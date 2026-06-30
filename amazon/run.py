#!/usr/bin/env python

"""Amazon 爬虫 CLI — 数据输出至项目 Amazon/ 目录。



示例:

  python amazon/run.py search -q "wireless earbuds" -n 30

  python amazon/run.py detail --asins B0TEST123,B0TEST456

  python amazon/run.py analyze --excel Amazon/excel_datas/wireless_earbuds.xlsx

  python amazon/run.py list-presets

  python amazon/run.py health

"""

import argparse

import json

import sys

from pathlib import Path



AMAZON_PKG = Path(__file__).resolve().parent

PROJECT_ROOT = AMAZON_PKG.parent

for p in (PROJECT_ROOT, AMAZON_PKG):

    s = str(p)

    if s not in sys.path:

        sys.path.insert(0, s)





def cmd_search(args):

    from amazon.crawler import AmazonSearchCrawler



    crawler = AmazonSearchCrawler(

        headless=args.headless == "1",

        marketplace=args.marketplace or None,

        data_source=getattr(args, "source", "auto"),

        fetch_mode=getattr(args, "fetch_mode", "http"),

    )

    report = crawler.crawl(

        query=args.query,

        require_num=args.num,

        excel_name=args.excel_name or args.query,

        save_jsonl=not args.no_jsonl,

    )

    if not report.get("ok"):

        raise SystemExit(1)

    print(f"\n已保存 {report['count']} 条 → {report['excel']}")

    if report.get("jsonl"):

        print(f"JSONL → {report['jsonl']}")

    return 0





def cmd_detail(args):

    from amazon.crawler import AmazonDetailCrawler



    items = [x.strip() for x in args.asins.replace("\n", ",").split(",") if x.strip()]

    crawler = AmazonDetailCrawler(

        headless=args.headless == "1",

        marketplace=args.marketplace or None,

        delay_sec=args.delay,

        fetch_mode=getattr(args, "fetch_mode", "http"),

    )

    report = crawler.crawl(items, excel_name=args.excel_name, save_jsonl=not args.no_jsonl)

    if not report.get("ok"):

        raise SystemExit(1)

    print(f"\n已保存 {report['count']} 条详情 → {report['excel']}")

    return 0





def cmd_analyze(args):

    from amazon.analysis.load_data import load_products_from_excel

    from amazon.analysis.product_research import analyze_amazon_products, prepare_products_df



    path = Path(args.excel)

    if not path.exists():

        print(f"文件不存在: {path}", file=sys.stderr)

        raise SystemExit(1)

    df = prepare_products_df(load_products_from_excel(str(path)))

    result = analyze_amazon_products(df, path.stem)

    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))

    print("\n选品建议:")

    for i, tip in enumerate(result.get("insights") or [], 1):

        print(f"  {i}. {tip}")

    return 0





def cmd_list_presets(_args):

    from amazon.presets import list_niches



    for n in list_niches():

        print(f"\n[{n.get('name')}]")

        for kw in n.get("keywords") or []:

            print(f"  - {kw}")

    return 0





def cmd_health(args):

    from amazon.health import run_health_check



    result = run_health_check(include_playwright=getattr(args, "browser", False))

    for c in result["checks"]:

        mark = "OK" if c["ok"] else "FAIL"

        detail = f" — {c['detail']}" if c.get("detail") else ""

        print(f"[{mark}] {c['name']}{detail}")

    raise SystemExit(0 if result["ok"] else 1)


def cmd_bulk(args):
    from amazon.bulk_crawler import run_bulk_from_config

    path = Path(args.config)
    report = run_bulk_from_config(path)
    print(f"批量完成: {report.get('keywords_done')}/{report.get('keywords_total')} 词, "
          f"{report.get('total_products')} 商品, 反爬 {report.get('antibot_hits')} 次")
    print(f"输出目录: {report.get('run_dir')}")
    print(json.dumps(report, ensure_ascii=False))
    if not report.get("ok"):
        raise SystemExit(1)
    return 0


def cmd_antibot(args):
    from amazon.anti_bot import (
        antibot_stats,
        read_recent_antibot_events,
        summarize_antibot_reference,
    )

    print(summarize_antibot_reference())
    print("\n=== 近期反爬事件统计 ===")
    stats = antibot_stats(500)
    if stats:
        for code, cnt in sorted(stats.items(), key=lambda x: -x[1]):
            print(f"  {code}: {cnt}")
    else:
        print("  （暂无记录）")
    events = read_recent_antibot_events(args.recent)
    if events:
        print(f"\n=== 最近 {len(events)} 条 ===")
        for e in events:
            print(
                f"{e.get('ts', '')} | {e.get('code')} | {e.get('message')} | kw={e.get('keyword', '')}"
            )
    return 0


def cmd_antibot_test(args):
    from amazon.antibot_suite import run_antibot_test_suite

    print("开始 Amazon 反爬全面探测…")
    report = run_antibot_test_suite(quick=bool(args.quick))
    print(f"\n场景: {report['scenarios_passed']}/{report['scenarios_total']} 通过")
    print(f"反爬触发统计: {report.get('antibot_triggered') or '无'}")
    print("\n摘要:")
    for line in report.get("summary", []):
        print(f"  - {line}")
    print(f"\n完整报告: {report.get('report_path')}")
    return 0


def cmd_probe_api(args):
    import json
    from urllib.parse import quote

    from playwright.sync_api import sync_playwright

    from amazon.api_capture import SearchApiSniffer
    from amazon.browser_session import launch_browser_context, resolve_chrome_profile, resolve_marketplace

    query = args.query
    marketplace = resolve_marketplace()
    profile = resolve_chrome_profile()
    sniffer = SearchApiSniffer()
    url = f"https://{marketplace}/s?k={quote(query)}"

    with sync_playwright() as p:
        ctx = launch_browser_context(p, headless=args.headless == "1", profile_dir=profile)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        sniffer.attach(page)
        page.goto(url, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(4000)
        page.mouse.wheel(0, 2000)
        page.wait_for_timeout(2000)
        ctx.close()

    summary = sniffer.summary()
    out = PROJECT_ROOT / "Amazon" / "api_probe"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"probe_{query.replace(' ', '_')[:30]}.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"关键词: {query}")
    print(f"捕获 API: {len(summary.get('endpoints', []))} 个")
    for e in summary.get("endpoints", [])[:8]:
        print(f"  {e['method']} {e['url'][:90]} -> parsed={e.get('parsed_count', 0)}")
    print(f"解析商品: {summary.get('total_parsed', 0)} 条（无需 a_bogus 类签名逆向）")
    print(f"报告: {path}")
    return 0


def cmd_reverse_info(_args):
    from amazon.api_capture import explain_reverse_engineering_need

    info = explain_reverse_engineering_need()
    print(info["summary"])
    print(f"\n需要密码学逆向: {'是' if info['need_crypto_reverse'] else '否'}")
    print(f"\n推荐: {info['recommendation']}\n")
    for i, ap in enumerate(info["approaches"], 1):
        print(f"{i}. {ap['name']}（逆向难度: {ap['reverse_level']}）")
        print(f"   优点: {'; '.join(ap['pros'])}")
        print(f"   缺点: {'; '.join(ap['cons'])}")
    return 0


def cmd_login(_args):

    from playwright.sync_api import sync_playwright

    from amazon.browser_session import (
        launch_browser_context,
        resolve_chrome_profile,
        resolve_marketplace,
        resolve_proxy,
    )

    profile = resolve_chrome_profile()
    profile.mkdir(parents=True, exist_ok=True)
    marketplace = resolve_marketplace()
    url = f"https://{marketplace}/"
    proxy = resolve_proxy()

    print(f"正在打开 {url}，请在 Chrome 中登录或完成验证后关闭窗口。")
    if proxy:
        print(f"使用代理: {proxy.get('server')}")
    else:
        print("提示: 若无法打开 Amazon，请在 .env 设置 AMAZON_PROXY=http://127.0.0.1:7890 并启动代理")

    with sync_playwright() as p:
        context = launch_browser_context(p, headless=False, profile_dir=profile, proxy=proxy)
        page = context.pages[0] if context.pages else context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
        except Exception as exc:
            err = str(exc)
            print("\n自动打开页面失败（网络/代理问题），Chrome 窗口仍保持打开。")
            print("请在地址栏手动输入:", url)
            if "ERR_FAILED" in err or "ERR_CONNECTION" in err or "ERR_PROXY" in err:
                print("\n常见处理:")
                print("  1) 启动 VPN/代理软件（如 Clash 7890 端口）")
                print("  2) 在项目 .env 添加: AMAZON_PROXY=http://127.0.0.1:7890")
                print("  3) 重跑: python amazon/run.py login")
            print(f"\n错误详情: {err[:240]}")

        input("\n登录/验证完成后，回到此处按 Enter 关闭浏览器…")
        context.close()

    print(f"登录态已保存至: {profile}")
    print("导出 HTTPS Cookie: python scripts/sync_amazon_cookie.py")





def main():

    parser = argparse.ArgumentParser(description="Amazon 商品爬虫")

    sub = parser.add_subparsers(dest="command")



    p_search = sub.add_parser("search", help="关键词搜索商品")

    p_search.add_argument("-q", "--query", required=True, help="搜索关键词")

    p_search.add_argument("-n", "--num", type=int, default=20, help="采集条数")

    p_search.add_argument("--excel-name", default="", help="Excel 文件名（不含扩展名）")

    p_search.add_argument("--headless", choices=("0", "1"), default="0", help="0=可见Chrome")

    p_search.add_argument(
        "--fetch-mode",
        choices=("http", "browser", "auto"),
        default="http",
        help="采集模式: http=HTTPS请求(默认), browser=浏览器, auto=HTTP优先回退浏览器",
    )

    p_search.add_argument("--marketplace", default="", help="站点域名")

    p_search.add_argument("--no-jsonl", action="store_true")
    p_search.add_argument(
        "--source",
        choices=("auto", "dom", "api"),
        default="auto",
        help="数据源: auto=API拦截+DOM兜底, dom=仅DOM, api=仅内部API",
    )
    p_search.set_defaults(func=cmd_search)



    p_detail = sub.add_parser("detail", help="按 ASIN/URL 抓取详情")

    p_detail.add_argument("--asins", required=True, help="逗号分隔 ASIN 或商品 URL")

    p_detail.add_argument("--excel-name", default="")

    p_detail.add_argument("--headless", choices=("0", "1"), default="0")

    p_detail.add_argument(
        "--fetch-mode",
        choices=("http", "browser", "auto"),
        default="http",
        help="采集模式: http=HTTPS请求(默认)",
    )

    p_detail.add_argument("--marketplace", default="")

    p_detail.add_argument("--delay", type=float, default=2.0, help="详情页间隔秒数")

    p_detail.add_argument("--no-jsonl", action="store_true")

    p_detail.set_defaults(func=cmd_detail)



    p_analyze = sub.add_parser("analyze", help="分析已有 Excel")

    p_analyze.add_argument("--excel", required=True)

    p_analyze.set_defaults(func=cmd_analyze)



    p_presets = sub.add_parser("list-presets", help="列出预设赛道关键词")

    p_presets.set_defaults(func=cmd_list_presets)



    p_health = sub.add_parser("health", help="模块健康检查")

    p_health.add_argument(
        "--browser",
        action="store_true",
        help="额外在子进程检测 Playwright+Chrome（Dashboard 默认跳过）",
    )

    p_health.set_defaults(func=cmd_health)

    p_bulk = sub.add_parser("bulk", help="大规模批量爬取（YAML 配置）")
    p_bulk.add_argument(
        "--config",
        default="config/amazon_bulk.example.yaml",
        help="批量配置文件路径",
    )
    p_bulk.set_defaults(func=cmd_bulk)

    p_antibot = sub.add_parser("antibot", help="反爬问题参考与近期记录")
    p_antibot.add_argument("--recent", type=int, default=20, help="显示最近 N 条反爬事件")
    p_antibot.set_defaults(func=cmd_antibot)

    p_abtest = sub.add_parser("antibot-test", help="全面反爬探测（多场景压测）")
    p_abtest.add_argument("--quick", action="store_true", help="快速模式（少场景、短翻页）")
    p_abtest.set_defaults(func=cmd_antibot_test)

    p_probe = sub.add_parser("probe-api", help="探测搜索页内部 API（无需密码学逆向）")
    p_probe.add_argument("-q", "--query", default="usb cable")
    p_probe.add_argument("--headless", choices=("0", "1"), default="1")
    p_probe.set_defaults(func=cmd_probe_api)

    p_rev = sub.add_parser("reverse-info", help="说明是否需要逆向及技术路线对比")
    p_rev.set_defaults(func=cmd_reverse_info)

    p_login = sub.add_parser("login", help="打开 Chrome 登录 Amazon")

    p_login.set_defaults(func=cmd_login)



    args = parser.parse_args()

    if not args.command:

        parser.print_help()

        raise SystemExit(0)

    args.func(args)





if __name__ == "__main__":

    main()


