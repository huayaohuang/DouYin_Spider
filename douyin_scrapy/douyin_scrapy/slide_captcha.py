"""抖音滑块拼图验证码：高精度缺口检测 + 多轮微调拖动。"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from douyin_scrapy.captcha_detect import detect_page_captcha, get_verify_frame, is_captcha_cleared
from douyin_scrapy.captcha_images import (
    assets_to_images,
    extract_captcha_assets,
    find_slider_box,
    get_slider_metrics,
    human_drag,
    max_auto_attempts,
    wait_captcha_assets,
)
from douyin_scrapy.captcha_types import AUTO_ENV_MASTER, AUTO_ENV_SLIDE, CAPTCHA_SLIDE, CAPTCHA_UNKNOWN
from douyin_scrapy.captcha_vision import estimate_slide_offset, estimate_slide_offset_candidates


def auto_slide_enabled() -> bool:
    if os.getenv(AUTO_ENV_MASTER, "").strip().lower() in ("1", "true", "yes"):
        return True
    return os.getenv(AUTO_ENV_SLIDE, "").strip().lower() in ("1", "true", "yes")


def pick_slide_image_pair(
    bg: Optional[Image.Image],
    piece: Optional[Image.Image],
    images: List[Image.Image],
) -> Optional[Tuple[Image.Image, Image.Image]]:
    if bg is not None and piece is not None and piece.size[0] < bg.size[0]:
        return bg, piece
    if len(images) < 2:
        return None
    sorted_imgs = sorted(images, key=lambda im: im.size[0] * im.size[1], reverse=True)
    bg_i, piece_i = sorted_imgs[0], sorted_imgs[1]
    if piece_i.size[0] >= bg_i.size[0]:
        return None
    return bg_i, piece_i


def offset_to_drag_distance(
    offset_px: float,
    metrics: Dict[str, float],
) -> float:
    """
    缺口像素 → 滑块拖动距离。
    可移动距离 = 轨道宽 - 滑块钮宽；缺口比例基于 (bg宽 - 拼图宽)。
    """
    track_w = metrics.get("track_width") or 260.0
    handle_w = metrics.get("handle_width") or 40.0
    bg_w = metrics.get("bg_width") or metrics.get("bg_natural_width") or 340.0
    piece_w = metrics.get("piece_width") or 60.0

    movable = max(track_w - handle_w, 1.0)
    max_gap = max(bg_w - piece_w, 1.0)
    ratio = max(0.0, min(1.0, offset_px / max_gap))
    return ratio * movable


def _drag_slide(page, frame, offset_px: int, metrics: Dict[str, float]) -> bool:
    slider_box = find_slider_box(frame)
    if not slider_box:
        return False
    drag_dist = offset_to_drag_distance(offset_px, metrics)
    start_x = slider_box["x"] + slider_box["width"] / 2
    start_y = slider_box["y"] + slider_box["height"] / 2
    human_drag(page, start_x, start_y, drag_dist)
    return True


def try_solve_slide_captcha(page, *, max_attempts: int | None = None) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "attempted": False,
        "solved": False,
        "offset_px": None,
        "attempts_used": 0,
        "message": "",
        "captcha_type": CAPTCHA_UNKNOWN,
    }

    if not auto_slide_enabled():
        result["message"] = f"未开启 {AUTO_ENV_SLIDE} 或 {AUTO_ENV_MASTER}"
        return result

    detection = detect_page_captcha(page)
    result["captcha_type"] = detection.get("captcha_type", CAPTCHA_UNKNOWN)
    if not detection.get("is_slide") and not detection.get("has_slider"):
        if detection.get("captcha_type") not in (CAPTCHA_UNKNOWN, CAPTCHA_SLIDE):
            result["message"] = "当前题型非滑块验证码"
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
        bg, piece, images = assets_to_images(assets)
        pair = pick_slide_image_pair(bg, piece, images)
        if not pair:
            result["message"] = "未能提取滑块背景/拼图图片"
            if attempt < limit - 1:
                page.wait_for_timeout(800)
                continue
            return result

        bg_i, piece_i = pair
        metrics = get_slider_metrics(frame)
        metrics["piece_width"] = metrics.get("piece_width") or float(piece_i.size[0])
        metrics["bg_natural_width"] = metrics.get("bg_natural_width") or float(bg_i.size[0])
        metrics["bg_width"] = metrics.get("bg_width") or float(bg_i.size[0])

        center = estimate_slide_offset(bg_i, piece_i, step=1, refine=True)
        candidates = estimate_slide_offset_candidates(bg_i, piece_i, center, radius=12)

        for offset in candidates:
            result["offset_px"] = offset
            if not _drag_slide(page, frame, offset, metrics):
                result["message"] = f"缺口≈{offset}px，未找到滑块"
                continue

            page.wait_for_timeout(1800)
            if is_captcha_cleared(page):
                result["solved"] = True
                result["message"] = f"滑块验证通过（缺口≈{offset}px，第{attempt + 1}轮）"
                return result

            # 失败后验证码常会刷新，跳出候选继续下一轮
            if not is_captcha_cleared(page):
                fresh = detect_page_captcha(page)
                if fresh.get("is_slide") or fresh.get("has_slider"):
                    break

        page.wait_for_timeout(600)

    result["message"] = (
        f"自动滑块未通过（最后缺口≈{result.get('offset_px')}px，"
        f"共 {result['attempts_used']} 轮），请手动完成"
    )
    return result
