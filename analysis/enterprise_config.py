# -*- coding: utf-8 -*-
"""企业数据分析配置加载。"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = PROJECT_ROOT / "config" / "enterprise_data.yaml"

_DEFAULTS: Dict[str, Any] = {
    "pipeline": {
        "analysis_version": "1.0",
        "block_on_quality_fail": True,
        "min_quality_score": 80,
        "use_semantic": True,
        "top_n_kol": 20,
        "default_niche_keywords": ["美食", "探店", "吃货", "种草", "推荐"],
    },
    "sample": {
        "min_topic_sample": 500,
        "min_topic_sample_warn": 30,
    },
    "dqa": {
        "max_zero_digg_ratio": 0.30,
        "max_empty_title_ratio": 0.15,
        "max_duplicate_ratio": 0.05,
        "max_missing_work_id_ratio": 0.02,
        "max_no_topic_ratio": 0.50,
        "min_rows": 1,
    },
    "sla": {
        "target_completion_ratio": 0.80,
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, val in (override or {}).items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], val)
        else:
            out[key] = val
    return out


@lru_cache(maxsize=1)
def load_enterprise_data_config() -> Dict[str, Any]:
    data = dict(_DEFAULTS)
    if not CONFIG_FILE.exists():
        return data
    try:
        import yaml
    except ImportError:
        return data
    try:
        raw = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8")) or {}
    except OSError:
        return data
    return _deep_merge(data, raw)


def pipeline_defaults() -> Dict[str, Any]:
    return dict(load_enterprise_data_config()["pipeline"])


def dqa_thresholds() -> Dict[str, Any]:
    return dict(load_enterprise_data_config()["dqa"])


def sample_thresholds() -> Dict[str, Any]:
    return dict(load_enterprise_data_config()["sample"])


def default_niche_keywords() -> List[str]:
    return list(pipeline_defaults().get("default_niche_keywords") or [])
