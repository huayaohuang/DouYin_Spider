"""子进程调用 Scrapy / 分析脚本。"""
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _base_env() -> dict:
    from utils.console_utf8 import patch_subprocess_env

    env = patch_subprocess_env(os.environ.copy())
    root = str(PROJECT_ROOT)
    pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = root if not pythonpath else f"{root}{os.pathsep}{pythonpath}"
    return env


def run_command(cmd: list, cwd: Path = None) -> tuple[int, str]:
    cwd = cwd or PROJECT_ROOT
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=_base_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, output


def run_scrapy_crawl(spider: str, args: dict) -> tuple[int, str]:
    """同步爬取（无进度反馈，供脚本调用）。"""
    cmd = [sys.executable, str(PROJECT_ROOT / "run_scrapy.py"), "crawl", spider]
    for key, value in args.items():
        if value is None or value == "":
            continue
        cmd.extend(["-a", f"{key}={value}"])
    return run_command(cmd)


def run_report(excel_path: str = "", track: str = "", days: int = 0) -> tuple[int, str]:
    cmd = [sys.executable, str(PROJECT_ROOT / "scripts" / "generate_report.py")]
    if excel_path:
        cmd.extend(["--excel", excel_path])
    elif track:
        cmd.extend(["--track", track])
        if days:
            cmd.extend(["--days", str(days)])
    return run_command(cmd)


def run_compare(names: list, skip_individual: bool = False) -> tuple[int, str]:
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "compare_brands.py"),
        *names,
    ]
    if skip_individual:
        cmd.append("--skip-individual")
    return run_command(cmd)
