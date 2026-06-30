"""小红书数据导出。"""
import json
from datetime import datetime
from pathlib import Path
from typing import List

import openpyxl
from loguru import logger

from xhs.constants import EXCEL_DIR, JSON_DIR


def _ensure_dirs():
    EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    JSON_DIR.mkdir(parents=True, exist_ok=True)


def save_notes_to_xlsx(notes: List[dict], file_path: Path) -> Path:
    _ensure_dirs()
    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "notes"
    headers = [
        "笔记id", "标题", "描述", "类型", "点赞", "收藏", "评论", "分享",
        "标签", "作者", "作者id", "粉丝数", "链接",
    ]
    ws.append(headers)
    for n in notes:
        tags_val = n.get("tags_str") or ""
        if not tags_val and isinstance(n.get("tags"), list):
            tags_val = " ".join(f"#{t}" for t in n["tags"])
        ws.append([
            n.get("note_id", ""),
            n.get("title", ""),
            n.get("desc", ""),
            n.get("type", ""),
            n.get("liked_count", 0),
            n.get("collected_count", 0),
            n.get("comment_count", 0),
            n.get("share_count", 0),
            tags_val,
            n.get("author_name", ""),
            n.get("author_id", ""),
            n.get("author_fans", 0),
            n.get("note_url", ""),
        ])
    wb.save(file_path)
    logger.info("小红书 Excel 已保存: {} ({} 条)", file_path, len(notes))
    return file_path


def save_notes_to_jsonl(notes: List[dict], file_path: Path) -> Path:
    _ensure_dirs()
    file_path = Path(file_path)
    with open(file_path, "w", encoding="utf-8") as f:
        for n in notes:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
    logger.info("小红书 JSONL 已保存: {} ({} 条)", file_path, len(notes))
    return file_path


def default_excel_path(keyword: str) -> Path:
    safe = keyword.replace("/", "_").replace("\\", "_")[:40]
    return EXCEL_DIR / f"{safe}.xlsx"


def default_jsonl_path(keyword: str) -> Path:
    safe = keyword.replace("/", "_").replace("\\", "_")[:40]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return JSON_DIR / f"{safe}_{stamp}.jsonl"
