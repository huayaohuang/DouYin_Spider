"""HTTPS 抓取 Amazon 商品详情。"""
from __future__ import annotations

import re
import time
from typing import List

from amazon.html_parser import parse_detail_html
from amazon.http_client import build_session, fetch_html
from amazon.product_parser import product_detail_from_dom
from utils.crawl_issue_log import log_crawl_issue

ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")


def _normalize_url(item: str, marketplace: str) -> tuple:
    item = (item or "").strip()
    if ASIN_RE.match(item):
        return item, f"https://{marketplace}/dp/{item}"
    if item.startswith("http"):
        m = re.search(r"/dp/([A-Z0-9]{10})", item)
        return (m.group(1) if m else ""), item.split("?")[0]
    return item.upper(), f"https://{marketplace}/dp/{item}"


def fetch_product_details_http(
    asins_or_urls: List[str],
    *,
    marketplace: str = "www.amazon.com",
    delay_sec: float = 1.5,
) -> List[dict]:
    if not asins_or_urls:
        return []

    session = build_session()
    collected: List[dict] = []
    seen: set = set()

    for idx, raw in enumerate(asins_or_urls):
        asin_hint, url = _normalize_url(raw, marketplace)
        if asin_hint and asin_hint in seen:
            continue

        try:
            status, html = fetch_html(url, session=session)
        except Exception as exc:
            log_crawl_issue("amazon", "detail", "warn", "http_fail", str(exc)[:120])
            continue

        if status != 200:
            log_crawl_issue("amazon", "detail", "warn", "http_status", f"HTTP {status}", url=url[:80])
            continue

        raw_data = parse_detail_html(html, asin_hint=asin_hint, marketplace=marketplace)
        if not raw_data:
            log_crawl_issue("amazon", "detail", "warn", "parse_fail", asin_hint or url[:60])
            continue

        item = product_detail_from_dom(raw_data, marketplace=marketplace)
        if not item or not item.get("asin"):
            continue
        if item["asin"] in seen:
            continue
        seen.add(item["asin"])
        collected.append(item)

        if idx + 1 < len(asins_or_urls) and delay_sec > 0:
            time.sleep(delay_sec)

    return collected
