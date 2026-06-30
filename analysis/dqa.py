# -*- coding: utf-8 -*-
"""企业 DQA 质量门禁：多维 SLA 检查 + 可阻断下游 ETL。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

from analysis.enterprise_config import dqa_thresholds, load_enterprise_data_config
from analysis.quality import check_users_df, check_works_df


def _ratio(n: int, total: int) -> float:
    return round(n / total, 4) if total else 0.0


def run_dqa_gate(
    works_df: pd.DataFrame,
    users_df: Optional[pd.DataFrame] = None,
    *,
    min_quality_score: Optional[int] = None,
    thresholds: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    企业质量门禁（在 prepare_works_df 之后调用）。

    返回:
      score, ok, blocked, issues, dimensions, works_check, users_check
    """
    cfg = load_enterprise_data_config()
    th = thresholds or dqa_thresholds()
    min_score = min_quality_score if min_quality_score is not None else int(
        cfg["pipeline"]["min_quality_score"]
    )

    works_check = check_works_df(works_df)
    users_check = (
        check_users_df(users_df)
        if users_df is not None and not users_df.empty
        else {"score": 100, "ok": True, "issues": [], "row_count": 0}
    )

    issues: List[str] = list(works_check.get("issues") or [])
    dimensions: Dict[str, Any] = {
        "row_count": len(works_df),
        "user_count": int(users_check.get("row_count") or 0),
    }

    n = len(works_df)
    if n < int(th.get("min_rows", 1)):
        issues.append("ODS 有效作品数为 0，无法进入 ETL")
        dimensions["empty_dataset"] = True

    if n > 0 and "work_id" in works_df.columns:
        dup = int(works_df["work_id"].duplicated().sum())
        dup_ratio = _ratio(dup, n)
        dimensions["duplicate_ratio"] = dup_ratio
        if dup_ratio > float(th.get("max_duplicate_ratio", 0.05)):
            issues.append(f"work_id 重复率 {dup_ratio:.1%} 超过阈值")

        missing_id = int(works_df["work_id"].fillna("").astype(str).str.strip().eq("").sum())
        miss_ratio = _ratio(missing_id, n)
        dimensions["missing_work_id_ratio"] = miss_ratio
        if miss_ratio > float(th.get("max_missing_work_id_ratio", 0.02)):
            issues.append(f"缺少 work_id 占比 {miss_ratio:.1%} 超过阈值")

    if n > 0 and "digg_count" in works_df.columns:
        zero_digg = int((works_df["digg_count"] <= 0).sum())
        zero_ratio = _ratio(zero_digg, n)
        dimensions["zero_digg_ratio"] = zero_ratio
        if zero_ratio > float(th.get("max_zero_digg_ratio", 0.30)):
            issues.append(f"{zero_digg}/{n} 条点赞为 0（{zero_ratio:.1%}），可能采集不完整")

    if n > 0 and "title" in works_df.columns:
        empty_title = int(works_df["title"].fillna("").astype(str).str.strip().eq("").sum())
        empty_ratio = _ratio(empty_title, n)
        dimensions["empty_title_ratio"] = empty_ratio
        if empty_ratio > float(th.get("max_empty_title_ratio", 0.15)):
            issues.append(f"{empty_title}/{n} 条缺少标题（{empty_ratio:.1%}）")

    if n > 0 and "topics_list" in works_df.columns:
        no_topic = sum(
            1
            for t in works_df["topics_list"]
            if not t or (isinstance(t, list) and len(t) == 0)
        )
        no_topic_ratio = _ratio(no_topic, n)
        dimensions["no_topic_ratio"] = no_topic_ratio
        if no_topic_ratio > float(th.get("max_no_topic_ratio", 0.50)):
            issues.append(f"{no_topic}/{n} 条无话题标签（{no_topic_ratio:.1%}）")

    # 综合分：基础分与 issue 扣分（企业常用加权扣分）
    penalty = min(len(issues) * 15, 100)
    base_score = min(int(works_check.get("score", 0)), int(users_check.get("score", 100)))
    score = max(0, base_score - max(0, penalty - (100 - base_score) // 2))

    ok = len(issues) == 0 and score >= min_score
    blocked = not ok and score < min_score

    return {
        "score": score,
        "ok": ok,
        "blocked": blocked,
        "issues": issues,
        "dimensions": dimensions,
        "works_check": works_check,
        "users_check": users_check,
        "min_quality_score": min_score,
    }
