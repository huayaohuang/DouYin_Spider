"""各平台任务执行器。"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _base_env() -> dict:
    from utils.console_utf8 import patch_subprocess_env

    env = patch_subprocess_env(os.environ.copy())
    root = str(PROJECT_ROOT)
    scrapy_dir = str(PROJECT_ROOT / "douyin_scrapy")
    pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join(
        [p for p in (root, scrapy_dir, pythonpath) if p]
    )
    return env


def execute_amazon_search(payload: dict) -> Dict[str, Any]:
    from amazon.crawler import AmazonSearchCrawler

    crawler = AmazonSearchCrawler(headless=str(payload.get("headless", "1")) in ("1", "true", True))
    report = crawler.crawl(
        query=payload["query"],
        require_num=int(payload.get("require_num", 20)),
        excel_name=payload.get("excel_name", "") or payload["query"],
        save_jsonl=not payload.get("no_jsonl"),
    )
    if not report.get("ok") or report.get("count", 0) == 0:
        raise RuntimeError(report.get("error") or f"Amazon 采集 0 条: {payload.get('query')}")
    return report


def execute_xhs_search(payload: dict) -> Dict[str, Any]:
    from xhs.crawler import XhsSearchCrawler

    crawler = XhsSearchCrawler(headless=str(payload.get("headless", "0")) in ("1", "true", True))
    report = crawler.crawl(
        query=payload["query"],
        require_num=int(payload.get("require_num", 20)),
        excel_name=payload.get("excel_name", "") or payload["query"],
        save_jsonl=not payload.get("no_jsonl"),
    )
    if not report.get("ok"):
        raise RuntimeError(f"小红书采集失败: {payload.get('query')}")
    return report


def execute_douyin_search(payload: dict) -> Dict[str, Any]:
    return _run_douyin_scrapy(
        "search",
        {
            "query": payload["query"],
            "require_num": payload.get("require_num", 20),
            "save_choice": payload.get("save_choice", "excel"),
            "crawl_mode": payload.get("crawl_mode", "safe"),
            "use_browser": payload.get("use_browser", "0"),
            "headless": payload.get("headless", "0"),
            **({"excel_name": payload["excel_name"]} if payload.get("excel_name") else {}),
            **(
                {"comment_num": payload["comment_num"], "reply_num": payload.get("reply_num", 0)}
                if int(payload.get("comment_num", 0) or 0) > 0
                else {}
            ),
        },
        payload,
    )


def execute_douyin_user_work(payload: dict) -> Dict[str, Any]:
    return _run_douyin_scrapy(
        "user_work",
        {
            "user_url": payload["user_url"],
            "save_choice": payload.get("save_choice", "excel"),
            "use_browser": payload.get("use_browser", "0"),
            "headless": payload.get("headless", "0"),
            "max_works": payload.get("max_works", 200),
            **({"excel_name": payload["excel_name"]} if payload.get("excel_name") else {}),
            **(
                {"comment_num": payload["comment_num"], "reply_num": payload.get("reply_num", 0)}
                if int(payload.get("comment_num", 0) or 0) > 0
                else {}
            ),
        },
        payload,
    )


def execute_douyin_work(payload: dict) -> Dict[str, Any]:
    urls = payload.get("work_urls") or payload.get("urls") or []
    if isinstance(urls, list):
        urls = ",".join(urls)
    return _run_douyin_scrapy(
        "work",
        {
            "work_urls": urls,
            "save_choice": payload.get("save_choice", "excel"),
            **({"excel_name": payload["excel_name"]} if payload.get("excel_name") else {}),
            **(
                {"comment_num": payload["comment_num"], "reply_num": payload.get("reply_num", 0)}
                if int(payload.get("comment_num", 0) or 0) > 0
                else {}
            ),
        },
        payload,
    )


def execute_douyin_user_search(payload: dict) -> Dict[str, Any]:
    return _run_douyin_scrapy(
        "user_search",
        {
            "query": payload["query"],
            "require_num": payload.get("require_num", 20),
            "save_choice": payload.get("save_choice", "excel"),
            "crawl_mode": payload.get("crawl_mode", "safe"),
            **({"excel_name": payload["excel_name"]} if payload.get("excel_name") else {}),
            **({"user_fans": payload["user_fans"]} if payload.get("user_fans") else {}),
        },
        payload,
    )


def execute_douyin_comment(payload: dict) -> Dict[str, Any]:
    urls = payload.get("work_urls") or payload.get("urls") or []
    if isinstance(urls, list):
        urls = ",".join(urls)
    return _run_douyin_scrapy(
        "comment",
        {
            "work_urls": urls,
            "comment_num": payload.get("comment_num", 200),
            "reply_num": payload.get("reply_num", 10),
            "comment_page_size": payload.get("comment_page_size", 20),
            "excel_name": payload.get("excel_name", "comments"),
            "save_choice": payload.get("save_choice", "excel"),
        },
        payload,
    )


def execute_douyin_live_search(payload: dict) -> Dict[str, Any]:
    return _run_douyin_scrapy(
        "live_search",
        {
            "query": payload["query"],
            "require_num": payload.get("require_num", 20),
            "save_choice": payload.get("save_choice", "excel"),
            "crawl_mode": payload.get("crawl_mode", "safe"),
            **({"excel_name": payload["excel_name"]} if payload.get("excel_name") else {}),
        },
        payload,
    )


def execute_douyin_favorite(payload: dict) -> Dict[str, Any]:
    return _run_douyin_scrapy(
        "favorite",
        {
            "user_url": payload["user_url"],
            "require_num": payload.get("require_num", 50),
            "save_choice": payload.get("save_choice", "excel"),
            **({"excel_name": payload["excel_name"]} if payload.get("excel_name") else {}),
        },
        payload,
    )


def execute_douyin_feed(payload: dict) -> Dict[str, Any]:
    return _run_douyin_scrapy(
        "feed",
        {
            "require_num": payload.get("require_num", 30),
            "refresh_rounds": payload.get("refresh_rounds", 2),
            "excel_name": payload.get("excel_name", "feed"),
            "save_choice": payload.get("save_choice", "excel"),
            "crawl_mode": payload.get("crawl_mode", "safe"),
        },
        payload,
    )


def execute_douyin_user_social(payload: dict) -> Dict[str, Any]:
    return _run_douyin_scrapy(
        "user_social",
        {
            "user_url": payload["user_url"],
            "list_type": payload.get("list_type", "follower"),
            "require_num": payload.get("require_num", 100),
            "save_choice": payload.get("save_choice", "excel"),
            **({"excel_name": payload["excel_name"]} if payload.get("excel_name") else {}),
        },
        payload,
    )


def _run_douyin_scrapy(spider: str, spider_args: dict, payload: dict) -> Dict[str, Any]:
    cmd = [sys.executable, str(PROJECT_ROOT / "run_scrapy.py"), "crawl", spider]
    for key, val in spider_args.items():
        if val is None or val == "":
            continue
        cmd.extend(["-a", f"{key}={val}"])

    proc = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        env=_base_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        raise RuntimeError(out[-800:] or f"抖音 {spider} 子进程失败")

    import re

    m = re.search(r"'item_scraped_count':\s*(\d+)", out)
    count = int(m.group(1)) if m else 0
    if count == 0:
        raise RuntimeError(out[-800:] or f"抖音 {spider} 采集 0 条")
    return {
        "ok": True,
        "platform": "douyin",
        "spider": spider,
        "count": count,
        "log_tail": out[-500:],
        **{k: payload[k] for k in ("query", "user_url", "work_urls") if k in payload},
    }


def execute_amazon_detail(payload: dict) -> Dict[str, Any]:
    from amazon.crawler import AmazonDetailCrawler

    asins = payload.get("asins") or payload.get("asin_list") or []
    if isinstance(asins, str):
        asins = [x.strip() for x in asins.replace("\n", ",").split(",") if x.strip()]
    crawler = AmazonDetailCrawler(
        headless=str(payload.get("headless", "1")) in ("1", "true", True),
        delay_sec=float(payload.get("delay_sec", 2.0)),
    )
    report = crawler.crawl(
        asins,
        excel_name=payload.get("excel_name", ""),
        save_jsonl=not payload.get("no_jsonl"),
    )
    if not report.get("ok") or report.get("count", 0) == 0:
        raise RuntimeError(report.get("error") or "Amazon 详情采集 0 条")
    return report


def execute_amazon_bulk(payload: dict) -> Dict[str, Any]:
    from pathlib import Path

    from amazon.bulk_crawler import AmazonBulkCrawler, BulkCrawlConfig

    if payload.get("config"):
        cfg = BulkCrawlConfig.from_yaml(Path(payload["config"]))
    else:
        cfg = BulkCrawlConfig.from_dict(payload)
    report = AmazonBulkCrawler(cfg).run()
    if not report.get("ok"):
        raise RuntimeError(f"Amazon 批量采集失败: {report.get('batch_name')}")
    return report


def execute_douyin_bulk(payload: dict) -> Dict[str, Any]:
    from douyin.bulk_crawler import DouyinBulkCrawler, DouyinBulkConfig

    if payload.get("config"):
        cfg = DouyinBulkConfig.from_yaml(Path(payload["config"]))
    else:
        cfg = DouyinBulkConfig.from_dict(payload)
    report = DouyinBulkCrawler(cfg).run()
    if report.get("unique_works", 0) == 0:
        raise RuntimeError(f"抖音批量采集 0 条: {report.get('batch_name')}")
    return report


EXECUTORS = {
    ("amazon", "search"): execute_amazon_search,
    ("amazon", "detail"): execute_amazon_detail,
    ("amazon", "bulk"): execute_amazon_bulk,
    ("xhs", "search"): execute_xhs_search,
    ("douyin", "search"): execute_douyin_search,
    ("douyin", "bulk"): execute_douyin_bulk,
    ("douyin", "user_work"): execute_douyin_user_work,
    ("douyin", "work"): execute_douyin_work,
    ("douyin", "user_search"): execute_douyin_user_search,
    ("douyin", "user_social"): execute_douyin_user_social,
    ("douyin", "comment"): execute_douyin_comment,
    ("douyin", "live_search"): execute_douyin_live_search,
    ("douyin", "favorite"): execute_douyin_favorite,
    ("douyin", "feed"): execute_douyin_feed,
}


def run_job(platform: str, task_type: str, payload: dict) -> Dict[str, Any]:
    key = (platform.lower(), task_type.lower())
    fn = EXECUTORS.get(key)
    if not fn:
        raise ValueError(f"不支持的任务: {platform}/{task_type}")
    return fn(payload)
