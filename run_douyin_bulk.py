#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""抖音大规模批量爬取入口。

示例:
  python run_douyin_bulk.py --config config/douyin_bulk_malatang.example.yaml
  python run_douyin_bulk.py --config config/douyin_bulk_malatang.example.yaml --analyze-only datas/douyin_bulk_runs/malatang_kol_campaign/works_master.jsonl
"""
import argparse
import json
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT))

from utils.console_utf8 import configure_utf8_stdio

configure_utf8_stdio()


def cmd_run(args):
    from douyin.bulk_crawler import run_bulk_from_config

    report = run_bulk_from_config(Path(args.config))
    out_path = PROJECT / "datas" / "douyin_bulk_runs" / report.get("batch_name", "bulk") / "batch_report.json"
    if out_path.parent.exists():
        out_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
    if not report.get("ok"):
        print(f"\n[WARN] 未达目标量: {report.get('unique_works')}/{report.get('target_total')}")
        raise SystemExit(1)
    print(f"\n[OK] 作品 {report['unique_works']} 条 | 达人 {report['unique_users']} 人")
    print(f"报告: {out_path}")
    if report.get("kol_analysis"):
        for rec in report["kol_analysis"].get("recommendations", [])[:3]:
            print(f"  -> {rec}")


def cmd_analyze(args):
    from analysis.product_kol_match import analyze_product_kol_campaign

    path = Path(args.analyze_only)
    if not path.is_absolute():
        path = PROJECT / path
    works = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            works.append(json.loads(line))
    result = analyze_product_kol_campaign(
        works,
        product_name=args.product or "麻辣烫",
        product_keywords=args.product_keywords.split(",") if args.product_keywords else None,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


def main():
    parser = argparse.ArgumentParser(description="抖音批量爬取（多关键词 → 1000+ 条）")
    parser.add_argument("--config", default="config/douyin_bulk_malatang.example.yaml")
    parser.add_argument("--analyze-only", default="", help="仅分析已有 works_master.jsonl")
    parser.add_argument("--product", default="麻辣烫")
    parser.add_argument("--product-keywords", default="")
    args = parser.parse_args()

    if args.analyze_only:
        cmd_analyze(args)
    else:
        cmd_run(args)


if __name__ == "__main__":
    main()
