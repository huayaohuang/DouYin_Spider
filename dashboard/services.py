"""Dashboard 后台服务：健康检查、Cookie、压测、账号池。"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv, set_key

from dashboard.constants import COOKIES_PATH, ENV_PATH, PROJECT_ROOT

RUN_SCRAPY = PROJECT_ROOT / "run_scrapy.py"


def _base_env() -> dict:
    from utils.console_utf8 import patch_subprocess_env

    env = patch_subprocess_env(os.environ.copy())
    root = str(PROJECT_ROOT)
    pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = root if not pythonpath else f"{root}{os.pathsep}{pythonpath}"
    return env


def run_health_check(query: str = "美食") -> dict:
    from scripts.health_check import run_health_check as _run

    return _run(query)


def sync_search_cookie(
    query: str,
    headless: bool = False,
    run_test: bool = False,
    verify_wait_sec: int = 120,
) -> dict:
    from scripts.sync_search_cookie import run_search_test, sync_search_cookie as _sync
    from douyin_scrapy.response_util import validate_cookie_fields
    from utils.dy_util import trans_cookies

    cookie = _sync(query, headless=headless, verify_wait_sec=verify_wait_sec)
    warnings = validate_cookie_fields(trans_cookies(cookie))
    result = {
        "cookie": cookie,
        "cookie_len": len(cookie),
        "warnings": warnings,
        "test_ok": None,
    }
    if run_test:
        try:
            run_search_test(query)
            result["test_ok"] = True
        except Exception as exc:
            result["test_ok"] = False
            result["test_error"] = str(exc)
    return result


def load_cookie_pool() -> List[dict]:
    if COOKIES_PATH.exists():
        try:
            raw = json.loads(COOKIES_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return raw
        except (json.JSONDecodeError, OSError):
            pass
    return []


def save_cookie_pool(accounts: List[dict]) -> None:
    COOKIES_PATH.parent.mkdir(parents=True, exist_ok=True)
    COOKIES_PATH.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")


def load_env_cookie() -> str:
    load_dotenv(ENV_PATH)
    return os.getenv("DY_COOKIES", "")


def save_env_cookie(cookie_str: str) -> None:
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")
    set_key(str(ENV_PATH), "DY_COOKIES", cookie_str)


def load_proxy_settings() -> Dict[str, str]:
    load_dotenv(ENV_PATH)
    return {
        "HTTP_PROXY": os.getenv("HTTP_PROXY", ""),
        "HTTPS_PROXY": os.getenv("HTTPS_PROXY", ""),
    }


def save_proxy_settings(http_proxy: str, https_proxy: str) -> None:
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")
    set_key(str(ENV_PATH), "HTTP_PROXY", http_proxy or "")
    set_key(str(ENV_PATH), "HTTPS_PROXY", https_proxy or "")


def run_benchmark_case(spider: str, args: dict, timeout: int = 600) -> dict:
    from scripts.benchmark_crawl import run_crawl

    return run_crawl(spider, args, timeout=timeout)


def default_benchmark_cases() -> List[Tuple[str, dict, str]]:
    return [
        (
            "作品搜索 ×30",
            {
                "query": "美食",
                "require_num": 30,
                "sort_type": "1",
                "save_choice": "excel",
                "excel_name": "bench_search_30",
                "crawl_mode": "safe",
            },
            "search",
        ),
        (
            "作品搜索 ×50",
            {
                "query": "美食",
                "require_num": 50,
                "sort_type": "1",
                "save_choice": "excel",
                "excel_name": "bench_search_50",
                "crawl_mode": "safe",
            },
            "search",
        ),
        (
            "达人搜索 ×20",
            {
                "query": "美食博主",
                "require_num": 20,
                "save_choice": "excel",
                "excel_name": "bench_users_20",
                "crawl_mode": "safe",
            },
            "user_search",
        ),
    ]


def run_subprocess_stream(cmd: List[str], on_line=None) -> Tuple[int, str]:
    proc = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        env=_base_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    lines: List[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        lines.append(line)
        if on_line:
            on_line(line)
    proc.wait()
    return proc.returncode, "".join(lines)
