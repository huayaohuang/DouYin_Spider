"""爬取策略预设：从 YAML 加载 safe/normal/benchmark 配置。"""
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PRESET_FILE = PROJECT_ROOT / "config" / "crawl_presets.yaml"

_NUMERIC_KEYS = {
    "CONCURRENT_REQUESTS",
    "CONCURRENT_REQUESTS_PER_DOMAIN",
    "DOWNLOAD_DELAY",
    "DOUYIN_JITTER_MIN",
    "DOUYIN_JITTER_MAX",
    "AUTOTHROTTLE_TARGET_CONCURRENCY",
}


def _load_yaml() -> dict:
    if not PRESET_FILE.exists():
        return {}
    try:
        import yaml
    except ImportError:
        return _fallback_presets()

    with open(PRESET_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _fallback_presets() -> dict:
    return {
        "safe": {
            "CONCURRENT_REQUESTS": 1,
            "DOWNLOAD_DELAY": 2.5,
            "DOUYIN_JITTER_MIN": 1.0,
            "DOUYIN_JITTER_MAX": 3.0,
        },
        "normal": {
            "CONCURRENT_REQUESTS": 2,
            "DOWNLOAD_DELAY": 1.0,
        },
    }


def get_preset_settings(mode: str = "normal") -> Dict[str, Any]:
    """返回可传入 Scrapy custom_settings 的字典（不含 hint）。"""
    data = _load_yaml()
    preset = data.get(mode) or data.get("normal") or {}
    settings = {}
    for key, val in preset.items():
        if key == "hint":
            continue
        if key in _NUMERIC_KEYS:
            settings[key] = float(val) if "." in str(val) else int(val)
        else:
            settings[key] = val
    return settings


def get_preset_hint(mode: str = "normal") -> str:
    data = _load_yaml()
    preset = data.get(mode) or {}
    return str(preset.get("hint", ""))


def get_run_limit(mode: str, spider: str) -> Optional[int]:
    """Dashboard 用：单次建议上限。"""
    data = _load_yaml()
    limits = data.get("limits", {}).get(mode, {})
    if spider in ("search", "work", "user_work"):
        return limits.get("max_search_per_run")
    if spider == "user_search":
        return limits.get("max_users_per_run")
    return None


def build_custom_settings(save_choice: str = "", crawl_mode: str = "normal") -> Dict[str, Any]:
    settings = get_preset_settings(crawl_mode or "normal")
    if save_choice:
        settings["DOUYIN_SAVE_CHOICE"] = save_choice
    return settings
