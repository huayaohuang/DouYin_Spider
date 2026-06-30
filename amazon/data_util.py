"""Amazon 数据导出 — 输出目录为 Amazon/。"""
import json
from datetime import datetime
from pathlib import Path
from typing import List

import openpyxl
from loguru import logger

from amazon.constants import DATA_ROOT, EXCEL_DIR, JSON_DIR


def _ensure_dirs():
    for d in (DATA_ROOT, EXCEL_DIR, JSON_DIR):
        d.mkdir(parents=True, exist_ok=True)


def save_products_to_xlsx(products: List[dict], file_path: Path) -> Path:
    _ensure_dirs()
    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "products"
    headers = [
        "ASIN", "标题", "价格", "货币", "评分", "评论数", "品牌",
        "类目", "Prime", "商品链接", "图片链接", "搜索词", "站点",
    ]
    ws.append(headers)
    for p in products:
        ws.append([
            p.get("asin", ""),
            p.get("title", ""),
            p.get("price", ""),
            p.get("currency", ""),
            p.get("rating", ""),
            p.get("review_count", 0),
            p.get("brand", ""),
            p.get("category", ""),
            "是" if p.get("is_prime") else "否",
            p.get("product_url", ""),
            p.get("image_url", ""),
            p.get("search_keyword", ""),
            p.get("marketplace", ""),
        ])
    wb.save(file_path)
    logger.info("Amazon Excel 已保存: {} ({} 条)", file_path, len(products))
    return file_path


def save_products_to_jsonl(products: List[dict], file_path: Path) -> Path:
    _ensure_dirs()
    file_path = Path(file_path)
    with open(file_path, "w", encoding="utf-8") as f:
        for p in products:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    logger.info("Amazon JSONL 已保存: {} ({} 条)", file_path, len(products))
    return file_path


def default_excel_path(keyword: str) -> Path:
    safe = keyword.replace("/", "_").replace("\\", "_")[:40]
    return EXCEL_DIR / f"{safe}.xlsx"


def default_jsonl_path(keyword: str) -> Path:
    safe = keyword.replace("/", "_").replace("\\", "_")[:40]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return JSON_DIR / f"{safe}_{stamp}.jsonl"


def default_detail_excel_path(name: str) -> Path:
    safe = name.replace("/", "_").replace("\\", "_")[:40]
    return EXCEL_DIR / f"{safe}_detail.xlsx"
