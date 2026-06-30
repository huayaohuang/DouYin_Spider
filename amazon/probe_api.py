"""探测 Amazon 搜索页内部 API（Playwright 网络拦截）。"""
import json
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from amazon.api_capture import SearchApiSniffer
from amazon.browser_session import launch_browser_context, resolve_chrome_profile, resolve_marketplace


def main():
    query = sys.argv[1] if len(sys.argv) > 1 else "usb cable"
    marketplace = resolve_marketplace()
    profile = resolve_chrome_profile()

    sniffer = SearchApiSniffer()
    url = f"https://{marketplace}/s?k={quote(query)}"

    with sync_playwright() as p:
        ctx = launch_browser_context(p, headless=True, profile_dir=profile)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        sniffer.attach(page)
        page.goto(url, wait_until="networkidle", timeout=90000)
        page.wait_for_timeout(3000)
        ctx.close()

    out_dir = ROOT / "Amazon" / "api_probe"
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = sniffer.summary()
    summary_path = out_dir / f"probe_{query.replace(' ', '_')[:30]}.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"捕获 {len(sniffer.events)} 个候选 API 响应")
    for e in summary.get("endpoints", [])[:10]:
        print(f"  {e['method']} {e['url'][:100]} -> {e['status']} products={e.get('parsed_count', 0)}")
    print(f"解析商品: {summary.get('total_parsed', 0)} 条")
    print(f"报告: {summary_path}")


if __name__ == "__main__":
    main()
