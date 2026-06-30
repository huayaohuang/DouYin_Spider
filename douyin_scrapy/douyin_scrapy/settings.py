import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from utils.console_utf8 import configure_utf8_stdio

    configure_utf8_stdio()
except ImportError:
    pass

BOT_NAME = "douyin_scrapy"

SPIDER_MODULES = ["douyin_scrapy.spiders"]
NEWSPIDER_MODULE = "douyin_scrapy.spiders"

ROBOTSTXT_OBEY = False

CONCURRENT_REQUESTS = 2
CONCURRENT_REQUESTS_PER_DOMAIN = 1
DOWNLOAD_DELAY = 1
DOWNLOAD_TIMEOUT = 30
RANDOMIZE_DOWNLOAD_DELAY = True
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 1
AUTOTHROTTLE_MAX_DELAY = 15
AUTOTHROTTLE_TARGET_CONCURRENCY = 1.5

DOUYIN_JITTER_ENABLED = True
DOUYIN_JITTER_MIN = 0.3
DOUYIN_JITTER_MAX = 1.5

RETRY_ENABLED = True
RETRY_TIMES = 3
RETRY_HTTP_CODES = [429, 500, 502, 503, 504, 522, 524, 408]

TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
FEED_EXPORT_ENCODING = "utf-8"

DOWNLOADER_CLIENT_TLS_METHOD = "TLS"
DOWNLOADER_CLIENTCONTEXTFACTORY = "douyin_scrapy.middlewares.InsecureSSLContextFactory"

DOWNLOADER_MIDDLEWARES = {
    "douyin_scrapy.middlewares.ProxyMiddleware": 350,
    "douyin_scrapy.middlewares.RequestJitterMiddleware": 400,
    "douyin_scrapy.middlewares.DouyinErrorMiddleware": 450,
    "scrapy.downloadermiddlewares.retry.RetryMiddleware": 550,
}

EXTENSIONS = {
    "douyin_scrapy.extensions.AntiBotStatsExtension": 500,
}

ITEM_PIPELINES = {
    "douyin_scrapy.pipelines.DedupPipeline": 100,
    "douyin_scrapy.pipelines.SqlitePipeline": 200,
    "douyin_scrapy.pipelines.WorkSavePipeline": 300,
    "douyin_scrapy.pipelines.ExcelExportPipeline": 400,
    "douyin_scrapy.pipelines.CommentExportPipeline": 410,
    "douyin_scrapy.pipelines.UserExcelPipeline": 420,
    "douyin_scrapy.pipelines.LiveExcelPipeline": 425,
    "douyin_scrapy.pipelines.SocialExcelPipeline": 430,
    "douyin_scrapy.pipelines.JsonLinesPipeline": 500,
}

LOG_LEVEL = "INFO"

MEDIA_BASE_PATH = os.path.abspath(os.path.join(PROJECT_ROOT, "datas", "media_datas"))
EXCEL_BASE_PATH = os.path.abspath(os.path.join(PROJECT_ROOT, "datas", "excel_datas"))
JSON_BASE_PATH = os.path.abspath(os.path.join(PROJECT_ROOT, "datas", "json_datas"))
SQLITE_DB_PATH = os.path.abspath(os.path.join(PROJECT_ROOT, "datas", "douyin.db"))

DOUYIN_SAVE_CHOICE = "all"
DOUYIN_EXCEL_NAME = ""
DOUYIN_JSONL_ENABLED = True
DOUYIN_SQLITE_ENABLED = True

HTTP_PROXY = os.getenv("HTTP_PROXY", "") or os.getenv("http_proxy", "")
HTTPS_PROXY = os.getenv("HTTPS_PROXY", "") or os.getenv("https_proxy", "")

DEFAULT_REQUEST_HEADERS = {
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
