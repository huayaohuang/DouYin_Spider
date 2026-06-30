"""Amazon 商品字段解析与规范化。"""
import re
from typing import Dict, List, Optional


def _parse_price(text: str) -> tuple:
    if not text:
        return "", ""
    cleaned = text.replace(",", "").strip()
    m = re.search(r"([$€£¥]|USD|EUR|GBP)?\s*([\d.]+)", cleaned)
    if not m:
        return cleaned, ""
    currency = m.group(1) or ""
    amount = m.group(2)
    return amount, currency


def _parse_rating(text: str) -> Optional[float]:
    if not text:
        return None
    m = re.search(r"([\d.]+)\s*out of", text, re.I)
    if m:
        return float(m.group(1))
    m = re.search(r"^([\d.]+)", text.strip())
    if m:
        try:
            val = float(m.group(1))
            return val if val <= 5 else None
        except ValueError:
            return None
    return None


def _parse_review_count(text: str) -> int:
    if not text:
        return 0
    cleaned = text.replace(",", "")
    m = re.search(r"([\d,]+)\s*ratings?", cleaned, re.I)
    if not m:
        m = re.search(r"([\d,]+)", cleaned)
    if not m:
        return 0
    try:
        return int(m.group(1).replace(",", ""))
    except ValueError:
        return 0


def product_item_from_dom(
    raw: dict,
    *,
    keyword: str = "",
    marketplace: str = "www.amazon.com",
) -> Optional[dict]:
    if not isinstance(raw, dict):
        return None
    asin = (raw.get("asin") or "").strip()
    if not asin:
        return None

    price, currency = _parse_price(raw.get("price_text", ""))
    if price and not currency and marketplace.endswith("amazon.com"):
        currency = "USD"
    product_url = raw.get("product_url") or f"https://{marketplace}/dp/{asin}"
    review_count = _parse_review_count(raw.get("review_text", ""))
    if not review_count:
        review_count = _parse_review_count(raw.get("rating_text", ""))

    return {
        "asin": asin,
        "title": (raw.get("title") or "").strip(),
        "price": price,
        "currency": currency,
        "rating": _parse_rating(raw.get("rating_text", "")),
        "review_count": review_count,
        "brand": (raw.get("brand") or "").strip(),
        "category": "",
        "is_prime": bool(raw.get("is_prime")),
        "product_url": product_url,
        "image_url": (raw.get("image_url") or "").strip(),
        "search_keyword": keyword,
        "marketplace": marketplace,
    }


def product_detail_from_dom(
    raw: dict,
    *,
    marketplace: str = "www.amazon.com",
) -> Optional[dict]:
    if not isinstance(raw, dict):
        return None
    asin = (raw.get("asin") or "").strip()
    if not asin:
        return None

    price, currency = _parse_price(raw.get("price_text", ""))
    list_price, _ = _parse_price(raw.get("list_price_text", ""))
    if price and not currency and marketplace.endswith("amazon.com"):
        currency = "USD"
    product_url = raw.get("product_url") or f"https://{marketplace}/dp/{asin}"
    images = raw.get("image_urls") or []
    if isinstance(images, str):
        images = [images]

    return {
        "asin": asin,
        "title": (raw.get("title") or "").strip(),
        "price": price,
        "list_price": list_price,
        "currency": currency,
        "rating": _parse_rating(raw.get("rating_text", "")),
        "review_count": _parse_review_count(raw.get("review_text", "")),
        "brand": (raw.get("brand") or "").strip(),
        "category": (raw.get("category") or "").strip(),
        "availability": (raw.get("availability") or "").strip(),
        "feature_bullets": raw.get("feature_bullets") or [],
        "description": (raw.get("description") or "").strip()[:2000],
        "seller": (raw.get("seller") or "").strip(),
        "is_prime": bool(raw.get("is_prime")),
        "product_url": product_url,
        "image_url": images[0] if images else "",
        "image_urls": images,
        "marketplace": marketplace,
        "source": "detail",
    }


def item_completeness(item: dict) -> int:
    """字段完整度评分，用于合并时保留更全的记录。"""
    score = 0
    if (item.get("title") or "").strip():
        score += 4
    if item.get("price"):
        score += 3
    if item.get("rating") is not None:
        score += 2
    if (item.get("review_count") or 0) > 0:
        score += 1
    if (item.get("image_url") or "").strip():
        score += 1
    if (item.get("brand") or "").strip():
        score += 1
    return score


def enrich_product(existing: dict, new: dict) -> dict:
    """用更完整的字段覆盖/补全已有商品。"""
    out = dict(existing)
    for key, val in new.items():
        if key == "asin":
            continue
        if val is None or val == "" or val == 0:
            continue
        if key in ("rating", "review_count") and not val:
            continue
        prev = out.get(key)
        if prev is None or prev == "" or prev == 0:
            out[key] = val
        elif key == "title" and len(str(val)) > len(str(prev)):
            out[key] = val
    return out


def upsert_products(
    items: List[dict],
    collected: List[dict],
    seen_asins: set,
    require_num: int,
) -> int:
    """
    合并商品：同 ASIN 用更完整字段 enrich，而非直接跳过。
    返回本轮新增或增强的条数。
    """
    by_asin = {p["asin"]: i for i, p in enumerate(collected) if p.get("asin")}
    touched = 0

    for item in items:
        if len(collected) >= require_num and item.get("asin") in seen_asins:
            # 已满且已存在：仍允许 enrich
            pass
        elif len(collected) >= require_num:
            break

        asin = item.get("asin")
        if not asin:
            continue

        if asin in by_asin:
            idx = by_asin[asin]
            before = item_completeness(collected[idx])
            collected[idx] = enrich_product(collected[idx], item)
            if item_completeness(collected[idx]) > before:
                touched += 1
            continue

        if len(collected) >= require_num:
            continue

        seen_asins.add(asin)
        collected.append(item)
        by_asin[asin] = len(collected) - 1
        touched += 1

    return touched


def merge_products(items: List[dict], seen_asins: set, require_num: int) -> List[dict]:
    """兼容旧接口：仅追加新 ASIN（内部批量场景请用 upsert_products）。"""
    merged = []
    for item in items:
        if len(merged) >= require_num:
            break
        asin = item.get("asin")
        if not asin or asin in seen_asins:
            continue
        seen_asins.add(asin)
        merged.append(item)
    return merged
