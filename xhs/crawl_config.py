# -*- coding: utf-8 -*-
"""小红书 Playwright 采集速率预设。"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRESET_FILE = PROJECT_ROOT / "config" / "xhs_crawl_presets.yaml"

_FALLBACK = {
    "safe": {
        "scroll_wait_ms": 2000,
        "poll_wait_ms": 2000,
        "login_wait_sec": 90,
        "guest_fail_sec": 20,
        "keyword_delay_sec": 18.0,
        "jitter_sec": 6.0,
        "reuse_browser": True,
        "hint": "低频稳健，适合长时间 bulk",
    },
    "normal": {
        "scroll_wait_ms": 1400,
        "poll_wait_ms": 1200,
        "login_wait_sec": 60,
        "guest_fail_sec": 15,
        "keyword_delay_sec": 12.0,
        "jitter_sec": 4.0,
        "reuse_browser": True,
        "hint": "默认：已登录 bulk 推荐",
    },
    "fast": {
        "scroll_wait_ms": 900,
        "poll_wait_ms": 700,
        "login_wait_sec": 45,
        "guest_fail_sec": 12,
        "keyword_delay_sec": 6.0,
        "jitter_sec": 2.0,
        "reuse_browser": True,
        "hint": "已登录 Profile 下加速 bulk，间隔缩短",
    },
}


def _load_yaml() -> dict:
    if not PRESET_FILE.exists():
        return {}
    try:
        import yaml

        with open(PRESET_FILE, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def get_xhs_preset(mode: str = "normal") -> Dict[str, Any]:
    data = _load_yaml()
    preset = dict(_FALLBACK.get(mode) or _FALLBACK["normal"])
    if mode in data:
        preset.update({k: v for k, v in data[mode].items() if k != "hint"})
    return preset


def get_xhs_preset_hint(mode: str = "normal") -> str:
    data = _load_yaml()
    if mode in data and data[mode].get("hint"):
        return str(data[mode]["hint"])
    return str(_FALLBACK.get(mode, _FALLBACK["normal"]).get("hint", ""))
