# -*- coding: utf-8 -*-
"""DWD → DWS 宽表：作品 + 作者主数据，供分析模块统一读取。"""
from __future__ import annotations

import json
from typing import Optional

import pandas as pd

from analysis.enterprise_db import init_enterprise_db
from analysis.load_data import prepare_works_df


def build_works_wide(batch_id: str) -> pd.DataFrame:
    """从 fact_work_batch JOIN dim_author 构建分析宽表。"""
    conn = init_enterprise_db()
    try:
        sql = """
        SELECT
            f.work_id,
            f.batch_id,
            f.author_key,
            f.keyword,
            f.spider,
            f.work_url,
            f.work_type,
            f.title,
            f.desc,
            f.digg_count,
            f.comment_count,
            f.collect_count,
            f.share_count,
            f.topics_json AS topics,
            f.create_time_ms,
            f.create_time,
            f.nickname,
            f.user_id,
            f.user_url,
            f.product_hit,
            f.niche_hit,
            f.semantic_score,
            COALESCE(a.follower_count, f.follower_count_raw, 0) AS follower_count,
            COALESCE(a.aweme_count, 0) AS author_aweme_count,
            COALESCE(a.total_favorited, 0) AS author_total_favorited,
            COALESCE(a.signature, '') AS author_signature,
            COALESCE(a.following_count, 0) AS author_following_count,
            COALESCE(a.is_verified, '') AS author_verified,
            a.sec_uid AS author_sec_uid
        FROM fact_work_batch f
        LEFT JOIN dim_author a ON f.author_key = a.author_key
        WHERE f.batch_id = ?
        ORDER BY f.digg_count DESC
        """
        df = pd.read_sql_query(sql, conn, params=(batch_id,))
    finally:
        conn.close()

    if df.empty:
        return df

    def _parse_topics(val):
        if isinstance(val, list):
            return val
        if not val:
            return []
        try:
            return json.loads(val)
        except (json.JSONDecodeError, TypeError):
            return []

    df["topics_list"] = df["topics"].apply(_parse_topics)
    df["track"] = batch_id
    df = prepare_works_df(df)

    df["engagement_rate"] = (
        df["engagement"] / df["follower_count"].clip(lower=1) * 100
    ).round(4)
    df["product_hit"] = df["product_hit"].astype(bool)
    df["niche_hit"] = df["niche_hit"].astype(bool)
    return df


def load_kol_scores(batch_id: str, top_n: int = 50) -> pd.DataFrame:
    conn = init_enterprise_db()
    try:
        df = pd.read_sql_query(
            """
            SELECT * FROM dws_kol_score
            WHERE batch_id=?
            ORDER BY promotion_fit_score DESC
            LIMIT ?
            """,
            conn,
            params=(batch_id, top_n),
        )
    finally:
        conn.close()
    return df


def load_topic_stats(batch_id: str) -> pd.DataFrame:
    conn = init_enterprise_db()
    try:
        df = pd.read_sql_query(
            "SELECT * FROM dws_topic_daily WHERE batch_id=? ORDER BY avg_digg DESC",
            conn,
            params=(batch_id,),
        )
    finally:
        conn.close()
    return df


def list_batches(limit: int = 20) -> pd.DataFrame:
    conn = init_enterprise_db()
    try:
        df = pd.read_sql_query(
            "SELECT * FROM batch_runs ORDER BY created_at DESC LIMIT ?",
            conn,
            params=(limit,),
        )
    finally:
        conn.close()
    return df
