# -*- coding: utf-8 -*-
"""企业数据分析流水线 CLI。

用法:
  python scripts/run_data_pipeline.py --batch malatang_kol_campaign \\
      --works datas/douyin_bulk_runs/malatang_kol_campaign/works_master.jsonl \\
      --users datas/douyin_bulk_runs/malatang_kol_campaign/users_master.jsonl \\
      --product 麻辣烫

  python scripts/run_data_pipeline.py --list-batches
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from analysis.enterprise_config import load_enterprise_data_config
from analysis.pipeline import run_pipeline_from_jsonl
from analysis.wide_table import list_batches


def main() -> int:
    parser = argparse.ArgumentParser(description="企业数据分析流水线")
    parser.add_argument("--batch", help="批次 ID / batch_name")
    parser.add_argument("--works", help="works_master.jsonl 路径")
    parser.add_argument("--users", help="users_master.jsonl 路径")
    parser.add_argument("--product", default="", help="产品/活动名")
    parser.add_argument("--campaign", default="", help="活动名")
    ent = load_enterprise_data_config()["pipeline"]
    parser.add_argument("--min-quality", type=int, default=int(ent["min_quality_score"]), help="质量门禁分数")
    parser.add_argument(
        "--no-block-on-fail",
        action="store_true",
        help="质量不达标仍继续分析（覆盖 enterprise_data.yaml 默认阻断）",
    )
    parser.add_argument("--list-batches", action="store_true", help="列出已入库批次")
    args = parser.parse_args()

    if args.list_batches:
        df = list_batches()
        if df.empty:
            print("暂无批次")
            return 0
        print(df[["batch_id", "batch_name", "work_count", "quality_score", "status", "created_at"]].to_string(index=False))
        return 0

    if not args.batch or not args.works:
        parser.error("需要 --batch 和 --works（或使用 --list-batches）")

    works_path = Path(args.works)
    users_path = Path(args.users) if args.users else None

    block = bool(ent.get("block_on_quality_fail", True)) and not args.no_block_on_fail

    report = run_pipeline_from_jsonl(
        args.batch,
        works_path,
        users_path,
        campaign_name=args.campaign or args.product or args.batch,
        product_name=args.product,
        min_quality_score=args.min_quality,
        block_on_quality_fail=block,
    )

    out = PROJECT_ROOT / "datas" / "reports" / f"pipeline_{args.batch}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    status = "OK" if report.get("ok") else "BLOCKED"
    print(f"[{status}] batch={args.batch} quality={report.get('quality_score')} wide_rows={report.get('wide_table_rows')}")
    if report.get("topic_ideas"):
        print("选题建议:")
        for tip in report["topic_ideas"][:3]:
            print(f"  - {tip}")
    if report.get("kol_analysis") and report["kol_analysis"].get("top_kols"):
        best = report["kol_analysis"]["top_kols"][0]
        print(f"首推 KOL: {best.get('nickname')} (fit={best.get('promotion_fit_score')})")
    print(f"报告: {out}")
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
