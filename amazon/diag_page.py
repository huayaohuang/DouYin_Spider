"""快速诊断当前 Amazon 页面状态。"""
import json
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright
from amazon.antibot_suite import probe_page_signals
from amazon.anti_bot import detect_page_antibot
from amazon.browser_session import launch_browser_context, resolve_chrome_profile, resolve_marketplace
from amazon.dom_extract import parse_search_products_js

kw = sys.argv[1] if len(sys.argv) > 1 else "usb cable"
marketplace = resolve_marketplace()
profile = resolve_chrome_profile()

with sync_playwright() as p:
    ctx = launch_browser_context(p, headless=True, profile_dir=profile)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(f"https://{marketplace}/s?k={quote(kw)}", wait_until="domcontentloaded", timeout=90000)
    page.wait_for_timeout(3000)
    signals = probe_page_signals(page, headless=True)
    evt = detect_page_antibot(page, keyword=kw, headless=True)
    try:
        raw = page.evaluate(parse_search_products_js())
        dom_count = len(json.loads(raw)) if raw else 0
    except Exception:
        dom_count = 0
    ctx.close()

out = {
    "keyword": kw,
    "title": signals.get("title"),
    "cardCount": signals.get("cardCount"),
    "dom_parsed": dom_count,
    "antibot": evt.to_dict() if evt else None,
    "signals": signals,
}
print(json.dumps(out, ensure_ascii=False, indent=2))
