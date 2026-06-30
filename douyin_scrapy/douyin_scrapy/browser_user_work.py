"""浏览器打开用户主页，拦截作品列表 API。"""
from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from douyin_scrapy.browser_search import resolve_chrome_profile
from douyin_scrapy.captcha_helper import (
    DEFAULT_VERIFY_WAIT_SEC,
    capture_from_request,
    maybe_auto_sync_cookie,
    wait_until_search_ready,
)

USER_POST_APIS = ("aweme/v1/web/aweme/post/", "aweme/post/")


def fetch_user_works_sync(
    user_url: str,
    *,
    max_works: int = 200,
    headless: bool = False,
    profile_dir: Path = None,
    verify_wait_sec: int = DEFAULT_VERIFY_WAIT_SEC,
) -> list:
    profile_dir = profile_dir or resolve_chrome_profile()
    profile_dir.mkdir(parents=True, exist_ok=True)

    collected: list = []
    seen_ids: set = set()
    captured_token = {"msToken": ""}

    def on_response(response):
        if len(collected) >= max_works:
            return
        if not any(api in response.url for api in USER_POST_APIS):
            return
        capture_from_request(response.request, captured_token)
        try:
            data = response.json()
        except Exception:
            return
        for aweme in data.get("aweme_list") or []:
            if not isinstance(aweme, dict):
                continue
            aweme_id = aweme.get("aweme_id")
            if not aweme_id or aweme_id in seen_ids:
                continue
            seen_ids.add(aweme_id)
            collected.append(aweme)
            if len(collected) >= max_works:
                break

    if not user_url.startswith("http"):
        user_url = f"https://www.douyin.com/user/{user_url}"

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            channel="chrome",
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
            viewport={"width": 1536, "height": 864},
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.on("response", on_response)

        page.goto(user_url, wait_until="domcontentloaded", timeout=60000)

        wait_until_search_ready(
            page,
            headless=headless,
            collected_count=lambda: len(collected),
            require_num=1,
            wait_sec=verify_wait_sec,
        )

        max_scroll = max(20, max_works // 8 + 5)
        stale = 0
        prev = 0
        for _ in range(max_scroll):
            if len(collected) >= max_works:
                break
            page.mouse.wheel(0, 2400)
            page.wait_for_timeout(2000)
            if len(collected) == prev:
                stale += 1
                if stale >= 3:
                    break
            else:
                stale = 0
            prev = len(collected)

        if not captured_token["msToken"]:
            for item in context.cookies():
                if item.get("name") == "msToken":
                    captured_token["msToken"] = item.get("value", "")
                    break

        maybe_auto_sync_cookie(context, captured_token["msToken"])
        context.close()

    return collected[:max_works]
