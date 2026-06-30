# -*- coding: utf-8 -*-
"""爬虫吞吐量基准测试（仅元数据，不下载媒体）。"""
import re
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUN = PROJECT_ROOT / "run_scrapy.py"


def run_crawl(spider: str, args: dict, timeout: int = 600) -> dict:
    cmd = [sys.executable, str(RUN), "crawl", spider]
    for k, v in args.items():
        cmd.extend(["-a", f"{k}={v}"])

    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    elapsed = time.perf_counter() - t0
    out = (proc.stdout or "") + (proc.stderr or "")

    items = 0
    m = re.search(r"'item_scraped_count': (\d+)", out)
    if m:
        items = int(m.group(1))
    m2 = re.search(r"items_per_minute': ([\d.]+)", out)
    ipm = float(m2.group(1)) if m2 else (items / elapsed * 60 if elapsed else 0)

    blocked = len(re.findall(r"\[风控\]", out))
    return {
        "ok": proc.returncode == 0 and items > 0,
        "items": items,
        "elapsed_s": round(elapsed, 1),
        "items_per_min": round(ipm, 1),
        "blocked_logs": blocked,
        "returncode": proc.returncode,
    }


def main():
    print("=" * 60)
    print("DouYin Spider 吞吐量测试（save_choice=excel，无媒体下载）")
    print("=" * 60)

    cases = [
        ("search", {"query": "美食", "require_num": 30, "sort_type": "1", "save_choice": "excel", "excel_name": "bench_search_30"}),
        ("search", {"query": "美食", "require_num": 50, "sort_type": "1", "save_choice": "excel", "excel_name": "bench_search_50"}),
        ("user_search", {"query": "美食博主", "require_num": 20, "save_choice": "excel", "excel_name": "bench_users_20"}),
        ("user_search", {"query": "美食博主", "require_num": 50, "save_choice": "excel", "excel_name": "bench_users_50"}),
    ]

    results = []
    for spider, args in cases:
        label = f"{spider} require_num={args['require_num']}"
        print(f"\n>>> 运行 {label} ...")
        try:
            r = run_crawl(spider, args)
            results.append((label, r))
            status = "OK" if r["ok"] else "FAIL"
            print(
                f"    [{status}] {r['items']} 条 | {r['elapsed_s']}s | "
                f"{r['items_per_min']} 条/分钟 | 风控日志 {r['blocked_logs']} 条"
            )
        except subprocess.TimeoutExpired:
            print("    [TIMEOUT]")
            results.append((label, {"ok": False, "items": 0}))

    print("\n" + "=" * 60)
    print("汇总与容量估算")
    print("=" * 60)

    search_rates = [r["items_per_min"] for lbl, r in results if "search require" in lbl and r.get("ok")]
    user_rates = [r["items_per_min"] for lbl, r in results if "user_search" in lbl and r.get("ok")]

    if search_rates:
        avg = sum(search_rates) / len(search_rates)
        print(f"作品搜索(search) 平均吞吐: ~{avg:.0f} 条/分钟（单 Cookie、当前限速配置）")
        print(f"  - 1 小时理论上限: ~{avg * 60:,.0f} 条（未计风控）")
        print(f"  - 8 小时连续: ~{avg * 60 * 8:,.0f} 条（实际会因 2483/验证码大幅下降）")

    if user_rates:
        avg = sum(user_rates) / len(user_rates)
        print(f"达人搜索(user_search) 平均吞吐: ~{avg:.0f} 条/分钟")
        print(f"  - 1 小时理论上限: ~{avg * 60:,.0f} 人")

    print("\n瓶颈说明:")
    print("  1. save_choice=all 会下载视频/图集，吞吐可下降 5~20 倍")
    print("  2. comment_num>0 每条作品额外 1+ 次 API")
    print("  3. 单 Cookie 高频易触发 2483 / verify_check，实际日采集建议保守")
    print("  4. 代码无 require_num 硬上限，但抖音 API 分页与风控是真实上限")

    # sqlite size
    db = PROJECT_ROOT / "datas" / "douyin.db"
    if db.exists():
        print(f"\n当前 SQLite: {db.stat().st_size / 1024 / 1024:.2f} MB")


if __name__ == "__main__":
    main()
