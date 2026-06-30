"""验证码视觉算法：边缘/NCC/环带匹配与粗精两阶段搜索。"""
from __future__ import annotations

from typing import Optional, Tuple

import numpy as np
from PIL import Image

from douyin_scrapy.captcha_images import to_gray_array


def sobel_magnitude(gray: np.ndarray) -> np.ndarray:
    gx = np.zeros_like(gray)
    gy = np.zeros_like(gray)
    gx[:, 1:-1] = gray[:, 2:] - gray[:, :-2]
    gy[1:-1, :] = gray[2:, :] - gray[:-2, :]
    mag = np.hypot(gx, gy)
    peak = float(mag.max()) or 1.0
    return mag / peak


def ring_mask(h: int, w: int, inner: float = 0.28, outer: float = 0.50) -> np.ndarray:
    cy, cx = h / 2.0, w / 2.0
    ys, xs = np.ogrid[:h, :w]
    r = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2) / max(min(h, w), 1)
    return (r > inner) & (r < outer)


def _align_heights(bg: np.ndarray, piece: np.ndarray) -> Tuple[np.ndarray, np.ndarray, int]:
    ph, pw = piece.shape
    bh, bw = bg.shape
    if ph >= bh:
        return bg, piece, 0
    y0 = max(0, (bh - ph) // 2)
    return bg[y0 : y0 + ph], piece, y0


def _ncc_score(region: np.ndarray, template: np.ndarray) -> float:
    r = region - region.mean()
    t = template - template.mean()
    denom = (np.linalg.norm(r) * np.linalg.norm(t)) or 1.0
    return float(np.sum(r * t) / denom)


def _mse_score(region: np.ndarray, template: np.ndarray, weight: Optional[np.ndarray] = None) -> float:
    diff = (region - template) ** 2
    if weight is not None:
        w = weight[: diff.shape[0], : diff.shape[1]]
        return float(np.mean(diff * w))
    return float(np.mean(diff))


def estimate_slide_offset(
    background: Image.Image,
    piece: Image.Image,
    *,
    step: int = 1,
    refine: bool = True,
) -> int:
    """
    多算法融合估计滑块缺口 x：
    1) 边缘 NCC  2) 灰度 NCC  3) 边缘加权 MSE
    粗搜 step=2，再在 ±6px 内 step=1 精搜。
    """
    bg_g = to_gray_array(background)
    piece_g = to_gray_array(piece)
    bg_crop, piece_g, _ = _align_heights(bg_g, piece_g)
    ph, pw = piece_g.shape
    bh, bw = bg_crop.shape
    if pw >= bw or ph > bh:
        return 0

    bg_edge = sobel_magnitude(bg_crop)
    piece_edge = sobel_magnitude(piece_g)
    max_x = bw - pw

    def _search(search_step: int, x_min: int, x_max: int) -> Tuple[int, float]:
        best_x, best_score = 0, -1e18
        for x in range(x_min, x_max + 1, search_step):
            region = bg_crop[:ph, x : x + pw]
            edge_r = bg_edge[:ph, x : x + pw]
            ncc_g = _ncc_score(region, piece_g)
            ncc_e = _ncc_score(edge_r, piece_edge)
            mse_e = _mse_score(region, piece_g, weight=edge_r + 0.15)
            # NCC 越大越好，MSE 越小越好
            combo = ncc_g * 0.35 + ncc_e * 0.45 - mse_e * 0.20
            if combo > best_score:
                best_score = combo
                best_x = x
        return best_x, best_score

    coarse_step = max(2, step)
    best_x, _ = _search(coarse_step, 0, max_x)
    if refine:
        best_x, _ = _search(1, max(0, best_x - 8), min(max_x, best_x + 8))
    return int(best_x)


def estimate_slide_offset_candidates(
    background: Image.Image,
    piece: Image.Image,
    center: int,
    radius: int = 10,
) -> list[int]:
    """生成微调候选缺口位置（去重、有序）。"""
    offsets = [center]
    for d in (1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 8, -8, 10, -10):
        offsets.append(center + d)
    bg_g = to_gray_array(background)
    piece_g = to_gray_array(piece)
    _, pw = piece_g.shape
    _, bw = bg_g.shape
    max_x = max(0, bw - pw)
    seen = set()
    ordered: list[int] = []
    for x in offsets:
        x = max(0, min(max_x, x))
        if x not in seen:
            seen.add(x)
            ordered.append(x)
    return ordered


def estimate_rotation_angle(
    inner: Image.Image,
    outer: Image.Image,
    *,
    step_deg: float = 2,
    use_ring: bool = True,
) -> float:
    """粗搜 + 精搜；环带区域 + 边缘加权。"""
    inner_g = to_gray_array(inner, size=(240, 240))
    outer_g = to_gray_array(outer, size=(240, 240))
    h, w = inner_g.shape
    mask = ring_mask(h, w) if use_ring else np.ones((h, w), dtype=bool)
    outer_edge = sobel_magnitude(outer_g)

    def _score(angle: float) -> float:
        rotated = np.asarray(
            Image.fromarray(inner_g.astype(np.uint8)).rotate(
                -angle, resample=Image.Resampling.BILINEAR
            ),
            dtype=np.float32,
        )
        diff = (rotated - outer_g)[mask]
        weight = outer_edge[mask] + 0.2
        mse = float(np.mean((diff**2) * weight))
        ncc = _ncc_score(rotated[mask], outer_g[mask])
        return ncc * 100.0 - mse

    best_angle = 0.0
    best_score = -1e18
    step_int = max(1, int(step_deg))
    for angle in range(0, 360, step_int):
        score = _score(float(angle))
        if score > best_score:
            best_score = score
            best_angle = float(angle)

    for delta in np.arange(-6.0, 6.5, 0.5):
        angle = (best_angle + delta) % 360.0
        score = _score(angle)
        if score > best_score:
            best_score = score
            best_angle = angle

    return float(best_angle)


def estimate_rotation_best_pair(
    images: list[Image.Image],
) -> Tuple[Image.Image, Image.Image, float]:
    """
    尝试两图正/反配对，返回 (inner, outer, angle)。
    若只有一对，两种顺序都试。
    """
    if len(images) < 2:
        raise ValueError("need at least 2 images")

    sorted_imgs = sorted(images, key=lambda im: im.size[0] * im.size[1], reverse=True)
    a, b = sorted_imgs[0], sorted_imgs[1]
    w = min(a.size[0], b.size[0])
    h = min(a.size[1], b.size[1])
    a = a.resize((w, h))
    b = b.resize((w, h))

    best = (a, b, 0.0)
    best_score = -1e18
    for inner, outer in ((a, b), (b, a)):
        angle = estimate_rotation_angle(inner, outer, step_deg=3)
        inner_g = to_gray_array(inner, size=(240, 240))
        outer_g = to_gray_array(outer, size=(240, 240))
        mask = ring_mask(*inner_g.shape)
        rot = np.asarray(
            Image.fromarray(inner_g.astype(np.uint8)).rotate(
                -angle, resample=Image.Resampling.BILINEAR
            ),
            dtype=np.float32,
        )
        ncc = _ncc_score(rot[mask], outer_g[mask])
        if ncc > best_score:
            best_score = ncc
            best = (inner, outer, angle)
    return best


def angle_candidates(center: float, span: float = 8.0, step: float = 0.5) -> list[float]:
    vals = [center]
    d = step
    while d <= span:
        vals.extend([(center + d) % 360.0, (center - d) % 360.0])
        d += step
    return vals
