"""Scrapy 扩展：爬虫结束时输出风控/重试统计 + JSON 运行报告。"""
import json
from datetime import datetime
from pathlib import Path

from scrapy import signals

from utils.crawl_issue_log import log_crawl_issue, log_shortfall

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = PROJECT_ROOT / "datas" / "reports"


class AntiBotStatsExtension:
    def __init__(self, stats):
        self.stats = stats

    @classmethod
    def from_crawler(cls, crawler):
        ext = cls(crawler.stats)
        crawler.signals.connect(ext.spider_closed, signal=signals.spider_closed)
        return ext

    def spider_closed(self, spider, reason):
        blocked = self.stats.get_value("douyin/blocked", 0)
        verify_check = self.stats.get_value("douyin/block_verify_check", 0)
        status_2483 = self.stats.get_value("douyin/block_status_2483", 0)
        ms_token_retry = self.stats.get_value("douyin/ms_token_retry", 0)
        cookie_reload = self.stats.get_value("douyin/cookie_reload", 0)
        account_rotate = self.stats.get_value("douyin/account_rotate", 0)
        items = self.stats.get_value("item_scraped_count", 0)

        if items == 0:
            log_crawl_issue(
                "douyin",
                spider.name,
                "error",
                "empty_result",
                f"reason={reason}",
                crawl_mode=getattr(spider, "crawl_mode", "normal"),
            )

        require = getattr(spider, "require_num", None)
        if require and items < int(require):
            log_shortfall("douyin", spider.name, int(require), items)

        if any((blocked, ms_token_retry, cookie_reload, account_rotate)):
            spider.logger.info(
                "反爬统计: 风控=%s verify_check=%s 2483=%s msToken重试=%s Cookie重载=%s 账号轮换=%s",
                blocked,
                verify_check,
                status_2483,
                ms_token_retry,
                cookie_reload,
                account_rotate,
            )

        report = {
            "spider": spider.name,
            "reason": reason,
            "finished_at": datetime.now().isoformat(timespec="seconds"),
            "item_scraped_count": items,
            "elapsed_seconds": self.stats.get_value("elapsed_time_seconds", 0),
            "douyin_blocked": blocked,
            "verify_check_count": verify_check,
            "status_2483_count": status_2483,
            "ms_token_retry": ms_token_retry,
            "cookie_reload": cookie_reload,
            "account_rotate": account_rotate,
            "crawl_mode": getattr(spider, "crawl_mode", "normal"),
        }
        try:
            REPORT_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = REPORT_DIR / f"crawl_{spider.name}_{stamp}.json"
            path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            spider.logger.info("运行报告: %s", path)
        except OSError as exc:
            spider.logger.warning("写入运行报告失败: %s", exc)
