"""从 SQLite 或 Excel 加载分析数据。"""
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd

from analysis.db import connect, init_db

EXCEL_COLUMN_MAP = {
    "作品id": "work_id",
    "作品url": "work_url",
    "作品类型": "work_type",
    "作品标题": "title",
    "描述": "desc",
    "点赞数量": "digg_count",
    "评论数量": "comment_count",
    "收藏数量": "collect_count",
    "分享数量": "share_count",
    "标签": "topics",
    "上传时间": "create_time",
    "用户主页url": "user_url",
    "用户id": "user_id",
    "昵称": "nickname",
    "粉丝数量": "follower_count",
}


def _parse_create_time(series: pd.Series) -> pd.Series:
    """解析上传时间：支持 datetime、日期字符串、Unix 秒/毫秒时间戳。"""
    if series.empty:
        return pd.Series(dtype="datetime64[ns]")

    if pd.api.types.is_datetime64_any_dtype(series):
        return series

    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().sum() >= max(len(series) // 2, 1):
        median = numeric.dropna().median()
        if median > 1e12:
            unit = "ms"
        elif median > 1e9:
            unit = "s"
        else:
            unit = None
        if unit:
            return pd.to_datetime(numeric, unit=unit, errors="coerce", utc=True).dt.tz_localize(None)
        return pd.to_datetime(numeric, errors="coerce", utc=True).dt.tz_localize(None)

    return pd.to_datetime(series, errors="coerce", utc=True).dt.tz_localize(None)


def _parse_topics(value) -> list:
    if isinstance(value, list):
        return value
    if not value or (isinstance(value, float) and pd.isna(value)):
        return []
    text = str(value)
    if text.startswith("["):
        try:
            return json.loads(text.replace("'", '"'))
        except json.JSONDecodeError:
            pass
    return [t.strip() for t in text.split(",") if t.strip()]


def load_works_from_db(track: str = "", days: int = 0) -> pd.DataFrame:
    conn = connect()
    init_db(conn)
    sql = "SELECT * FROM works WHERE 1=1"
    params = []
    if track:
        sql += " AND track = ?"
        params.append(track)
    if days > 0:
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        sql += " AND crawled_at >= ?"
        params.append(since)
    sql += " ORDER BY digg_count DESC"
    df = pd.read_sql_query(sql, conn, params=params)
    conn.close()
    if df.empty:
        return df
    df["topics_list"] = df["topics"].apply(_parse_topics)
    for col in ("digg_count", "comment_count", "collect_count", "share_count", "follower_count"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
    return df


def load_works_from_excel(excel_path: str) -> pd.DataFrame:
    path = Path(excel_path)
    if not path.exists():
        raise FileNotFoundError(f"Excel 不存在: {path}")

    raw = pd.read_excel(path)
    rename = {k: v for k, v in EXCEL_COLUMN_MAP.items() if k in raw.columns}
    df = raw.rename(columns=rename)
    if "work_id" not in df.columns:
        raise ValueError("Excel 缺少作品 id 列，请使用爬虫导出的标准格式")

    df["track"] = path.stem
    df["topics_list"] = df.get("topics", pd.Series([""] * len(df))).apply(_parse_topics)

    for col in ("digg_count", "comment_count", "collect_count", "share_count", "follower_count"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
        else:
            df[col] = 0

    if "create_time" in df.columns:
        df["create_time"] = _parse_create_time(df["create_time"])
        df["publish_hour"] = df["create_time"].dt.hour
    else:
        df["publish_hour"] = None

    df["engagement"] = df["digg_count"] + df["comment_count"] + df["share_count"]
    return df


def load_comments_from_db(track: str = "", days: int = 0) -> pd.DataFrame:
    conn = connect()
    init_db(conn)
    sql = "SELECT * FROM comments WHERE 1=1"
    params = []
    if track:
        sql += " AND track = ?"
        params.append(track)
    if days > 0:
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        sql += " AND crawled_at >= ?"
        params.append(since)
    df = pd.read_sql_query(sql, conn, params=params)
    conn.close()
    return df


def prepare_works_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    if "topics_list" not in df.columns:
        df["topics_list"] = df.get("topics", pd.Series([""] * len(df))).apply(_parse_topics)

    if "create_time_ms" in df.columns and df["create_time_ms"].notna().any():
        df["create_time"] = pd.to_datetime(df["create_time_ms"], unit="ms", errors="coerce")
    elif "create_time" in df.columns:
        df["create_time"] = _parse_create_time(df["create_time"])

    if "create_time" in df.columns:
        df["publish_hour"] = df["create_time"].dt.hour

    for col in ("digg_count", "comment_count", "share_count", "follower_count"):
        if col not in df.columns:
            df[col] = 0
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

    df["engagement"] = df["digg_count"] + df["comment_count"] + df["share_count"]
    return df


USER_EXCEL_MAP = {
    "uid": "uid",
    "抖音号": "user_id",
    "sec_uid": "sec_uid",
    "主页url": "user_url",
    "昵称": "nickname",
    "签名": "signature",
    "头像url": "avatar_url",
    "粉丝数": "follower_count",
    "关注数": "following_count",
    "获赞数": "total_favorited",
    "作品数": "aweme_count",
    "性别": "gender",
    "ip归属地": "ip_location",
    "认证信息": "is_verified",
}


def load_users_from_excel(excel_path: str) -> pd.DataFrame:
    path = Path(excel_path)
    if not path.exists():
        raise FileNotFoundError(f"Excel 不存在: {path}")
    raw = pd.read_excel(path)
    rename = {k: v for k, v in USER_EXCEL_MAP.items() if k in raw.columns}
    df = raw.rename(columns=rename)
    for col in ("follower_count", "following_count", "total_favorited", "aweme_count"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
        else:
            df[col] = 0
    return df


def load_works_from_jsonl(jsonl_path: str) -> pd.DataFrame:
    """从 works_master / JSONL 加载作品并标准化。"""
    import json
    from pathlib import Path

    path = Path(jsonl_path)
    if not path.exists():
        raise FileNotFoundError(f"JSONL 不存在: {path}")
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        rows.append(obj.get("work_info") or obj)
    return prepare_works_df(pd.DataFrame(rows))


def load_works_from_batch(batch_id: str) -> pd.DataFrame:
    """从企业宽表加载批次作品（含作者主数据 enrichment）。"""
    from analysis.wide_table import build_works_wide

    return build_works_wide(batch_id)


def load_kol_from_batch(batch_id: str, top_n: int = 50) -> pd.DataFrame:
    """从 DWS 加载批次 KOL 评分。"""
    from analysis.wide_table import load_kol_scores

    return load_kol_scores(batch_id, top_n=top_n)


def list_analysis_batches(limit: int = 20) -> pd.DataFrame:
    """列出已入库的分析批次。"""
    from analysis.wide_table import list_batches

    return list_batches(limit=limit)


def list_user_excel_files(excel_dir: Path) -> list:
    if not excel_dir.exists():
        return []
    return sorted(
        [p for p in excel_dir.glob("*.xlsx") if p.name.startswith("users_") or "达人" in p.name],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
