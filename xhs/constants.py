"""小红书模块路径与常量。"""
from pathlib import Path

XHS_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = XHS_ROOT.parent

DATA_DIR = PROJECT_ROOT / "datas" / "xhs"
EXCEL_DIR = DATA_DIR / "excel_datas"
JSON_DIR = DATA_DIR / "json_datas"
MEDIA_DIR = DATA_DIR / "media_datas"
REPORT_DIR = DATA_DIR / "reports"
DB_PATH = DATA_DIR / "xhs.db"

# 笔记互动字段（与抖音作品字段对齐，便于共用 analysis 模式）
NOTE_FIELDS = [
    "note_id",
    "title",
    "desc",
    "type",           # 图文 / 视频
    "liked_count",
    "collected_count",  # 收藏 — 小红书核心指标
    "comment_count",
    "share_count",
    "tags",
    "publish_time",
    "author_id",
    "author_name",
    "author_fans",
    "note_url",
]

# 小红书更偏「收藏/种草」而非纯点赞
ENGAGEMENT_WEIGHTS = {
    "liked": 1.0,
    "collected": 2.0,   # 收藏权重高于赞
    "comment": 1.5,
    "share": 1.2,
}
