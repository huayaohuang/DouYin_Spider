"""抖音 API 风控检测与 Cookie/msToken 刷新工具。"""

import json
from typing import Optional, Tuple

from builder.auth import DouyinAuth
from utils.dy_util import generate_msToken

# 抖音 JSON 响应中常见的风控/限流 status_code
BLOCK_STATUS_CODES = frozenset({2483, 2484, 2485})

# search_nil_type 风控类型
BLOCK_NIL_TYPES = frozenset({"verify_check", "hit_shark"})


def parse_api_json(text: str) -> Optional[dict]:
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def block_kind(data: dict) -> str:
    """返回风控类型: none | verify_check | hit_shark | status_2483 | status_other"""
    from douyin_scrapy.captcha_helper import classify_api_block

    return classify_api_block(data)


def should_retry_ms_token(data: dict) -> bool:
    """verify_check 需人工过验，不应优先刷新 msToken。"""
    from douyin_scrapy.captcha_helper import should_retry_ms_token as _should

    return _should(data)


def detect_block(data: dict) -> Tuple[bool, str]:
    """
    检测 API 响应是否被风控拦截。
    返回 (is_blocked, reason)。
    """
    if not isinstance(data, dict):
        return False, ""

    status_code = data.get("status_code", 0)
    if status_code in BLOCK_STATUS_CODES:
        if status_code == 2483:
            return True, "msToken 失效或与 Cookie 不匹配 (2483)"
        return True, f"API 风控 status_code={status_code}"

    nil_info = data.get("search_nil_info") or {}
    nil_type = nil_info.get("search_nil_type") or nil_info.get("search_nil_item")
    if nil_type in BLOCK_NIL_TYPES:
        return True, f"搜索风控 {nil_type}"

    return False, ""


def refresh_ms_token(auth: DouyinAuth) -> str:
    """重新生成 msToken 并写回 auth / cookie。"""
    token = generate_msToken()
    auth.msToken = token
    auth.cookie["msToken"] = token
    auth.cookie_str = "; ".join(f"{k}={v}" for k, v in auth.cookie.items())
    return token


def reload_auth_from_env(auth: DouyinAuth) -> bool:
    """从 .env 重新加载 Cookie（用户可能在运行期间更新了 .env）。"""
    from douyin_scrapy.request_builder import load_douyin_auth

    new_auth = load_douyin_auth()
    if not new_auth.cookie_str or not new_auth.cookie_str.strip():
        return False
    auth.cookie = new_auth.cookie
    auth.cookie_str = new_auth.cookie_str
    auth.msToken = new_auth.msToken
    return True
