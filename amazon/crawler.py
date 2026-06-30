"""Amazon 爬虫封装：搜索 + 详情（默认 HTTPS，可选浏览器兜底）。"""
import json
from datetime import datetime
from pathlib import Path
from typing import List, Literal, Optional

from loguru import logger

from utils.crawl_issue_log import log_crawl_issue, log_shortfall

from amazon.browser_detail import fetch_product_details_sync
from amazon.browser_search import fetch_search_products_sync, resolve_marketplace
from amazon.constants import REPORT_DIR
from amazon.data_util import (
    default_detail_excel_path,
    default_excel_path,
    default_jsonl_path,
    save_products_to_jsonl,
    save_products_to_xlsx,
)
from amazon.crawl_config import single_keyword_cap
from amazon.http_detail import fetch_product_details_http
from amazon.http_search import fetch_search_products_http
from amazon.keyword_util import normalize_search_query

FetchMode = Literal["http", "browser", "auto"]


def _resolve_search_products(
    query: str,
    require_num: int,
    *,
    fetch_mode: FetchMode,
    headless: bool,
    profile_dir: Optional[Path],
    marketplace: str,
    data_source: str,
) -> tuple:
    mode = (fetch_mode or "http").lower()
    search_q, query_note = normalize_search_query(query, marketplace)
    if query_note:
        logger.info("搜索词调整: {}", query_note)

    if mode == "http":
        products, evt, meta = fetch_search_products_http(search_q, require_num, marketplace=marketplace)
        if query_note:
            meta = {**(meta or {}), "query_note": query_note, "search_query": search_q}
        return products, "http", meta

    if mode == "browser":
        products = fetch_search_products_sync(
            search_q,
            require_num=require_num,
            headless=headless,
            profile_dir=profile_dir,
            marketplace=marketplace,
            data_source=data_source,
        )
        return products, "browser", {"query_note": query_note, "search_query": search_q} if query_note else {}

    products, evt, meta = fetch_search_products_http(search_q, require_num, marketplace=marketplace)
    if query_note:
        meta = {**(meta or {}), "query_note": query_note, "search_query": search_q}
    if products and (not evt or evt.severity != "error"):
        if len(products) >= max(5, int(require_num * 0.3)):
            return products, "http", meta

    logger.warning("HTTPS 结果不足，回退浏览器模式")
    products = fetch_search_products_sync(
        search_q,
        require_num=require_num,
        headless=headless,
        profile_dir=profile_dir,
        marketplace=marketplace,
        data_source=data_source,
    )
    return products, "browser", meta


def _resolve_detail_products(
    items: List[str],
    *,
    fetch_mode: FetchMode,
    headless: bool,
    profile_dir: Optional[Path],
    marketplace: str,
    delay_sec: float,
) -> tuple:
    mode = (fetch_mode or "http").lower()
    if mode == "http":
        return fetch_product_details_http(items, marketplace=marketplace, delay_sec=delay_sec), "http"

    if mode == "browser":
        return fetch_product_details_sync(
            items,
            headless=headless,
            profile_dir=profile_dir,
            marketplace=marketplace,
            delay_sec=delay_sec,
        ), "browser"

    products = fetch_product_details_http(items, marketplace=marketplace, delay_sec=delay_sec)
    if products and len(products) >= max(1, len(items) // 2):
        return products, "http"

    logger.warning("HTTPS 详情不足，回退浏览器模式")
    return fetch_product_details_sync(
        items,
        headless=headless,
        profile_dir=profile_dir,
        marketplace=marketplace,
        delay_sec=delay_sec,
    ), "browser"


class AmazonSearchCrawler:
    def __init__(
        self,
        headless: bool = False,
        profile_dir: Optional[Path] = None,
        marketplace: str = None,
        data_source: str = "auto",
        fetch_mode: FetchMode = "http",
    ):
        self.headless = headless
        self.profile_dir = profile_dir
        self.marketplace = marketplace or resolve_marketplace()
        self.data_source = data_source
        self.fetch_mode = fetch_mode

    def crawl(
        self,
        query: str,
        require_num: int = 20,
        excel_name: str = "",
        save_jsonl: bool = True,
    ) -> dict:
        cap = single_keyword_cap()
        if require_num > cap:
            logger.warning("单词采集上限 {}，已截断（更多请用大规模采集）", cap)
            require_num = cap
        logger.info(
            "开始爬取 Amazon [{}] 搜索「{}」目标 {} 条 (mode={})",
            self.marketplace,
            query,
            require_num,
            self.fetch_mode,
        )
        products, used_mode, meta = _resolve_search_products(
            query,
            require_num,
            fetch_mode=self.fetch_mode,
            headless=self.headless,
            profile_dir=self.profile_dir,
            marketplace=self.marketplace,
            data_source=self.data_source,
        )
        if not products:
            hint = (meta or {}).get("hint") or (meta or {}).get("query_note") or (
                "可设置 AMAZON_COOKIE 或 fetch_mode=auto/browser"
            )
            log_crawl_issue(
                "amazon",
                "search",
                "error",
                "empty_result",
                f"关键词={query} 搜索词={(meta or {}).get('search_query', query)} mode={used_mode}",
                headless=self.headless,
            )
            logger.error("未获取到商品。{}；站点 {}", hint, self.marketplace)
            return {
                "ok": False,
                "query": query,
                "search_query": (meta or {}).get("search_query", query),
                "count": 0,
                "products": [],
                "fetch_mode": used_mode,
                "error_reason": (meta or {}).get("antibot_code") or (meta or {}).get("error") or "empty_result",
                "hint": hint,
                "query_note": (meta or {}).get("query_note"),
                "cookie_source": (meta or {}).get("cookie_source"),
            }

        excel_path = default_excel_path(excel_name or query)
        save_products_to_xlsx(products, excel_path)
        jsonl_path = None
        if save_jsonl:
            jsonl_path = save_products_to_jsonl(
                products, default_jsonl_path(excel_name or query)
            )

        report = {
            "ok": len(products) > 0,
            "platform": "amazon",
            "task": "search",
            "fetch_mode": used_mode,
            "data_source": self.data_source,
            "marketplace": self.marketplace,
            "query": query,
            "search_query": (meta or {}).get("search_query", query),
            "query_note": (meta or {}).get("query_note"),
            "require_num": require_num,
            "count": len(products),
            "excel": str(excel_path.resolve()),
            "jsonl": str(jsonl_path.resolve()) if jsonl_path else "",
            "finished_at": datetime.now().isoformat(timespec="seconds"),
        }
        _write_report("crawl_search", report)
        logger.info("爬取完成: {} 条 → {} ({})", len(products), excel_path.name, used_mode)

        missing_price = sum(1 for p in products if not p.get("price"))
        if missing_price:
            log_crawl_issue(
                "amazon",
                "search",
                "warn",
                "data_quality",
                f"{missing_price}条缺少价格",
                query=query,
                total=len(products),
            )
        return report


class AmazonDetailCrawler:
    def __init__(
        self,
        headless: bool = False,
        profile_dir: Optional[Path] = None,
        marketplace: str = None,
        delay_sec: float = 2.0,
        fetch_mode: FetchMode = "http",
    ):
        self.headless = headless
        self.profile_dir = profile_dir
        self.marketplace = marketplace or resolve_marketplace()
        self.delay_sec = delay_sec
        self.fetch_mode = fetch_mode

    def crawl(
        self,
        asins_or_urls: List[str],
        excel_name: str = "",
        save_jsonl: bool = True,
    ) -> dict:
        items = [x.strip() for x in asins_or_urls if (x or "").strip()]
        logger.info("开始爬取 Amazon 详情 {} 条 (mode={})", len(items), self.fetch_mode)
        products, used_mode = _resolve_detail_products(
            items,
            fetch_mode=self.fetch_mode,
            headless=self.headless,
            profile_dir=self.profile_dir,
            marketplace=self.marketplace,
            delay_sec=self.delay_sec,
        )
        if not products:
            log_crawl_issue("amazon", "detail", "error", "empty_result", f"目标={len(items)}条")
            return {"ok": False, "count": 0, "products": [], "fetch_mode": used_mode}

        name = excel_name or f"detail_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        excel_path = default_detail_excel_path(name)
        save_products_to_xlsx(products, excel_path)
        jsonl_path = None
        if save_jsonl:
            jsonl_path = save_products_to_jsonl(products, default_jsonl_path(name))

        report = {
            "ok": True,
            "platform": "amazon",
            "task": "detail",
            "fetch_mode": used_mode,
            "marketplace": self.marketplace,
            "count": len(products),
            "require_num": len(items),
            "excel": str(excel_path.resolve()),
            "jsonl": str(jsonl_path.resolve()) if jsonl_path else "",
            "finished_at": datetime.now().isoformat(timespec="seconds"),
        }
        _write_report("crawl_detail", report)
        if len(products) < len(items):
            log_shortfall("amazon", "detail", len(items), len(products))
        return report


def _write_report(prefix: str, report: dict) -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORT_DIR / f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
