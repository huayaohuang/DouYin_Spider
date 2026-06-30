"""视觉算法专项测试。"""
import numpy as np
from PIL import Image

from douyin_scrapy.captcha_vision import (
    angle_candidates,
    estimate_rotation_angle,
    estimate_rotation_best_pair,
    estimate_slide_offset,
    estimate_slide_offset_candidates,
)


def test_slide_offset_refine():
    bg = Image.new("RGB", (240, 80), (210, 210, 210))
    piece = Image.new("RGB", (44, 80), (30, 30, 30))
    gap = 112
    for x in range(gap, gap + 44):
        for y in range(80):
            bg.putpixel((x, y), (30, 30, 30))
    offset = estimate_slide_offset(bg, piece, step=2, refine=True)
    assert abs(offset - gap) <= 3


def test_slide_candidates_order():
    cands = estimate_slide_offset_candidates(
        Image.new("RGB", (200, 80)),
        Image.new("RGB", (40, 80)),
        100,
        radius=6,
    )
    assert cands[0] == 100
    assert 99 in cands or 101 in cands


def test_rotation_best_pair():
    size = 100
    a = Image.new("RGB", (size, size), (0, 0, 0))
    b = Image.new("RGB", (size, size), (0, 0, 0))
    cx, cy = size // 2, size // 2
    for img, shift in ((a, 0), (b, 45)):
        for y in range(size):
            for x in range(size):
                dx, dy = x - cx, y - cy
                r = (dx * dx + dy * dy) ** 0.5
                if 25 < r < 40:
                    theta = (np.degrees(np.arctan2(dy, dx)) + shift) % 360
                    if theta < 50:
                        img.putpixel((x, y), (200, 100, 50))
    _, _, angle = estimate_rotation_best_pair([a, b])
    assert abs(angle - 45) <= 5 or abs(angle - 315) <= 5


def test_angle_candidates_center_first():
    vals = angle_candidates(90.0, span=2.0, step=0.5)
    assert vals[0] == 90.0
    assert len(vals) > 5
