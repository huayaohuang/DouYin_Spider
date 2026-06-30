# -*- coding: utf-8 -*-
"""选题研究专用 bulk 配置：单关键词扩展为多词，突破 API 单词 ~144 条上限。"""
from __future__ import annotations

import re
from datetime import datetime
from typing import List, Optional

# 抖音 search API 单关键词实际可翻页上限（实测 120~144）
SEARCH_SINGLE_KEYWORD_MAX = 144

# 选题研究建议最低样本
TOPIC_ANALYSIS_MIN_SAMPLE = 500

_GENERIC_FOOD_KEYWORDS = [
    "美食探店",
    "美食vlog",
    "吃货日常",
    "深夜食堂",
    "平价美食",
    "校园美食",
]

_SUFFIXES = ("探店", "推荐", "教程", "测评", "种草", "vlog", "做法", "开箱")


def _safe_batch_name(keyword: str) -> str:
    base = re.sub(r'[\\/:*?"<>|\s]+', "_", keyword.strip())[:24] or "topic"
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    return f"topic_{base}_{stamp}"


def expand_topic_keywords(seed: str, extra: Optional[List[str]] = None) -> List[str]:
    """从赛道词扩展出 bulk 用多关键词列表（去重保序）。"""
    seed = (seed or "").strip()
    if not seed:
        return list(_GENERIC_FOOD_KEYWORDS)

    out: List[str] = []
    seen = set()

    def add(kw: str) -> None:
        kw = kw.strip()
        if kw and kw not in seen:
            seen.add(kw)
            out.append(kw)

    add(seed)
    for suf in _SUFFIXES:
        add(f"{seed}{suf}")
    for kw in _GENERIC_FOOD_KEYWORDS:
        add(kw)
    for kw in extra or []:
        add(kw)
    return out


def build_topic_bulk_config(
    keyword: str,
    *,
    target_total: int = 1000,
    require_num_per_keyword: int = 120,
    batch_name: str = "",
    extra_keywords: Optional[List[str]] = None,
    crawl_mode: str = "normal",
    resume: bool = True,
) -> dict:
    """生成选题 bulk 爬取 YAML 兼容 dict（不含达人搜索，仅作品）。"""
    work_keywords = expand_topic_keywords(keyword, extra_keywords)
    per_kw = min(require_num_per_keyword, SEARCH_SINGLE_KEYWORD_MAX)
    return {
        "batch_name": batch_name or _safe_batch_name(keyword),
        "target_total": int(target_total),
        "require_num_per_keyword": per_kw,
        "require_num_per_user_keyword": 0,
        "delay_between_keywords_sec": 20,
        "jitter_sec": 8,
        "work_keywords": work_keywords,
        "user_search_keywords": [],
        "product_name": "",
        "product_keywords": [],
        "crawl_mode": crawl_mode,
        "sort_type": "1",
        "resume": resume,
        "sync_cookie_on_verify": True,
    }


def estimated_keyword_count_for_target(target: int, per_keyword: int = 120) -> int:
    """估算达到 target 所需关键词数量（含冗余）。"""
    per = min(max(per_keyword, 1), SEARCH_SINGLE_KEYWORD_MAX)
    import math

    return max(3, math.ceil(target / per) + 2)
