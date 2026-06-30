"""抖音批量爬取断点记录。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = PROJECT_ROOT / "datas"


@dataclass
class DouyinBulkCheckpoint:
    batch_name: str
    completed_work_keywords: List[str] = field(default_factory=list)
    completed_user_keywords: List[str] = field(default_factory=list)
    failed_keywords: Dict[str, str] = field(default_factory=dict)
    total_works: int = 0
    total_users: int = 0
    antibot_hits: int = 0
    started_at: str = ""
    updated_at: str = ""

    def path(self) -> Path:
        return DATA_ROOT / "douyin_bulk_runs" / self.batch_name / "checkpoint.json"

    def save(self) -> None:
        self.updated_at = datetime.now().isoformat(timespec="seconds")
        p = self.path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(
                {
                    "batch_name": self.batch_name,
                    "completed_work_keywords": self.completed_work_keywords,
                    "completed_user_keywords": self.completed_user_keywords,
                    "failed_keywords": self.failed_keywords,
                    "total_works": self.total_works,
                    "total_users": self.total_users,
                    "antibot_hits": self.antibot_hits,
                    "started_at": self.started_at,
                    "updated_at": self.updated_at,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, batch_name: str) -> "DouyinBulkCheckpoint":
        cp = cls(batch_name=batch_name, started_at=datetime.now().isoformat(timespec="seconds"))
        p = cp.path()
        if not p.exists():
            return cp
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            cp.completed_work_keywords = list(data.get("completed_work_keywords") or [])
            cp.completed_user_keywords = list(data.get("completed_user_keywords") or [])
            cp.failed_keywords = dict(data.get("failed_keywords") or {})
            cp.total_works = int(data.get("total_works") or 0)
            cp.total_users = int(data.get("total_users") or 0)
            cp.antibot_hits = int(data.get("antibot_hits") or 0)
            cp.started_at = data.get("started_at") or cp.started_at
            cp.updated_at = data.get("updated_at") or ""
        except Exception:
            pass
        return cp

    def is_work_done(self, keyword: str) -> bool:
        return keyword in self.completed_work_keywords

    def is_user_done(self, keyword: str) -> bool:
        return keyword in self.completed_user_keywords

    def mark_work_done(self, keyword: str, count: int) -> None:
        if keyword not in self.completed_work_keywords:
            self.completed_work_keywords.append(keyword)
        self.failed_keywords.pop(keyword, None)
        self.total_works += count

    def mark_user_done(self, keyword: str, count: int) -> None:
        if keyword not in self.completed_user_keywords:
            self.completed_user_keywords.append(keyword)
        self.failed_keywords.pop(f"user:{keyword}", None)
        self.total_users += count

    def mark_fail(self, keyword: str, error: str, *, user: bool = False) -> None:
        key = f"user:{keyword}" if user else keyword
        self.failed_keywords[key] = error[:200]


def bulk_run_dir(batch_name: str) -> Path:
    p = DATA_ROOT / "douyin_bulk_runs" / batch_name
    p.mkdir(parents=True, exist_ok=True)
    return p


def master_works_jsonl(batch_name: str) -> Path:
    return bulk_run_dir(batch_name) / "works_master.jsonl"


def master_users_jsonl(batch_name: str) -> Path:
    return bulk_run_dir(batch_name) / "users_master.jsonl"
