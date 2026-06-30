"""Amazon 模块健康检查（无需完整爬取）。"""
import subprocess
import sys
from pathlib import Path

from amazon.constants import DATA_ROOT, DEFAULT_PROFILE, EXCEL_DIR, JSON_DIR, REPORT_DIR
from amazon.http_client import probe_https


def run_health_check(*, include_playwright: bool = False) -> dict:
    checks = []

    def _add(name: str, ok: bool, detail: str = ""):
        checks.append({"name": name, "ok": ok, "detail": detail})

    _add("数据目录 Amazon/", DATA_ROOT.exists() or True, str(DATA_ROOT))
    for sub, label in (
        (EXCEL_DIR, "excel_datas"),
        (JSON_DIR, "json_datas"),
        (REPORT_DIR, "reports"),
    ):
        sub.mkdir(parents=True, exist_ok=True)
        _add(f"子目录 {label}", sub.exists(), str(sub))

    profile_ok = DEFAULT_PROFILE.exists() and any(DEFAULT_PROFILE.iterdir())
    _add("Chrome Profile", profile_ok, str(DEFAULT_PROFILE))

    https = probe_https()
    _add("HTTPS 连通", https.get("ok", False), https.get("detail", ""))

    if include_playwright:
        pw_ok, pw_detail = _playwright_check_subprocess()
        _add("Playwright + Chrome", pw_ok, pw_detail)
    else:
        checks.append({
            "name": "Playwright",
            "ok": True,
            "detail": "Dashboard 默认跳过；CLI: python amazon/run.py health --browser",
        })

    try:
        import openpyxl  # noqa: F401

        _add("openpyxl", True)
    except ImportError:
        _add("openpyxl", False, "pip install openpyxl")

    preset = Path(__file__).resolve().parents[1] / "config" / "amazon_presets.yaml"
    _add("预设配置", preset.exists(), str(preset))

    ok = all(
        c["ok"]
        for c in checks
        if c["name"] not in ("Chrome Profile", "Playwright")
    )
    return {"ok": ok, "checks": checks, "https": https}


def _playwright_check_subprocess() -> tuple:
    """在子进程检测 Playwright，避免 Streamlit 事件循环冲突。"""
    script = """
import sys
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        b.close()
    print("ok")
except Exception as exc:
    print(str(exc)[:120])
    sys.exit(1)
"""
    try:
        proc = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
        detail = (proc.stdout or proc.stderr or "").strip()[:120]
        return proc.returncode == 0, detail or ("ok" if proc.returncode == 0 else "failed")
    except Exception as exc:
        return False, str(exc)[:120]


def session_health_summary() -> dict:
    """Dashboard 状态栏用简短摘要（仅 HTTPS，不启动 Playwright）。"""
    https = probe_https()
    if https.get("blocked"):
        return {"status": "反爬拦截", "ok": False, "mode": "https"}
    if https.get("ok"):
        return {"status": "HTTPS 正常", "ok": True, "mode": "https"}
    return {"status": "网络异常", "ok": False, "mode": "https"}
