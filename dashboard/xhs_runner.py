"""Dashboard 调用小红书爬虫（子进程，避免 Playwright 与 Streamlit 冲突）。"""
import json
import subprocess
import sys
from pathlib import Path
from typing import Tuple

from dashboard.progress import TaskProgress, run_subprocess_with_progress

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKER = PROJECT_ROOT / "xhs" / "crawl_worker.py"


def _build_xhs_cmd(
    query: str,
    require_num: int,
    sort: str,
    headless: bool,
    excel_name: str,
) -> list:
    cmd = [
        sys.executable,
        str(WORKER),
        "--query",
        query,
        "--num",
        str(require_num),
        "--sort",
        sort,
        "--headless",
        "1" if headless else "0",
    ]
    if excel_name:
        cmd.extend(["--excel-name", excel_name])
    return cmd


def run_xhs_search_streaming(
    query: str,
    require_num: int,
    sort: str,
    headless: bool,
    excel_name: str,
    tracker: TaskProgress,
) -> Tuple[dict, str]:
    cmd = _build_xhs_cmd(query, require_num, sort, headless, excel_name)
    tracker.total = require_num
    tracker.set_phase(0.05, "启动 Chrome 搜索小红书…")
    code, output = run_subprocess_with_progress(cmd, tracker, mode="scrapy")
    report = {"ok": False, "query": query, "count": 0}
    for line in reversed(output.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                report = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    if code != 0 and not report.get("ok"):
        report["returncode"] = code
    return report, output


def run_xhs_search(
    query: str,
    require_num: int = 20,
    sort: str = "general",
    headless: bool = False,
    excel_name: str = "",
    timeout: int = 600,
) -> Tuple[dict, str]:
    """
    运行小红书搜索爬取。
    返回 (report_dict, log_output)。
    """
    cmd = _build_xhs_cmd(query, require_num, sort, headless, excel_name)

    proc = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    report = {"ok": False, "query": query, "count": 0}
    if proc.stdout:
        try:
            report = json.loads(proc.stdout.strip().splitlines()[-1])
        except json.JSONDecodeError:
            report["error"] = "无法解析爬虫输出"
    if proc.returncode != 0 and not report.get("ok"):
        report["returncode"] = proc.returncode
    return report, output
