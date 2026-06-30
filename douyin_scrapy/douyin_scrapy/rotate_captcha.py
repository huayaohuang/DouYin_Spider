"""抖音旋转/轮盘验证码：环带匹配 + 粗精搜索 + 多轮微调。"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from douyin_scrapy.captcha_detect import detect_page_captcha, get_verify_frame, is_captcha_cleared
from douyin_scrapy.captcha_images import (
    assets_to_images,
    extract_captcha_assets,
    extract_images_from_frame,
    find_slider_box,
    get_slider_metrics,
    get_track_width,
    human_drag,
    max_auto_attempts,
    wait_captcha_assets,
)
from douyin_scrapy.captcha_types import (
    AUTO_ENV_MASTER,
    AUTO_ENV_ROTATE,
    CAPTCHA_CLICK,
    CAPTCHA_ROTATE,
    CAPTCHA_SLIDE,
    CAPTCHA_UNKNOWN,
)
from douyin_scrapy.captcha_vision import (
    angle_candidates,
    estimate_rotation_angle,
    estimate_rotation_best_pair,
)


def auto_rotate_enabled() -> bool:
    if os.getenv(AUTO_ENV_MASTER, "").strip().lower() in ("1", "true", "yes"):
        return True
    return os.getenv(AUTO_ENV_ROTATE, "").strip().lower() in ("1", "true", "yes")


def classify_captcha_from_text(text: str) -> str:
    from douyin_scrapy.captcha_detect import classify_captcha_from_text as _cls

    return _cls(text)


def detect_rotate_captcha(page) -> Dict[str, Any]:
    state = detect_page_captcha(page)
    return {
        "captcha_type": state.get("captcha_type"),
        "has_verify_frame": state.get("has_verify_frame"),
        "frame_info": (state.get("frame_infos") or [{}])[0] if state.get("frame_infos") else {},
        "is_rotate": state.get("is_rotate"),
    }


def pick_rotate_image_pair(images: List[Image.Image]) -> Optional[Tuple[Image.Image, Image.Image]]:
    if len(images) < 2:
        return None
    sorted_imgs = sorted(images, key=lambda im: im.size[0] * im.size[1], reverse=True)
    a, b = sorted_imgs[0], sorted_imgs[1]
    w = min(a.size[0], b.size[0])
    h = min(a.size[1], b.size[1])
    return a.resize((w, h)), b.resize((w, h))


def angle_to_drag_distance(
    angle_deg: float,
    track_width: float,
    handle_width: float = 40.0,
    max_angle: float = 360.0,
) -> float:
    movable = max(track_width - handle_width, 1.0)
    ratio = max(0.0, min(1.0, angle_deg / max_angle))
    return ratio * movable


def _drag_rotate(page, frame, angle: float) -> bool:
    slider_box = find_slider_box(frame)
    if not slider_box:
        return False
    metrics = get_slider_metrics(frame)
    track_w = metrics.get("track_width") or get_track_width(frame)
    handle_w = metrics.get("handle_width") or slider_box.get("width") or 40.0
    drag_dist = angle_to_drag_distance(angle, track_w, handle_w)
    start_x = slider_box["x"] + slider_box["width"] / 2
    start_y = slider_box["y"] + slider_box["height"] / 2
    human_drag(page, start_x, start_y, drag_dist)
    return True


def try_solve_rotate_captcha(page, *, max_attempts: int | None = None) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "attempted": False,
        "solved": False,
        "angle": None,
        "attempts_used": 0,
        "message": "",
        "captcha_type": CAPTCHA_UNKNOWN,
    }

    if not auto_rotate_enabled():
        result["message"] = f"未开启 {AUTO_ENV_ROTATE} 或 {AUTO_ENV_MASTER}"
        return result

    detection = detect_page_captcha(page)
    result["captcha_type"] = detection.get("captcha_type", CAPTCHA_UNKNOWN)
    if not detection.get("is_rotate"):
        result["message"] = "当前题型非旋转验证码"
        return result

    frame = get_verify_frame(page)
    if frame is None:
        result["message"] = "未找到 verify iframe"
        return result

    result["attempted"] = True
    limit = max_attempts if max_attempts is not None else max_auto_attempts()
    wait_captcha_assets(frame)

    for attempt in range(limit):
        result["attempts_used"] = attempt + 1
        assets = extract_captcha_assets(frame)
        _, _, images = assets_to_images(assets)
        if len(images) < 2:
            images = extract_images_from_frame(frame)
        if len(images) < 2:
            result["message"] = "未能提取验证码图片"
            if attempt < limit - 1:
                page.wait_for_timeout(800)
                continue
            return result

        try:
            inner, outer, base_angle = estimate_rotation_best_pair(images)
        except ValueError:
            pair = pick_rotate_image_pair(images)
            if not pair:
                result["message"] = "未能提取验证码图片"
                return result
            inner, outer = pair
            base_angle = estimate_rotation_angle(inner, outer, step_deg=2)

        for angle in angle_candidates(base_angle, span=10.0, step=0.5):
            result["angle"] = angle
            if not _drag_rotate(page, frame, angle):
                result["message"] = f"角度≈{angle:.1f}°，未找到滑块"
                continue

            page.wait_for_timeout(1800)
            if is_captcha_cleared(page):
                result["solved"] = True
                result["message"] = f"旋转验证通过（角度≈{angle:.1f}°，第{attempt + 1}轮）"
                return result

            fresh = detect_page_captcha(page)
            if fresh.get("is_rotate") or fresh.get("has_verify_frame"):
                break

        page.wait_for_timeout(600)

    result["message"] = (
        f"自动旋转未通过（最后角度≈{result.get('angle')}°，"
        f"共 {result['attempts_used']} 轮），请手动完成"
    )
    return result
