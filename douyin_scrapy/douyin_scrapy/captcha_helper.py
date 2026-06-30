"""抖音人机验证（滑块/点选/旋转/登录）检测、等待与 Cookie 捕获。"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Dict, Optional
from urllib.parse import parse_qs, urlparse

from douyin_scrapy.captcha_types import (
    AUTO_ENV_MASTER,
    CAPTCHA_3D,
    CAPTCHA_CLICK,
    CAPTCHA_LOGIN,
    CAPTCHA_ROTATE,
    CAPTCHA_SLIDE,
    CAPTCHA_SMS,
    CAPTCHA_UNKNOWN,
    CAPTCHA_USER_HINTS,
)
from douyin_scrapy.captcha_detect import detect_page_captcha
from douyin_scrapy.captcha_solver import attempt_auto_captcha, captcha_status_message

DOUYIN_SEARCH_APIS = ("general/search/single", "search/item")
DEFAULT_VERIFY_WAIT_SEC = 120


def classify_api_block(data: dict) -> str:
    """
    分类 API 风控类型。
    返回: none | verify_check | hit_shark | status_2483 | status_other
    """
    if not isinstance(data, dict):
        return "none"

    status_code = data.get("status_code", 0)
    if status_code == 2483:
        return "status_2483"
    if status_code in (2484, 2485):
        return "status_other"

    nil_info = data.get("search_nil_info") or {}
    nil_type = nil_info.get("search_nil_type") or nil_info.get("search_nil_item")
    if nil_type == "verify_check":
        return "verify_check"
    if nil_type == "hit_shark":
        return "hit_shark"
    return "none"


def should_retry_ms_token(data: dict) -> bool:
    """verify_check 需人工过验，刷新 msToken 通常无效。"""
    return classify_api_block(data) not in ("verify_check", "none")


def needs_human_verification(page) -> Dict[str, object]:
    """检测页面是否可能需要登录或验证码（统一检测入口）。"""
    try:
        state = detect_page_captcha(page)
        hint = ""
        if state.get("needs_login"):
            hint = "login"
        elif state.get("needs_captcha"):
            hint = "captcha"
        return {
            "needs_login": state.get("needs_login", False),
            "needs_captcha": state.get("needs_captcha", False),
            "needs_captcha_any": state.get("needs_captcha_any", False),
            "hint": hint,
            "captcha_type": state.get("captcha_type", CAPTCHA_UNKNOWN),
            "click_instruction": state.get("click_instruction", ""),
            "has_verify_frame": state.get("has_verify_frame", False),
        }
    except Exception:
        return {
            "needs_login": False,
            "needs_captcha": False,
            "needs_captcha_any": False,
            "hint": "",
            "captcha_type": CAPTCHA_UNKNOWN,
        }


def print_verification_banner(
    phase: str = "search",
    wait_sec: int = DEFAULT_VERIFY_WAIT_SEC,
    captcha_type: str = "",
    click_instruction: str = "",
) -> None:
    """在终端提示用户完成人机验证。"""
    ctype = captcha_type or CAPTCHA_UNKNOWN
    user_hint = CAPTCHA_USER_HINTS.get(ctype, CAPTCHA_USER_HINTS[CAPTCHA_UNKNOWN])

    lines = [
        "",
        "=" * 56,
        "  请在弹出的 Chrome 窗口中完成以下操作：",
        "  1. 如未登录 → 扫码或密码登录抖音",
    ]

    if ctype == CAPTCHA_LOGIN:
        lines.append(f"  2. {user_hint}")
    elif ctype in (CAPTCHA_SLIDE, CAPTCHA_ROTATE):
        lines.append(f"  2. {user_hint}")
        lines.append(f"     （可设置 {AUTO_ENV_MASTER}=1 尝试自动过验）")
    elif ctype == CAPTCHA_CLICK:
        detail = click_instruction or user_hint
        lines.append(f"  2. 点选验证 → {detail}")
    elif ctype == CAPTCHA_3D:
        lines.append(f"  2. {user_hint}")
    elif ctype == CAPTCHA_SMS:
        lines.append(f"  2. {user_hint}")
    else:
        lines.append("  2. 滑块 / 点选 / 旋转 / 3D 等验证 → 按页面提示手动完成")

    if phase == "search":
        lines.append("  3. 确认搜索页已出现视频列表")
    lines.extend([
        f"  最多等待 {wait_sec} 秒…",
        "=" * 56,
        "",
    ])
    print("\n".join(lines), flush=True)


def wait_until_search_ready(
    page,
    *,
    headless: bool,
    collected_count: Callable[[], int],
    require_num: int = 1,
    wait_sec: int = DEFAULT_VERIFY_WAIT_SEC,
    on_status: Optional[Callable[[str], None]] = None,
) -> bool:
    """
    轮询直到搜索 API 拦截到足够数据，或超时。
    可见模式下检测登录/验证码并给出状态反馈。
    """
    if headless:
        rounds = max(wait_sec // 2, 10)
    else:
        state = needs_human_verification(page)
        captcha_type = str(state.get("captcha_type") or CAPTCHA_UNKNOWN)
        if state.get("needs_login") or state.get("needs_captcha"):
            print_verification_banner(
                wait_sec=wait_sec,
                captcha_type=captcha_type,
                click_instruction=str(state.get("click_instruction") or ""),
            )
        rounds = max(wait_sec // 2, 20)

    auto_tried_types: set = set()

    def _status(msg: str) -> None:
        if on_status:
            on_status(msg)
        else:
            print(f"  [人机验证] {msg}", flush=True)

    for i in range(rounds):
        if collected_count() >= require_num:
            return True

        if not headless:
            state = needs_human_verification(page)
            if state.get("needs_login"):
                _status(f"等待登录… ({i + 1}/{rounds})")
            elif state.get("needs_captcha"):
                captcha_type = str(state.get("captcha_type") or CAPTCHA_UNKNOWN)
                msg = captcha_status_message(state)
                _status(f"{msg} ({i + 1}/{rounds})")

                if captcha_type in (CAPTCHA_SLIDE, CAPTCHA_ROTATE):
                    auto_key = f"{captcha_type}:{i // 4}"
                    if auto_key not in auto_tried_types and (
                        os.getenv(AUTO_ENV_MASTER, "").strip().lower() in ("1", "true", "yes")
                        or os.getenv(f"DOUYIN_AUTO_{captcha_type.upper()}_CAPTCHA", "").strip().lower()
                        in ("1", "true", "yes")
                    ):
                        auto_tried_types.add(auto_key)
                        result = attempt_auto_captcha(page)
                        if result.get("solved"):
                            _status(result.get("message", "验证已通过"))
                            continue
                        if result.get("attempted"):
                            _status(result.get("message", "自动过验未成功，继续重试或请手动完成"))
            elif collected_count() == 0 and i % 4 == 0:
                _status(f"等待搜索数据… ({i + 1}/{rounds})")

        page.wait_for_timeout(2000)
        if not headless and i in (2, 6, 12, 20, 30):
            try:
                page.mouse.wheel(0, 1500)
            except Exception:
                pass

    return collected_count() >= require_num


def ms_token_from_url(url: str) -> str:
    token_list = parse_qs(urlparse(url).query).get("msToken") or []
    return token_list[0] if token_list else ""


def capture_from_request(request, captured: dict) -> None:
    """从搜索 API 请求中捕获 Cookie 与 msToken。"""
    url = request.url
    if not any(api in url for api in DOUYIN_SEARCH_APIS):
        return
    headers = request.headers
    token = (
        headers.get("x-ms-token")
        or headers.get("X-Ms-Token")
        or ms_token_from_url(url)
    )
    cookie_hdr = headers.get("cookie") or headers.get("Cookie") or ""
    if token:
        captured["msToken"] = token
    if cookie_hdr:
        captured["cookie_str"] = cookie_hdr


def cookies_to_header(context) -> str:
    cookies = {}
    for item in context.cookies():
        if "douyin.com" in item.get("domain", ""):
            cookies[item["name"]] = item["value"]
    return "; ".join(f"{k}={v}" for k, v in cookies.items())


def export_cookies_to_env(
    cookie_str: str,
    ms_token: str = "",
    env_path: Optional[Path] = None,
) -> str:
    """将 Cookie 写入项目 .env 的 DY_COOKIES。"""
    from dotenv import load_dotenv, set_key

    from utils.dy_util import normalize_cookie_str

    project_root = Path(__file__).resolve().parents[2]
    env_path = env_path or project_root / ".env"
    normalized = normalize_cookie_str(cookie_str, ms_token)
    load_dotenv(env_path)
    set_key(str(env_path), "DY_COOKIES", normalized)
    return normalized


def maybe_auto_sync_cookie(context, ms_token: str = "") -> bool:
    """爬取成功后可选自动同步 Cookie 到 .env（DOUYIN_AUTO_SYNC_COOKIE=1）。"""
    if os.getenv("DOUYIN_AUTO_SYNC_COOKIE", "").strip() not in ("1", "true", "yes"):
        return False
    cookie_str = cookies_to_header(context)
    if not cookie_str or "sessionid" not in cookie_str:
        return False
    if not ms_token:
        for item in context.cookies():
            if item.get("name") == "msToken":
                ms_token = item.get("value", "")
                break
    try:
        export_cookies_to_env(cookie_str, ms_token)
        print("  [人机验证] 已自动同步 Cookie 到 .env", flush=True)
        return True
    except Exception as exc:
        print(f"  [人机验证] 自动同步 Cookie 失败: {exc}", flush=True)
        return False
