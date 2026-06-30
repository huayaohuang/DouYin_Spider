"""社交关系 API 响应解析测试。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "douyin_scrapy"))

from douyin_scrapy.response_util import analyze_social_list_response


def test_social_list_ok_when_has_more_but_empty_page():
    data = {"status_code": 0, "followers": [], "has_more": 1, "min_time": 123}
    result = analyze_social_list_response(data, "follower")
    assert result["ok"] is True


def test_social_list_status_2096_privacy():
    data = {
        "status_code": 2096,
        "status_msg": "由于该用户隐私设置，列表不可见",
        "followers": [],
    }
    result = analyze_social_list_response(data, "follower")
    assert result["ok"] is False
    assert "2096" in result["message"]
    assert "隐私" in result["message"]
