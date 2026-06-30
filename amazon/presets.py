"""Amazon 预设关键词赛道。"""
from pathlib import Path
from typing import List

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRESET_FILE = PROJECT_ROOT / "config" / "amazon_presets.yaml"


def _load() -> dict:
    if not PRESET_FILE.exists():
        return {}
    try:
        import yaml

        with open(PRESET_FILE, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def list_niches() -> List[dict]:
    return _load().get("niches", [])


def get_niche_keywords(niche_name: str) -> List[str]:
    for n in list_niches():
        if n.get("name") == niche_name:
            return list(n.get("keywords") or [])
    return []
