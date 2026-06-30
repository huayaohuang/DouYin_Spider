"""Dashboard 批量爬取 — 流式日志 + 进度。"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, Tuple, Union

import yaml

from dashboard.progress import TaskProgress, run_subprocess_with_progress

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_bulk_with_progress(
    cfg: Union[dict, str, Path],
    tracker: TaskProgress,
) -> Tuple[int, str, dict]:
    """
    运行 run_douyin_bulk.py，流式更新 tracker。
    返回 (exit_code, output, report_dict)。
    """
    if isinstance(cfg, (str, Path)):
        cfg_path = Path(cfg)
        if not cfg_path.is_absolute():
            cfg_path = PROJECT_ROOT / cfg_path
    else:
        fd, tmp = tempfile.mkstemp(suffix=".yaml", prefix="douyin_bulk_")
        import os

        with os.fdopen(fd, "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, allow_unicode=True)
        cfg_path = Path(tmp)

    target = 1000
    if isinstance(cfg, dict):
        target = int(cfg.get("target_total", 1000))
    else:
        try:
            with open(cfg_path, encoding="utf-8") as f:
                target = int((yaml.safe_load(f) or {}).get("target_total", 1000))
        except Exception:
            pass

    tracker.total = target
    tracker.state["bulk_target"] = target

    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "run_douyin_bulk.py"),
        "--config",
        str(cfg_path),
    ]
    code, output = run_subprocess_with_progress(cmd, tracker, mode="bulk")

    report: dict = {}
    batch_name = ""
    if isinstance(cfg, dict):
        batch_name = cfg.get("batch_name", "")
    if not batch_name and cfg_path.exists():
        try:
            with open(cfg_path, encoding="utf-8") as f:
                batch_name = (yaml.safe_load(f) or {}).get("batch_name", "")
        except Exception:
            pass

    if batch_name:
        rp = PROJECT_ROOT / "datas" / "douyin_bulk_runs" / batch_name / "batch_report.json"
        wm = PROJECT_ROOT / "datas" / "douyin_bulk_runs" / batch_name / "works_master.jsonl"
        if rp.exists():
            try:
                report = json.loads(rp.read_text(encoding="utf-8"))
            except Exception:
                pass
        if wm.exists():
            report["works_master"] = str(wm)

    return code, output, report
