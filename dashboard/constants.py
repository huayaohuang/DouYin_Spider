"""Dashboard 路径与常量。"""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXCEL_DIR = PROJECT_ROOT / "datas" / "excel_datas"
BULK_RUNS_DIR = PROJECT_ROOT / "datas" / "douyin_bulk_runs"
JSON_DIR = PROJECT_ROOT / "datas" / "json_datas"
MEDIA_DIR = PROJECT_ROOT / "datas" / "media_datas"
REPORT_DIR = PROJECT_ROOT / "datas" / "reports"
CRAWL_REPORT_DIR = PROJECT_ROOT / "datas" / "reports"
DB_PATH = PROJECT_ROOT / "datas" / "douyin.db"
ENV_PATH = PROJECT_ROOT / ".env"
COOKIES_PATH = PROJECT_ROOT / "config" / "cookies.json"
COOKIES_EXAMPLE = PROJECT_ROOT / "config" / "cookies.example.json"

XHS_EXCEL_DIR = PROJECT_ROOT / "datas" / "xhs" / "excel_datas"
XHS_JSON_DIR = PROJECT_ROOT / "datas" / "xhs" / "json_datas"
XHS_REPORT_DIR = PROJECT_ROOT / "datas" / "xhs" / "reports"
XHS_PROFILE_DIR = PROJECT_ROOT / ".xhs_chrome_profile"

AMAZON_DATA_ROOT = PROJECT_ROOT / "Amazon"
AMAZON_EXCEL_DIR = AMAZON_DATA_ROOT / "excel_datas"
AMAZON_JSON_DIR = AMAZON_DATA_ROOT / "json_datas"
AMAZON_REPORT_DIR = AMAZON_DATA_ROOT / "reports"
AMAZON_PROFILE_DIR = PROJECT_ROOT / ".amazon_chrome_profile"

NAV_ITEMS = [
    ("home", "工作台", "🏠"),
    ("crawl", "数据采集", "📡"),
    ("topic", "选题研究", "🔥"),
    ("xhs", "小红书选题", "📕"),
    ("kol", "KOL 筛选", "👤"),
    ("reports", "报告中心", "📊"),
    ("data", "数据管理", "📁"),
    ("enterprise", "任务队列", "🏭"),
    ("settings", "系统设置", "⚙️"),
]

SAVE_CHOICES = {
    "excel": "仅 Excel（最快，推荐）",
    "all": "Excel + 媒体下载",
    "media": "仅下载媒体",
    "media-video": "仅视频",
    "media-image": "仅图集",
    "sqlite": "SQLite 入库",
    "jsonl": "JSONL 导出",
}

CRAWL_MODES = {
    "safe": "安全 — 低速，降低封禁风险",
    "normal": "标准 — 默认平衡",
    "benchmark": "压测 — 高速，易触发风控",
}

# 抖音 search 单关键词 API 实测上限（120~144）
SEARCH_SINGLE_KEYWORD_MAX = 144
TOPIC_ANALYSIS_MIN_SAMPLE = 500
