#!/usr/bin/env python
"""Dashboard 子进程爬取入口，stdout 输出 JSON。"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from xhs.crawler import XhsSearchCrawler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", required=True)
    parser.add_argument("--num", type=int, default=20)
    parser.add_argument("--sort", default="general")
    parser.add_argument("--headless", choices=("0", "1"), default="0")
    parser.add_argument("--excel-name", default="")
    args = parser.parse_args()

    crawler = XhsSearchCrawler(headless=args.headless == "1")
    report = crawler.crawl(
        query=args.query,
        require_num=args.num,
        sort=args.sort,
        excel_name=args.excel_name or args.query,
    )
    # 子进程 stdout 不输出完整 notes，避免 JSON 过大
    out = {k: v for k, v in report.items() if k != "notes"}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
