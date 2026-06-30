"""人机验证检测与调度测试。"""
from unittest.mock import MagicMock

import numpy as np
from PIL import Image

from douyin_scrapy.captcha_detect import (
    classify_captcha_from_text,
    extract_click_instruction,
    subtype_from_url,
)
from douyin_scrapy.captcha_helper import (
    classify_api_block,
    needs_human_verification,
    print_verification_banner,
    should_retry_ms_token,
)
from douyin_scrapy.captcha_solver import attempt_auto_captcha, auto_captcha_enabled, captcha_status_message
from douyin_scrapy.captcha_types import (
    CAPTCHA_3D,
    CAPTCHA_CLICK,
    CAPTCHA_LOGIN,
    CAPTCHA_ROTATE,
    CAPTCHA_SLIDE,
    CAPTCHA_SMS,
)
from douyin_scrapy.captcha_vision import estimate_rotation_angle, estimate_slide_offset
from douyin_scrapy.rotate_captcha import (
    angle_to_drag_distance,
    auto_rotate_enabled,
    pick_rotate_image_pair,
)
from douyin_scrapy.slide_captcha import (
    auto_slide_enabled,
    offset_to_drag_distance,
    pick_slide_image_pair,
)


def test_classify_all_captcha_text_types():
    assert classify_captcha_from_text("请拖动滑块旋转图片至正确位置") == CAPTCHA_ROTATE
    assert classify_captcha_from_text("向右滑动完成拼图验证") == CAPTCHA_SLIDE
    assert classify_captcha_from_text("请依次点击：车 树 人") == CAPTCHA_CLICK
    assert classify_captcha_from_text("请完成3D物体验证") == CAPTCHA_3D
    assert classify_captcha_from_text("短信验证码已发送") == CAPTCHA_SMS


def test_subtype_from_verify_url():
    url = (
        "https://rmc.bytedance.com/verifycenter/captcha/v2?"
        'verify_data={"subtype":"slide","type":"verify"}'
    )
    assert subtype_from_url(url) == CAPTCHA_SLIDE

    rotate_url = "https://verify.zijieapi.com/captcha?subtype=rotate"
    assert subtype_from_url(rotate_url) == CAPTCHA_ROTATE


def test_extract_click_instruction():
    text = "安全验证\n请依次点击：苹果 香蕉\n其他说明"
    assert extract_click_instruction(text) == "苹果 香蕉"


def test_api_block_classify():
    assert classify_api_block({"status_code": 2483}) == "status_2483"
    assert classify_api_block(
        {"search_nil_info": {"search_nil_type": "verify_check"}}
    ) == "verify_check"
    assert classify_api_block(
        {"search_nil_info": {"search_nil_type": "hit_shark"}}
    ) == "hit_shark"
    assert should_retry_ms_token(
        {"search_nil_info": {"search_nil_type": "verify_check"}}
    ) is False
    assert should_retry_ms_token({"status_code": 2483}) is True


def test_captcha_status_messages():
    assert "登录" in captcha_status_message({"needs_login": True})
    assert "点选" in captcha_status_message(
        {"captcha_type": CAPTCHA_CLICK, "needs_captcha": True, "click_instruction": "车 树"}
    )
    assert "旋转" in captcha_status_message(
        {"captcha_type": CAPTCHA_ROTATE, "needs_captcha": True}
    )


def test_auto_env_flags(monkeypatch):
    monkeypatch.delenv("DOUYIN_AUTO_CAPTCHA", raising=False)
    monkeypatch.delenv("DOUYIN_AUTO_SLIDE_CAPTCHA", raising=False)
    monkeypatch.delenv("DOUYIN_AUTO_ROTATE_CAPTCHA", raising=False)
    assert auto_captcha_enabled(CAPTCHA_SLIDE) is False
    assert auto_rotate_enabled() is False
    assert auto_slide_enabled() is False

    monkeypatch.setenv("DOUYIN_AUTO_CAPTCHA", "1")
    assert auto_captcha_enabled(CAPTCHA_SLIDE) is True
    assert auto_rotate_enabled() is True
    assert auto_slide_enabled() is True


def _mock_page_eval(script: str):
    s = str(script)
    if "hasLogin" in s or ("login" in s.lower() and "querySelector" in s):
        return False
    if "querySelector" in s and "captcha" in s:
        return False
    if "document.body" in s and "innerText" in s:
        return "请依次点击：红色 蓝色"
    return False


def test_needs_human_verification_mock_page():
    page = MagicMock()
    page.evaluate.side_effect = _mock_page_eval
    page.frames = []

    state = needs_human_verification(page)
    assert state["needs_captcha"] is True
    assert state["captcha_type"] == CAPTCHA_CLICK
    assert "红色" in state["click_instruction"]


def test_attempt_auto_click_skips(monkeypatch):
    monkeypatch.setenv("DOUYIN_AUTO_CAPTCHA", "1")
    page = MagicMock()
    page.frames = []
    page.evaluate.side_effect = _mock_page_eval
    result = attempt_auto_captcha(page)
    assert result["attempted"] is False
    assert result["captcha_type"] == CAPTCHA_CLICK


def test_slide_offset_synthetic():
    bg = Image.new("RGB", (200, 80), (200, 200, 200))
    piece = Image.new("RGB", (40, 80), (50, 50, 50))
    for x in range(90, 130):
        for y in range(80):
            bg.putpixel((x, y), (50, 50, 50))
    offset = estimate_slide_offset(bg, piece, step=2)
    assert 80 <= offset <= 100


def test_slide_drag_mapping():
    metrics = {
        "track_width": 260,
        "handle_width": 40,
        "bg_width": 340,
        "piece_width": 60,
        "bg_natural_width": 340,
    }
    # 170 / (340-60) * (260-40) = 133.57
    drag = offset_to_drag_distance(170, metrics)
    assert 130 <= drag <= 137


def test_angle_to_drag():
    assert angle_to_drag_distance(180, 260, 40) == 110.0


def test_rotate_angle_synthetic():
    size = 120
    arr = np.zeros((size, size, 3), dtype=np.uint8)
    cx, cy = size // 2, size // 2
    target = 72
    for y in range(size):
        for x in range(size):
            dx, dy = x - cx, y - cy
            r = (dx * dx + dy * dy) ** 0.5
            if 30 < r < 50:
                theta = (np.degrees(np.arctan2(dy, dx)) + target) % 360
                if theta < 60 or theta > 300:
                    arr[y, x] = (220, 80, 40)
    inner = Image.fromarray(arr)
    outer = Image.fromarray(np.zeros_like(arr))
    for y in range(size):
        for x in range(size):
            dx, dy = x - cx, y - cy
            r = (dx * dx + dy * dy) ** 0.5
            if 30 < r < 50:
                theta = np.degrees(np.arctan2(dy, dx)) % 360
                if theta < 60 or theta > 300:
                    outer.putpixel((x, y), (220, 80, 40))
    estimated = estimate_rotation_angle(inner, outer, step_deg=4)
    diff = min(abs(estimated - target), 360 - abs(estimated - target))
    assert diff <= 8


def test_pick_image_pairs():
    small = Image.new("RGB", (50, 50))
    large_a = Image.new("RGB", (200, 200))
    large_b = Image.new("RGB", (180, 180))
    assert pick_rotate_image_pair([small, large_a, large_b]) is not None
    slide_pair = pick_slide_image_pair(None, None, [small, large_a, Image.new("RGB", (60, 60))])
    assert slide_pair is not None


def test_print_banner_no_crash(capsys):
    print_verification_banner(captcha_type=CAPTCHA_SLIDE)
    print_verification_banner(captcha_type=CAPTCHA_CLICK, click_instruction="车 树")
    print_verification_banner(captcha_type=CAPTCHA_LOGIN)
    assert "Chrome" in capsys.readouterr().out
