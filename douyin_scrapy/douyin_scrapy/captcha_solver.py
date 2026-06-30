"""抖音人机验证统一调度：检测 + 可选自动过验。"""
from __future__ import annotations

import os
from typing import Any, Dict, List

from douyin_scrapy.captcha_detect import detect_page_captcha, is_captcha_cleared
from douyin_scrapy.captcha_types import (
    AUTO_ENV_MASTER,
    AUTO_ENV_ROTATE,
    AUTO_ENV_SLIDE,
    CAPTCHA_3D,
    CAPTCHA_CLICK,
    CAPTCHA_LOGIN,
    CAPTCHA_ROTATE,
    CAPTCHA_SLIDE,
    CAPTCHA_SMS,
    CAPTCHA_UNKNOWN,
    CAPTCHA_TYPE_LABELS,
    CAPTCHA_USER_HINTS,
)
from douyin_scrapy.rotate_captcha import try_solve_rotate_captcha
from douyin_scrapy.slide_captcha import try_solve_slide_captcha


def auto_captcha_enabled(captcha_type: str = "") -> bool:
    master = os.getenv(AUTO_ENV_MASTER, "").strip().lower() in ("1", "true", "yes")
    if master:
        return True
    if captcha_type == CAPTCHA_SLIDE:
        return os.getenv(AUTO_ENV_SLIDE, "").strip().lower() in ("1", "true", "yes")
    if captcha_type == CAPTCHA_ROTATE:
        return os.getenv(AUTO_ENV_ROTATE, "").strip().lower() in ("1", "true", "yes")
    return False


def captcha_status_message(state: Dict[str, Any]) -> str:
    captcha_type = state.get("captcha_type") or CAPTCHA_UNKNOWN
    if state.get("needs_login"):
        return "等待登录…"
    if not state.get("needs_captcha_any") and not state.get("needs_captcha"):
        return "等待搜索数据…"

    hint = CAPTCHA_USER_HINTS.get(captcha_type, CAPTCHA_USER_HINTS[CAPTCHA_UNKNOWN])
    label = CAPTCHA_TYPE_LABELS.get(captcha_type, CAPTCHA_TYPE_LABELS[CAPTCHA_UNKNOWN])
    if captcha_type == CAPTCHA_CLICK and state.get("click_instruction"):
        return f"点选验证：{state['click_instruction']}"
    return f"等待完成{label} — {hint}"


def attempt_auto_captcha(page, *, tried_types: List[str] | None = None) -> Dict[str, Any]:
    """
    按题型尝试自动过验（目前支持 slide / rotate）。
    tried_types: 本会话已尝试过的题型，避免重复。
    """
    tried = set(tried_types or [])
    state = detect_page_captcha(page)
    captcha_type = state.get("captcha_type") or CAPTCHA_UNKNOWN

    noop = {
        "attempted": False,
        "solved": False,
        "message": "",
        "captcha_type": captcha_type,
    }

    if captcha_type in (CAPTCHA_CLICK, CAPTCHA_3D, CAPTCHA_SMS, CAPTCHA_LOGIN):
        noop["message"] = CAPTCHA_USER_HINTS.get(captcha_type, "需人工完成")
        return noop

    if captcha_type == CAPTCHA_UNKNOWN and state.get("has_slider"):
        captcha_type = CAPTCHA_SLIDE

    if captcha_type == CAPTCHA_ROTATE and CAPTCHA_ROTATE not in tried:
        if auto_captcha_enabled(CAPTCHA_ROTATE):
            result = try_solve_rotate_captcha(page)
            result["captcha_type"] = CAPTCHA_ROTATE
            return result

    if captcha_type == CAPTCHA_SLIDE and CAPTCHA_SLIDE not in tried:
        if auto_captcha_enabled(CAPTCHA_SLIDE):
            result = try_solve_slide_captcha(page)
            result["captcha_type"] = CAPTCHA_SLIDE
            return result

    if captcha_type == CAPTCHA_UNKNOWN:
        noop["message"] = "未知验证题型，请手动完成"
    else:
        noop["message"] = f"题型 {captcha_type} 未开启自动处理"
    return noop


def attempt_auto_captcha_all(page) -> Dict[str, Any]:
    """依次尝试 slide / rotate（用于 verify 弹窗出现时）。"""
    for ctype in (CAPTCHA_ROTATE, CAPTCHA_SLIDE):
        if not auto_captcha_enabled(ctype):
            continue
        state = detect_page_captcha(page)
        if state.get("captcha_type") not in (ctype, CAPTCHA_UNKNOWN):
            continue
        if ctype == CAPTCHA_ROTATE:
            result = try_solve_rotate_captcha(page)
        else:
            result = try_solve_slide_captcha(page)
        if result.get("solved"):
            return result
    return {
        "attempted": False,
        "solved": False,
        "message": "自动过验未成功",
        "captcha_type": detect_page_captcha(page).get("captcha_type"),
    }
