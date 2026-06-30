"""诊断 Amazon 搜索页 DOM（开发用）。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from amazon.dom_extract import parse_search_products_js


def main():
    profile = ROOT / ".amazon_chrome_profile"
    profile.mkdir(exist_ok=True)
    with sync_playwright() as p:
        try:
            ctx = p.chromium.launch_persistent_context(
                str(profile), channel="chrome", headless=True, locale="en-US"
            )
        except Exception:
            ctx = p.chromium.launch_persistent_context(
                str(profile), headless=True, locale="en-US"
            )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(
            "https://www.amazon.com/s?k=wireless+earbuds",
            wait_until="domcontentloaded",
            timeout=90000,
        )
        page.wait_for_timeout(8000)
        print("title:", page.title())
        print("url:", page.url)
        count = page.evaluate(
            "() => document.querySelectorAll('div[data-asin]').length"
        )
        print("data-asin divs:", count)
        raw = page.evaluate(parse_search_products_js())
        items = json.loads(raw) if raw else []
        print("parsed items:", len(items))
        if items:
            print("sample:", json.dumps(items[0], ensure_ascii=False)[:300])
        snippet = page.evaluate(
            "() => (document.body.innerText || '').slice(0, 400)"
        )
        print("snippet:", snippet.replace("\n", " ")[:300])
        ctx.close()


if __name__ == "__main__":
    main()
