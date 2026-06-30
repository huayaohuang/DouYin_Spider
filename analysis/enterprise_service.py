# -*- coding: utf-8 -*-
"""企业分析统一入口：Dashboard / bulk / CLI 共用同一套 ODS→DQA→Pipeline。"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from analysis.enterprise_config import (
    default_niche_keywords,
    load_enterprise_data_config,
    pipeline_defaults,
)
from analysis.load_data import load_works_from_batch, load_works_from_excel, prepare_works_df
from analysis.pipeline import run_batch_analysis_pipeline
from analysis.ods import ingest_ods_users, ingest_ods_works


def make_batch_id(prefix: str, seed: str = "") -> str:
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", (seed or "batch").strip())[:32] or "batch"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{safe}_{stamp}"


def works_records_from_excel(excel_path: str | Path) -> List[dict]:
    df = load_works_from_excel(str(excel_path))
    return df.to_dict("records")


def run_enterprise_analysis(
    batch_id: str,
    works: List[dict],
    users: Optional[List[dict]] = None,
    *,
    batch_name: str = "",
    campaign_name: str = "",
    product_name: str = "",
    product_keywords: Optional[List[str]] = None,
    niche_keywords: Optional[List[str]] = None,
    source: str = "crawl",
    source_path: str = "",
    block_on_quality_fail: Optional[bool] = None,
    min_quality_score: Optional[int] = None,
    use_semantic: Optional[bool] = None,
    top_n: Optional[int] = None,
    save_report_dir: Optional[Path] = None,
) -> Tuple[Dict[str, Any], pd.DataFrame]:
    """
    企业标准分析入口。

    返回 (pipeline_report, analysis_dataframe)。
    成功时 DataFrame 来自 DWD 宽表；被阻断时返回 ODS 清洗后的 prepare_works_df。
    """
    cfg = pipeline_defaults()
    ods = ingest_ods_works(
        works,
        batch_id=batch_id,
        source=source,
        source_path=source_path,
    )
    ods_users = ingest_ods_users(users or [], batch_id=batch_id, source=source)

    report = run_batch_analysis_pipeline(
        batch_id,
        ods.records,
        ods_users,
        batch_name=batch_name or batch_id,
        campaign_name=campaign_name or product_name or batch_id,
        product_name=product_name,
        product_keywords=product_keywords,
        niche_keywords=niche_keywords or default_niche_keywords(),
        min_quality_score=min_quality_score if min_quality_score is not None else int(cfg["min_quality_score"]),
        block_on_quality_fail=(
            block_on_quality_fail
            if block_on_quality_fail is not None
            else bool(cfg.get("block_on_quality_fail", True))
        ),
        top_n=top_n if top_n is not None else int(cfg.get("top_n_kol", 20)),
        use_semantic=use_semantic if use_semantic is not None else bool(cfg.get("use_semantic", True)),
        ods_stats=ods.stats,
        ods_lineage=ods.lineage,
    )

    if report.get("ok") and not report.get("blocked"):
        df = load_works_from_batch(batch_id)
    else:
        df = prepare_works_df(pd.DataFrame(ods.records))

    if save_report_dir:
        save_report_dir.mkdir(parents=True, exist_ok=True)
        out = save_report_dir / f"pipeline_{batch_id}.json"
        payload = dict(report)
        payload["ods"] = {"stats": ods.stats, "lineage": ods.lineage}
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    return report, df


def run_enterprise_analysis_from_excel(
    excel_path: str | Path,
    *,
    batch_id: str = "",
    keyword: str = "",
    product_name: str = "",
    **kwargs,
) -> Tuple[Dict[str, Any], pd.DataFrame]:
    path = Path(excel_path)
    seed = keyword or path.stem
    bid = batch_id or make_batch_id("excel", seed)
    works = works_records_from_excel(path)
    return run_enterprise_analysis(
        bid,
        works,
        campaign_name=keyword or path.stem,
        product_name=product_name or keyword or path.stem,
        source="excel",
        source_path=str(path),
        **kwargs,
    )
