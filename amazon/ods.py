# -*- coding: utf-8 -*-
"""Amazon ODS：商品标准化、ASIN 去重、血缘标记。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_valid_product_row(row: dict) -> bool:
    asin = str(row.get("asin") or "").strip()
    if not asin or len(asin) != 10:
        return False
    title = str(row.get("title") or "").strip()
    price = row.get("price")
    reviews = int(row.get("review_count") or 0)
    return bool(title) or (price not in (None, "", 0) and str(price).strip()) or reviews > 0


def normalize_product_row(raw: dict) -> Optional[dict]:
    if not isinstance(raw, dict):
        return None
    asin = str(raw.get("asin") or "").upper().strip()
    if not asin:
        return None
    price = raw.get("price")
    try:
        price_val = float(str(price).replace(",", "")) if price not in (None, "") else None
    except ValueError:
        price_val = None
    return {
        "asin": asin,
        "title": str(raw.get("title") or "").strip(),
        "price": price_val if price_val is not None else price,
        "currency": str(raw.get("currency") or "").strip(),
        "rating": raw.get("rating"),
        "review_count": int(raw.get("review_count") or 0),
        "brand": str(raw.get("brand") or "").strip(),
        "category": str(raw.get("category") or "").strip(),
        "is_prime": bool(raw.get("is_prime")),
        "product_url": raw.get("product_url") or f"https://www.amazon.com/dp/{asin}",
        "image_url": str(raw.get("image_url") or "").strip(),
        "search_keyword": str(raw.get("search_keyword") or "").strip(),
        "marketplace": str(raw.get("marketplace") or "www.amazon.com").strip(),
        "bsr_rank": raw.get("bsr_rank"),
        "bullet_points": raw.get("bullet_points") or [],
    }


@dataclass
class OdsIngestResult:
    records: List[dict] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)


def ingest_ods_products(
    products: List[dict],
    *,
    batch_id: str,
    source: str = "crawl",
    keyword: str = "",
) -> OdsIngestResult:
    seen: set = set()
    out: List[dict] = []
    stats = {"input_count": len(products or []), "invalid_count": 0, "duplicate_count": 0, "output_count": 0}
    ingested_at = _utc_now_iso()

    for raw in products or []:
        row = normalize_product_row(raw)
        if not row or not is_valid_product_row(row):
            stats["invalid_count"] += 1
            continue
        if row["asin"] in seen:
            stats["duplicate_count"] += 1
            continue
        seen.add(row["asin"])
        row["_ods_batch_id"] = batch_id
        row["_ods_source"] = source
        row["_ods_keyword"] = keyword
        row["_ods_ingested_at"] = ingested_at
        out.append(row)

    stats["output_count"] = len(out)
    return OdsIngestResult(records=out, stats=stats)
