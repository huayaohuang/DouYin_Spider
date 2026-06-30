"""抖音人机验证检测：页面文案、iframe、URL subtype。"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, unquote, urlparse

from douyin_scrapy.captcha_types import (
    CAPTCHA_3D,
    CAPTCHA_CLICK,
    CAPTCHA_LOGIN,
    CAPTCHA_ROTATE,
    CAPTCHA_SLIDE,
    CAPTCHA_SMS,
    CAPTCHA_UNKNOWN,
    CLICK_KEYWORDS,
    ROTATE_KEYWORDS,
    SLIDE_KEYWORDS,
    SMS_KEYWORDS,
    THREE_D_KEYWORDS,
)

DETECT_CAPTCHA_JS = """
() => {
    const text = (document.body && document.body.innerText) || '';
    const rotate = /旋转|轮盘|rotate|rotation|转至正确|拖动旋转/.test(text);
    const slide = (/滑动|滑块|slide|拼图|缺口/.test(text)) && !rotate;
    const click = /点选|依次点击|请点击/.test(text);
    const d3 = /3[Dd]|物体|空间验证/.test(text);
    const sms = /短信验证|验证码已发送|输入验证码/.test(text);
    let type = 'unknown';
    if (rotate) type = 'rotate';
    else if (click) type = 'click';
    else if (d3) type = '3d';
    else if (sms) type = 'sms';
    else if (slide) type = 'slide';

    const sliderSel = [
        '[class*="slider"]', '[class*="slide-btn"]', '[class*="captcha_slider"]',
        '[class*="secsdk-captcha-drag-icon"]', '.captcha-slider-btn',
    ].join(',');
    const slider = document.querySelector(sliderSel);

    return {
        type,
        text_sample: text.slice(0, 300),
        has_slider: !!slider,
        image_count: document.querySelectorAll('img').length,
        canvas_count: document.querySelectorAll('canvas').length,
    };
}
"""

VERIFY_FRAME_HINTS = (
    "verifycenter",
    "verify.zijieapi",
    "/captcha/",
    "rmc.bytedance.com",
    "secsdk",
)


def classify_captcha_from_text(text: str) -> str:
    if not text:
        return CAPTCHA_UNKNOWN
    lower = text.lower()
    if any(k in text or k.lower() in lower for k in ROTATE_KEYWORDS):
        return CAPTCHA_ROTATE
    if any(k in text for k in CLICK_KEYWORDS):
        return CAPTCHA_CLICK
    if any(k in text for k in THREE_D_KEYWORDS):
        return CAPTCHA_3D
    if any(k in text for k in SMS_KEYWORDS):
        return CAPTCHA_SMS
    if any(k in text for k in SLIDE_KEYWORDS):
        return CAPTCHA_SLIDE
    return CAPTCHA_UNKNOWN


def subtype_from_url(url: str) -> str:
    """从 verifycenter iframe URL 解析 subtype。"""
    if not url:
        return CAPTCHA_UNKNOWN
    lower = url.lower()
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    for key in ("subtype", "verify_type", "type"):
        vals = query.get(key) or []
        for val in vals:
            mapped = _map_subtype(val)
            if mapped != CAPTCHA_UNKNOWN:
                return mapped

    verify_data_vals = query.get("verify_data") or []
    for raw in verify_data_vals:
        try:
            data = json.loads(unquote(raw))
            mapped = _map_subtype(str(data.get("subtype", "")))
            if mapped != CAPTCHA_UNKNOWN:
                return mapped
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    if "subtype=rotate" in lower or '"subtype":"rotate"' in lower:
        return CAPTCHA_ROTATE
    if "subtype=slide" in lower or '"subtype":"slide"' in lower:
        return CAPTCHA_SLIDE
    if "subtype=click" in lower or '"subtype":"click"' in lower:
        return CAPTCHA_CLICK
    if "subtype=3d" in lower or '"subtype":"3d"' in lower:
        return CAPTCHA_3D
    return CAPTCHA_UNKNOWN


def _map_subtype(raw: str) -> str:
    val = (raw or "").strip().lower()
    mapping = {
        "slide": CAPTCHA_SLIDE,
        "rotate": CAPTCHA_ROTATE,
        "click": CAPTCHA_CLICK,
        "3d": CAPTCHA_3D,
        "sms": CAPTCHA_SMS,
        "word_order": CAPTCHA_CLICK,
        "text_click": CAPTCHA_CLICK,
    }
    return mapping.get(val, CAPTCHA_UNKNOWN)


def get_verify_frames(page) -> List:
    frames: List = []
    try:
        for frame in page.frames:
            url = (frame.url or "").lower()
            if any(h in url for h in VERIFY_FRAME_HINTS):
                frames.append(frame)
    except Exception:
        pass
    return frames


def get_verify_frame(page):
    frames = get_verify_frames(page)
    return frames[0] if frames else None


def detect_captcha_in_frame(frame) -> Dict[str, Any]:
    if frame is None:
        return {"type": CAPTCHA_UNKNOWN, "has_slider": False}
    url_type = subtype_from_url(frame.url or "")
    try:
        data = frame.evaluate(DETECT_CAPTCHA_JS)
        if not isinstance(data, dict):
            data = {"type": CAPTCHA_UNKNOWN}
    except Exception:
        data = {"type": CAPTCHA_UNKNOWN, "has_slider": False}

    frame_type = data.get("type") or CAPTCHA_UNKNOWN
    if url_type != CAPTCHA_UNKNOWN:
        captcha_type = url_type
    elif frame_type != CAPTCHA_UNKNOWN:
        captcha_type = frame_type
    else:
        captcha_type = CAPTCHA_UNKNOWN

    data["type"] = captcha_type
    data["url_subtype"] = url_type
    return data


def extract_click_instruction(text: str) -> str:
    """从页面文案提取点选提示（如「请依次点击：车 树」）。"""
    if not text:
        return ""
    patterns = [
        r"请依次点击[：:]\s*(.+)",
        r"请点击[：:]\s*(.+)",
        r"点选[：:]\s*(.+)",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return m.group(1).strip().split("\n")[0][:80]
    return ""


def detect_login_state(page) -> bool:
    try:
        return bool(
            page.evaluate(
                """() => {
                    const text = (document.body && document.body.innerText) || '';
                    return (
                        (text.includes('登录') && (text.includes('扫码') || text.includes('密码')))
                        || !!document.querySelector('[class*="login"], [id*="login"]')
                    );
                }"""
            )
        )
    except Exception:
        return False


def detect_page_captcha(page) -> Dict[str, Any]:
    """综合检测主页面 + 所有 verify iframe。"""
    body_text = ""
    try:
        body_text = page.evaluate("() => (document.body && document.body.innerText) || ''")
    except Exception:
        pass

    captcha_type = classify_captcha_from_text(body_text)
    needs_login = detect_login_state(page)
    if needs_login:
        captcha_type = CAPTCHA_LOGIN

    frames = get_verify_frames(page)
    frame_infos: List[Dict[str, Any]] = []
    for frame in frames:
        info = detect_captcha_in_frame(frame)
        frame_infos.append(info)
        if info.get("type") not in (CAPTCHA_UNKNOWN, None, ""):
            if captcha_type in (CAPTCHA_UNKNOWN, CAPTCHA_LOGIN):
                captcha_type = info["type"]
            elif captcha_type == CAPTCHA_LOGIN and info["type"] != CAPTCHA_UNKNOWN:
                captcha_type = info["type"]

    has_verify_frame = bool(frames)
    has_slider = any(f.get("has_slider") for f in frame_infos)
    click_instruction = extract_click_instruction(body_text)
    for info in frame_infos:
        if not click_instruction:
            click_instruction = extract_click_instruction(info.get("text_sample", ""))

    captcha_sel_present = False
    try:
        captcha_sel_present = bool(
            page.evaluate(
                """() => !!document.querySelector(
                    'iframe[src*="captcha"], iframe[src*="verifycenter"], '
                    + '[class*="captcha"], [class*="verify"], [id*="captcha"]'
                )"""
            )
        )
    except Exception:
        pass

    verify_keywords = (
        "请完成验证",
        "滑动",
        "点选",
        "依次点击",
        "旋转",
        "轮盘",
        "验证码",
        "安全验证",
        "短信验证",
    )
    text_has_verify = any(k in body_text for k in verify_keywords)
    needs_captcha = bool(
        has_verify_frame
        or captcha_sel_present
        or text_has_verify
        or captcha_type in (CAPTCHA_SLIDE, CAPTCHA_ROTATE, CAPTCHA_CLICK, CAPTCHA_3D, CAPTCHA_SMS)
    )

    if needs_login and captcha_type == CAPTCHA_UNKNOWN and not needs_captcha:
        captcha_type = CAPTCHA_LOGIN

    return {
        "captcha_type": captcha_type,
        "needs_login": needs_login,
        "needs_captcha": needs_captcha,
        "needs_captcha_any": needs_captcha or needs_login,
        "has_verify_frame": has_verify_frame,
        "has_slider": has_slider,
        "frame_infos": frame_infos,
        "click_instruction": click_instruction,
        "body_text_sample": body_text[:300],
        "is_rotate": captcha_type == CAPTCHA_ROTATE,
        "is_slide": captcha_type == CAPTCHA_SLIDE,
        "is_click": captcha_type == CAPTCHA_CLICK,
    }


def is_captcha_cleared(page) -> bool:
    """验证框是否已消失。"""
    state = detect_page_captcha(page)
    if state.get("has_verify_frame"):
        return False
    if state.get("needs_captcha") and state.get("captcha_type") not in (
        CAPTCHA_UNKNOWN,
        CAPTCHA_LOGIN,
    ):
        return False
    return True
