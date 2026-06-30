#!/usr/bin/env python
"""Dashboard 子进程 Amazon 爬取入口，stdout 末行输出 JSON。"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Windows 子进程统一 UTF-8，避免中文关键词/日志乱码
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from amazon.crawler import AmazonDetailCrawler, AmazonSearchCrawler


def _resolve_query(args) -> str:
    q = (os.environ.get("AMAZON_CRAWL_QUERY") or "").strip()
    if q:
        return q
    if getattr(args, "query_file", ""):
        p = Path(args.query_file)
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
    return (args.query or "").strip()


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search")
    p_search.add_argument("--query", default="")
    p_search.add_argument("--query-file", default="", help="UTF-8 关键词文件（避免 Windows 命令行乱码）")
    p_search.add_argument("--num", type=int, default=20)
    p_search.add_argument("--headless", choices=("0", "1"), default="0")
    p_search.add_argument("--fetch-mode", choices=("http", "browser", "auto"), default="http")
    p_search.add_argument("--excel-name", default="")
    p_search.add_argument("--marketplace", default="")

    p_detail = sub.add_parser("detail")
    p_detail.add_argument("--asins", required=True, help="逗号分隔 ASIN 或 URL")
    p_detail.add_argument("--headless", choices=("0", "1"), default="0")
    p_detail.add_argument("--fetch-mode", choices=("http", "browser", "auto"), default="http")
    p_detail.add_argument("--excel-name", default="")

    args = parser.parse_args()

    if args.command == "search":
        query = _resolve_query(args)
        if not query:
            print(json.dumps({"ok": False, "error": "关键词为空"}, ensure_ascii=False))
            raise SystemExit(1)
        crawler = AmazonSearchCrawler(
            headless=args.headless == "1",
            marketplace=args.marketplace or None,
            fetch_mode=args.fetch_mode,
        )
        report = crawler.crawl(
            query=query,
            require_num=args.num,
            excel_name=args.excel_name or query,
        )
    else:
        items = [x.strip() for x in args.asins.split(",") if x.strip()]
        crawler = AmazonDetailCrawler(
            headless=args.headless == "1",
            fetch_mode=args.fetch_mode,
        )
        report = crawler.crawl(items, excel_name=args.excel_name)

    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
