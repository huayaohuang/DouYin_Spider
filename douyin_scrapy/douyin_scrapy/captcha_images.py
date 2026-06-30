"""验证码图片提取与滑块拖动工具。"""
from __future__ import annotations

import base64
import io
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

EXTRACT_CAPTCHA_ASSETS_JS = """
async () => {
    const out = { bg: null, piece: null, images: [], metrics: {} };

    async function toDataUrl(src) {
        if (!src) return null;
        if (src.startsWith('data:')) return src;
        if (!src.startsWith('http')) return null;
        try {
            const r = await fetch(src, { credentials: 'include' });
            const blob = await r.blob();
            return await new Promise((resolve) => {
                const fr = new FileReader();
                fr.onload = () => resolve(fr.result);
                fr.onerror = () => resolve(null);
                fr.readAsDataURL(blob);
            });
        } catch (e) {
            return null;
        }
    }

    const pushImg = async (el, role) => {
        if (!el) return;
        let src = el.src || '';
        if (!src && el.style && el.style.backgroundImage) {
            const m = el.style.backgroundImage.match(/url\\(["']?(.*?)["']?\\)/);
            if (m) src = m[1];
        }
        if (el.tagName === 'CANVAS') {
            try { src = el.toDataURL('image/png'); } catch (e) { return; }
        }
        src = await toDataUrl(src);
        if (!src) return;
        const w = el.naturalWidth || el.width || el.offsetWidth || 0;
        const h = el.naturalHeight || el.height || el.offsetHeight || 0;
        if (w < 30 || h < 30) return;
        const item = { src, w, h, role };
        out.images.push(item);
        if (role === 'bg' && !out.bg) out.bg = item;
        if (role === 'piece' && !out.piece) out.piece = item;
    };

    const roleOf = (el) => {
        const cls = (el.className || '').toString().toLowerCase();
        const id = (el.id || '').toString().toLowerCase();
        const hint = cls + ' ' + id;
        if (/piece|jigsaw|slide|block|cut|drag-img|small/.test(hint)) return 'piece';
        if (/bg|background|main|large|verify-img/.test(hint)) return 'bg';
        return 'unknown';
    };

    const nodes = [
        ...document.querySelectorAll('img'),
        ...document.querySelectorAll('canvas'),
        ...document.querySelectorAll('[style*="background-image"]'),
    ];
    for (const el of nodes) {
        await pushImg(el, roleOf(el));
    }

    if (!out.bg || !out.piece) {
        const sorted = [...out.images].sort((a, b) => (b.w * b.h) - (a.w * a.h));
        if (sorted.length >= 2) {
            out.bg = out.bg || sorted[0];
            out.piece = out.piece || sorted[1];
        } else if (sorted.length === 1) {
            out.bg = out.bg || sorted[0];
        }
    }

    const track = document.querySelector(
        '[class*="track"], [class*="bar-bg"], [class*="captcha-slider"], [class*="slider-track"]'
    );
    const handle = document.querySelector(
        '[class*="drag"], [class*="slide-btn"], [class*="slider-btn"], '
        + '[class*="secsdk-captcha-drag-icon"], [role="slider"]'
    );
    const bgEl = document.querySelector(
        'img[class*="captcha"], img[class*="verify"], canvas, [class*="captcha"] img'
    );
    const tr = track ? track.getBoundingClientRect() : null;
    const hr = handle ? handle.getBoundingClientRect() : null;
    const br = bgEl ? bgEl.getBoundingClientRect() : null;
    out.metrics = {
        track_width: tr ? tr.width : 0,
        track_x: tr ? tr.x : 0,
        handle_width: hr ? hr.width : 0,
        handle_x: hr ? hr.x : 0,
        handle_y: hr ? hr.y : 0,
        handle_h: hr ? hr.height : 0,
        bg_width: br ? br.width : (out.bg ? out.bg.w : 0),
        bg_natural_width: out.bg ? out.bg.w : 0,
        piece_width: out.piece ? out.piece.w : 0,
    };
    return out;
}
"""

SLIDER_SELECTORS = [
    '[class*="secsdk-captcha-drag-icon"]',
    '[class*="drag-icon"]',
    '[class*="slide-btn"]',
    '[class*="slider-btn"]',
    ".captcha-slider-btn",
    '[class*="captcha_slider"]',
    '[class*="slider"]',
    '[role="slider"]',
]


def decode_image_src(src: str) -> Optional[Image.Image]:
    if not src:
        return None
    try:
        if src.startswith("data:"):
            b64 = src.split(",", 1)[-1]
            raw = base64.b64decode(b64)
        elif src.startswith("http"):
            return None
        else:
            raw = base64.b64decode(src)
        return Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        return None


def wait_captcha_assets(frame, timeout_ms: int = 5000) -> bool:
    """等待验证码图片加载完成。"""
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        try:
            assets = frame.evaluate(EXTRACT_CAPTCHA_ASSETS_JS)
            if isinstance(assets, dict) and assets.get("images"):
                imgs = assets["images"]
                if len(imgs) >= 2 or (len(imgs) == 1 and imgs[0].get("w", 0) > 100):
                    return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def extract_captcha_assets(frame) -> Dict[str, Any]:
    try:
        data = frame.evaluate(EXTRACT_CAPTCHA_ASSETS_JS)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def assets_to_images(assets: Dict[str, Any]) -> Tuple[Optional[Image.Image], Optional[Image.Image], List[Image.Image]]:
    bg_img = piece_img = None
    all_images: List[Image.Image] = []
    for key in ("bg", "piece"):
        item = assets.get(key)
        if isinstance(item, dict):
            img = decode_image_src(str(item.get("src", "")))
            if img:
                if key == "bg":
                    bg_img = img
                else:
                    piece_img = img
                all_images.append(img)
    for item in assets.get("images") or []:
        if not isinstance(item, dict):
            continue
        img = decode_image_src(str(item.get("src", "")))
        if img is not None and img not in all_images:
            all_images.append(img)
    return bg_img, piece_img, all_images


def extract_images_from_frame(frame) -> List[Image.Image]:
    assets = extract_captcha_assets(frame)
    _, _, images = assets_to_images(assets)
    return images


def to_gray_array(img: Image.Image, size: tuple[int, int] | None = None) -> np.ndarray:
    if size:
        img = img.resize(size, Image.Resampling.BILINEAR)
    return np.asarray(img.convert("L"), dtype=np.float32)


def human_drag(
    page,
    start_x: float,
    start_y: float,
    distance: float,
    *,
    steps: Optional[int] = None,
) -> None:
    steps = steps or random.randint(22, 32)
    page.mouse.move(start_x, start_y)
    time.sleep(random.uniform(0.04, 0.10))
    page.mouse.down()
    time.sleep(random.uniform(0.06, 0.14))

    for i in range(1, steps + 1):
        t = i / steps
        # ease-out + 轻微 overshoot 再回正（更像真人）
        if t < 0.92:
            progress = 1 - (1 - t / 0.92) ** 2.2
            x = start_x + distance * progress
        else:
            overshoot = distance * random.uniform(0.008, 0.025)
            x = start_x + distance + overshoot * (1 - (t - 0.92) / 0.08)
        jitter = random.uniform(-0.6, 0.6)
        y = start_y + random.uniform(-1.2, 1.2)
        page.mouse.move(x + jitter, y)
        time.sleep(random.uniform(0.006, 0.018))

    page.mouse.move(start_x + distance, start_y)
    time.sleep(random.uniform(0.03, 0.08))
    page.mouse.up()


def find_slider_box(frame) -> Optional[Dict[str, float]]:
    for sel in SLIDER_SELECTORS:
        try:
            loc = frame.locator(sel).first
            if loc.count() > 0 and loc.is_visible(timeout=1000):
                box = loc.bounding_box()
                if box and box.get("width", 0) > 8:
                    return box
        except Exception:
            continue

    try:
        box = frame.evaluate(
            """() => {
                const handle = document.querySelector(
                    '[class*="drag"], [class*="slide-btn"], [class*="slider-btn"], '
                    + '[class*="secsdk-captcha-drag-icon"]'
                );
                if (handle) {
                    const r = handle.getBoundingClientRect();
                    return { x: r.x, y: r.y, width: r.width, height: r.height };
                }
                const els = [...document.querySelectorAll('div, span, button')];
                for (const el of els) {
                    const r = el.getBoundingClientRect();
                    if (r.width > 120 && r.height > 20 && r.height < 60) {
                        const cls = (el.className || '').toString().toLowerCase();
                        if (cls.includes('slider') || cls.includes('drag') || cls.includes('slide')) {
                            return { x: r.x, y: r.y, width: r.width, height: r.height };
                        }
                    }
                }
                return null;
            }"""
        )
        if isinstance(box, dict) and box.get("width"):
            return box
    except Exception:
        pass
    return None


def get_slider_metrics(frame) -> Dict[str, float]:
    assets = extract_captcha_assets(frame)
    m = assets.get("metrics") if isinstance(assets.get("metrics"), dict) else {}
    defaults = {
        "track_width": 260.0,
        "handle_width": 40.0,
        "bg_width": 340.0,
        "piece_width": 60.0,
        "bg_natural_width": 340.0,
    }
    out = dict(defaults)
    for k in defaults:
        try:
            v = float(m.get(k) or 0)
            if v > 0:
                out[k] = v
        except (TypeError, ValueError):
            pass
    return out


def get_track_width(frame, default: float = 260.0) -> float:
    return get_slider_metrics(frame).get("track_width", default)


def get_bg_width(frame, default: float = 340.0) -> float:
    m = get_slider_metrics(frame)
    return m.get("bg_width") or m.get("bg_natural_width") or default


def max_auto_attempts() -> int:
    try:
        return max(3, min(12, int(os.getenv("DOUYIN_CAPTCHA_MAX_ATTEMPTS", "8"))))
    except ValueError:
        return 8
