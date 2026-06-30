"""Dashboard 调用 Amazon 爬虫（子进程）。"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKER = PROJECT_ROOT / "amazon" / "crawl_worker.py"

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _worker_env() -> dict:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text or "")


def _run_worker(cmd: list, timeout: int = 900, *, query: str = "") -> Tuple[dict, str]:
    env = _worker_env()
    query_file = ""
    if query:
        env["AMAZON_CRAWL_QUERY"] = query
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(query)
            query_file = f.name
        if "--query-file" not in cmd:
            cmd = cmd + ["--query-file", query_file]

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
    finally:
        if query_file:
            try:
                Path(query_file).unlink(missing_ok=True)
            except Exception:
                pass

    output = _strip_ansi((proc.stdout or "") + (proc.stderr or ""))
    report = {"ok": False, "count": 0}
    if proc.stdout:
        for line in reversed(proc.stdout.strip().splitlines()):
            line = line.strip()
            if line.startswith("{"):
                try:
                    report = json.loads(line)
                    break
                except json.JSONDecodeError:
                    continue
        else:
            report["error"] = "无法解析爬虫输出"
    if proc.returncode != 0 and not report.get("ok"):
        report["returncode"] = proc.returncode
    return report, output


def run_amazon_search(
    query: str,
    require_num: int = 20,
    headless: bool = False,
    excel_name: str = "",
    marketplace: str = "",
    fetch_mode: str = "auto",
    timeout: int = 900,
) -> Tuple[dict, str]:
    cmd = [
        sys.executable,
        str(WORKER),
        "search",
        "--query",
        query,
        "--num",
        str(require_num),
        "--headless",
        "1" if headless else "0",
        "--fetch-mode",
        fetch_mode,
    ]
    if excel_name:
        cmd.extend(["--excel-name", excel_name])
    if marketplace:
        cmd.extend(["--marketplace", marketplace])
    report, output = _run_worker(cmd, timeout=timeout, query=query)
    report.setdefault("query", query)
    return report, output


def run_amazon_detail(
    asins: list,
    headless: bool = False,
    excel_name: str = "",
    fetch_mode: str = "auto",
    timeout: int = 1200,
) -> Tuple[dict, str]:
    cmd = [
        sys.executable,
        str(WORKER),
        "detail",
        "--asins",
        ",".join(asins),
        "--headless",
        "1" if headless else "0",
        "--fetch-mode",
        fetch_mode,
    ]
    if excel_name:
        cmd.extend(["--excel-name", excel_name])
    return _run_worker(cmd, timeout=timeout)


def run_amazon_bulk(
    batch_name: str,
    keywords: list,
    require_num_per_keyword: int = 30,
    delay_between_keywords_sec: float = 45.0,
    headless: bool = False,
    resume: bool = True,
    marketplace: str = "www.amazon.com",
    fetch_mode: str = "http",
    timeout: int = 7200,
) -> Tuple[dict, str]:
    """子进程执行 bulk（写临时 YAML）。"""
    import yaml

    payload = {
        "batch_name": batch_name,
        "keywords": keywords,
        "marketplace": marketplace,
        "headless": "1" if headless else "0",
        "fetch_mode": fetch_mode,
        "require_num_per_keyword": require_num_per_keyword,
        "delay_between_keywords_sec": delay_between_keywords_sec,
        "resume": resume,
        "merge_master_jsonl": True,
    }
    run_script = PROJECT_ROOT / "amazon" / "run.py"
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as f:
        yaml.safe_dump(payload, f, allow_unicode=True)
        cfg_path = f.name
    cmd = [sys.executable, str(run_script), "bulk", "--config", cfg_path]
    try:
        return _run_worker(cmd, timeout=timeout)
    finally:
        try:
            Path(cfg_path).unlink(missing_ok=True)
        except Exception:
            pass


def run_amazon_large_crawl(
    target_total: int,
    keywords: list,
    batch_name: str = "",
    marketplace: str = "www.amazon.com",
    fetch_mode: str = "http",
    auto_expand: bool = True,
    timeout: int = 0,
) -> Tuple[dict, str]:
    """子进程大规模采集（断点续爬 + ASIN 去重）。"""
    if timeout <= 0:
        timeout = max(7200, int(target_total) * 4)
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "amazon" / "large_crawl_worker.py"),
        "--target",
        str(int(target_total)),
        "--keywords",
        ",".join(keywords),
        "--fetch-mode",
        fetch_mode,
    ]
    if batch_name:
        cmd.extend(["--batch", batch_name])
    if marketplace:
        cmd.extend(["--marketplace", marketplace])
    if not auto_expand:
        cmd.append("--no-expand")
    return _run_worker(cmd, timeout=timeout)
