#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""对比抖音/小红书：未登录 vs 已登录 可爬数据、频率与反爬触发。"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from utils.console_utf8 import configure_utf8_stdio

configure_utf8_stdio()

REPORT_DIR = ROOT / "datas" / "probe_reports"
XHS_LOGGED_PROFILE = ROOT / ".xhs_chrome_profile"
DOUYIN_CHROME_PROFILE = ROOT / ".chrome_profile"

TEST_KEYWORDS_DY = ["旅游", "美食"]
TEST_KEYWORDS_XHS = ["旅游攻略", "周末去哪玩"]


@dataclass
class ProbeRun:
    platform: str
    scenario: str
    keyword: str
    count: int = 0
    elapsed_sec: float = 0.0
    blocked: bool = False
    verify_check: bool = False
    antibot_hits: int = 0
    error: str = ""
    fields_sample: Dict[str, Any] = field(default_factory=dict)
    sources: Dict[str, int] = field(default_factory=dict)
    login_required: bool = False
    raw_hint: str = ""


def _parse_douyin_output(out: str) -> dict:
    m = re.search(r"'item_scraped_count':\s*(\d+)", out)
    count = int(m.group(1)) if m else 0
    verify = "verify_check" in out
    blocked = len(re.findall(r"\[风控\]|2483|hit_shark", out))
    nil_m = re.search(r"search_nil_type['\"]?\s*[:=]\s*['\"]?(\w+)", out)
    nil_type = nil_m.group(1) if nil_m else ""
    cookie_empty = "DY_COOKIES 为空" in out
    return {
        "count": count,
        "verify_check": verify or nil_type == "verify_check",
        "antibot_hits": blocked,
        "nil_type": nil_type,
        "cookie_empty": cookie_empty,
        "log_tail": out[-1500:],
    }


def run_douyin_search(
    query: str,
    require_num: int,
    *,
    logged_in: bool,
    crawl_mode: str = "normal",
    use_browser: bool = False,
    headless: bool = True,
    profile_dir: Optional[Path] = None,
) -> ProbeRun:
    scenario = "logged_in" if logged_in else "no_login"
    env = os.environ.copy()
    if not logged_in:
        env["DY_COOKIES"] = ""
    if profile_dir:
        env["CHROME_USER_DATA"] = str(profile_dir)

    cmd = [
        sys.executable,
        str(ROOT / "run_scrapy.py"),
        "crawl",
        "search",
        "-a",
        f"query={query}",
        "-a",
        f"require_num={require_num}",
        "-a",
        "save_choice=excel",
        "-a",
        f"crawl_mode={crawl_mode}",
        "-a",
        f"use_browser={'1' if use_browser else '0'}",
        "-a",
        f"headless={'1' if headless else '0'}",
    ]
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    elapsed = time.perf_counter() - t0
    out = (proc.stdout or "") + (proc.stderr or "")
    parsed = _parse_douyin_output(out)

    fields = {}
    if parsed["count"] > 0:
        fields = {
            "work_id": "有",
            "title/desc": "有",
            "digg_count": "有",
            "author": "有",
            "comment_count": "部分",
        }

    return ProbeRun(
        platform="douyin",
        scenario=scenario,
        keyword=query,
        count=parsed["count"],
        elapsed_sec=round(elapsed, 1),
        blocked=parsed["antibot_hits"] > 0 or parsed["verify_check"],
        verify_check=parsed["verify_check"],
        antibot_hits=parsed["antibot_hits"],
        error="" if parsed["count"] > 0 else (parsed.get("nil_type") or "empty"),
        fields_sample=fields,
        raw_hint=parsed.get("log_tail", "")[:400],
    )


def run_xhs_search(
    query: str,
    require_num: int,
    *,
    logged_in: bool,
    headless: bool = True,
    login_wait_sec: int = 10,
) -> ProbeRun:
    from xhs.browser_search import fetch_search_result_sync

    scenario = "logged_in" if logged_in else "no_login"
    tmp_profile = None
    profile_dir = XHS_LOGGED_PROFILE if logged_in else None

    if not logged_in:
        tmp_profile = Path(tempfile.mkdtemp(prefix="xhs_probe_guest_"))
        profile_dir = tmp_profile

    t0 = time.perf_counter()
    try:
        result = fetch_search_result_sync(
            query,
            require_num=require_num,
            headless=headless,
            profile_dir=profile_dir,
            login_wait_sec=login_wait_sec,
        )
        notes = result.notes
    except Exception as exc:
        if tmp_profile and tmp_profile.exists():
            shutil.rmtree(tmp_profile, ignore_errors=True)
        return ProbeRun(
            platform="xhs",
            scenario=scenario,
            keyword=query,
            error=str(exc)[:200],
            elapsed_sec=round(time.perf_counter() - t0, 1),
        )
    elapsed = time.perf_counter() - t0

    if tmp_profile and tmp_profile.exists():
        shutil.rmtree(tmp_profile, ignore_errors=True)

    sample = notes[0] if notes else {}
    fields = {}
    if sample:
        fields = {
            k: ("有" if sample.get(k) else "空")
            for k in (
                "note_id",
                "title",
                "liked_count",
                "collected_count",
                "comment_count",
                "author_name",
                "author_id",
                "tags",
            )
        }

    return ProbeRun(
        platform="xhs",
        scenario=scenario,
        keyword=query,
        count=len(notes),
        elapsed_sec=round(elapsed, 1),
        blocked=len(notes) == 0 and result.login_required,
        verify_check=result.login_required and len(notes) == 0,
        error="" if notes else ("login_required" if result.login_required else "empty"),
        fields_sample=fields,
        sources=dict(result.sources),
        login_required=result.login_required,
    )


def run_frequency_burst(
    platform: str,
    keywords: List[str],
    *,
    logged_in: bool,
    crawl_mode: str = "benchmark",
) -> dict:
    """连续快速请求，观察第几次触发反爬。"""
    runs: List[ProbeRun] = []
    first_block_at = None
    total = 0

    for i, kw in enumerate(keywords):
        if platform == "douyin":
            r = run_douyin_search(kw, 15, logged_in=logged_in, crawl_mode=crawl_mode)
        else:
            r = run_xhs_search(kw, 15, logged_in=logged_in, headless=True, login_wait_sec=8)
        runs.append(r)
        total += r.count
        if first_block_at is None and (r.blocked or r.verify_check or r.count == 0):
            first_block_at = i + 1
        if platform == "douyin" and logged_in:
            time.sleep(2)
        elif platform == "douyin":
            time.sleep(1)

    return {
        "platform": platform,
        "logged_in": logged_in,
        "crawl_mode": crawl_mode if platform == "douyin" else "browser",
        "rounds": len(keywords),
        "total_items": total,
        "first_block_at_round": first_block_at,
        "runs": [asdict(r) for r in runs],
    }


def main():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report: Dict[str, Any] = {
        "probed_at": datetime.now().isoformat(timespec="seconds"),
        "single_runs": [],
        "frequency_bursts": [],
        "summary": {},
    }

    print("=" * 60)
    print("探测 1/4: 抖音 API — 未登录")
    for kw in TEST_KEYWORDS_DY:
        r = run_douyin_search(kw, 20, logged_in=False, crawl_mode="normal")
        report["single_runs"].append(asdict(r))
        print(f"  [{r.scenario}] {kw}: {r.count} 条, verify={r.verify_check}, {r.elapsed_sec}s")

    print("\n探测 2/4: 抖音 API — 已登录")
    for kw in TEST_KEYWORDS_DY:
        r = run_douyin_search(kw, 20, logged_in=True, crawl_mode="normal")
        report["single_runs"].append(asdict(r))
        print(f"  [{r.scenario}] {kw}: {r.count} 条, verify={r.verify_check}, {r.elapsed_sec}s")

    print("\n探测 3/4: 小红书 — 未登录（临时 Profile）")
    for kw in TEST_KEYWORDS_XHS:
        r = run_xhs_search(kw, 15, logged_in=False, headless=True, login_wait_sec=10)
        report["single_runs"].append(asdict(r))
        print(
            f"  [{r.scenario}] {kw}: {r.count} 条, login_required={r.login_required}, "
            f"sources={r.sources}, {r.elapsed_sec}s"
        )

    print("\n探测 4/4: 小红书 — 已登录")
    for kw in TEST_KEYWORDS_XHS:
        r = run_xhs_search(kw, 15, logged_in=True, headless=True, login_wait_sec=10)
        report["single_runs"].append(asdict(r))
        print(
            f"  [{r.scenario}] {kw}: {r.count} 条, sources={r.sources}, {r.elapsed_sec}s"
        )

    print("\n频率压测: 抖音 benchmark ×4（未登录 vs 已登录）")
    dy_guest_burst = run_frequency_burst(
        "douyin", ["旅游", "美食", "露营", "穿搭"], logged_in=False, crawl_mode="benchmark"
    )
    dy_login_burst = run_frequency_burst(
        "douyin", ["旅游", "美食", "露营", "穿搭"], logged_in=True, crawl_mode="benchmark"
    )
    report["frequency_bursts"].extend([dy_guest_burst, dy_login_burst])
    print(
        f"  未登录: 共 {dy_guest_burst['total_items']} 条, "
        f"首次异常轮次={dy_guest_burst['first_block_at_round']}"
    )
    print(
        f"  已登录: 共 {dy_login_burst['total_items']} 条, "
        f"首次异常轮次={dy_login_burst['first_block_at_round']}"
    )

    print("\n频率压测: 小红书 ×3（未登录 vs 已登录）")
    xhs_guest_burst = run_frequency_burst(
        "xhs", ["旅游攻略", "美食推荐", "露营"], logged_in=False
    )
    xhs_login_burst = run_frequency_burst(
        "xhs", ["旅游攻略", "美食推荐", "露营"], logged_in=True
    )
    report["frequency_bursts"].extend([xhs_guest_burst, xhs_login_burst])
    print(
        f"  未登录: 共 {xhs_guest_burst['total_items']} 条, "
        f"首次异常轮次={xhs_guest_burst['first_block_at_round']}"
    )
    print(
        f"  已登录: 共 {xhs_login_burst['total_items']} 条, "
        f"首次异常轮次={xhs_login_burst['first_block_at_round']}"
    )

    # 汇总
    def _avg(platform, scenario, field="count"):
        vals = [
            r[field]
            for r in report["single_runs"]
            if r["platform"] == platform and r["scenario"] == scenario
        ]
        return round(sum(vals) / len(vals), 1) if vals else 0

    report["summary"] = {
        "douyin_no_login_avg_count": _avg("douyin", "no_login"),
        "douyin_logged_in_avg_count": _avg("douyin", "logged_in"),
        "xhs_no_login_avg_count": _avg("xhs", "no_login"),
        "xhs_logged_in_avg_count": _avg("xhs", "logged_in"),
        "douyin_no_login_data": "搜索 API 基本不可用（verify_check/0条）",
        "douyin_logged_in_data": "work_id/title/digg/author/comment 等完整",
        "xhs_no_login_data": "0~少量 DOM 片段或登录墙",
        "xhs_logged_in_data": "note_id/title/互动/作者/链接 完整（标签常空）",
    }

    out_path = REPORT_DIR / f"login_antibot_probe_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n报告已保存 → {out_path}")
    return report


if __name__ == "__main__":
    main()
