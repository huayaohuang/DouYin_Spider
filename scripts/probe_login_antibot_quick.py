#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""快速版：登录 vs 未登录 对比（单次 + 频率，不含完整压测）。"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.probe_login_antibot import (
    REPORT_DIR,
    run_douyin_search,
    run_frequency_burst,
    run_xhs_search,
)
from utils.console_utf8 import configure_utf8_stdio

configure_utf8_stdio()


def main():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    runs = []

    print("抖音 未登录", flush=True)
    runs.append(run_douyin_search("旅游", 15, logged_in=False))
    print(f"  count={runs[-1].count} verify={runs[-1].verify_check}", flush=True)

    print("抖音 已登录", flush=True)
    runs.append(run_douyin_search("旅游", 15, logged_in=True))
    print(f"  count={runs[-1].count} verify={runs[-1].verify_check}", flush=True)

    print("小红书 未登录", flush=True)
    runs.append(run_xhs_search("旅游攻略", 10, logged_in=False, login_wait_sec=8))
    print(f"  count={runs[-1].count} login={runs[-1].login_required} src={runs[-1].sources}", flush=True)

    print("小红书 已登录", flush=True)
    runs.append(run_xhs_search("旅游攻略", 10, logged_in=True, login_wait_sec=8))
    print(f"  count={runs[-1].count} src={runs[-1].sources}", flush=True)

    print("抖音频率 benchmark×3 未登录", flush=True)
    b1 = run_frequency_burst("douyin", ["旅游", "美食", "露营"], logged_in=False)
    print(f"  total={b1['total_items']} first_block={b1['first_block_at_round']}", flush=True)

    print("抖音频率 benchmark×3 已登录", flush=True)
    b2 = run_frequency_burst("douyin", ["旅游", "美食", "露营"], logged_in=True)
    print(f"  total={b2['total_items']} first_block={b2['first_block_at_round']}", flush=True)

    report = {
        "probed_at": datetime.now().isoformat(timespec="seconds"),
        "runs": [r.__dict__ for r in runs],
        "bursts": [b1, b2],
    }
    out = REPORT_DIR / f"login_probe_quick_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"saved {out}", flush=True)


if __name__ == "__main__":
    main()
