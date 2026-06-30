"""Amazon 大规模批量爬取 — 单会话多关键词 + 断点续爬 + 反爬记录。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from loguru import logger
from playwright.sync_api import sync_playwright

from amazon.anti_bot import (
    AntiBotEvent,
    backoff_seconds,
    record_antibot_event,
    wait_with_jitter,
)
from amazon.browser_search import fetch_search_on_page
from amazon.browser_session import launch_browser_context, resolve_chrome_profile, resolve_marketplace
from amazon.checkpoint import BulkCheckpoint, bulk_run_dir, master_jsonl_path
from amazon.crawl_config import load_crawl_config
from amazon.data_util import save_products_to_xlsx
from amazon.http_search import fetch_search_products_http
from amazon.rate_limiter import RateLimiter, from_config
from utils.crawl_issue_log import log_crawl_issue

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BULK_CONFIG = PROJECT_ROOT / "config" / "amazon_bulk.example.yaml"


@dataclass
class BulkCrawlConfig:
    batch_name: str
    keywords: List[str] = field(default_factory=list)
    keyword_file: str = ""
    marketplace: str = "www.amazon.com"
    headless: bool = True
    require_num_per_keyword: int = 50
    delay_between_keywords_sec: float = 45.0
    jitter_sec: float = 15.0
    max_consecutive_blocks: int = 3
    block_pause_sec: float = 600.0
    resume: bool = True
    merge_master_jsonl: bool = True
    requests_per_min: float = 0.0  # 0 = 用 enterprise.yaml
    data_source: str = "auto"  # dom | api | auto
    fetch_mode: str = "http"  # http | browser | auto
    target_total: int = 0  # 0=不限制；>0 时达到即停

    @classmethod
    def from_dict(cls, data: dict) -> "BulkCrawlConfig":
        keywords = list(data.get("keywords") or [])
        kf = (data.get("keyword_file") or "").strip()
        if kf:
            kpath = Path(kf)
            if not kpath.is_absolute():
                kpath = PROJECT_ROOT / kpath
            if kpath.exists():
                file_kws = [
                    ln.strip()
                    for ln in kpath.read_text(encoding="utf-8").splitlines()
                    if ln.strip() and not ln.strip().startswith("#")
                ]
                keywords = file_kws or keywords
        headless_raw = str(data.get("headless", "1")).strip().lower()
        crawl_cfg = load_crawl_config()
        bulk_defaults = crawl_cfg.get("bulk") or {}
        return cls(
            batch_name=data.get("batch_name") or f"bulk_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            keywords=keywords,
            keyword_file=kf,
            marketplace=data.get("marketplace") or "www.amazon.com",
            headless=headless_raw in ("1", "true", "yes"),
            require_num_per_keyword=int(
                data.get("require_num_per_keyword", bulk_defaults.get("require_num_per_keyword", 48))
            ),
            delay_between_keywords_sec=float(
                data.get("delay_between_keywords_sec", bulk_defaults.get("delay_between_keywords_sec", 30))
            ),
            jitter_sec=float(data.get("jitter_sec", bulk_defaults.get("jitter_sec", 10))),
            max_consecutive_blocks=int(
                data.get("max_consecutive_blocks", bulk_defaults.get("max_consecutive_blocks", 3))
            ),
            block_pause_sec=float(data.get("block_pause_sec", bulk_defaults.get("block_pause_sec", 600))),
            resume=bool(data.get("resume", True)),
            merge_master_jsonl=bool(data.get("merge_master_jsonl", True)),
            requests_per_min=float(data.get("requests_per_min", bulk_defaults.get("requests_per_min", 0))),
            data_source=str(data.get("data_source", "auto")),
            fetch_mode=str(data.get("fetch_mode", "http")),
            target_total=int(data.get("target_total") or 0),
        )

    @classmethod
    def from_yaml(cls, path: Path) -> "BulkCrawlConfig":
        import yaml

        p = path if path.is_absolute() else PROJECT_ROOT / path
        with open(p, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return cls.from_dict(data)


def _append_master_jsonl(batch_name: str, products: List[dict]) -> None:
    path = master_jsonl_path(batch_name)
    with open(path, "a", encoding="utf-8") as f:
        for p in products:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")


class AmazonBulkCrawler:
    def __init__(self, config: BulkCrawlConfig):
        self.config = config
        self.checkpoint = BulkCheckpoint.load(config.batch_name)
        if config.target_total > 0:
            self.checkpoint.target_total = config.target_total
        self.rate_limiter = (
            RateLimiter(config.requests_per_min)
            if config.requests_per_min > 0
            else from_config()
        )

    def run(self) -> dict:
        cfg = self.config
        if not cfg.keywords:
            raise ValueError("关键词列表为空，请配置 keywords 或 keyword_file")

        run_dir = bulk_run_dir(cfg.batch_name)
        profile = resolve_chrome_profile()
        marketplace = cfg.marketplace or resolve_marketplace()
        consecutive_blocks = 0
        keyword_results: List[dict] = []

        pending = [
            kw for kw in cfg.keywords
            if not (cfg.resume and self.checkpoint.is_done(kw))
        ]

        logger.info(
            "批量爬取 [{}] 共 {} 关键词，待执行 {} (mode={})",
            cfg.batch_name,
            len(cfg.keywords),
            len(pending),
            cfg.fetch_mode,
        )

        if cfg.fetch_mode in ("http", "auto"):
            self._run_http_bulk(
                pending,
                marketplace,
                consecutive_blocks,
                keyword_results,
            )
        else:
            self._run_browser_bulk(
                pending,
                profile,
                marketplace,
                consecutive_blocks,
                keyword_results,
            )

        report = {
            "ok": self.checkpoint.total_products > 0,
            "platform": "amazon",
            "task": "bulk",
            "batch_name": cfg.batch_name,
            "marketplace": marketplace,
            "keywords_total": len(cfg.keywords),
            "keywords_done": len(self.checkpoint.completed_keywords),
            "keywords_failed": len(self.checkpoint.failed_keywords),
            "total_products": self.checkpoint.total_products,
            "target_total": cfg.target_total,
            "unique_asins": len(self.checkpoint.seen_asins),
            "antibot_hits": self.checkpoint.antibot_hits,
            "run_dir": str(run_dir.resolve()),
            "master_jsonl": str(master_jsonl_path(cfg.batch_name).resolve())
            if cfg.merge_master_jsonl
            else "",
            "keyword_results": keyword_results,
            "finished_at": datetime.now().isoformat(timespec="seconds"),
        }
        report_path = run_dir / f"bulk_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(
            "批量完成: {} 关键词, {} 商品, 反爬命中 {}",
            len(self.checkpoint.completed_keywords),
            self.checkpoint.total_products,
            self.checkpoint.antibot_hits,
        )
        return report

    def _save_keyword_result(
        self,
        keyword: str,
        products: list,
        *,
        ok: bool,
        antibot: str = "",
        run_dir: Path = None,
    ) -> dict:
        cfg = self.config
        run_dir = run_dir or bulk_run_dir(cfg.batch_name)
        if ok and products:
            safe_name = keyword.replace("/", "_")[:40]
            excel_path = run_dir / f"{safe_name}.xlsx"
            save_products_to_xlsx(products, excel_path)
            seen_before = self.checkpoint._seen_set
            new_products = [
                p for p in products
                if str(p.get("asin") or "").upper() not in seen_before and p.get("asin")
            ]
            new_count = self.checkpoint.mark_done(keyword, products)
            if cfg.merge_master_jsonl and new_products:
                _append_master_jsonl(cfg.batch_name, new_products)
            self.checkpoint.save()
            return {
                "keyword": keyword,
                "count": new_count,
                "raw_count": len(products),
                "ok": True,
                "excel": str(excel_path),
            }
        self.checkpoint.mark_fail(keyword, antibot or "0 条结果")
        self.checkpoint.save()
        return {
            "keyword": keyword,
            "count": len(products),
            "ok": False,
            "antibot": antibot,
        }

    def _remaining_per_keyword(self) -> int:
        cfg = self.config
        if cfg.target_total <= 0:
            return cfg.require_num_per_keyword
        left = cfg.target_total - self.checkpoint.total_products
        if left <= 0:
            return 0
        return min(cfg.require_num_per_keyword, left)

    def _run_http_bulk(self, pending, marketplace, consecutive_blocks, keyword_results):
        cfg = self.config
        run_dir = bulk_run_dir(cfg.batch_name)
        for idx, keyword in enumerate(pending):
            if self.checkpoint.reached_target():
                logger.info("已达目标 {} 条，停止批量", cfg.target_total)
                break
            per_kw = self._remaining_per_keyword()
            if per_kw <= 0:
                break
            if consecutive_blocks >= cfg.max_consecutive_blocks:
                pause = cfg.block_pause_sec
                logger.warning("连续反爬 {} 次，暂停 {:.0f}s", consecutive_blocks, pause)
                wait_with_jitter(pause, cfg.jitter_sec)
                consecutive_blocks = 0

            self.rate_limiter.wait()
            logger.info("[{}/{}] HTTPS 关键词: {}", idx + 1, len(pending), keyword)

            products, evt = fetch_search_products_http(
                keyword,
                per_kw,
                marketplace=marketplace,
            )[:2]

            if evt and evt.severity == "error":
                consecutive_blocks += 1
                self.checkpoint.antibot_hits += 1
                keyword_results.append(
                    self._save_keyword_result(keyword, products, ok=False, antibot=evt.code, run_dir=run_dir)
                )
                wait_with_jitter(backoff_seconds(consecutive_blocks), cfg.jitter_sec)
                if cfg.fetch_mode == "auto":
                    logger.warning("HTTPS 失败，单关键词回退浏览器: {}", keyword)
                    browser_products, browser_evt = self._browser_fetch_one(
                        keyword, marketplace, run_dir, per_kw
                    )
                    if browser_products:
                        consecutive_blocks = 0
                        keyword_results[-1] = self._save_keyword_result(
                            keyword, browser_products, ok=True, run_dir=run_dir
                        )
                continue

            if evt and evt.severity == "warn":
                self.checkpoint.antibot_hits += 1
                consecutive_blocks += 1

            if not products:
                keyword_results.append(
                    self._save_keyword_result(keyword, [], ok=False, run_dir=run_dir)
                )
                consecutive_blocks += 1
                continue

            consecutive_blocks = 0
            keyword_results.append(
                self._save_keyword_result(keyword, products, ok=True, run_dir=run_dir)
            )
            if idx + 1 < len(pending):
                wait_with_jitter(cfg.delay_between_keywords_sec, cfg.jitter_sec)

    def _browser_fetch_one(self, keyword, marketplace, run_dir, require_num: int):
        cfg = self.config
        profile = resolve_chrome_profile()
        with sync_playwright() as p:
            context = launch_browser_context(p, headless=cfg.headless, profile_dir=profile)
            page = context.pages[0] if context.pages else context.new_page()
            products, evt = fetch_search_on_page(
                page,
                keyword,
                require_num,
                marketplace,
                headless=cfg.headless,
                check_antibot=True,
                data_source=cfg.data_source,
            )
            context.close()
        return products, evt

    def _run_browser_bulk(self, pending, profile, marketplace, consecutive_blocks, keyword_results):
        cfg = self.config
        run_dir = bulk_run_dir(cfg.batch_name)
        with sync_playwright() as p:
            context = launch_browser_context(p, headless=cfg.headless, profile_dir=profile)
            page = context.pages[0] if context.pages else context.new_page()

            for idx, keyword in enumerate(pending):
                if self.checkpoint.reached_target():
                    logger.info("已达目标 {} 条，停止批量", cfg.target_total)
                    break
                per_kw = self._remaining_per_keyword()
                if per_kw <= 0:
                    break
                if consecutive_blocks >= cfg.max_consecutive_blocks:
                    pause = cfg.block_pause_sec
                    logger.warning("连续反爬 {} 次，暂停 {:.0f}s", consecutive_blocks, pause)
                    wait_with_jitter(pause, cfg.jitter_sec)
                    consecutive_blocks = 0

                self.rate_limiter.wait()
                logger.info("[{}/{}] 浏览器关键词: {}", idx + 1, len(pending), keyword)

                products, evt = fetch_search_on_page(
                    page,
                    keyword,
                    per_kw,
                    marketplace,
                    headless=cfg.headless,
                    check_antibot=True,
                    data_source=cfg.data_source,
                )

                if evt and evt.severity == "error":
                    consecutive_blocks += 1
                    self.checkpoint.antibot_hits += 1
                    keyword_results.append(
                        self._save_keyword_result(keyword, products, ok=False, antibot=evt.code, run_dir=run_dir)
                    )
                    wait_with_jitter(backoff_seconds(consecutive_blocks), cfg.jitter_sec)
                    continue

                if evt and evt.severity == "warn":
                    self.checkpoint.antibot_hits += 1
                    consecutive_blocks += 1

                if not products:
                    keyword_results.append(
                        self._save_keyword_result(keyword, [], ok=False, run_dir=run_dir)
                    )
                    consecutive_blocks += 1
                    continue

                consecutive_blocks = 0
                keyword_results.append(
                    self._save_keyword_result(keyword, products, ok=True, run_dir=run_dir)
                )
                if idx + 1 < len(pending):
                    wait_with_jitter(cfg.delay_between_keywords_sec, cfg.jitter_sec)

            context.close()


def run_bulk_from_config(config_path: Path) -> dict:
    cfg = BulkCrawlConfig.from_yaml(config_path)
    return AmazonBulkCrawler(cfg).run()
