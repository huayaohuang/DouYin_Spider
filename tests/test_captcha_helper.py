"""人机验证辅助模块测试。"""
from douyin_scrapy.captcha_helper import (
    classify_api_block,
    should_retry_ms_token,
)
from douyin_scrapy.anti_bot import block_kind, should_retry_ms_token as anti_should


def test_classify_verify_check():
    assert classify_api_block(
        {"status_code": 0, "search_nil_info": {"search_nil_type": "verify_check"}}
    ) == "verify_check"


def test_classify_2483():
    assert classify_api_block({"status_code": 2483}) == "status_2483"


def test_should_not_retry_mstoken_on_verify_check():
    data = {"search_nil_info": {"search_nil_type": "verify_check"}}
    assert should_retry_ms_token(data) is False
    assert anti_should(data) is False


def test_should_retry_mstoken_on_2483():
    data = {"status_code": 2483}
    assert should_retry_ms_token(data) is True
    assert block_kind(data) == "status_2483"
