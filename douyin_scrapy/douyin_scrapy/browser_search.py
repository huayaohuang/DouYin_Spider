"""使用本机 Google Chrome 打开搜索页，拦截 API 响应获取作品列表。"""
import os
import time
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import Playwright, sync_playwright

from douyin_scrapy.captcha_helper import (
    DEFAULT_VERIFY_WAIT_SEC,
    DOUYIN_SEARCH_APIS,
    capture_from_request,
    cookies_to_header,
    maybe_auto_sync_cookie,
    wait_until_search_ready,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROFILE = PROJECT_ROOT / ".douyin_chrome_profile"


def resolve_chrome_profile() -> Path:
    custom = os.getenv("CHROME_USER_DATA", "").strip()
    if custom:
        return Path(custom)
    return DEFAULT_PROFILE


def _launch_persistent_context(playwright: Playwright, profile_dir: Path, *, headless: bool):
    profile_dir.mkdir(parents=True, exist_ok=True)
    launch_kwargs = dict(
        user_data_dir=str(profile_dir),
        headless=headless,
        args=["--disable-blink-features=AutomationControlled"],
        viewport={"width": 1536, "height": 864},
        ignore_default_args=["--enable-automation"],
    )
    last_err = None
    for channel in ("chrome", None):
        try:
            if channel:
                return playwright.chromium.launch_persistent_context(channel=channel, **launch_kwargs)
            return playwright.chromium.launch_persistent_context(**launch_kwargs)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"无法启动 Chrome: {last_err}")


def _extract_aweme_list(data: dict) -> list:
    items = data.get("data") or data.get("aweme_list") or []
    aweme_list = []
    for item in items:
        if not isinstance(item, dict):
            continue
        aweme = item.get("aweme_info")
        if not aweme and item.get("aweme_id"):
            aweme = item
        if aweme and aweme.get("aweme_id"):
            aweme_list.append(aweme)
    return aweme_list


def fetch_search_results_sync(
    query: str,
    require_num: int = 20,
    headless: bool = False,
    profile_dir: Path = None,
    verify_wait_sec: int = DEFAULT_VERIFY_WAIT_SEC,
) -> list:
    profile_dir = profile_dir or resolve_chrome_profile()

    collected = []
    seen_ids = set()
    captured_token = {"msToken": ""}

    def on_response(response):
        if len(collected) >= require_num:
            return
        if not any(api in response.url for api in DOUYIN_SEARCH_APIS):
            return
        capture_from_request(response.request, captured_token)
        try:
            data = response.json()
        except Exception:
            return
        for aweme in _extract_aweme_list(data):
            aweme_id = aweme.get("aweme_id")
            if not aweme_id or aweme_id in seen_ids:
                continue
            seen_ids.add(aweme_id)
            collected.append(aweme)
            if len(collected) >= require_num:
                break

    search_url = f"https://www.douyin.com/search/{quote(query)}?type=general"

    with sync_playwright() as p:
        context = _launch_persistent_context(p, profile_dir, headless=headless)
        page = context.pages[0] if context.pages else context.new_page()
        page.on("response", on_response)
        try:
            page.goto(search_url, wait_until="domcontentloaded", timeout=60000)

            wait_until_search_ready(
                page,
                headless=headless,
                collected_count=lambda: len(collected),
                require_num=min(require_num, max(5, require_num // 4)),
                wait_sec=verify_wait_sec if not headless else min(verify_wait_sec, 45),
            )

            max_scroll = max(10, require_num // 3 + 4)
            stall_rounds = 0
            prev_count = len(collected)
            for i in range(max_scroll):
                if len(collected) >= require_num:
                    break
                page.mouse.wheel(0, 2600)
                wait_ms = 1200 if i < 4 else 1600
                page.wait_for_timeout(wait_ms)
                if len(collected) == prev_count:
                    stall_rounds += 1
                    if stall_rounds >= 3:
                        break
                else:
                    stall_rounds = 0
                    prev_count = len(collected)

            if not captured_token["msToken"]:
                for item in context.cookies():
                    if item.get("name") == "msToken":
                        captured_token["msToken"] = item.get("value", "")
                        break

            maybe_auto_sync_cookie(context, captured_token["msToken"])
        finally:
            try:
                page.remove_listener("response", on_response)
            except Exception:
                pass
            context.close()

    return collected[:require_num]
