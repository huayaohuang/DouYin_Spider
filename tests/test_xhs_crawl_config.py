"""小红书 crawl_config 测试。"""
from xhs.crawl_config import get_xhs_preset, get_xhs_preset_hint


def test_xhs_preset_fast():
    p = get_xhs_preset("fast")
    assert p["scroll_wait_ms"] < get_xhs_preset("safe")["scroll_wait_ms"]
    assert p["keyword_delay_sec"] < get_xhs_preset("safe")["keyword_delay_sec"]
    assert get_xhs_preset_hint("fast")
