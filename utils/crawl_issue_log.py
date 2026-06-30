"""全平台爬虫问题精简日志 — 统一写入 datas/crawl_issues.log。"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ISSUE_LOG_PATH = PROJECT_ROOT / "datas" / "crawl_issues.log"

_lock = threading.Lock()

# 常见 issue code，便于检索
# shortfall      实得条数 < 目标
# empty_result   0 条
# parse_fail     单条解析失败
# api_block      API 风控 (verify_check/2483/hit_shark)
# captcha        人机验证 / Robot Check
# cookie_invalid Cookie 缺失或失效
# download_fail  媒体下载失败
# comment_fail   评论拉取失败


def _format_line(
    platform: str,
    task: str,
    level: str,
    code: str,
    message: str,
    extra: Optional[dict] = None,
) -> str:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    base = f"{ts} | {platform} | {task} | {level.upper()} | {code} | {message}"
    if extra:
        try:
            detail = json.dumps(extra, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError):
            detail = str(extra)
        if len(detail) > 200:
            detail = detail[:197] + "..."
        base = f"{base} | {detail}"
    return base


def log_crawl_issue(
    platform: str,
    task: str,
    level: str,
    code: str,
    message: str,
    **extra: Any,
) -> None:
    """追加一条精简问题日志（线程安全）。"""
    line = _format_line(platform, task, level, code, message, extra or None)
    ISSUE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        with open(ISSUE_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def log_shortfall(platform: str, task: str, require: int, got: int, **extra: Any) -> None:
    if got >= require:
        return
    log_crawl_issue(
        platform,
        task,
        "warn" if got > 0 else "error",
        "shortfall",
        f"目标{require}实得{got}",
        require=require,
        got=got,
        **extra,
    )


def log_parse_fail(platform: str, task: str, item_id: str, error: str, **extra: Any) -> None:
    log_crawl_issue(
        platform,
        task,
        "warn",
        "parse_fail",
        f"{item_id}: {error[:120]}",
        item_id=item_id,
        **extra,
    )


def log_api_block(platform: str, task: str, block_kind: str, detail: str = "", **extra: Any) -> None:
    log_crawl_issue(
        platform,
        task,
        "error",
        "api_block",
        detail or block_kind,
        block_kind=block_kind,
        **extra,
    )


def log_captcha(platform: str, task: str, detail: str = "需人工验证", **extra: Any) -> None:
    log_crawl_issue(platform, task, "warn", "captcha", detail, **extra)


def read_recent_issues(limit: int = 50) -> list[str]:
    if not ISSUE_LOG_PATH.exists():
        return []
    lines = ISSUE_LOG_PATH.read_text(encoding="utf-8").splitlines()
    return lines[-limit:]
