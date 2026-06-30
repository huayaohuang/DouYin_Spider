# -*- coding: utf-8 -*-
"""企业数据层：批次、作者主数据、作品事实表、分析评分表。"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from analysis.db import connect, get_db_path

ENTERPRISE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS batch_runs (
    batch_id TEXT PRIMARY KEY,
    batch_name TEXT NOT NULL,
    campaign_name TEXT,
    work_count INTEGER DEFAULT 0,
    user_count INTEGER DEFAULT 0,
    author_count INTEGER DEFAULT 0,
    quality_score REAL,
    quality_ok INTEGER DEFAULT 0,
    status TEXT DEFAULT 'pending',
    meta_json TEXT,
    created_at TEXT,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS dim_author (
    author_key TEXT PRIMARY KEY,
    sec_uid TEXT,
    user_id TEXT,
    user_url TEXT,
    nickname TEXT,
    follower_count INTEGER DEFAULT 0,
    following_count INTEGER DEFAULT 0,
    aweme_count INTEGER DEFAULT 0,
    total_favorited INTEGER DEFAULT 0,
    signature TEXT,
    is_verified TEXT,
    source TEXT,
    updated_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_dim_author_sec_uid ON dim_author(sec_uid);
CREATE INDEX IF NOT EXISTS idx_dim_author_user_url ON dim_author(user_url);

CREATE TABLE IF NOT EXISTS fact_work_batch (
    work_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    author_key TEXT,
    keyword TEXT,
    spider TEXT DEFAULT 'search',
    work_url TEXT,
    work_type TEXT,
    title TEXT,
    desc TEXT,
    digg_count INTEGER DEFAULT 0,
    comment_count INTEGER DEFAULT 0,
    collect_count INTEGER DEFAULT 0,
    share_count INTEGER DEFAULT 0,
    topics_json TEXT,
    create_time_ms INTEGER,
    create_time TEXT,
    nickname TEXT,
    user_id TEXT,
    user_url TEXT,
    follower_count_raw INTEGER DEFAULT 0,
    product_hit INTEGER DEFAULT 0,
    niche_hit INTEGER DEFAULT 0,
    semantic_score REAL,
    crawled_at TEXT,
    PRIMARY KEY (work_id, batch_id)
);

CREATE INDEX IF NOT EXISTS idx_fact_work_batch ON fact_work_batch(batch_id);
CREATE INDEX IF NOT EXISTS idx_fact_work_author ON fact_work_batch(author_key);

CREATE TABLE IF NOT EXISTS dws_kol_score (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    author_key TEXT NOT NULL,
    nickname TEXT,
    user_url TEXT,
    kol_score REAL,
    promotion_fit_score REAL,
    semantic_score REAL,
    follower_tier TEXT,
    follower_count INTEGER DEFAULT 0,
    product_relevance_rate REAL,
    product_hit_works INTEGER DEFAULT 0,
    avg_digg REAL,
    scored_at TEXT,
    meta_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_dws_kol_batch ON dws_kol_score(batch_id, promotion_fit_score DESC);

CREATE TABLE IF NOT EXISTS dws_topic_daily (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    keyword TEXT,
    topic TEXT,
    work_count INTEGER DEFAULT 0,
    avg_digg REAL,
    total_digg INTEGER DEFAULT 0,
    scored_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_dws_topic_batch ON dws_topic_daily(batch_id);
"""


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def author_key_from_row(row: dict) -> str:
    for key in ("sec_uid", "user_url", "user_id", "nickname"):
        val = str(row.get(key) or "").strip()
        if val:
            return val
    return str(row.get("work_id") or "unknown")


def init_enterprise_db(conn: Optional[sqlite3.Connection] = None) -> sqlite3.Connection:
    conn = conn or connect()
    conn.executescript(ENTERPRISE_SCHEMA_SQL)
    conn.commit()
    return conn


def upsert_batch_run(
    conn: sqlite3.Connection,
    batch_id: str,
    batch_name: str,
    *,
    campaign_name: str = "",
    work_count: int = 0,
    user_count: int = 0,
    author_count: int = 0,
    quality_score: float = 0,
    quality_ok: bool = False,
    status: str = "running",
    meta: Optional[dict] = None,
) -> None:
    conn.execute(
        """
        INSERT INTO batch_runs (
            batch_id, batch_name, campaign_name, work_count, user_count,
            author_count, quality_score, quality_ok, status, meta_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(batch_id) DO UPDATE SET
            work_count=excluded.work_count,
            user_count=excluded.user_count,
            author_count=excluded.author_count,
            quality_score=excluded.quality_score,
            quality_ok=excluded.quality_ok,
            status=excluded.status,
            meta_json=excluded.meta_json,
            finished_at=excluded.finished_at
        """,
        (
            batch_id,
            batch_name,
            campaign_name,
            work_count,
            user_count,
            author_count,
            quality_score,
            1 if quality_ok else 0,
            status,
            json.dumps(meta or {}, ensure_ascii=False),
            _now_iso(),
        ),
    )


def finish_batch_run(
    conn: sqlite3.Connection,
    batch_id: str,
    status: str,
    meta: Optional[dict] = None,
) -> None:
    conn.execute(
        """
        UPDATE batch_runs
        SET status=?, finished_at=?, meta_json=COALESCE(?, meta_json)
        WHERE batch_id=?
        """,
        (status, _now_iso(), json.dumps(meta, ensure_ascii=False) if meta else None, batch_id),
    )


def upsert_dim_author(conn: sqlite3.Connection, row: dict, source: str = "merged") -> str:
    key = author_key_from_row(row)
    if not key or key == "unknown":
        return ""

    existing = conn.execute(
        "SELECT * FROM dim_author WHERE author_key=?", (key,)
    ).fetchone()

    def _int(val, default=0) -> int:
        try:
            return int(float(val or default))
        except (TypeError, ValueError):
            return default

    follower = _int(row.get("follower_count"))
    following = _int(row.get("following_count"))
    aweme = _int(row.get("aweme_count"))
    favorited = _int(row.get("total_favorited"))

    if existing:
        ex = dict(existing)
        if source == "user_search" or follower > _int(ex.get("follower_count")):
            follower = max(follower, _int(ex.get("follower_count")))
            following = max(following, _int(ex.get("following_count")))
            aweme = max(aweme, _int(ex.get("aweme_count")))
            favorited = max(favorited, _int(ex.get("total_favorited")))
        nickname = row.get("nickname") or ex.get("nickname") or ""
        signature = row.get("signature") or ex.get("signature") or ""
        user_url = row.get("user_url") or ex.get("user_url") or ""
        sec_uid = row.get("sec_uid") or ex.get("sec_uid") or ""
        user_id = str(row.get("user_id") or ex.get("user_id") or "")
        merged_source = "merged" if ex.get("source") != source else source
    else:
        nickname = row.get("nickname") or ""
        signature = row.get("signature") or ""
        user_url = row.get("user_url") or ""
        sec_uid = row.get("sec_uid") or ""
        user_id = str(row.get("user_id") or "")
        merged_source = source

    conn.execute(
        """
        INSERT INTO dim_author (
            author_key, sec_uid, user_id, user_url, nickname,
            follower_count, following_count, aweme_count, total_favorited,
            signature, is_verified, source, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(author_key) DO UPDATE SET
            sec_uid=excluded.sec_uid,
            user_id=excluded.user_id,
            user_url=excluded.user_url,
            nickname=excluded.nickname,
            follower_count=excluded.follower_count,
            following_count=excluded.following_count,
            aweme_count=excluded.aweme_count,
            total_favorited=excluded.total_favorited,
            signature=excluded.signature,
            is_verified=excluded.is_verified,
            source=excluded.source,
            updated_at=excluded.updated_at
        """,
        (
            key,
            sec_uid,
            user_id,
            user_url,
            nickname,
            follower,
            following,
            aweme,
            favorited,
            signature,
            str(row.get("is_verified") or ""),
            merged_source,
            _now_iso(),
        ),
    )
    return key


def upsert_fact_work(
    conn: sqlite3.Connection,
    batch_id: str,
    work: dict,
    *,
    keyword: str = "",
    spider: str = "search",
    product_hit: bool = False,
    niche_hit: bool = False,
    semantic_score: float = 0.0,
) -> None:
    author_key = author_key_from_row(work)
    topics = work.get("topics") or work.get("topics_list") or []
    if not isinstance(topics, list):
        topics = [str(topics)] if topics else []

    create_time_ms = work.get("create_time") or 0
    try:
        create_time_ms = int(create_time_ms)
    except (TypeError, ValueError):
        create_time_ms = 0

    create_time_str = ""
    if create_time_ms:
        create_time_str = datetime.fromtimestamp(create_time_ms / 1000).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    conn.execute(
        """
        INSERT INTO fact_work_batch (
            work_id, batch_id, author_key, keyword, spider,
            work_url, work_type, title, desc,
            digg_count, comment_count, collect_count, share_count,
            topics_json, create_time_ms, create_time,
            nickname, user_id, user_url, follower_count_raw,
            product_hit, niche_hit, semantic_score, crawled_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(work_id, batch_id) DO UPDATE SET
            author_key=excluded.author_key,
            digg_count=excluded.digg_count,
            comment_count=excluded.comment_count,
            collect_count=excluded.collect_count,
            share_count=excluded.share_count,
            product_hit=excluded.product_hit,
            niche_hit=excluded.niche_hit,
            semantic_score=excluded.semantic_score,
            crawled_at=excluded.crawled_at
        """,
        (
            str(work.get("work_id") or ""),
            batch_id,
            author_key,
            keyword or work.get("_bulk_keyword") or "",
            spider,
            work.get("work_url") or "",
            work.get("work_type") or "",
            work.get("title") or "",
            work.get("desc") or "",
            int(work.get("digg_count") or 0),
            int(work.get("comment_count") or 0),
            int(work.get("collect_count") or 0),
            int(work.get("share_count") or 0),
            json.dumps(topics, ensure_ascii=False),
            create_time_ms,
            create_time_str,
            work.get("nickname") or "",
            str(work.get("user_id") or ""),
            work.get("user_url") or "",
            int(work.get("follower_count") or 0),
            1 if product_hit else 0,
            1 if niche_hit else 0,
            float(semantic_score or 0),
            _now_iso(),
        ),
    )


def clear_dws_for_batch(conn: sqlite3.Connection, batch_id: str) -> None:
    conn.execute("DELETE FROM dws_kol_score WHERE batch_id=?", (batch_id,))
    conn.execute("DELETE FROM dws_topic_daily WHERE batch_id=?", (batch_id,))


def save_dws_kol_scores(conn: sqlite3.Connection, batch_id: str, rows: List[dict]) -> int:
    clear_dws_for_batch(conn, batch_id)
    for row in rows:
        conn.execute(
            """
            INSERT INTO dws_kol_score (
                batch_id, author_key, nickname, user_url,
                kol_score, promotion_fit_score, semantic_score,
                follower_tier, follower_count, product_relevance_rate,
                product_hit_works, avg_digg, scored_at, meta_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                row.get("author_key") or author_key_from_row(row),
                row.get("nickname", ""),
                row.get("user_url", ""),
                row.get("kol_score"),
                row.get("promotion_fit_score"),
                row.get("semantic_score"),
                row.get("follower_tier", ""),
                int(row.get("follower_count") or 0),
                row.get("product_relevance_rate"),
                int(row.get("product_hit_works") or 0),
                row.get("avg_digg"),
                _now_iso(),
                json.dumps(
                    {
                        k: row[k]
                        for k in (
                            "sample_titles",
                            "top_product_keywords",
                            "bulk_keywords",
                            "source",
                        )
                        if k in row
                    },
                    ensure_ascii=False,
                    default=str,
                ),
            ),
        )
    return len(rows)


def save_dws_topic_stats(conn: sqlite3.Connection, batch_id: str, keyword: str, topics: List[dict]) -> int:
    conn.execute("DELETE FROM dws_topic_daily WHERE batch_id=?", (batch_id,))
    for t in topics:
        conn.execute(
            """
            INSERT INTO dws_topic_daily (
                batch_id, keyword, topic, work_count, avg_digg, total_digg, scored_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                keyword,
                t.get("topic", ""),
                int(t.get("count") or 0),
                float(t.get("avg_digg") or 0),
                int(t.get("total_digg") or 0),
                _now_iso(),
            ),
        )
    return len(topics)


def get_batch_run(conn: sqlite3.Connection, batch_id: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM batch_runs WHERE batch_id=?", (batch_id,)).fetchone()
    return dict(row) if row else None


def list_batch_runs(conn: sqlite3.Connection, limit: int = 20) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM batch_runs ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]
