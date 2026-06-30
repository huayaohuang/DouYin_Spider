# -*- coding: utf-8 -*-
"""大规模采集规划：目标 N 条 → 多关键词 × 每词上限。"""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

from amazon.crawl_config import load_crawl_config, single_keyword_cap
from amazon.keyword_util import normalize_search_query

# 在基础词上扩展长尾，突破单关键词搜索结果上限
KEYWORD_SUFFIXES = [
    "",
    " best seller",
    " cheap",
    " premium",
    " pro",
    " mini",
    " portable",
    " wireless",
    " for kids",
    " 2024",
    " waterproof",
    " rechargeable",
    " set",
    " kit",
    " bundle",
    " under 50",
    " top rated",
    " new",
    " sale",
    " amazon choice",
]


def _load_niche_keywords(niche_name: str) -> List[str]:
    from amazon.presets import list_niches

    for n in list_niches():
        if n.get("name") == niche_name or niche_name in str(n.get("name", "")):
            return list(n.get("keywords") or [])
    return []


def expand_keywords(base_keywords: List[str], need_count: int, *, exclude: Optional[set] = None) -> List[str]:
    """扩展关键词列表至至少 need_count 个（去重）。优先轮询各种子词再加后缀，减少重叠。"""
    seen = set(exclude or set())
    out: List[str] = []

    def add(kw: str) -> bool:
        kw = (kw or "").strip()
        if not kw:
            return False
        key = kw.lower()
        if key in seen:
            return False
        seen.add(key)
        out.append(kw)
        return True

    bases = [b.strip() for b in base_keywords if b.strip()]
    if not bases:
        bases = ["electronics"]

    for base in bases:
        add(base)

    for suf in KEYWORD_SUFFIXES:
        if suf == "":
            continue
        if len(out) >= need_count:
            break
        for base in bases:
            if len(out) >= need_count:
                break
            add(f"{base}{suf}".strip())

    return out


def plan_large_crawl(
    target_total: int,
    keywords: List[str],
    *,
    marketplace: str = "www.amazon.com",
    niche_name: str = "",
    auto_expand: bool = True,
) -> dict:
    """
    规划 Bulk 任务。
    返回 keywords, require_num_per_keyword, estimated_total, notes
    """
    cfg = load_crawl_config()
    cap = single_keyword_cap()
    per_kw_default = int(cfg.get("bulk", {}).get("require_num_per_keyword", cap))
    per_kw = min(cap, per_kw_default)
    # 跨词 ASIN 去重后有效率约 50~70%，规划时多备关键词
    dedup_factor = float(cfg.get("large_crawl", {}).get("dedup_yield_factor", 0.55))

    base_kws = [k.strip() for k in keywords if k.strip()]
    if niche_name and not base_kws:
        base_kws = _load_niche_keywords(niche_name)
    if not base_kws:
        base_kws = ["electronics"]

    # 中文 → 英文
    normalized = []
    notes = []
    for kw in base_kws:
        q, note = normalize_search_query(kw, marketplace)
        normalized.append(q)
        if note:
            notes.append(note)
    base_kws = normalized
    seeds = list(base_kws)

    min_kws = max(1, math.ceil(target_total / (per_kw * dedup_factor)))
    if auto_expand and len(base_kws) < min_kws:
        seeds = list(base_kws)
        base_kws = expand_keywords(seeds, min_kws)
        notes.append(
            f"已自动扩展至 {len(base_kws)} 个关键词（考虑去重有效率 {dedup_factor:.0%}）"
        )

    est_unique = int(len(base_kws) * per_kw * dedup_factor)
    if est_unique < target_total:
        notes.append(
            f"预计去重后约 {est_unique} 条（目标 {target_total}）；"
            f"未达标将自动追加更多差异化关键词继续采"
        )

    est = min(target_total, est_unique)
    return {
        "target_total": target_total,
        "keywords": base_kws,
        "require_num_per_keyword": per_kw,
        "estimated_total": est,
        "estimated_unique": est_unique,
        "dedup_yield_factor": dedup_factor,
        "seed_keywords": seeds,
        "keyword_count": len(base_kws),
        "notes": notes,
    }


def per_keyword_for_target(target_total: int, keyword_count: int) -> int:
    """单关键词应采条数（不超过平台 cap）。"""
    if keyword_count <= 0:
        return single_keyword_cap()
    cap = single_keyword_cap()
    return min(cap, max(1, math.ceil(target_total / keyword_count)))
