"""Amazon 搜索词规范化（amazon.com 中文 → 英文等）。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional, Tuple

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# 常见中文赛道 → 英文搜索词（amazon.com）
NICHE_ZH_TO_EN = {
    "电子数码": "electronics",
    "电子": "electronics",
    "数码": "electronics",
    "家居厨房": "kitchen home",
    "家居": "home kitchen",
    "厨房": "kitchen",
    "运动户外": "sports outdoors",
    "运动": "sports fitness",
    "户外": "outdoor camping",
    "美妆个护": "beauty personal care",
    "美妆": "beauty cosmetics",
    "个护": "personal care",
    "无线耳机": "wireless earbuds",
    "充电宝": "power bank",
    "数据线": "usb cable",
    "机械键盘": "mechanical keyboard",
}


def contains_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text or ""))


def _load_preset_niche_map() -> dict:
    path = Path(__file__).resolve().parents[1] / "config" / "amazon_presets.yaml"
    if not path.exists():
        return {}
    try:
        import yaml

        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        out = {}
        for niche in data.get("niches") or []:
            name = str(niche.get("name") or "").strip()
            kws = niche.get("keywords") or []
            if name and kws:
                out[name] = str(kws[0])
        return out
    except Exception:
        return {}


def normalize_search_query(
    query: str,
    marketplace: str = "www.amazon.com",
) -> Tuple[str, Optional[str]]:
    """
    返回 (实际搜索词, 提示说明)。
    amazon.com 上中文词常无结果，自动映射为英文。
    """
    q = (query or "").strip()
    if not q or not contains_cjk(q):
        return q, None

    mp = (marketplace or "").lower()
    if "amazon.cn" in mp or mp.endswith(".cn"):
        return q, None

    mapping = {**_load_preset_niche_map(), **NICHE_ZH_TO_EN}
    if q in mapping:
        en = mapping[q]
        return en, f"中文「{q}」→ 英文搜索「{en}」（amazon.com）"

    # 子串匹配：电子数码产品 → electronics
    for zh, en in sorted(mapping.items(), key=lambda x: -len(x[0])):
        if zh in q:
            return en, f"中文「{q}」含「{zh}」，改用英文「{en}」"

    return q, (
        f"amazon.com 对中文「{q}」支持差，建议改用英文（如 electronics、wireless earbuds）"
    )
