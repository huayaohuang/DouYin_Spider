# -*- coding: utf-8 -*-
"""小红书 DQA 质量门禁。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd


DEFAULT_THRESHOLDS = {
    "min_rows": 5,
    "max_duplicate_ratio": 0.02,
    "max_empty_title_ratio": 0.25,
    "max_zero_engagement_ratio": 0.35,
    "min_quality_score": 60,
}


def _ratio(n: int, total: int) -> float:
    return round(n / total, 4) if total else 0.0


def check_notes_df(df: pd.DataFrame) -> Dict[str, Any]:
    """单维度笔记质量检查。"""
    issues: List[str] = []
    n = len(df)
    if n == 0:
        return {"score": 0, "ok": False, "issues": ["数据集为空"], "row_count": 0}

    score = 100
    if "note_id" in df.columns:
        dup = int(df["note_id"].duplicated().sum())
        if dup:
            issues.append(f"note_id 重复 {dup} 条")
            score -= min(30, dup * 5)

    if "title" in df.columns:
        empty = int(df["title"].fillna("").astype(str).str.strip().eq("").sum())
        if empty / n > 0.15:
            issues.append(f"{empty}/{n} 条缺少标题")
            score -= 15

    liked = pd.to_numeric(df.get("liked_count", 0), errors="coerce").fillna(0)
    collected = pd.to_numeric(df.get("collected_count", 0), errors="coerce").fillna(0)
    zero_eng = int(((liked <= 0) & (collected <= 0)).sum())
    if zero_eng / n > 0.2:
        issues.append(f"{zero_eng}/{n} 条点赞与收藏均为 0")
        score -= 10

    score = max(0, score)
    return {"score": score, "ok": score >= 60, "issues": issues, "row_count": n}


def run_xhs_dqa_gate(
    df: pd.DataFrame,
    *,
    min_quality_score: Optional[int] = None,
    thresholds: Optional[dict] = None,
) -> Dict[str, Any]:
    """小红书质量门禁，返回 score / ok / blocked / dimensions。"""
    th = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    min_score = min_quality_score if min_quality_score is not None else int(th["min_quality_score"])

    notes_check = check_notes_df(df)
    issues: List[str] = list(notes_check.get("issues") or [])
    n = len(df)
    dimensions: Dict[str, Any] = {"row_count": n}

    if n < int(th["min_rows"]):
        issues.append(f"有效笔记数 {n} 低于最低要求 {th['min_rows']}")

    if n > 0 and "note_id" in df.columns:
        dup = int(df["note_id"].duplicated().sum())
        dup_ratio = _ratio(dup, n)
        dimensions["duplicate_ratio"] = dup_ratio
        if dup_ratio > float(th["max_duplicate_ratio"]):
            issues.append(f"note_id 重复率 {dup_ratio:.1%} 超过阈值")

    if n > 0 and "title" in df.columns:
        empty = int(df["title"].fillna("").astype(str).str.strip().eq("").sum())
        empty_ratio = _ratio(empty, n)
        dimensions["empty_title_ratio"] = empty_ratio
        if empty_ratio > float(th["max_empty_title_ratio"]):
            issues.append(f"缺少标题占比 {empty_ratio:.1%} 超过阈值")

    if n > 0:
        liked = pd.to_numeric(df.get("liked_count", 0), errors="coerce").fillna(0)
        collected = pd.to_numeric(df.get("collected_count", 0), errors="coerce").fillna(0)
        zero = int(((liked <= 0) & (collected <= 0)).sum())
        zero_ratio = _ratio(zero, n)
        dimensions["zero_engagement_ratio"] = zero_ratio
        if zero_ratio > float(th["max_zero_engagement_ratio"]):
            issues.append(f"零互动占比 {zero_ratio:.1%} 超过阈值")

    score = notes_check["score"]
    if issues:
        score = max(0, score - min(40, len(issues) * 8))

    ok = score >= min_score and n >= int(th["min_rows"])
    return {
        "score": score,
        "ok": ok,
        "blocked": not ok,
        "issues": issues,
        "dimensions": dimensions,
        "notes_check": notes_check,
        "min_quality_score": min_score,
    }
