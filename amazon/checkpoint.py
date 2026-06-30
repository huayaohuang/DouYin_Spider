"""大规模批量爬取断点记录。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Set

from amazon.constants import DATA_ROOT


@dataclass
class BulkCheckpoint:
    batch_name: str
    completed_keywords: List[str] = field(default_factory=list)
    failed_keywords: Dict[str, str] = field(default_factory=dict)
    seen_asins: List[str] = field(default_factory=list)
    total_products: int = 0
    antibot_hits: int = 0
    target_total: int = 0
    started_at: str = ""
    updated_at: str = ""

    @property
    def _seen_set(self) -> Set[str]:
        return {a.upper() for a in self.seen_asins if a}

    def path(self) -> Path:
        return DATA_ROOT / "bulk_runs" / self.batch_name / "checkpoint.json"

    def save(self) -> None:
        self.updated_at = datetime.now().isoformat(timespec="seconds")
        p = self.path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(
                {
                    "batch_name": self.batch_name,
                    "completed_keywords": self.completed_keywords,
                    "failed_keywords": self.failed_keywords,
                    "seen_asins": self.seen_asins,
                    "total_products": self.total_products,
                    "antibot_hits": self.antibot_hits,
                    "target_total": self.target_total,
                    "started_at": self.started_at,
                    "updated_at": self.updated_at,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, batch_name: str) -> "BulkCheckpoint":
        cp = cls(batch_name=batch_name, started_at=datetime.now().isoformat(timespec="seconds"))
        p = cp.path()
        if not p.exists():
            return cp
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            cp.completed_keywords = list(data.get("completed_keywords") or [])
            cp.failed_keywords = dict(data.get("failed_keywords") or {})
            cp.seen_asins = list(data.get("seen_asins") or [])
            cp.total_products = int(data.get("total_products") or 0)
            cp.antibot_hits = int(data.get("antibot_hits") or 0)
            cp.target_total = int(data.get("target_total") or 0)
            cp.started_at = data.get("started_at") or cp.started_at
            cp.updated_at = data.get("updated_at") or ""
        except Exception:
            pass
        return cp

    def is_done(self, keyword: str) -> bool:
        return keyword in self.completed_keywords

    def count_new_products(self, products: List[dict]) -> int:
        new = 0
        for p in products:
            asin = str(p.get("asin") or "").upper().strip()
            if not asin or asin in self._seen_set:
                continue
            self.seen_asins.append(asin)
            new += 1
        return new

    def mark_done(self, keyword: str, products: List[dict]) -> int:
        new_count = self.count_new_products(products)
        if keyword not in self.completed_keywords:
            self.completed_keywords.append(keyword)
        self.failed_keywords.pop(keyword, None)
        self.total_products += new_count
        return new_count

    def mark_fail(self, keyword: str, error: str) -> None:
        self.failed_keywords[keyword] = error[:200]

    def reached_target(self) -> bool:
        return self.target_total > 0 and self.total_products >= self.target_total


def bulk_run_dir(batch_name: str) -> Path:
    p = DATA_ROOT / "bulk_runs" / batch_name
    p.mkdir(parents=True, exist_ok=True)
    return p


def master_jsonl_path(batch_name: str) -> Path:
    return bulk_run_dir(batch_name) / "master.jsonl"
