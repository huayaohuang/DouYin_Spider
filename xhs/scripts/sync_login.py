#!/usr/bin/env python
"""打开浏览器登录小红书，提示用户扫码。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from xhs.browser_search import resolve_chrome_profile


def main():
    profile = resolve_chrome_profile()
    profile.mkdir(parents=True, exist_ok=True)
    print("正在打开 Chrome，请扫码登录 www.xiaohongshu.com …")
    print(f"Profile: {profile}")
    with sync_playwright() as p:
        try:
            ctx = p.chromium.launch_persistent_context(
                str(profile), channel="chrome", headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
        except Exception:
            ctx = p.chromium.launch_persistent_context(
                str(profile), headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.xiaohongshu.com/explore", timeout=60000)
        print("登录完成后关闭浏览器窗口即可，Cookie 会保存在 profile 中。")
        page.wait_for_timeout(300000)
        ctx.close()


if __name__ == "__main__":
    main()
