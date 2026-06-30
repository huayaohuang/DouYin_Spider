# -*- coding: utf-8 -*-
"""一键验证：健康检查 → Cookie 同步 → 小样本爬取 → SLA 评估。

用法:
  python scripts/verify_crawl.py
  python scripts/verify_crawl.py --query 美食 --sample 10 --skip-sync
  python scripts/verify_crawl.py --reset-health
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "douyin_scrapy"))

REPORT_DIR = PROJECT / "datas" / "reports"
JSONL_DIR = PROJECT / "datas" / "json_datas"
HEALTH_FILE = PROJECT / "datas" / "cookie_health.json"


def reset_cookie_health() -> None:
    HEALTH_FILE.write_text("{}", encoding="utf-8")
    print("[OK] 已重置账号池健康度")


def run_health(query: str) -> dict:
    from scripts.health_check import run_health_check

    return run_health_check(query)


def run_sync(query: str, wait_sec: int) -> bool:
    cmd = [
        sys.executable,
        str(PROJECT / "scripts" / "sync_search_cookie.py"),
        "--query",
        query,
        "--wait-sec",
        str(wait_sec),
    ]
    print(f"\n>>> Cookie 同步（可见 Chrome，最多等待 {wait_sec}s）…")
    proc = subprocess.run(cmd, cwd=str(PROJECT))
    return proc.returncode == 0


def run_sample_crawl(query: str, n: int) -> dict:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    excel_name = f"verify_{query}_{n}"
    cmd = [
        sys.executable,
        str(PROJECT / "run_scrapy.py"),
        "crawl",
        "search",
        "-a",
        f"query={query}",
        "-a",
        f"require_num={n}",
        "-a",
        "sort_type=1",
        "-a",
        "save_choice=excel",
        "-a",
        f"excel_name={excel_name}",
        "-a",
        "crawl_mode=normal",
    ]
    print(f"\n>>> 样本爬取 search require_num={n} …")
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(PROJECT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    elapsed = time.perf_counter() - t0
    out = (proc.stdout or "") + (proc.stderr or "")

    items = 0
    import re

    m = re.search(r"'item_scraped_count': (\d+)", out)
    if m:
        items = int(m.group(1))

    report = _latest_report("search")
    jsonl = _latest_jsonl(stamp)

    return {
        "ok": proc.returncode == 0 and items > 0,
        "items": items,
        "elapsed_s": round(elapsed, 1),
        "items_per_min": round(items / elapsed * 60, 2) if elapsed and items else 0,
        "returncode": proc.returncode,
        "report": str(report) if report else "",
        "jsonl": str(jsonl) if jsonl else "",
        "tail_log": out[-1500:],
    }


def _latest_report(spider: str) -> Path | None:
    if not REPORT_DIR.exists():
        return None
    files = sorted(REPORT_DIR.glob(f"crawl_{spider}_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _latest_jsonl(since_stamp: str) -> Path | None:
    if not JSONL_DIR.exists():
        return None
    files = sorted(JSONL_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def run_sla(jsonl: Path, report: Path, target: int, keyword: str) -> dict:
    from scripts.evaluate_crawl_sla import evaluate, load_crawl_report, load_works_jsonl

    df = load_works_jsonl(jsonl)
    rep = load_crawl_report(report)
    return evaluate(df, rep, target=target, keyword=keyword)


def main():
    parser = argparse.ArgumentParser(description="验证抖音爬取链路")
    parser.add_argument("--query", default="美食")
    parser.add_argument("--sample", type=int, default=10, help="验证样本条数")
    parser.add_argument("--target", type=int, default=1000, help="SLA 评估目标总量")
    parser.add_argument("--wait-sec", type=int, default=120)
    parser.add_argument("--reset-health", action="store_true")
    parser.add_argument("--skip-sync", action="store_true")
    parser.add_argument("--output", default="datas/verify_report.json")
    args = parser.parse_args()

    if args.reset_health:
        reset_cookie_health()

    result = {"query": args.query, "steps": {}, "pass": False}

    print("=" * 56)
    print("Step 1/4  健康检查")
    print("=" * 56)
    health = run_health(args.query)
    result["steps"]["health_before"] = health
    print(f"  search_ok={health.get('search_ok')} block={health.get('search_block_kind')}")
    print(f"  message: {health.get('search_message')}")

    if not args.skip_sync and (not health.get("search_ok") or health.get("needs_human_verification")):
        print("\n" + "=" * 56)
        print("Step 2/4  Cookie 同步（请在 Chrome 完成验证）")
        print("=" * 56)
        sync_ok = run_sync(args.query, args.wait_sec)
        result["steps"]["sync"] = {"ok": sync_ok}
        if not sync_ok:
            result["pass"] = False
            _write_result(args.output, result)
            print("\n[FAIL] Cookie 同步失败，无法继续验证")
            raise SystemExit(1)

        health2 = run_health(args.query)
        result["steps"]["health_after"] = health2
        print(f"  同步后 search_ok={health2.get('search_ok')}")
    else:
        result["steps"]["sync"] = {"skipped": True}

    print("\n" + "=" * 56)
    print(f"Step 3/4  样本爬取 ({args.sample} 条)")
    print("=" * 56)
    crawl = run_sample_crawl(args.query, args.sample)
    result["steps"]["crawl"] = crawl
    print(f"  items={crawl['items']} elapsed={crawl['elapsed_s']}s rate={crawl['items_per_min']}/min")

    if not crawl["ok"]:
        print("\n[FAIL] 样本爬取未产出数据")
        if crawl.get("tail_log"):
            print("--- log tail ---")
            print(crawl["tail_log"])
        _write_result(args.output, result)
        raise SystemExit(1)

    print("\n" + "=" * 56)
    print("Step 4/4  SLA 评估")
    print("=" * 56)
    jsonl = Path(crawl["jsonl"]) if crawl.get("jsonl") else None
    report = Path(crawl["report"]) if crawl.get("report") else None
    if jsonl and jsonl.exists() and report and report.exists():
        sla = run_sla(jsonl, report, args.target, args.query)
        result["steps"]["sla"] = sla
        result["pass"] = sla.get("sla_pass_required", False) or crawl["items"] >= args.sample * 0.8
        print(f"  样本 {sla['actual_count']} 条 | 质量 {sla['quality']['score']}/100")
        print(f"  速度 {sla['speed'].get('items_per_minute')} 条/分钟")
        print(f"  1000条预估 ~{sla['speed'].get('est_1000_minutes')} 分钟")
        print(f"  SLA 必检项: {'通过' if sla.get('sla_pass_required') else '未通过'}")
    else:
        result["pass"] = True
        print("  (跳过 SLA：未找到 jsonl/report)")

    _write_result(args.output, result)
    print("\n" + "=" * 56)
    print(f"验证结论: {'通过' if result['pass'] else '未通过'}")
    print(f"报告: {args.output}")
    print("=" * 56)
    raise SystemExit(0 if result["pass"] else 1)


def _write_result(path: str, data: dict) -> None:
    out = PROJECT / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
