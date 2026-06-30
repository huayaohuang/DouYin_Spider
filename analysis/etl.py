# -*- coding: utf-8 -*-
"""ODS → DWD：批次作品/达人入库、打标、作者主数据合并。"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from analysis.enterprise_db import (
    author_key_from_row,
    init_enterprise_db,
    upsert_batch_run,
    upsert_dim_author,
    upsert_fact_work,
)
from analysis.semantic import match_score


def _text_blob(row: dict) -> str:
    parts = [
        str(row.get("title") or ""),
        str(row.get("desc") or ""),
        str(row.get("signature") or ""),
    ]
    topics = row.get("topics") or row.get("topics_list") or []
    if isinstance(topics, list):
        parts.extend(str(t) for t in topics)
    return " ".join(parts)


def _tag_hits(
    text: str,
    product_keywords: Sequence[str],
    niche_keywords: Sequence[str],
) -> Tuple[bool, bool, float]:
    text_l = text.lower()
    product_hit = any(kw and kw.lower() in text_l for kw in product_keywords)
    niche_hit = any(kw and kw.lower() in text_l for kw in niche_keywords)
    all_kws = list(product_keywords) + list(niche_keywords)
    semantic = match_score(text, all_kws) if all_kws else 0.0
    return product_hit, niche_hit, semantic


def ingest_batch(
    batch_id: str,
    works: List[dict],
    users: Optional[List[dict]] = None,
    *,
    batch_name: str = "",
    campaign_name: str = "",
    product_keywords: Optional[List[str]] = None,
    niche_keywords: Optional[List[str]] = None,
    spider: str = "bulk",
) -> Dict[str, Any]:
    """将 bulk / JSONL 批次写入企业表（fact_work_batch + dim_author）。"""
    product_keywords = product_keywords or []
    niche_keywords = niche_keywords or ["美食", "探店", "吃货", "种草", "推荐"]

    conn = init_enterprise_db()
    try:
        upsert_batch_run(
            conn,
            batch_id,
            batch_name or batch_id,
            campaign_name=campaign_name,
            status="running",
        )

        author_keys = set()
        for work in works:
            key = author_key_from_row(work)
            if key:
                author_keys.add(key)
                upsert_dim_author(conn, work, source="work_aggregate")

        for user in users or []:
            key = upsert_dim_author(conn, user, source="user_search")
            if key:
                author_keys.add(key)

        for work in works:
            text = _text_blob(work)
            product_hit, niche_hit, semantic = _tag_hits(
                text, product_keywords, niche_keywords
            )
            upsert_fact_work(
                conn,
                batch_id,
                work,
                keyword=work.get("_bulk_keyword") or "",
                spider=spider,
                product_hit=product_hit,
                niche_hit=niche_hit,
                semantic_score=semantic,
            )

        conn.commit()
        return {
            "batch_id": batch_id,
            "work_count": len(works),
            "user_count": len(users or []),
            "author_count": len(author_keys),
        }
    finally:
        conn.close()


def enrich_authors_from_users(batch_id: str, users: List[dict]) -> int:
    """用 user_search 结果覆盖/补全 dim_author。"""
    conn = init_enterprise_db()
    count = 0
    try:
        for user in users:
            if upsert_dim_author(conn, user, source="user_search"):
                count += 1
        conn.commit()
        return count
    finally:
        conn.close()
