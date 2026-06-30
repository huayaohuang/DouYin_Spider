"""解析 Amazon 搜索内部 API 响应（从浏览器拦截的 JSON/HTML 片段）。"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")


def _walk(obj: Any):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def _text_from(node: dict, *keys: str) -> str:
    for k in keys:
        v = node.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
        if isinstance(v, dict):
            t = v.get("text") or v.get("#text") or v.get("value")
            if isinstance(t, str) and t.strip():
                return t.strip()
    return ""


def _extract_from_product_node(node: dict) -> Optional[dict]:
    asin = (
        node.get("asin")
        or node.get("ASIN")
        or (node.get("id") if isinstance(node.get("id"), str) and ASIN_RE.match(node["id"]) else "")
    )
    if not asin and isinstance(node.get("data"), dict):
        asin = node["data"].get("asin") or node["data"].get("ASIN") or ""

    if not asin or not ASIN_RE.match(str(asin)):
        return None

    title = _text_from(node, "title", "productTitle", "name")
    if not title:
        for sub in ("title", "productTitle", "name"):
            subv = node.get(sub)
            if isinstance(subv, dict):
                title = _text_from(subv, "displayString", "text", "value")
                if title:
                    break

    price_text = ""
    for pk in ("price", "priceInfo", "buyingPrice", "displayPrice"):
        pv = node.get(pk)
        if isinstance(pv, str):
            price_text = pv
            break
        if isinstance(pv, dict):
            price_text = _text_from(pv, "displayPrice", "amount", "price", "value", "label")
            if price_text:
                break

    rating_text = _text_from(node, "rating", "starRating", "averageRating")
    review_text = _text_from(node, "reviewCount", "ratingsTotal", "totalReviews")
    if not review_text and isinstance(node.get("reviews"), dict):
        review_text = _text_from(node["reviews"], "count", "total")

    image_url = ""
    for ik in ("image", "imageUrl", "thumbnail", "thumb"):
        iv = node.get(ik)
        if isinstance(iv, str) and iv.startswith("http"):
            image_url = iv
            break
        if isinstance(iv, dict):
            image_url = iv.get("url") or iv.get("src") or ""
            if image_url:
                break

    product_url = node.get("detailPageURL") or node.get("url") or node.get("productUrl") or ""
    brand = _text_from(node, "brand", "byLineInfo")

    return {
        "asin": str(asin),
        "title": title,
        "price_text": price_text,
        "rating_text": rating_text,
        "review_text": str(review_text) if review_text else "",
        "brand": brand,
        "is_prime": bool(node.get("isPrime") or node.get("prime")),
        "product_url": product_url,
        "image_url": image_url,
        "_source": "api",
    }


def _parse_html_fragment(html: str) -> List[dict]:
    """从 API 返回的 HTML 片段中用正则提取 ASIN（兜底）。"""
    if not html or "data-asin" not in html:
        return []
    items = []
    seen = set()
    for m in re.finditer(r'data-asin="([A-Z0-9]{10})"', html):
        asin = m.group(1)
        if asin in seen:
            continue
        seen.add(asin)
        items.append({"asin": asin, "title": "", "price_text": "", "_source": "api_html"})
    return items


def parse_search_api_body(body: str, content_type: str = "") -> List[dict]:
    """解析单个 API 响应体，返回 raw 商品 dict 列表。"""
    if not body:
        return []

    if "json" in (content_type or "").lower() or body.lstrip().startswith(("{", "[")):
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            return _parse_html_fragment(body)
        return parse_search_api_json(data)

    return _parse_html_fragment(body)


def parse_search_api_json(data: Any) -> List[dict]:
    results: List[dict] = []
    seen: set = set()

    # 常见：整段 HTML
    if isinstance(data, dict):
        for hk in ("html", "content", "resultsHtml", "widgetHTML"):
            hv = data.get(hk)
            if isinstance(hv, str) and "data-asin" in hv:
                for raw in _parse_html_fragment(hv):
                    if raw["asin"] not in seen:
                        seen.add(raw["asin"])
                        results.append(raw)

    for node in _walk(data):
        if not isinstance(node, dict):
            continue
        raw = _extract_from_product_node(node)
        if raw and raw["asin"] not in seen:
            seen.add(raw["asin"])
            results.append(raw)

    return results


def merge_api_raw_items(items: List[dict]) -> List[dict]:
    """按 ASIN 去重，优先保留字段更全的。"""
    by_asin: Dict[str, dict] = {}
    for item in items:
        asin = item.get("asin")
        if not asin:
            continue
        prev = by_asin.get(asin)
        if not prev or len(json.dumps(item)) > len(json.dumps(prev)):
            by_asin[asin] = item
    return list(by_asin.values())
