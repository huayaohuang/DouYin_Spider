"""抖音爬取风控恢复：Cookie 同步、账号健康度协作。"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def auto_sync_on_verify_enabled() -> bool:
    return os.getenv("DOUYIN_AUTO_SYNC_ON_VERIFY", "1").strip().lower() in (
        "1",
        "true",
        "yes",
    )


def run_cookie_sync_subprocess(
    query: str = "美食",
    *,
    headless: bool = False,
    wait_sec: int = 120,
    timeout: int = 300,
) -> bool:
    """
    调用 scripts/sync_search_cookie.py 在可见 Chrome 中过验并写 .env。
    成功返回 True。
    """
    script = PROJECT_ROOT / "scripts" / "sync_search_cookie.py"
    if not script.exists():
        return False

    env = os.environ.copy()
    root = str(PROJECT_ROOT)
    scrapy_dir = str(PROJECT_ROOT / "douyin_scrapy")
    pythonpath = env.get("PYTHONPATH", "")
    parts = [p for p in (root, scrapy_dir, pythonpath) if p]
    env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(parts))

    cmd = [
        sys.executable,
        str(script),
        "--query",
        query,
        "--wait-sec",
        str(wait_sec),
    ]
    if headless:
        cmd.append("--headless")

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (subprocess.TimeoutExpired, OSError):
        return False

    if proc.returncode != 0:
        return False
    return "sessionid" in (proc.stdout or "").lower() or proc.returncode == 0


def reload_crawl_auth(auth) -> bool:
    """Cookie 同步后重载账号池与 auth。"""
    from douyin_scrapy.account_pool import get_pool, reload_pool
    from douyin_scrapy.anti_bot import reload_auth_from_env

    reload_pool()
    pool = get_pool()
    if pool.apply_to_auth(auth):
        return True
    return reload_auth_from_env(auth)


def after_cookie_sync_success(auth) -> None:
    from douyin_scrapy.account_pool import get_pool

    pool = get_pool()
    pool.record_success(pool.current_name())
    reload_crawl_auth(auth)


def after_block_failure(auth, block_kind: str = "") -> None:
    from douyin_scrapy.account_pool import get_pool

    pool = get_pool()
    name = pool.current_name()
    pool.record_failure(name, reason=block_kind)
    if block_kind == "verify_check":
        pool.mark_unhealthy(name, reason="verify_check")


def try_refresh_cookie_for_verify(auth, query: str) -> bool:
    """verify_check 时尝试浏览器同步 Cookie 并重载 auth。"""
    if not auto_sync_on_verify_enabled():
        return False
    if not run_cookie_sync_subprocess(query, headless=False):
        after_block_failure(auth, "verify_check")
        return False
    after_cookie_sync_success(auth)
    return True
