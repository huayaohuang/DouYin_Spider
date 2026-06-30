import json
import os
import random
import ssl
import time

from scrapy.core.downloader.contextfactory import ScrapyClientContextFactory

from douyin_scrapy.anti_bot import detect_block, parse_api_json
from douyin_scrapy.captcha_helper import classify_api_block
from douyin_scrapy.response_util import NIL_TYPE_MESSAGES
from utils.crawl_issue_log import log_api_block


class InsecureSSLContextFactory(ScrapyClientContextFactory):
    def getContext(self, hostname=None, port=None):
        ctx = super().getContext(hostname, port)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx


class ProxyMiddleware:
    """通过 HTTP_PROXY / HTTPS_PROXY 环境变量或 settings 注入代理。"""

    def __init__(self, http_proxy="", https_proxy=""):
        self.http_proxy = http_proxy
        self.https_proxy = https_proxy or http_proxy

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            http_proxy=crawler.settings.get("HTTP_PROXY", "")
            or os.getenv("HTTP_PROXY", "")
            or os.getenv("http_proxy", ""),
            https_proxy=crawler.settings.get("HTTPS_PROXY", "")
            or os.getenv("HTTPS_PROXY", "")
            or os.getenv("https_proxy", ""),
        )

    def process_request(self, request, spider):
        proxy = self.https_proxy if request.url.startswith("https") else self.http_proxy
        if proxy and "proxy" not in request.meta:
            request.meta["proxy"] = proxy


class RequestJitterMiddleware:
    """请求前随机短暂停顿，降低固定频率特征。"""

    def __init__(self, enabled, jitter_min, jitter_max):
        self.enabled = enabled
        self.jitter_min = jitter_min
        self.jitter_max = jitter_max

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            enabled=crawler.settings.getbool("DOUYIN_JITTER_ENABLED", True),
            jitter_min=crawler.settings.getfloat("DOUYIN_JITTER_MIN", 0.3),
            jitter_max=crawler.settings.getfloat("DOUYIN_JITTER_MAX", 1.5),
        )

    def process_request(self, request, spider):
        if not self.enabled or request.meta.get("skip_jitter"):
            return None
        delay = random.uniform(self.jitter_min, self.jitter_max)
        time.sleep(delay)
        return None


class DouyinErrorMiddleware:
    """统一记录抖音 API 风控响应，并写入 Scrapy stats。"""

    def process_response(self, request, response, spider):
        if response.status != 200:
            if response.status in (429, 403):
                spider.crawler.stats.inc_value(f"douyin/http_{response.status}")
                spider.logger.warning("[风控] HTTP %s: %s", response.status, request.url[:120])
            return response

        content_type = response.headers.get("Content-Type", b"")
        if isinstance(content_type, bytes):
            content_type = content_type.decode("utf-8", errors="ignore")
        if "json" not in content_type.lower():
            return response

        data = parse_api_json(response.text)
        if not data:
            return response

        blocked, reason = detect_block(data)
        if blocked:
            spider.crawler.stats.inc_value("douyin/blocked")
            kind = classify_api_block(data)
            if kind != "none":
                spider.crawler.stats.inc_value(f"douyin/block_{kind}")
                log_api_block("douyin", spider.name, kind, reason[:120])
            spider.logger.warning("[风控] %s | %s", reason, request.url[:100])

        nil_info = data.get("search_nil_info") or {}
        nil_type = nil_info.get("search_nil_type") or nil_info.get("search_nil_item")
        if nil_type in NIL_TYPE_MESSAGES:
            spider.logger.warning("[风控] %s", NIL_TYPE_MESSAGES[nil_type])

        status_code = data.get("status_code")
        if status_code == 2483:
            spider.logger.warning(
                "[风控] 可尝试: python scripts/sync_search_cookie.py --query 关键词"
            )

        return response
