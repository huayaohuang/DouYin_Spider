"""读取 xhs/config/topics.yaml 预设赛道。"""
from pathlib import Path
from typing import Dict, List, Optional

import yaml

TOPICS_FILE = Path(__file__).resolve().parent / "config" / "topics.yaml"


def load_topics_config() -> dict:
    if not TOPICS_FILE.exists():
        return {}
    return yaml.safe_load(TOPICS_FILE.read_text(encoding="utf-8")) or {}


def list_niches() -> List[Dict[str, str]]:
    cfg = load_topics_config()
    out = []
    for tier, block in (cfg.get("tiers") or {}).items():
        for niche in block.get("niches") or []:
            out.append({
                "tier": tier,
                "name": niche.get("name", ""),
                "keywords": niche.get("keywords") or [],
                "angles": niche.get("angles") or [],
            })
    return out


def get_niche_keywords(niche_name: str) -> Optional[List[str]]:
    for n in list_niches():
        if n["name"] == niche_name:
            return n["keywords"]
    return None
