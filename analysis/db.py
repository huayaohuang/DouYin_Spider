"""SQLite 存储：作品 / 评论 / 用户。"""
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "datas" / "douyin.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS works (
    work_id TEXT PRIMARY KEY,
    track TEXT,
    spider TEXT,
    work_url TEXT,
    work_type TEXT,
    title TEXT,
    desc TEXT,
    digg_count INTEGER DEFAULT 0,
    comment_count INTEGER DEFAULT 0,
    collect_count INTEGER DEFAULT 0,
    share_count INTEGER DEFAULT 0,
    topics TEXT,
    create_time_ms INTEGER,
    create_time TEXT,
    nickname TEXT,
    user_id TEXT,
    user_url TEXT,
    follower_count INTEGER DEFAULT 0,
    crawled_at TEXT
);

CREATE TABLE IF NOT EXISTS comments (
    comment_id TEXT PRIMARY KEY,
    work_id TEXT,
    track TEXT,
    content TEXT,
    digg_count INTEGER DEFAULT 0,
    nickname TEXT,
    is_reply INTEGER DEFAULT 0,
    create_time TEXT,
    crawled_at TEXT
);

CREATE TABLE IF NOT EXISTS authors (
    sec_uid TEXT PRIMARY KEY,
    track TEXT,
    uid TEXT,
    user_id TEXT,
    nickname TEXT,
    follower_count INTEGER DEFAULT 0,
    following_count INTEGER DEFAULT 0,
    aweme_count INTEGER DEFAULT 0,
    crawled_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_works_track ON works(track);
CREATE INDEX IF NOT EXISTS idx_works_crawled ON works(crawled_at);
CREATE INDEX IF NOT EXISTS idx_comments_work ON comments(work_id);
CREATE INDEX IF NOT EXISTS idx_comments_track ON comments(track);
"""


def get_db_path() -> Path:
    custom = os.getenv("DOUYIN_DB_PATH", "").strip()
    if custom:
        return Path(custom)
    return DEFAULT_DB_PATH


def connect(db_path: Path = None) -> sqlite3.Connection:
    db_path = db_path or get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    try:
        from analysis.enterprise_db import init_enterprise_db

        init_enterprise_db(conn)
    except ImportError:
        pass


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _topics_json(topics) -> str:
    if isinstance(topics, list):
        return json.dumps(topics, ensure_ascii=False)
    if isinstance(topics, str):
        return json.dumps([t.strip() for t in topics.split(",") if t.strip()], ensure_ascii=False)
    return "[]"


def upsert_work(conn, work_info: dict, track: str, spider: str) -> None:
    create_time_ms = work_info.get("create_time") or 0
    try:
        create_time_ms = int(create_time_ms)
    except (TypeError, ValueError):
        create_time_ms = 0

    create_time_str = ""
    if create_time_ms:
        create_time_str = datetime.fromtimestamp(create_time_ms / 1000).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    follower = work_info.get("follower_count", 0)
    try:
        follower = int(follower)
    except (TypeError, ValueError):
        follower = 0

    conn.execute(
        """
        INSERT INTO works (
            work_id, track, spider, work_url, work_type, title, desc,
            digg_count, comment_count, collect_count, share_count, topics,
            create_time_ms, create_time, nickname, user_id, user_url,
            follower_count, crawled_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(work_id) DO UPDATE SET
            track=excluded.track,
            digg_count=excluded.digg_count,
            comment_count=excluded.comment_count,
            collect_count=excluded.collect_count,
            share_count=excluded.share_count,
            topics=excluded.topics,
            crawled_at=excluded.crawled_at
        """,
        (
            str(work_info.get("work_id", "")),
            track,
            spider,
            work_info.get("work_url", ""),
            work_info.get("work_type", ""),
            work_info.get("title", ""),
            work_info.get("desc", ""),
            int(work_info.get("digg_count") or 0),
            int(work_info.get("comment_count") or 0),
            int(work_info.get("collect_count") or 0),
            int(work_info.get("share_count") or 0),
            _topics_json(work_info.get("topics", [])),
            create_time_ms,
            create_time_str,
            work_info.get("nickname", ""),
            str(work_info.get("user_id", "")),
            work_info.get("user_url", ""),
            follower,
            _now_iso(),
        ),
    )


def upsert_comment(conn, comment_info: dict, track: str) -> None:
    is_reply = 1 if comment_info.get("is_reply") == "是" else 0
    conn.execute(
        """
        INSERT INTO comments (
            comment_id, work_id, track, content, digg_count,
            nickname, is_reply, create_time, crawled_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(comment_id) DO UPDATE SET
            digg_count=excluded.digg_count,
            crawled_at=excluded.crawled_at
        """,
        (
            str(comment_info.get("comment_id", "")),
            str(comment_info.get("work_id", "")),
            track,
            comment_info.get("content", ""),
            int(comment_info.get("digg_count") or 0),
            comment_info.get("nickname", ""),
            is_reply,
            comment_info.get("create_time", ""),
            _now_iso(),
        ),
    )


def upsert_author(conn, user_info: dict, track: str) -> None:
    sec_uid = user_info.get("sec_uid", "")
    if not sec_uid:
        return
    conn.execute(
        """
        INSERT INTO authors (
            sec_uid, track, uid, user_id, nickname,
            follower_count, following_count, aweme_count, crawled_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(sec_uid) DO UPDATE SET
            follower_count=excluded.follower_count,
            following_count=excluded.following_count,
            aweme_count=excluded.aweme_count,
            crawled_at=excluded.crawled_at
        """,
        (
            sec_uid,
            track,
            str(user_info.get("uid", "")),
            str(user_info.get("user_id", "")),
            user_info.get("nickname", ""),
            int(user_info.get("follower_count") or 0),
            int(user_info.get("following_count") or 0),
            int(user_info.get("aweme_count") or 0),
            _now_iso(),
        ),
    )
