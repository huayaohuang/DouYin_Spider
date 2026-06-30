# -*- coding: utf-8 -*-
"""企业数据分析流水线：DQA 门禁 → ETL → 宽表 → 建模打分 → 持久化。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from loguru import logger

from analysis.enterprise_db import (
    finish_batch_run,
    init_enterprise_db,
    save_dws_kol_scores,
    save_dws_topic_stats,
    upsert_batch_run,
)
from analysis.dqa import run_dqa_gate
from analysis.enterprise_config import load_enterprise_data_config, pipeline_defaults
from analysis.etl import ingest_batch
from analysis.kol_screening import score_kol_row
from analysis.load_data import prepare_works_df
from analysis.product_kol_match import analyze_product_kol_campaign
from analysis.semantic import match_score
from analysis.topic_research import analyze_topic_research
from analysis.wide_table import build_works_wide

DEFAULT_MIN_QUALITY = 80


def _author_semantic_score(row: dict, product_keywords: List[str], niche_keywords: List[str]) -> float:
    parts = [
        " ".join(row.get("sample_titles") or []),
        str(row.get("author_signature") or row.get("signature") or ""),
    ]
    return match_score(" ".join(parts), list(product_keywords) + list(niche_keywords))


def run_batch_analysis_pipeline(
    batch_id: str,
    works: List[dict],
    users: Optional[List[dict]] = None,
    *,
    batch_name: str = "",
    campaign_name: str = "",
    product_name: str = "",
    product_keywords: Optional[List[str]] = None,
    niche_keywords: Optional[List[str]] = None,
    min_quality_score: int = DEFAULT_MIN_QUALITY,
    block_on_quality_fail: bool = False,
    top_n: int = 20,
    use_semantic: bool = True,
    ods_stats: Optional[Dict[str, Any]] = None,
    ods_lineage: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    企业标准分析流水线：
    1. ODS 已在 enterprise_service 完成标准化（传入 ods_stats/lineage）
    2. DQA 质量门禁（可阻断）
    3. ETL 入库 + 作者主数据 (DWD)
    4. 宽表构建
    5. 选题 / KOL / 推广分析
    6. DWS 评分持久化
    """
    ent_cfg = load_enterprise_data_config()
    analysis_version = str(ent_cfg.get("pipeline", {}).get("analysis_version", "1.0"))

    users = users or []
    product_keywords = product_keywords or ([product_name] if product_name else [])
    niche_keywords = niche_keywords or pipeline_defaults().get("default_niche_keywords") or [
        "美食", "探店", "吃货", "种草", "推荐"
    ]

    works_df = prepare_works_df(pd.DataFrame(works)) if works else pd.DataFrame()
    users_df = pd.DataFrame(users) if users else pd.DataFrame()
    dqa = run_dqa_gate(works_df, users_df, min_quality_score=min_quality_score)

    quality_score = int(dqa["score"])
    quality_ok = bool(dqa["ok"])
    quality_works = dqa["works_check"]
    quality_users = dqa["users_check"]

    if block_on_quality_fail and dqa.get("blocked"):
        logger.warning("质量门禁阻断: score={} < {}", quality_score, min_quality_score)
        conn = init_enterprise_db()
        try:
            upsert_batch_run(
                conn,
                batch_id,
                batch_name or batch_id,
                campaign_name=campaign_name,
                work_count=len(works),
                user_count=len(users),
                quality_score=quality_score,
                quality_ok=False,
                status="blocked_quality",
                meta={
                    "analysis_version": analysis_version,
                    "dqa": dqa,
                    "ods_stats": ods_stats,
                    "ods_lineage": ods_lineage,
                },
            )
            conn.commit()
        finally:
            conn.close()
        return {
            "ok": False,
            "blocked": True,
            "reason": "quality_gate",
            "batch_id": batch_id,
            "quality_score": quality_score,
            "quality_works": quality_works,
            "quality_users": quality_users,
            "dqa": dqa,
            "ods_stats": ods_stats,
            "ods_lineage": ods_lineage,
            "analysis_version": analysis_version,
        }

    etl_stats = ingest_batch(
        batch_id,
        works,
        users,
        batch_name=batch_name or batch_id,
        campaign_name=campaign_name or product_name,
        product_keywords=product_keywords,
        niche_keywords=niche_keywords,
    )

    wide_df = build_works_wide(batch_id)
    if wide_df.empty and works:
        wide_df = works_df

    keyword = campaign_name or batch_name or batch_id
    topic_result = analyze_topic_research(wide_df, keyword) if not wide_df.empty else None

    kol_analysis = None
    if product_name or product_keywords:
        kol_analysis = analyze_product_kol_campaign(
            wide_df.to_dict("records") if not wide_df.empty else works,
            users_df_data=users,
            product_name=product_name or (product_keywords[0] if product_keywords else ""),
            product_keywords=product_keywords,
            niche_keywords=niche_keywords,
            top_n=top_n,
            use_semantic=use_semantic,
        )

    conn = init_enterprise_db()
    try:
        if topic_result:
            save_dws_topic_stats(
                conn,
                batch_id,
                keyword,
                topic_result.get("topic_engagement") or [],
            )

        dws_rows = []
        if kol_analysis and kol_analysis.get("top_kols"):
            for kol in kol_analysis["top_kols"]:
                sem = kol.get("semantic_score")
                if sem is None:
                    sem = _author_semantic_score(kol, product_keywords, niche_keywords)
                row = dict(kol)
                row["author_key"] = kol.get("user_url") or kol.get("nickname") or ""
                row["semantic_score"] = sem
                dws_rows.append(row)
            save_dws_kol_scores(conn, batch_id, dws_rows)
        elif not wide_df.empty:
            author_groups = wide_df.groupby("author_key", dropna=False)
            for author_key, grp in author_groups:
                if not author_key:
                    continue
                row_s = grp.iloc[0]
                kol_row = pd.Series({
                    "nickname": row_s.get("nickname"),
                    "user_url": row_s.get("user_url"),
                    "follower_count": row_s.get("follower_count"),
                    "aweme_count": row_s.get("author_aweme_count"),
                    "total_favorited": row_s.get("author_total_favorited"),
                })
                scored = score_kol_row(kol_row)
                scored["author_key"] = author_key
                scored["promotion_fit_score"] = scored["kol_score"]
                dws_rows.append(scored)
            if dws_rows:
                save_dws_kol_scores(conn, batch_id, dws_rows)

        upsert_batch_run(
            conn,
            batch_id,
            batch_name or batch_id,
            campaign_name=campaign_name or product_name,
            work_count=len(works),
            user_count=len(users),
            author_count=etl_stats.get("author_count", 0),
            quality_score=quality_score,
            quality_ok=quality_ok,
            status="success",
            meta={
                "analysis_version": analysis_version,
                "dqa": dqa,
                "quality_works": quality_works,
                "quality_users": quality_users,
                "etl": etl_stats,
                "ods_stats": ods_stats,
                "ods_lineage": ods_lineage,
            },
        )
        finish_batch_run(
            conn,
            batch_id,
            "success",
            meta={
                "analysis_version": analysis_version,
                "topic_ideas": (topic_result or {}).get("topic_ideas", [])[:3],
                "top_kol": (kol_analysis or {}).get("top_kols", [{}])[0].get("nickname")
                if kol_analysis and kol_analysis.get("top_kols")
                else None,
            },
        )
        conn.commit()
    finally:
        conn.close()

    report = {
        "ok": True,
        "blocked": False,
        "batch_id": batch_id,
        "analysis_version": analysis_version,
        "quality_score": quality_score,
        "quality_ok": quality_ok,
        "quality_works": quality_works,
        "quality_users": quality_users,
        "dqa": dqa,
        "ods_stats": ods_stats,
        "ods_lineage": ods_lineage,
        "etl": etl_stats,
        "wide_table_rows": len(wide_df),
        "topic_summary": topic_result["summary"] if topic_result else None,
        "topic_ideas": topic_result["topic_ideas"][:5] if topic_result else [],
        "kol_analysis": kol_analysis,
        "dws_kol_count": len(kol_analysis.get("top_kols", [])) if kol_analysis else 0,
    }
    return report


def run_pipeline_from_jsonl(
    batch_id: str,
    works_jsonl: Path,
    users_jsonl: Optional[Path] = None,
    **kwargs,
) -> Dict[str, Any]:
    """从 bulk master JSONL 运行企业流水线（ODS→DQA→ETL→DWS）。"""
    from analysis.enterprise_service import run_enterprise_analysis

    works = []
    for line in works_jsonl.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        works.append(obj.get("work_info") or obj)

    users = []
    if users_jsonl and users_jsonl.exists():
        for line in users_jsonl.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            users.append(obj.get("user_info") or obj)

    report, _ = run_enterprise_analysis(
        batch_id,
        works,
        users,
        batch_name=batch_id,
        source="jsonl",
        source_path=str(works_jsonl),
        **kwargs,
    )
    return report
