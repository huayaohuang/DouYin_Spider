"""选题 bulk 配置测试。"""
from douyin.topic_bulk import (
    SEARCH_SINGLE_KEYWORD_MAX,
    build_topic_bulk_config,
    expand_topic_keywords,
    estimated_keyword_count_for_target,
)


def test_expand_topic_keywords_includes_seed():
    kws = expand_topic_keywords("麻辣烫")
    assert "麻辣烫" in kws
    assert "麻辣烫探店" in kws
    assert "美食探店" in kws
    assert len(kws) >= 10


def test_build_topic_bulk_config_caps_per_keyword():
    cfg = build_topic_bulk_config("麻辣烫", target_total=1000, require_num_per_keyword=500)
    assert cfg["require_num_per_keyword"] == SEARCH_SINGLE_KEYWORD_MAX
    assert cfg["user_search_keywords"] == []
    assert cfg["product_name"] == ""


def test_estimated_keyword_count():
    assert estimated_keyword_count_for_target(1000, 120) >= 9
