#!/usr/bin/env python
"""小红书爬虫 CLI。

示例:
  python xhs/run.py search -q 平价护肤 -n 30
  python xhs/run.py search -q 平价护肤 -n 30 --analyze
  python xhs/run.py search -q 平价护肤 --headless 0
  python xhs/run.py preset -n 美妆护肤 -k 0
  python xhs/run.py list-presets
"""
import argparse
import sys
from pathlib import Path

XHS_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = XHS_ROOT.parent
for p in (PROJECT_ROOT, XHS_ROOT):
    s = str(p)
    if s not in sys.path:
        sys.path.insert(0, s)


def cmd_search(args):
    from xhs.crawler import XhsSearchCrawler

    crawler = XhsSearchCrawler(headless=args.headless == "1", crawl_mode=args.crawl_mode)
    report = crawler.crawl(
        query=args.query,
        require_num=args.num,
        sort=args.sort,
        excel_name=args.excel_name or args.query,
        save_jsonl=not args.no_jsonl,
    )
    if not report.get("ok"):
        raise SystemExit(1)

    print(f"\n已保存 {report['count']} 条 → {report['excel']}")
    sources = report.get("sources") or {}
    if sources:
        print(
            f"数据来源: API={sources.get('api', 0)} "
            f"DOM={sources.get('dom', 0)} "
            f"INITIAL_STATE={sources.get('initial_state', 0)}"
        )
    dqa = report.get("dqa") or {}
    if dqa:
        print(f"质量分: {dqa.get('score')} {'✓' if dqa.get('ok') else '⚠'}")

    if args.analyze:
        _print_analysis(report["excel"], args.query)
    return 0


def cmd_preset(args):
    from xhs.crawler import XhsSearchCrawler
    from xhs.presets import get_niche_keywords, list_niches

    keywords = get_niche_keywords(args.niche)
    if not keywords:
        print(f"未找到赛道「{args.niche}」，可用:", [n["name"] for n in list_niches()])
        raise SystemExit(1)
    idx = min(args.keyword_index, len(keywords) - 1)
    query = keywords[idx]
    print(f"赛道: {args.niche} → 关键词: {query}")

    crawler = XhsSearchCrawler(headless=args.headless == "1")
    report = crawler.crawl(query=query, require_num=args.num, excel_name=f"{args.niche}_{query}")
    if not report.get("ok"):
        raise SystemExit(1)
    print(f"\n已保存 {report['count']} 条 → {report['excel']}")
    if args.analyze:
        _print_analysis(report["excel"], query)


def cmd_bulk(args):
    from pathlib import Path

    from xhs.bulk_crawler import run_xhs_bulk

    cfg = Path(args.config) if args.config else None
    report = run_xhs_bulk(
        cfg,
        batch_name=args.batch_name or None,
        target_total=args.target if args.target else None,
        headless=args.headless == "1",
        resume=not args.no_resume,
        crawl_mode=args.crawl_mode or None,
    )
    if not report.get("ok"):
        raise SystemExit(1)
    print(f"\n批量完成: {report['total_notes']} 条 → {report['master_excel']}")
    dqa = report.get("dqa") or {}
    print(f"质量分: {dqa.get('score')}  关键词完成: {report['keywords_completed']}")
    if args.analyze and report.get("master_excel"):
        _print_analysis(report["master_excel"], report.get("batch_name", ""))


def cmd_list_presets(_args):
    from xhs.presets import list_niches

    for n in list_niches():
        kws = "、".join(n["keywords"][:4])
        print(f"[{n['tier']}] {n['name']} — {kws}")


def cmd_login(_args):
    import subprocess

    script = XHS_ROOT / "scripts" / "sync_login.py"
    raise SystemExit(subprocess.call([sys.executable, str(script)]))


def _print_analysis(excel_path: str, keyword: str):
    from xhs.analysis.load_data import load_notes_from_excel
    from xhs.analysis.topic_research import analyze_xhs_topic, prepare_notes_df

    df = prepare_notes_df(load_notes_from_excel(excel_path))
    result = analyze_xhs_topic(df, keyword)
    s = result["summary"]
    print("\n=== 选题分析 ===")
    print(f"笔记数: {s['note_count']}  均赞: {s.get('avg_liked')}  均收藏: {s.get('avg_collected')}")
    print(f"收藏/赞比: {s.get('collect_like_ratio')}  爆款数: {s.get('hit_count')}")
    for i, idea in enumerate(result.get("topic_ideas") or [], 1):
        print(f"  {i}. {idea}")


def main():
    parser = argparse.ArgumentParser(description="小红书 XHS 爬虫")
    sub = parser.add_subparsers(dest="command")

    p_search = sub.add_parser("search", help="关键词搜索笔记")
    p_search.add_argument("-q", "--query", required=True, help="搜索关键词")
    p_search.add_argument("-n", "--num", type=int, default=20, help="采集条数")
    p_search.add_argument("--sort", choices=["general", "popular", "latest"], default="general")
    p_search.add_argument("--excel-name", default="", help="Excel 文件名（不含扩展名）")
    p_search.add_argument("--headless", choices=("0", "1"), default="0", help="0=可见Chrome")
    p_search.add_argument("--crawl-mode", choices=["safe", "normal", "fast"], default="normal")
    p_search.add_argument("--analyze", action="store_true", help="爬完立即分析")
    p_search.add_argument("--no-jsonl", action="store_true")
    p_search.set_defaults(func=cmd_search)

    p_preset = sub.add_parser("preset", help="按 config/topics.yaml 赛道爬取")
    p_preset.add_argument("-n", "--niche", required=True, help="赛道名，如 美妆护肤")
    p_preset.add_argument("-k", "--keyword-index", type=int, default=0, help="该赛道第几个关键词")
    p_preset.add_argument("--num", type=int, default=20)
    p_preset.add_argument("--headless", choices=("0", "1"), default="0")
    p_preset.add_argument("--analyze", action="store_true")
    p_preset.set_defaults(func=cmd_preset)

    p_list = sub.add_parser("list-presets", help="列出预设赛道")
    p_list.set_defaults(func=cmd_list_presets)

    p_login = sub.add_parser("login", help="打开 Chrome 扫码登录小红书")
    p_login.set_defaults(func=cmd_login)

    p_bulk = sub.add_parser("bulk", help="多关键词批量爬取（断点续爬）")
    p_bulk.add_argument("-c", "--config", default="config/xhs_bulk.example.yaml", help="YAML 配置")
    p_bulk.add_argument("--batch-name", default="", help="覆盖 batch_name")
    p_bulk.add_argument("--target", type=int, default=0, help="覆盖 target_total")
    p_bulk.add_argument("--headless", choices=("0", "1"), default="0")
    p_bulk.add_argument("--no-resume", action="store_true", help="忽略断点从头爬")
    p_bulk.add_argument("--crawl-mode", choices=["safe", "normal", "fast"], default="")
    p_bulk.add_argument("--analyze", action="store_true", help="完成后分析 master Excel")
    p_bulk.set_defaults(func=cmd_bulk)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        raise SystemExit(0)
    args.func(args)


if __name__ == "__main__":
    main()
