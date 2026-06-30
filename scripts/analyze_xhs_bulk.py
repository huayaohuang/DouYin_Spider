#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""分析小红书批量爬取效果与数据处理结果。"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from xhs.analysis.topic_research import analyze_xhs_topic, prepare_notes_df
from xhs.constants import DATA_DIR
from xhs.dqa import run_xhs_dqa_gate
from xhs.ods import ingest_ods_notes


def load_batch_report(batch_name: str) -> dict:
    p = DATA_DIR / "bulk_runs" / batch_name / "bulk_report.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def analyze_crawl_effectiveness(report: dict, df: pd.DataFrame) -> dict:
    """爬虫效果：关键词命中率、来源、缺口、重复。"""
    kw_stats = report.get("keyword_stats") or []
    ok_kws = [k for k in kw_stats if k.get("ok")]
    fail_kws = [k for k in kw_stats if not k.get("ok")]

    source_totals = Counter()
    for k in ok_kws:
        for ch, n in (k.get("sources") or {}).items():
            source_totals[ch] += int(n or 0)

    target = int(report.get("target_total") or 0)
    total = int(report.get("total_notes") or len(df))
    fill_rate = round(total / target, 4) if target else 0

    per_kw_counts = [k.get("new_count", k.get("count", 0)) for k in ok_kws]
    avg_per_kw = round(sum(per_kw_counts) / len(per_kw_counts), 1) if per_kw_counts else 0

    return {
        "target_total": target,
        "actual_total": total,
        "fill_rate_pct": round(fill_rate * 100, 1),
        "keywords_total": len(kw_stats),
        "keywords_ok": len(ok_kws),
        "keywords_failed": len(fail_kws),
        "failed_list": [(k.get("keyword"), k.get("error", "")) for k in fail_kws],
        "avg_new_per_keyword": avg_per_kw,
        "source_channel_totals": dict(source_totals),
        "ods_stats": report.get("ods_stats") or {},
    }


def analyze_data_quality(df: pd.DataFrame) -> dict:
    """数据处理：DQA、字段完整度、互动分布。"""
    dqa = run_xhs_dqa_gate(df)
    n = len(df)
    if n == 0:
        return {"dqa": dqa, "field_completeness": {}, "engagement": {}}

    completeness = {}
    for col in ("title", "desc", "author_name", "author_id", "tags_str", "note_url"):
        if col in df.columns:
            filled = int(df[col].fillna("").astype(str).str.strip().ne("").sum())
            completeness[col] = round(filled / n * 100, 1)

    liked = pd.to_numeric(df.get("liked_count", 0), errors="coerce").fillna(0)
    collected = pd.to_numeric(df.get("collected_count", 0), errors="coerce").fillna(0)
    comment = pd.to_numeric(df.get("comment_count", 0), errors="coerce").fillna(0)

    zero_both = int(((liked <= 0) & (collected <= 0)).sum())
    type_mix = df["type"].value_counts().to_dict() if "type" in df.columns else {}

    return {
        "dqa": dqa,
        "field_completeness_pct": completeness,
        "engagement": {
            "avg_liked": round(float(liked.mean()), 1),
            "avg_collected": round(float(collected.mean()), 1),
            "avg_comment": round(float(comment.mean()), 1),
            "median_liked": round(float(liked.median()), 1),
            "median_collected": round(float(collected.median()), 1),
            "collect_like_ratio": round(float((collected / liked.replace(0, 1)).mean()), 2),
            "zero_engagement_count": zero_both,
            "zero_engagement_pct": round(zero_both / n * 100, 1),
        },
        "content_type_mix": type_mix,
        "unique_authors": int(df["author_id"].nunique()) if "author_id" in df.columns else 0,
    }


def print_report(batch_name: str) -> dict:
    report = load_batch_report(batch_name)
    excel_path = report.get("master_excel") or str(
        DATA_DIR / "bulk_runs" / batch_name / "notes_master.xlsx"
    )
    if not Path(excel_path).exists():
        print(f"未找到 Excel: {excel_path}")
        return {}

    from xhs.analysis.load_data import load_notes_from_excel

    df = prepare_notes_df(load_notes_from_excel(excel_path))
    crawl = analyze_crawl_effectiveness(report, df)
    quality = analyze_data_quality(df)
    topic = analyze_xhs_topic(df, "旅游")

    out = {
        "batch_name": batch_name,
        "crawl_effectiveness": crawl,
        "data_quality": quality,
        "topic_analysis": {
            "summary": topic["summary"],
            "top_tags": topic.get("top_tags", [])[:8],
            "topic_ideas": topic.get("topic_ideas", []),
        },
    }

    print("=" * 60)
    print(f"小红书批量分析 · {batch_name}")
    print("=" * 60)
    print("\n【爬虫效果】")
    print(f"  目标/实际: {crawl['target_total']} / {crawl['actual_total']} ({crawl['fill_rate_pct']}%)")
    print(f"  关键词: 成功 {crawl['keywords_ok']} / 共 {crawl['keywords_total']}")
    print(f"  平均每词新增: {crawl['avg_new_per_keyword']} 条")
    print(f"  采集通道累计: {crawl['source_channel_totals']}")
    ods = crawl.get("ods_stats") or {}
    if ods:
        print(f"  ODS: 输入 {ods.get('input_count')} → 输出 {ods.get('output_count')} "
              f"(重复 {ods.get('duplicate_count')}, 无效 {ods.get('invalid_count')})")
    if crawl.get("failed_list"):
        print("  失败关键词:")
        for kw, err in crawl["failed_list"][:5]:
            print(f"    - {kw}: {err}")

    print("\n【数据质量 DQA】")
    dqa = quality["dqa"]
    print(f"  质量分: {dqa.get('score')}  通过: {dqa.get('ok')}")
    for issue in dqa.get("issues") or []:
        print(f"  ⚠ {issue}")
    print(f"  字段完整度: {quality.get('field_completeness_pct')}")
    eng = quality.get("engagement") or {}
    print(f"  互动: 均赞 {eng.get('avg_liked')} 均收藏 {eng.get('avg_collected')} "
          f"收藏/赞比 {eng.get('collect_like_ratio')}")
    print(f"  零互动: {eng.get('zero_engagement_count')} ({eng.get('zero_engagement_pct')}%)")
    print(f"  内容类型: {quality.get('content_type_mix')}  独立作者: {quality.get('unique_authors')}")

    print("\n【选题分析】")
    s = topic["summary"]
    print(f"  爆款数: {s.get('hit_count')}  均赞: {s.get('avg_liked')}  均收藏: {s.get('avg_collected')}")
    for i, idea in enumerate(topic.get("topic_ideas") or [], 1):
        print(f"  {i}. {idea}")

    out_path = DATA_DIR / "bulk_runs" / batch_name / "analysis_report.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"\n完整报告 → {out_path}")
    return out


if __name__ == "__main__":
    batch = sys.argv[1] if len(sys.argv) > 1 else "xhs_travel_1000"
    print_report(batch)
