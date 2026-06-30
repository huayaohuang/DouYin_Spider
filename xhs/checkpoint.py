"""小红书批量爬取断点记录。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from xhs.constants import DATA_DIR

BULK_RUNS_ROOT = DATA_DIR / "bulk_runs"


@dataclass
class XhsBulkCheckpoint:
    batch_name: str
    completed_keywords: List[str] = field(default_factory=list)
    failed_keywords: Dict[str, str] = field(default_factory=dict)
    total_notes: int = 0
    started_at: str = ""
    updated_at: str = ""

    def path(self) -> Path:
        return bulk_run_dir(self.batch_name) / "checkpoint.json"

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
                    "total_notes": self.total_notes,
                    "started_at": self.started_at,
                    "updated_at": self.updated_at,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, batch_name: str) -> "XhsBulkCheckpoint":
        cp = cls(batch_name=batch_name, started_at=datetime.now().isoformat(timespec="seconds"))
        p = cp.path()
        if not p.exists():
            return cp
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            cp.completed_keywords = list(data.get("completed_keywords") or [])
            cp.failed_keywords = dict(data.get("failed_keywords") or {})
            cp.total_notes = int(data.get("total_notes") or 0)
            cp.started_at = data.get("started_at") or cp.started_at
            cp.updated_at = data.get("updated_at") or ""
        except Exception:
            pass
        return cp

    def is_done(self, keyword: str) -> bool:
        return keyword in self.completed_keywords

    def mark_done(self, keyword: str, count: int) -> None:
        if keyword not in self.completed_keywords:
            self.completed_keywords.append(keyword)
        self.failed_keywords.pop(keyword, None)
        self.total_notes += count

    def mark_fail(self, keyword: str, error: str) -> None:
        self.failed_keywords[keyword] = error[:200]


def bulk_run_dir(batch_name: str) -> Path:
    p = BULK_RUNS_ROOT / batch_name
    p.mkdir(parents=True, exist_ok=True)
    return p


def master_notes_jsonl(batch_name: str) -> Path:
    return bulk_run_dir(batch_name) / "notes_master.jsonl"


def master_notes_excel(batch_name: str) -> Path:
    return bulk_run_dir(batch_name) / "notes_master.xlsx"
