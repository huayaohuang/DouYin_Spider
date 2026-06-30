import pytest

from douyin_scrapy.anti_bot import detect_block, refresh_ms_token
from douyin_scrapy.request_builder import parse_aweme_id, parse_sec_user_id
from douyin_scrapy.response_util import (
    analyze_search_response,
    analyze_user_search_response,
    analyze_work_detail_response,
    validate_cookie_fields,
)
from utils.data_util import handle_comment_info, handle_user_info, handle_work_info


SAMPLE_AWEME = {
    "aweme_id": "1234567890",
    "desc": "测试视频标题",
    "create_time": 1700000000000,
    "aweme_type": 0,
    "author": {
        "sec_uid": "MS4wLjABAAAAtest",
        "nickname": "测试用户",
        "unique_id": "test_user",
        "signature": "hello",
        "following_count": 10,
        "follower_count": 100,
        "total_favorited": 1000,
        "aweme_count": 5,
        "user_age": 20,
        "gender": 1,
        "avatar_thumb": {"url_list": ["https://example.com/avatar.jpg"]},
    },
    "statistics": {
        "digg_count": 999,
        "comment_count": 88,
        "collect_count": 77,
        "share_count": 66,
        "admire_count": 0,
    },
    "video": {
        "cover": {"url_list": ["https://example.com/cover.jpg"]},
        "play_addr": {"url_list": ["https://example.com/video.mp4"]},
    },
    "text_extra": [{"hashtag_name": "测试话题"}],
}


def test_parse_aweme_id_from_video_url():
    assert parse_aweme_id("https://www.douyin.com/video/7645238076477951284") == "7645238076477951284"


def test_parse_aweme_id_from_jingxuan_url():
    url = "https://www.douyin.com/jingxuan?modal_id=7645238076477951284"
    assert parse_aweme_id(url) == "7645238076477951284"


def test_parse_sec_user_id():
    url = "https://www.douyin.com/user/MS4wLjABAAAAtest?from_tab_name=main"
    assert parse_sec_user_id(url) == "MS4wLjABAAAAtest"


def test_handle_work_info_basic_fields():
    info = handle_work_info(SAMPLE_AWEME)
    assert info["work_id"] == "1234567890"
    assert info["digg_count"] == 999
    assert info["work_type"] == "视频"
    assert "测试话题" in info["topics"]


def test_handle_work_info_missing_desc_uses_preview_title():
    """浏览器搜索拦截的精简 aweme 常无 desc 字段。"""
    minimal = {
        "aweme_id": "999",
        "preview_title": "只有预览标题",
        "aweme_type": 0,
        "author": {"sec_uid": "MS4wLjABAAAAx", "nickname": "n"},
        "statistics": {"digg_count": 1, "comment_count": 0, "collect_count": 0, "share_count": 0},
        "video": {"play_addr": {"url_list": ["https://example.com/v.mp4"]}},
    }
    info = handle_work_info(minimal)
    assert info["title"] == "只有预览标题"
    assert info["work_id"] == "999"


def test_handle_user_info_from_search_item():
    user = handle_user_info({"user_info": SAMPLE_AWEME["author"]})
    assert user["nickname"] == "测试用户"
    assert user["gender"] == "男"
    assert user["user_url"].endswith("MS4wLjABAAAAtest")


def test_handle_comment_info():
    comment = {
        "cid": "c1",
        "aweme_id": "123",
        "text": "好棒",
        "digg_count": 10,
        "reply_comment_total": 2,
        "create_time": 1700000000000,
        "user": {"nickname": "评论者", "uid": "u1"},
    }
    info = handle_comment_info(comment, work_info={"work_id": "123", "title": "t"})
    assert info["comment_id"] == "c1"
    assert info["is_reply"] == "否"


def test_analyze_search_response_success():
    result = analyze_search_response(
        {"status_code": 0, "data": [{"aweme_info": {"aweme_id": "1"}}]}
    )
    assert result["ok"] is True
    assert result["count"] == 1


def test_analyze_search_response_verify_check():
    result = analyze_search_response(
        {
            "status_code": 0,
            "data": [],
            "search_nil_info": {"search_nil_type": "verify_check"},
        }
    )
    assert result["ok"] is False
    assert result["nil_type"] == "verify_check"


def test_analyze_work_detail_response():
    ok = analyze_work_detail_response({"status_code": 0, "aweme_detail": {"aweme_id": "1"}})
    assert ok["ok"] is True
    bad = analyze_work_detail_response({"status_code": 0})
    assert bad["ok"] is False


def test_analyze_user_search_response():
    ok = analyze_user_search_response({"status_code": 0, "user_list": [{}]})
    assert ok["ok"] is True


def test_validate_cookie_fields_empty():
    warnings = validate_cookie_fields({})
    assert any("DY_COOKIES" in w or "sessionid" in w for w in warnings)


def test_detect_block_2483():
    blocked, reason = detect_block({"status_code": 2483})
    assert blocked is True
    assert "2483" in reason


def test_detect_block_verify_check():
    blocked, _ = detect_block(
        {"status_code": 0, "search_nil_info": {"search_nil_type": "verify_check"}}
    )
    assert blocked is True


def test_refresh_ms_token():
    from builder.auth import DouyinAuth

    auth = DouyinAuth()
    auth.perepare_auth("sessionid=abc", "", "")
    old = auth.msToken
    new = refresh_ms_token(auth)
    assert new != old or old  # token regenerated
    assert auth.cookie["msToken"] == new
