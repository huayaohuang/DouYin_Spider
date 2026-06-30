"""自动打开浏览器搜索，抓取 Cookie + msToken 并写入 .env。"""
import argparse
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "douyin_scrapy"))

from dotenv import load_dotenv

from douyin_scrapy.captcha_helper import (
    DEFAULT_VERIFY_WAIT_SEC,
    DOUYIN_SEARCH_APIS,
    capture_from_request,
    cookies_to_header,
    export_cookies_to_env,
    print_verification_banner,
    wait_until_search_ready,
)
from douyin_scrapy.response_util import validate_cookie_fields
from utils.dy_util import normalize_cookie_str, trans_cookies

PROFILE_DIR = ROOT / ".douyin_chrome_profile"


def sync_search_cookie(
    query: str,
    headless: bool = False,
    verify_wait_sec: int = DEFAULT_VERIFY_WAIT_SEC,
) -> str:
    PROFILE_DIR.mkdir(exist_ok=True)
    captured = {"cookie_str": "", "msToken": ""}
    api_hit = {"count": 0}

    print(f"正在打开浏览器并搜索「{query}」...")
    if not headless:
        print_verification_banner(wait_sec=verify_wait_sec)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            channel="chrome",
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
            viewport={"width": 1536, "height": 864},
        )
        page = context.pages[0] if context.pages else context.new_page()

        def on_request(req):
            capture_from_request(req, captured)
            if any(api in req.url for api in DOUYIN_SEARCH_APIS):
                api_hit["count"] += 1

        page.on("request", on_request)

        search_url = f"https://www.douyin.com/search/{quote(query)}?type=general"
        try:
            with page.expect_response(
                lambda resp: any(api in resp.url for api in DOUYIN_SEARCH_APIS),
                timeout=45000,
            ) as resp_info:
                page.goto(search_url, wait_until="domcontentloaded", timeout=60000)
            response = resp_info.value
            capture_from_request(response.request, captured)
            api_hit["count"] += 1
        except Exception:
            page.goto(search_url, wait_until="domcontentloaded", timeout=60000)

        ready = wait_until_search_ready(
            page,
            headless=headless,
            collected_count=lambda: 1 if captured["cookie_str"] and captured["msToken"] else api_hit["count"],
            require_num=1,
            wait_sec=verify_wait_sec,
            on_status=lambda msg: print(f"  {msg}"),
        )

        if not captured["cookie_str"]:
            captured["cookie_str"] = cookies_to_header(context)

        if not captured["msToken"]:
            for item in context.cookies():
                if item["name"] == "msToken":
                    captured["msToken"] = item["value"]
                    break

        context.close()

    if not captured["cookie_str"]:
        raise RuntimeError("未捕获到 Cookie。请确认已在浏览器登录 www.douyin.com")

    if not captured["msToken"]:
        raise RuntimeError(
            "未捕获到 msToken。请在弹出窗口中完成登录/验证码，"
            "并确认搜索页已加载出视频列表后重试。"
        )

    if not ready:
        print("警告: 等待超时，仍将尝试写入已捕获的 Cookie…")

    cookie_str = normalize_cookie_str(captured["cookie_str"], captured["msToken"])
    cookie_dict = trans_cookies(cookie_str)

    print(f"\n捕获字段数: {len(cookie_dict)}")
    for key in ("sessionid", "s_v_web_id", "msToken", "ttwid"):
        print(f"  {key}: {'有' if key in cookie_dict else '缺'}")
    for warning in validate_cookie_fields(cookie_dict):
        print(f"  WARN: {warning}")

    env_path = ROOT / ".env"
    load_dotenv(env_path)
    export_cookies_to_env(cookie_str, captured["msToken"], env_path)
    print(f"\n已写入: {env_path}")
    return cookie_str


def run_search_test(query: str):
    print(f"\n正在测试搜索爬取: query={query}")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "run_scrapy.py"),
            "crawl",
            "search",
            "-a",
            f"query={query}",
            "-a",
            "require_num=5",
            "-a",
            "save_choice=excel",
        ],
        cwd=str(ROOT),
    )
    if proc.returncode != 0:
        raise RuntimeError("搜索测试未通过，请查看上方日志")
    print("搜索测试完成。")


def main():
    parser = argparse.ArgumentParser(description="自动同步抖音搜索 Cookie 到 .env")
    parser.add_argument("--query", default="美食", help="用于触发搜索 API 的关键词")
    parser.add_argument("--headless", action="store_true", help="无界面模式（不建议）")
    parser.add_argument(
        "--wait-sec",
        type=int,
        default=DEFAULT_VERIFY_WAIT_SEC,
        help=f"等待人机验证的最长时间（默认 {DEFAULT_VERIFY_WAIT_SEC}s）",
    )
    parser.add_argument("--test", action="store_true", help="写入 .env 后立即跑一次 search 爬虫")
    args = parser.parse_args()

    sync_search_cookie(args.query, headless=args.headless, verify_wait_sec=args.wait_sec)
    if args.test:
        run_search_test(args.query)


if __name__ == "__main__":
    main()
