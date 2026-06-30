"""Playwright 抓取 Amazon 商品详情页。"""
import json
import re
import time
from typing import List

from playwright.sync_api import sync_playwright

from amazon.browser_session import (
    launch_browser_context,
    needs_human_action,
    print_verify_banner,
    resolve_chrome_profile,
    resolve_marketplace,
)
from amazon.dom_extract import parse_product_detail_js
from amazon.product_parser import product_detail_from_dom
from utils.crawl_issue_log import log_captcha, log_crawl_issue

ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")


def _normalize_asin_or_url(item: str, marketplace: str) -> str:
    item = (item or "").strip()
    if ASIN_RE.match(item):
        return f"https://{marketplace}/dp/{item}"
    if item.startswith("http"):
        return item.split("?")[0]
    return f"https://{marketplace}/dp/{item}"


def _read_detail_page(page, marketplace: str) -> dict:
    try:
        raw = page.evaluate(parse_product_detail_js())
        if not raw:
            return {}
        data = json.loads(raw)
        return product_detail_from_dom(data, marketplace=marketplace) or {}
    except Exception as exc:
        log_crawl_issue("amazon", "detail", "warn", "dom_read_fail", str(exc)[:120])
        return {}


def fetch_product_details_sync(
    asins_or_urls: List[str],
    *,
    headless: bool = False,
    profile_dir=None,
    marketplace: str = None,
    delay_sec: float = 2.0,
) -> List[dict]:
    """按 ASIN 或商品 URL 列表抓取详情。"""
    if not asins_or_urls:
        return []

    profile_dir = profile_dir or resolve_chrome_profile()
    marketplace = marketplace or resolve_marketplace()
    urls = [_normalize_asin_or_url(x, marketplace) for x in asins_or_urls if (x or "").strip()]

    collected: List[dict] = []
    seen: set = set()

    with sync_playwright() as p:
        context = launch_browser_context(p, headless=headless, profile_dir=profile_dir)
        page = context.pages[0] if context.pages else context.new_page()

        if not headless:
            print_verify_banner()

        for idx, url in enumerate(urls):
            asin_hint = (re.search(r"/dp/([A-Z0-9]{10})", url) or [None, ""])[1]
            if asin_hint and asin_hint in seen:
                continue

            try:
                page.goto(url, wait_until="domcontentloaded", timeout=90000)
                page.wait_for_timeout(1500)
            except Exception as exc:
                log_crawl_issue(
                    "amazon", "detail", "warn", "page_load_fail",
                    f"{asin_hint or url}: {str(exc)[:80]}",
                )
                continue

            if not headless:
                state = needs_human_action(page)
                if state.get("captcha") or state.get("robot"):
                    log_captcha("amazon", "detail", "Robot Check / 验证码")
                    page.wait_for_timeout(5000)

            item = _read_detail_page(page, marketplace)
            if not item or not item.get("asin"):
                log_crawl_issue(
                    "amazon", "detail", "warn", "empty_detail",
                    asin_hint or url,
                )
                continue

            if item["asin"] in seen:
                continue
            seen.add(item["asin"])
            collected.append(item)

            if idx + 1 < len(urls) and delay_sec > 0:
                time.sleep(delay_sec)

        context.close()

    return collected
