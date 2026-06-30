"""HTTPS 搜索 Amazon 商品（默认采集路径，不启动浏览器）。"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from amazon.anti_bot import AntiBotEvent, detect_html_antibot, record_antibot_event
from amazon.cookie_loader import cookie_source_hint
from amazon.crawl_config import http_max_pages_for, load_crawl_config
from amazon.html_parser import parse_search_html
from amazon.http_client import build_session, fetch_html
from amazon.product_parser import product_item_from_dom, upsert_products
from utils.crawl_issue_log import log_crawl_issue, log_shortfall


def fetch_search_products_http(
    query: str,
    require_num: int = 20,
    *,
    marketplace: str = "www.amazon.com",
    delay_sec: float = 1.5,
    max_pages: Optional[int] = None,
) -> Tuple[List[dict], Optional[AntiBotEvent], Dict[str, Any]]:
    cfg = load_crawl_config()
    if delay_sec <= 0:
        delay_sec = float(cfg.get("bulk", {}).get("page_delay_sec", 1.5))
    if max_pages is None:
        max_pages = http_max_pages_for(require_num)
    # 大规模时略增页间延迟，降低封禁
    if require_num > 100:
        delay_sec = max(delay_sec, 2.0)
    if require_num > 500:
        delay_sec = max(delay_sec, 2.5)
    session = build_session()
    collected: List[dict] = []
    seen_asins: set = set()
    last_evt: Optional[AntiBotEvent] = None
    meta: Dict[str, Any] = {
        "cookie_source": cookie_source_hint(),
        "http_status": None,
        "pages_fetched": 0,
    }

    for page_num in range(1, max_pages + 1):
        if len(collected) >= require_num:
            break

        url = f"https://{marketplace}/s?k={quote(query)}&page={page_num}"
        try:
            status, html = fetch_html(url, session=session)
            meta["http_status"] = status
            meta["pages_fetched"] = page_num
        except Exception as exc:
            err = str(exc)
            meta["error"] = err[:200]
            if "proxy" in err.lower():
                meta["hint"] = "代理连接失败：启动本地代理，或在 .env 设置 AMAZON_BYPASS_PROXY=1"
            else:
                meta["hint"] = "网络请求失败，请检查代理/防火墙"
            log_crawl_issue("amazon", "search", "warn", "http_fail", err[:120], keyword=query)
            break

        if status != 200:
            meta["error"] = f"HTTP {status}"
            meta["hint"] = "站点返回非 200，可切换采集模式为 auto"
            log_crawl_issue(
                "amazon", "search", "warn", "http_status",
                f"HTTP {status}", keyword=query, url=url[:80],
            )
            break

        evt = detect_html_antibot(html, url=url, keyword=query)
        if evt:
            last_evt = evt
            meta["antibot_code"] = evt.code
            record_antibot_event(evt)
            if evt.severity == "error":
                meta["hint"] = (
                    "Amazon 反爬拦截。请运行 `python scripts/sync_amazon_cookie.py`，"
                    "或在 .env 设置 AMAZON_COOKIE，或采集模式选 auto"
                )
                break

        raw_items = parse_search_html(html)
        if not raw_items:
            if page_num == 1:
                last_evt = last_evt or AntiBotEvent(
                    code="empty_result",
                    severity="warn",
                    message="首页无商品卡片",
                    keyword=query,
                    url=url,
                )
                meta["antibot_code"] = last_evt.code
                if meta["cookie_source"] == "未配置":
                    meta["hint"] = (
                        "HTTPS 未带 Cookie，Amazon 常返回空页。"
                        "运行 `python scripts/sync_amazon_cookie.py` 或 `python amazon/run.py login` 后选 auto"
                    )
                else:
                    meta["hint"] = "页面无商品卡片，可换英文关键词或切换 auto 模式"
            break

        parsed = [
            product_item_from_dom(r, keyword=query, marketplace=marketplace)
            for r in raw_items
        ]
        parsed = [p for p in parsed if p]
        upsert_products(parsed, collected, seen_asins, require_num)

        if len(raw_items) < 5:
            break
        if page_num < max_pages and delay_sec > 0:
            time.sleep(delay_sec)

    if len(collected) < require_num and collected:
        log_shortfall("amazon", "search", require_num, len(collected))

    meta["count"] = len(collected)
    return collected, last_evt, meta
