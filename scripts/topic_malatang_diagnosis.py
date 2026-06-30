# -*- coding: utf-8 -*-
"""麻辣烫选题研究：对比单关键词 vs bulk 1000，输出诊断报告。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis.load_data import prepare_works_df
from analysis.topic_research import analyze_topic_research

SINGLE_KW = ROOT / "datas" / "json_datas" / "麻辣烫_20260620_213635.jsonl"
BULK_1000 = ROOT / "datas" / "douyin_bulk_runs" / "malatang_kol_campaign" / "works_master.jsonl"
OUT = ROOT / "datas" / "reports" / "topic_malatang_diagnosis.json"


def load_jsonl(path: Path) -> pd.DataFrame:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        rows.append(obj.get("work_info") or obj)
    return prepare_works_df(pd.DataFrame(rows))


def main():
    report = {"single_keyword": {}, "bulk_1000": {}, "diagnosis": []}

    if SINGLE_KW.exists():
        df = load_jsonl(SINGLE_KW)
        ar = analyze_topic_research(df, "麻辣烫")
        s = ar["summary"]
        report["single_keyword"] = {
            "source": str(SINGLE_KW),
            "count": len(df),
            "target_if_dashboard_1000": 1000,
            "completion_rate": round(len(df) / 1000 * 100, 1),
            "avg_digg": s["avg_digg"],
            "hit_count": s["hit_count"],
            "hit_rate": s["hit_rate"],
            "top_topics": ar["topic_engagement"][:8],
            "topic_ideas": ar["topic_ideas"][:5],
        }

    if BULK_1000.exists():
        df = load_jsonl(BULK_1000)
        ar = analyze_topic_research(df, "麻辣烫")
        s = ar["summary"]
        report["bulk_1000"] = {
            "source": str(BULK_1000),
            "count": len(df),
            "avg_digg": s["avg_digg"],
            "hit_count": s["hit_count"],
            "hit_rate": s["hit_rate"],
            "top_topics": ar["topic_engagement"][:8],
            "topic_ideas": ar["topic_ideas"][:5],
        }

    report["diagnosis"] = [
        "单关键词 search API 分页上限约 120~144 条，Dashboard 设 1000 时完成率约 10%~14% 是平台限制，不是程序 bug",
        "verify_check / Cookie 失效时可能只爬到 0~20 条，需运行 scripts/sync_search_cookie.py",
        "空壳作品（无标题+0赞）会在 spider 层过滤，略减少条数",
        "要 1000 条选题样本必须用 bulk 多关键词：config/douyin_bulk_malatang.example.yaml",
        "每个关键词约 100~120 条，12 个词去重合并可达 1000",
    ]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
