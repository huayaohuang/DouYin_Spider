# -*- coding: utf-8 -*-
"""Amazon 采集规模与限速配置。"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "amazon_crawl.yaml"

DEFAULTS: Dict[str, Any] = {
    "single_keyword_max": 48,
    "max_pages_per_keyword": 25,
    "results_per_page_hint": 16,
    "target_total_max": 10000,
    "bulk": {
        "require_num_per_keyword": 48,
        "delay_between_keywords_sec": 30.0,
        "jitter_sec": 10.0,
        "requests_per_min": 15.0,
        "page_delay_sec": 1.5,
        "max_consecutive_blocks": 3,
        "block_pause_sec": 600.0,
    },
    "large_crawl": {
        "auto_expand_keywords": True,
        "min_keywords_for_500_plus": 8,
    },
}


def load_crawl_config() -> Dict[str, Any]:
    cfg = {**DEFAULTS, "bulk": dict(DEFAULTS["bulk"]), "large_crawl": dict(DEFAULTS["large_crawl"])}
    if not CONFIG_PATH.exists():
        return cfg
    try:
        import yaml

        data = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
        for k, v in data.items():
            if k in ("bulk", "large_crawl") and isinstance(v, dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    except Exception:
        pass
    return cfg


def single_keyword_cap() -> int:
    return int(load_crawl_config().get("single_keyword_max", 48))


def target_total_cap() -> int:
    return int(load_crawl_config().get("target_total_max", 10000))


def http_max_pages_for(require_num: int) -> int:
    cfg = load_crawl_config()
    per_page = max(int(cfg.get("results_per_page_hint", 16)), 1)
    cap = int(cfg.get("max_pages_per_keyword", 25))
    return min(cap, max(3, (require_num + per_page - 1) // per_page + 1))
