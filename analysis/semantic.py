# -*- coding: utf-8 -*-
"""轻量文本匹配：关键词 + 字符 n-gram Jaccard（无额外 ML 依赖）。"""
from __future__ import annotations

import re
from typing import Iterable, Sequence, Set


def _char_ngrams(text: str, n: int = 2) -> Set[str]:
    text = re.sub(r"\s+", "", text.lower())
    if len(text) < n:
        return {text} if text else set()
    return {text[i : i + n] for i in range(len(text) - n + 1)}


def _tokenize(text: str) -> Set[str]:
    tokens: Set[str] = set()
    for word in re.findall(r"[\u4e00-\u9fff]{2,8}|[a-zA-Z0-9]{2,}", text.lower()):
        tokens.add(word)
    tokens.update(_char_ngrams(text, 2))
    return tokens


def jaccard_similarity(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def keyword_hit_rate(text: str, keywords: Sequence[str]) -> float:
    if not text or not keywords:
        return 0.0
    text_l = text.lower()
    hits = sum(1 for kw in keywords if kw and kw.lower() in text_l)
    return hits / len(keywords)


def match_score(text: str, keywords: Sequence[str]) -> float:
    """0~1 综合匹配分：关键词命中率 60% + n-gram Jaccard 40%。"""
    if not text.strip() or not keywords:
        return 0.0
    kr = keyword_hit_rate(text, keywords)
    text_tokens = _tokenize(text)
    kw_tokens: Set[str] = set()
    for kw in keywords:
        kw_tokens.update(_tokenize(kw))
    jacc = jaccard_similarity(text_tokens, kw_tokens)
    return round(min(kr * 0.6 + jacc * 0.4, 1.0), 4)


def batch_match_scores(texts: Iterable[str], keywords: Sequence[str]) -> list:
    return [match_score(t, keywords) for t in texts]
