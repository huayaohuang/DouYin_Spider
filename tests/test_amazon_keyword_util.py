# -*- coding: utf-8 -*-
from amazon.keyword_util import normalize_search_query


def test_chinese_niche_maps_to_english():
    q, note = normalize_search_query("电子数码", "www.amazon.com")
    assert q == "electronics"
    assert note and "electronics" in note


def test_english_unchanged():
    q, note = normalize_search_query("wireless earbuds", "www.amazon.com")
    assert q == "wireless earbuds"
    assert note is None
