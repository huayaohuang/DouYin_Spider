"""简单令牌桶限速 — 用于大规模爬取。"""
from __future__ import annotations

import threading
import time


class RateLimiter:
    def __init__(self, requests_per_min: float = 20.0):
        self.interval = 60.0 / max(requests_per_min, 0.1)
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last
            if elapsed < self.interval:
                time.sleep(self.interval - elapsed)
            self._last = time.monotonic()


def from_config() -> "RateLimiter":
    try:
        from enterprise.config import load_enterprise_config

        rpm = float(load_enterprise_config()["rate_limit"]["amazon_requests_per_min"])
    except Exception:
        rpm = 20.0
    return RateLimiter(rpm)
