"""Playwright 搜索 Amazon 商品 — DOM 解析 + 分页。"""
import json
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import quote

from playwright.sync_api import sync_playwright

from amazon.api_capture import SearchApiSniffer
from amazon.anti_bot import AntiBotEvent, detect_page_antibot, record_antibot_event
from amazon.browser_session import (
    DEFAULT_VERIFY_WAIT_SEC,
    launch_browser_context,
    needs_human_action,
    print_verify_banner,
    resolve_chrome_profile,
    resolve_marketplace,
)
from amazon.dom_extract import parse_search_products_js
from amazon.product_parser import item_completeness, product_item_from_dom, upsert_products
from utils.crawl_issue_log import log_captcha, log_crawl_issue, log_shortfall


def _read_dom_products(page) -> list:
    try:
        raw = page.evaluate(parse_search_products_js())
        if not raw:
            return []
        items = json.loads(raw)
        return items if isinstance(items, list) else []
    except Exception as exc:
        log_crawl_issue("amazon", "search", "warn", "dom_read_fail", str(exc)[:120])
        return []


def _ingest_items(
    raw_items,
    collected,
    seen_asins,
    require_num,
    query,
    marketplace,
    *,
    min_completeness: int = 0,
) -> int:
    """解析并 upsert 商品；min_completeness>0 时跳过过于稀疏的记录（防 API 空壳占位）。"""
    parsed = []
    for raw in raw_items:
        item = product_item_from_dom(raw, keyword=query, marketplace=marketplace)
        if not item:
            continue
        if min_completeness > 0 and item_completeness(item) < min_completeness:
            continue
        parsed.append(item)
    return upsert_products(parsed, collected, seen_asins, require_num)


def _ingest_api_items(sniffer, collected, seen_asins, require_num, query, marketplace) -> int:
    """API 仅补充：要求至少有标题或价格，避免空 ASIN 占位。"""
    return _ingest_items(
        sniffer.drain_products(),
        collected,
        seen_asins,
        require_num,
        query,
        marketplace,
        min_completeness=3,  # 至少有 title(4) 或 price(3)
    )


def _ingest_dom_items(dom_items, collected, seen_asins, require_num, query, marketplace) -> int:
    return _ingest_items(
        dom_items,
        collected,
        seen_asins,
        require_num,
        query,
        marketplace,
        min_completeness=0,
    )


def _try_next_page(page) -> bool:
    try:
        next_btn = page.locator("a.s-pagination-next:not(.s-pagination-disabled)").first
        if next_btn.count() == 0:
            return False
        next_btn.click(timeout=5000)
        page.wait_for_timeout(2500)
        try:
            page.wait_for_selector("div[data-asin]:not([data-asin=''])", timeout=15000)
        except Exception:
            pass
        return True
    except Exception as exc:
        log_crawl_issue("amazon", "search", "warn", "pagination_fail", str(exc)[:120])
        return False


def fetch_search_on_page(
    page,
    query: str,
    require_num: int,
    marketplace: str,
    *,
    headless: bool = False,
    verify_wait_sec: int = DEFAULT_VERIFY_WAIT_SEC,
    check_antibot: bool = True,
    data_source: str = "auto",
) -> Tuple[List[dict], Optional[AntiBotEvent]]:
    """
    在已有 page 上执行一次关键词搜索。
    data_source: dom | api | auto（auto = DOM 为主 + API 补充，DOM 字段优先）
    返回 (商品列表, 反爬事件或 None)。
    """
    source = (data_source or "auto").lower()
    use_api = source in ("api", "auto")
    use_dom = source in ("dom", "auto")

    collected: list = []
    seen_asins: set = set()
    search_url = f"https://{marketplace}/s?k={quote(query)}"
    max_pages = max(3, (require_num + 15) // 16 + 1)
    scroll_rounds_per_page = max(8, require_num // 10 + 5)

    sniffer = SearchApiSniffer() if use_api else None
    if sniffer:
        sniffer.attach(page)

    page.goto(search_url, wait_until="domcontentloaded", timeout=90000)
    page.wait_for_timeout(2000)

    # auto 模式不在首屏先吃 API 空 ASIN，等 DOM 渲染后再合并
    if sniffer and source == "api":
        _ingest_api_items(sniffer, collected, seen_asins, require_num, query, marketplace)
        if collected:
            return collected[:require_num], None

    if check_antibot:
        evt = detect_page_antibot(page, keyword=query, headless=headless)
        if evt and evt.code in ("robot_check", "rate_limit", "signin_wall"):
            record_antibot_event(evt)
            return [], evt

    try:
        page.wait_for_selector("div[data-asin]:not([data-asin=''])", timeout=20000)
    except Exception:
        log_crawl_issue("amazon", "search", "warn", "selector_timeout", "首屏未出现商品卡片")
        if check_antibot:
            evt = detect_page_antibot(page, keyword=query, headless=headless)
            if evt:
                record_antibot_event(evt)
                return [], evt

    if not headless:
        print_verify_banner(verify_wait_sec)

    human_rounds = max(verify_wait_sec // 3, 15) if not headless else 0

    for page_idx in range(max_pages):
        if len(collected) >= require_num:
            break

        stale_scrolls = 0
        rounds = human_rounds if not headless and page_idx == 0 else scroll_rounds_per_page

        for i in range(rounds):
            if len(collected) >= require_num:
                break

            before = len(collected)
            added = 0
            # DOM 优先，保证 title/price 不被 API 空壳抢占
            if use_dom:
                added += _ingest_dom_items(
                    _read_dom_products(page),
                    collected,
                    seen_asins,
                    require_num,
                    query,
                    marketplace,
                )
            if sniffer and use_api:
                added += _ingest_api_items(
                    sniffer,
                    collected,
                    seen_asins,
                    require_num,
                    query,
                    marketplace,
                )

            if len(collected) >= require_num:
                break

            if added == 0:
                stale_scrolls += 1
            else:
                stale_scrolls = 0

            if not headless:
                state = needs_human_action(page)
                if state.get("captcha") or state.get("robot"):
                    log_captcha("amazon", "search", "Robot Check / 验证码")
                    print(f"  [Amazon] 等待验证码… ({i + 1}/{rounds})", flush=True)

            if check_antibot and stale_scrolls >= 2:
                evt = detect_page_antibot(page, keyword=query, headless=headless)
                if evt and evt.code == "soft_block":
                    record_antibot_event(evt)
                    return collected[:require_num], evt

            if stale_scrolls >= 3 and before == len(collected):
                break

            page.mouse.wheel(0, 2200)
            page.wait_for_timeout(1800 if i < 5 else 2200)

        if len(collected) >= require_num:
            break
        if page_idx + 1 < max_pages:
            if not _try_next_page(page):
                log_crawl_issue("amazon", "search", "info", "no_next_page", f"第{page_idx + 1}页后无下一页")
                if check_antibot and len(collected) < require_num // 2:
                    evt = AntiBotEvent(
                        code="pagination_block",
                        severity="warn",
                        message=f"翻页过早结束，仅得{len(collected)}条",
                        keyword=query,
                        headless=headless,
                    )
                    record_antibot_event(evt)
                    return collected[:require_num], evt
                break

    return collected[:require_num], None


def fetch_search_products_sync(
    query: str,
    require_num: int = 20,
    headless: bool = False,
    profile_dir: Path = None,
    marketplace: str = None,
    verify_wait_sec: int = DEFAULT_VERIFY_WAIT_SEC,
    data_source: str = "auto",
) -> list:
    profile_dir = profile_dir or resolve_chrome_profile()
    profile_dir.mkdir(parents=True, exist_ok=True)
    marketplace = marketplace or resolve_marketplace()

    with sync_playwright() as p:
        context = launch_browser_context(p, headless=headless, profile_dir=profile_dir)
        page = context.pages[0] if context.pages else context.new_page()
        result, _evt = fetch_search_on_page(
            page,
            query,
            require_num,
            marketplace,
            headless=headless,
            verify_wait_sec=verify_wait_sec,
            data_source=data_source,
        )
        context.close()

    if len(result) < require_num:
        log_shortfall(
            "amazon",
            "search",
            require_num,
            len(result),
            query=query,
            marketplace=marketplace,
            headless=headless,
        )
    return result
