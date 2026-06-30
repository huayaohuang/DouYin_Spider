# -*- coding: utf-8 -*-
"""Amazon DQA 质量门禁。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

DEFAULT_THRESHOLDS = {
    "min_rows": 5,
    "max_duplicate_ratio": 0.02,
    "max_missing_price_ratio": 0.35,
    "max_missing_title_ratio": 0.10,
    "min_quality_score": 60,
}


def run_amazon_dqa_gate(df: pd.DataFrame, *, min_quality_score: Optional[int] = None) -> Dict[str, Any]:
    th = DEFAULT_THRESHOLDS.copy()
    min_score = min_quality_score if min_quality_score is not None else th["min_quality_score"]
    issues: List[str] = []
    n = len(df)

    if n < th["min_rows"]:
        issues.append(f"有效商品数 {n} 低于最低 {th['min_rows']}")

    if n > 0 and "asin" in df.columns:
        dup = int(df["asin"].duplicated().sum())
        if dup / n > th["max_duplicate_ratio"]:
            issues.append(f"ASIN 重复率 {dup / n:.1%} 超阈值")

    if n > 0 and "price" in df.columns:
        miss = int(pd.to_numeric(df["price"], errors="coerce").isna().sum())
        if miss / n > th["max_missing_price_ratio"]:
            issues.append(f"缺价格占比 {miss / n:.1%}，建议跑 detail 补全")

    if n > 0 and "title" in df.columns:
        empty = int(df["title"].fillna("").astype(str).str.strip().eq("").sum())
        if empty / n > th["max_missing_title_ratio"]:
            issues.append(f"缺标题占比 {empty / n:.1%}")

    score = 100 - len(issues) * 12
    score = max(0, min(100, score))
    ok = score >= min_score and n >= th["min_rows"]
    return {"score": score, "ok": ok, "blocked": not ok, "issues": issues, "row_count": n}
