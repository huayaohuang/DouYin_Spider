"""Amazon 模块路径与常量 — 所有产出数据位于项目根目录 Amazon/ 下。"""
from pathlib import Path

AMAZON_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = AMAZON_ROOT.parent

# 用户指定：亚马逊相关数据统一放在 Amazon 文件夹
DATA_ROOT = PROJECT_ROOT / "Amazon"
EXCEL_DIR = DATA_ROOT / "excel_datas"
JSON_DIR = DATA_ROOT / "json_datas"
REPORT_DIR = DATA_ROOT / "reports"
MEDIA_DIR = DATA_ROOT / "media_datas"
DB_PATH = DATA_ROOT / "amazon.db"

DEFAULT_PROFILE = PROJECT_ROOT / ".amazon_chrome_profile"
DEFAULT_MARKETPLACE = "www.amazon.com"

PRODUCT_FIELDS = [
    "asin",
    "title",
    "price",
    "currency",
    "rating",
    "review_count",
    "brand",
    "category",
    "is_prime",
    "product_url",
    "image_url",
    "search_keyword",
    "marketplace",
]
