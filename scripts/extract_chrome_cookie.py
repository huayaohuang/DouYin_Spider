"""从本机 Chrome 读取 www.douyin.com Cookie，写入 .env 的 DY_COOKIES。

方式 1（推荐）: 暂时关闭 Chrome，脚本自动从 Cookie 数据库读取
方式 2: 先用 --remote-debugging-port=9222 启动 Chrome，脚本通过 CDP 读取
方式 3: Playwright 打开浏览器，手动登录后按 Enter 导出
"""
import argparse
import base64
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "douyin_scrapy"))

from dotenv import load_dotenv, set_key

from douyin_scrapy.response_util import validate_cookie_fields


def _chrome_user_data() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data"


def _get_encryption_key(user_data: Path) -> bytes:
    import win32crypt

    raw = json.loads((user_data / "Local State").read_text(encoding="utf-8"))
    encrypted_key = base64.b64decode(raw["os_crypt"]["encrypted_key"])
    return win32crypt.CryptUnprotectData(encrypted_key[5:], None, None, None, 0)[1]


def _decrypt_value(encrypted: bytes, key: bytes) -> str:
    import win32crypt
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if encrypted[:3] in (b"v10", b"v11"):
        nonce = encrypted[3:15]
        return AESGCM(key).decrypt(nonce, encrypted[15:], None).decode("utf-8")
    return win32crypt.CryptUnprotectData(encrypted, None, None, None, 0)[1].decode("utf-8")


def _read_from_db(profile: str = "Default") -> dict:
    user_data = _chrome_user_data()
    db_path = user_data / profile / "Network" / "Cookies"
    if not db_path.exists():
        db_path = user_data / profile / "Cookies"
    if not db_path.exists():
        raise FileNotFoundError(f"未找到 Chrome Cookie 文件: {db_path}")

    key = _get_encryption_key(user_data)
    tmp_dir = Path(tempfile.mkdtemp())
    tmp_db = tmp_dir / "Cookies"
    shutil.copy2(db_path, tmp_db)

    conn = sqlite3.connect(tmp_db)
    rows = conn.execute(
        "SELECT name, encrypted_value FROM cookies WHERE host_key LIKE '%douyin.com%'"
    ).fetchall()
    conn.close()
    shutil.rmtree(tmp_dir, ignore_errors=True)

    cookies = {}
    for name, enc in rows:
        try:
            cookies[name] = _decrypt_value(enc, key)
        except Exception:
            continue
    return cookies


def _read_from_cdp(port: int = 9222) -> dict:
    from playwright.sync_api import sync_playwright

    endpoint = f"http://127.0.0.1:{port}"
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(endpoint)
        cookies = {}
        for context in browser.contexts:
            for c in context.cookies():
                if "douyin.com" in c.get("domain", ""):
                    cookies[c["name"]] = c["value"]
        browser.close()
    return cookies


def _read_interactive() -> dict:
    from playwright.sync_api import sync_playwright

    profile_dir = ROOT / ".douyin_chrome_profile"
    profile_dir.mkdir(exist_ok=True)
    print("正在打开 Chrome 窗口，请登录 www.douyin.com（扫码/密码均可）...")
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            channel="chrome",
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://www.douyin.com", wait_until="domcontentloaded")
        input("\n>>> 登录完成后，在浏览器里搜索一次关键词，然后回到此处按 Enter <<<\n")
        cookies = {}
        for c in context.cookies():
            if "douyin.com" in c.get("domain", ""):
                cookies[c["name"]] = c["value"]
        context.close()
    return cookies


def _save(cookies: dict, source: str):
    cookies.pop("douyin.com", None)
    if not cookies:
        raise ValueError("Cookie 为空")

    cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
    print(f"\n来源: {source}")
    print(f"字段数: {len(cookies)}")
    for key in ("sessionid", "s_v_web_id", "msToken", "ttwid"):
        print(f"  {key}: {'有' if key in cookies else '缺'}")
    for w in validate_cookie_fields(cookies):
        print(f"  WARN: {w}")

    env_path = ROOT / ".env"
    load_dotenv(env_path)
    set_key(str(env_path), "DY_COOKIES", cookie_str)
    print(f"\n已写入: {env_path}")


def _wait_and_read_db(wait_seconds: int) -> dict:
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        try:
            cookies = _read_from_db()
            if cookies:
                return cookies
        except PermissionError:
            remaining = int(deadline - time.time())
            print(f"\r等待关闭 Chrome... 剩余 {remaining}s ", end="", flush=True)
            time.sleep(2)
        except Exception as exc:
            raise exc
    raise PermissionError("Chrome 仍占用 Cookie 文件，请关闭后重试")


def main():
    parser = argparse.ArgumentParser(description="从 Chrome 导出抖音 Cookie 到 .env")
    parser.add_argument("--cdp-port", type=int, default=9222, help="Chrome 远程调试端口")
    parser.add_argument("--interactive", action="store_true", help="Playwright 打开浏览器手动登录")
    parser.add_argument("--wait", type=int, default=120, help="等待关闭 Chrome 的秒数")
    args = parser.parse_args()

    if args.interactive:
        _save(_read_interactive(), "Playwright 交互登录")
        return

    try:
        cookies = _read_from_db()
        _save(cookies, "Chrome Cookie 数据库")
        return
    except PermissionError:
        print("Chrome 正在运行，Cookie 文件被锁定。")
    except FileNotFoundError as exc:
        print(exc)
        sys.exit(1)

    try:
        cookies = _read_from_cdp(args.cdp_port)
        if cookies:
            _save(cookies, f"Chrome CDP :{args.cdp_port}")
            return
    except Exception:
        pass

    print(f"\n请暂时关闭所有 Chrome 窗口，{args.wait} 秒内会自动读取...")
    print("（或运行: python scripts/extract_chrome_cookie.py --interactive）\n")
    try:
        cookies = _wait_and_read_db(args.wait)
        _save(cookies, "Chrome Cookie 数据库")
    except PermissionError:
        print("\n超时。可选方案:")
        print("  1) 关闭 Chrome 后重跑: python scripts/extract_chrome_cookie.py")
        print("  2) 交互登录: python scripts/extract_chrome_cookie.py --interactive")
        sys.exit(1)


if __name__ == "__main__":
    main()
