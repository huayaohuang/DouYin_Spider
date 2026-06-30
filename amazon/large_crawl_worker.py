#!/usr/bin/env python
"""Dashboard 子进程：大规模 Amazon 采集，stdout 末行 JSON。"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from amazon.large_crawl import run_large_crawl


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, required=True)
    parser.add_argument("--keywords", required=True, help="逗号或换行分隔")
    parser.add_argument("--batch", default="")
    parser.add_argument("--marketplace", default="www.amazon.com")
    parser.add_argument("--fetch-mode", default="http", choices=("http", "browser", "auto"))
    parser.add_argument("--no-expand", action="store_true")
    args = parser.parse_args()

    kws = [k.strip() for k in args.keywords.replace("\n", ",").split(",") if k.strip()]
    report = run_large_crawl(
        args.target,
        kws,
        batch_name=args.batch,
        marketplace=args.marketplace,
        fetch_mode=args.fetch_mode,
        auto_expand=not args.no_expand,
    )
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
