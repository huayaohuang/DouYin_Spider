"""新增爬虫与解析测试。"""
from douyin_scrapy.response_util import (
    analyze_favorite_response,
    analyze_feed_response,
    analyze_live_search_response,
)
from utils.data_util import handle_live_info


def test_analyze_live_search_ok():
    r = analyze_live_search_response({"status_code": 0, "data": [{"lives": {}}], "has_more": 0})
    assert r["ok"] is True


def test_analyze_favorite_empty():
    r = analyze_favorite_response({"status_code": 0, "aweme_list": [], "has_more": 0})
    assert r["ok"] is False


def test_analyze_feed_with_aweme():
    r = analyze_feed_response(
        {
            "status_code": 0,
            "data": [{"aweme": {"aweme_id": "1", "desc": "test"}}],
        }
    )
    assert r["ok"] is True
    assert len(r["aweme_list"]) == 1


def test_handle_live_info():
    info = handle_live_info(
        {
            "lives": {
                "room_id": "12345",
                "title": "测试直播",
                "user_count": 999,
                "author": {"nickname": "主播A", "sec_uid": "MS4xx"},
            },
            "_search_keyword": "美食",
        }
    )
    assert info["room_id"] == "12345"
    assert info["nickname"] == "主播A"
    assert "live.douyin.com" in info["live_url"]
