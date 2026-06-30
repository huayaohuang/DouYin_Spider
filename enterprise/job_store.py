"""SQLite 任务队列 — 支持入队、认领、重试、状态查询。"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from enterprise.config import db_path

_lock = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS crawl_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    task_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    priority INTEGER NOT NULL DEFAULT 0,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 3,
    worker_id TEXT,
    result_json TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    lease_until TEXT
);

CREATE INDEX IF NOT EXISTS idx_jobs_status_priority
    ON crawl_jobs(status, priority DESC, id ASC);

CREATE TABLE IF NOT EXISTS platform_circuit (
    platform TEXT PRIMARY KEY,
    fail_streak INTEGER NOT NULL DEFAULT 0,
    open_until TEXT,
    updated_at TEXT
);
"""


@dataclass
class CrawlJob:
    id: int
    platform: str
    task_type: str
    payload: dict
    status: str
    priority: int
    retry_count: int
    max_retries: int
    worker_id: Optional[str]
    result: Optional[dict]
    error_message: Optional[str]
    created_at: str
    started_at: Optional[str]
    finished_at: Optional[str]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def _conn():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _lock:
        with _conn() as conn:
            conn.executescript(_SCHEMA)


def enqueue_job(
    platform: str,
    task_type: str,
    payload: dict,
    *,
    priority: int = 0,
    max_retries: int = 3,
) -> int:
    init_db()
    with _lock:
        with _conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO crawl_jobs
                (platform, task_type, payload_json, priority, max_retries, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (platform, task_type, json.dumps(payload, ensure_ascii=False), priority, max_retries, _now()),
            )
            return int(cur.lastrowid)


def reclaim_stale_jobs(lease_sec: int) -> int:
    """将超时 running 任务重置为 pending。"""
    init_db()
    now = _now()
    with _lock:
        with _conn() as conn:
            cur = conn.execute(
                """
                UPDATE crawl_jobs
                SET status='pending', worker_id=NULL, started_at=NULL, lease_until=NULL
                WHERE status='running' AND lease_until IS NOT NULL AND lease_until < ?
                """,
                (now,),
            )
            return cur.rowcount


def claim_next_job(worker_id: str, lease_sec: int = 600) -> Optional[CrawlJob]:
    init_db()
    reclaim_stale_jobs(lease_sec)
    lease_until = (datetime.now() + timedelta(seconds=lease_sec)).isoformat(timespec="seconds")
    with _lock:
        with _conn() as conn:
            row = conn.execute(
                """
                SELECT id FROM crawl_jobs
                WHERE status='pending'
                ORDER BY priority DESC, id ASC
                LIMIT 1
                """
            ).fetchone()
            if not row:
                return None
            job_id = row["id"]
            conn.execute(
                """
                UPDATE crawl_jobs
                SET status='running', worker_id=?, started_at=?, lease_until=?
                WHERE id=? AND status='pending'
                """,
                (worker_id, _now(), lease_until, job_id),
            )
            job_row = conn.execute("SELECT * FROM crawl_jobs WHERE id=?", (job_id,)).fetchone()
            return _row_to_job(job_row) if job_row else None


def complete_job(job_id: int, result: dict) -> None:
    with _lock:
        with _conn() as conn:
            conn.execute(
                """
                UPDATE crawl_jobs
                SET status='success', result_json=?, finished_at=?, lease_until=NULL, error_message=NULL
                WHERE id=?
                """,
                (json.dumps(result, ensure_ascii=False), _now(), job_id),
            )
            platform = conn.execute("SELECT platform FROM crawl_jobs WHERE id=?", (job_id,)).fetchone()
            if platform:
                _reset_circuit(conn, platform["platform"])


def fail_job(job_id: int, error: str, *, retry: bool) -> None:
    with _lock:
        with _conn() as conn:
            row = conn.execute("SELECT * FROM crawl_jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                return
            retry_count = int(row["retry_count"]) + 1
            max_retries = int(row["max_retries"])
            platform = row["platform"]

            if retry and retry_count < max_retries:
                conn.execute(
                    """
                    UPDATE crawl_jobs
                    SET status='pending', retry_count=?, error_message=?, worker_id=NULL,
                        started_at=NULL, lease_until=NULL
                    WHERE id=?
                    """,
                    (retry_count, error[:500], job_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE crawl_jobs
                    SET status='failed', retry_count=?, error_message=?, finished_at=?, lease_until=NULL
                    WHERE id=?
                    """,
                    (retry_count, error[:500], _now(), job_id),
                )
            _record_circuit_fail(conn, platform)


def _reset_circuit(conn, platform: str) -> None:
    conn.execute(
        """
        INSERT INTO platform_circuit(platform, fail_streak, open_until, updated_at)
        VALUES (?, 0, NULL, ?)
        ON CONFLICT(platform) DO UPDATE SET fail_streak=0, open_until=NULL, updated_at=excluded.updated_at
        """,
        (platform, _now()),
    )


def _record_circuit_fail(conn, platform: str) -> None:
    from enterprise.config import load_enterprise_config

    threshold = int(load_enterprise_config()["circuit_breaker"]["fail_threshold"])
    cooldown = int(load_enterprise_config()["circuit_breaker"]["cooldown_sec"])
    row = conn.execute(
        "SELECT fail_streak FROM platform_circuit WHERE platform=?", (platform,)
    ).fetchone()
    streak = (int(row["fail_streak"]) if row else 0) + 1
    open_until = None
    if streak >= threshold:
        open_until = (datetime.now() + timedelta(seconds=cooldown)).isoformat(timespec="seconds")
    conn.execute(
        """
        INSERT INTO platform_circuit(platform, fail_streak, open_until, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(platform) DO UPDATE SET
            fail_streak=excluded.fail_streak,
            open_until=excluded.open_until,
            updated_at=excluded.updated_at
        """,
        (platform, streak, open_until, _now()),
    )


def is_platform_open(platform: str) -> bool:
    init_db()
    with _conn() as conn:
        row = conn.execute(
            "SELECT open_until FROM platform_circuit WHERE platform=?", (platform,)
        ).fetchone()
        if not row or not row["open_until"]:
            return False
        return row["open_until"] > _now()


def list_jobs(status: Optional[str] = None, limit: int = 50) -> List[CrawlJob]:
    init_db()
    with _conn() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM crawl_jobs WHERE status=? ORDER BY id DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM crawl_jobs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_row_to_job(r) for r in rows]


def job_stats() -> Dict[str, int]:
    init_db()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) AS c FROM crawl_jobs GROUP BY status"
        ).fetchall()
        return {r["status"]: int(r["c"]) for r in rows}


def _row_to_job(row: sqlite3.Row) -> CrawlJob:
    return CrawlJob(
        id=int(row["id"]),
        platform=row["platform"],
        task_type=row["task_type"],
        payload=json.loads(row["payload_json"]),
        status=row["status"],
        priority=int(row["priority"]),
        retry_count=int(row["retry_count"]),
        max_retries=int(row["max_retries"]),
        worker_id=row["worker_id"],
        result=json.loads(row["result_json"]) if row["result_json"] else None,
        error_message=row["error_message"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )
