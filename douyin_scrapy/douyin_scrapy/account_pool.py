"""轻量 Cookie 账号池：多账号轮换 + 健康度统计。"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

from builder.auth import DouyinAuth
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
POOL_FILE = PROJECT_ROOT / "config" / "cookies.json"
HEALTH_FILE = PROJECT_ROOT / "datas" / "cookie_health.json"

MAX_FAILURES = 3
COOLDOWN_SEC = 3600

_pool: Optional["CookiePool"] = None
_lock = threading.Lock()


class CookiePool:
    def __init__(self, accounts: List[dict], health: Dict[str, dict]):
        self.accounts = [a for a in accounts if a.get("enabled", True) and a.get("cookie")]
        self._index = 0
        self._health = health

    @classmethod
    def load(cls) -> "CookiePool":
        load_dotenv(PROJECT_ROOT / ".env")
        accounts: List[dict] = []

        if POOL_FILE.exists():
            try:
                raw = json.loads(POOL_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    accounts.extend(raw)
            except (json.JSONDecodeError, OSError):
                pass

        env_cookie = os.getenv("DY_COOKIES", "").strip()
        if env_cookie and not any(a.get("name") == "env_default" for a in accounts):
            accounts.insert(0, {"name": "env_default", "cookie": env_cookie, "enabled": True})

        if not accounts and env_cookie:
            accounts = [{"name": "env_default", "cookie": env_cookie, "enabled": True}]

        health = cls._load_health()
        return cls(accounts, health)

    @staticmethod
    def _load_health() -> Dict[str, dict]:
        if not HEALTH_FILE.exists():
            return {}
        try:
            raw = json.loads(HEALTH_FILE.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (json.JSONDecodeError, OSError):
            return {}

    def _save_health(self) -> None:
        HEALTH_FILE.parent.mkdir(parents=True, exist_ok=True)
        HEALTH_FILE.write_text(
            json.dumps(self._health, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _health_entry(self, name: str) -> dict:
        entry = self._health.get(name) or {}
        return {
            "failures": int(entry.get("failures") or 0),
            "successes": int(entry.get("successes") or 0),
            "unhealthy_until": float(entry.get("unhealthy_until") or 0),
            "last_reason": str(entry.get("last_reason") or ""),
        }

    def is_healthy(self, name: str) -> bool:
        entry = self._health_entry(name)
        if entry["unhealthy_until"] > time.time():
            return False
        if entry["failures"] >= MAX_FAILURES and entry["unhealthy_until"] == 0:
            return False
        return True

    def record_success(self, name: str) -> None:
        entry = self._health_entry(name)
        entry["successes"] += 1
        entry["failures"] = 0
        entry["unhealthy_until"] = 0
        entry["last_reason"] = ""
        self._health[name] = entry
        self._save_health()

    def record_failure(self, name: str, reason: str = "") -> None:
        entry = self._health_entry(name)
        entry["failures"] += 1
        entry["last_reason"] = reason or entry["last_reason"]
        if entry["failures"] >= MAX_FAILURES:
            entry["unhealthy_until"] = time.time() + COOLDOWN_SEC
        self._health[name] = entry
        self._save_health()

    def mark_unhealthy(self, name: str, reason: str = "", cooldown_sec: int = COOLDOWN_SEC) -> None:
        entry = self._health_entry(name)
        entry["unhealthy_until"] = time.time() + cooldown_sec
        entry["last_reason"] = reason or entry["last_reason"]
        entry["failures"] = max(entry["failures"], MAX_FAILURES)
        self._health[name] = entry
        self._save_health()

    def health_summary(self) -> List[dict]:
        out = []
        for acc in self.accounts:
            name = acc.get("name", "unknown")
            entry = self._health_entry(name)
            out.append(
                {
                    "name": name,
                    "healthy": self.is_healthy(name),
                    **entry,
                }
            )
        return out

    @property
    def size(self) -> int:
        return len(self.accounts)

    def current(self) -> Optional[dict]:
        if not self.accounts:
            return None
        return self.accounts[self._index % len(self.accounts)]

    def auth_from_current(self) -> DouyinAuth:
        acc = self.current()
        auth = DouyinAuth()
        cookie = acc["cookie"] if acc else os.getenv("DY_COOKIES", "")
        auth.perepare_auth(cookie, "", "")
        return auth

    def apply_to_auth(self, auth: DouyinAuth) -> bool:
        acc = self.current()
        if not acc:
            return False
        auth.perepare_auth(acc["cookie"], "", "")
        return True

    def rotate(self, *, skip_unhealthy: bool = True) -> bool:
        if len(self.accounts) <= 1:
            return False
        start = self._index
        for _ in range(len(self.accounts)):
            self._index = (self._index + 1) % len(self.accounts)
            acc = self.current()
            if not acc:
                continue
            if skip_unhealthy and not self.is_healthy(acc.get("name", "")):
                continue
            if self._index != start:
                return True
        return False

    def current_name(self) -> str:
        acc = self.current()
        return acc.get("name", "unknown") if acc else "none"


def get_pool() -> CookiePool:
    global _pool
    with _lock:
        if _pool is None:
            _pool = CookiePool.load()
        return _pool


def reload_pool() -> CookiePool:
    global _pool
    with _lock:
        _pool = CookiePool.load()
        return _pool
