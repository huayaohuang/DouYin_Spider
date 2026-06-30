"""加载 enterprise.yaml 配置。"""
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = PROJECT_ROOT / "config" / "enterprise.yaml"

_DEFAULTS = {
    "worker": {
        "poll_interval_sec": 2,
        "max_retries": 3,
        "worker_id": "",
        "job_lease_sec": 600,
    },
    "rate_limit": {
        "douyin_requests_per_min": 30,
        "amazon_requests_per_min": 20,
        "xhs_requests_per_min": 20,
    },
    "circuit_breaker": {
        "fail_threshold": 5,
        "cooldown_sec": 300,
    },
    "queue": {
        "db_path": "datas/enterprise/crawl_jobs.db",
    },
}


def load_enterprise_config() -> Dict[str, Any]:
    data = dict(_DEFAULTS)
    if not CONFIG_FILE.exists():
        return data
    try:
        import yaml

        with open(CONFIG_FILE, encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
    except Exception:
        return data

    for section, defaults in _DEFAULTS.items():
        merged = dict(defaults)
        if isinstance(raw.get(section), dict):
            merged.update(raw[section])
        data[section] = merged
    return data


def db_path() -> Path:
    cfg = load_enterprise_config()
    rel = cfg["queue"]["db_path"]
    p = Path(rel)
    return p if p.is_absolute() else PROJECT_ROOT / p
