"""Amazon 反爬检测、结构化记录与退避策略。"""
from __future__ import annotations

import json
import random
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from utils.crawl_issue_log import log_captcha, log_crawl_issue

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ANTIBOT_LOG_PATH = PROJECT_ROOT / "datas" / "amazon_antibot.jsonl"
ANTIBOT_REF_PATH = PROJECT_ROOT / "config" / "amazon_antibot.yaml"

_lock = threading.Lock()


@dataclass
class AntiBotEvent:
    code: str
    severity: str  # info | warn | error
    message: str
    keyword: str = ""
    url: str = ""
    headless: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["ts"] = datetime.now().isoformat(timespec="seconds")
        return d


def load_antibot_reference() -> List[dict]:
    if not ANTIBOT_REF_PATH.exists():
        return []
    try:
        import yaml

        with open(ANTIBOT_REF_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return list(data.get("issues") or [])
    except Exception:
        return []


def summarize_antibot_reference() -> str:
    lines = ["=== Amazon 常见反爬问题 ==="]
    for item in load_antibot_reference():
        lines.append(f"\n[{item.get('code')}] {item.get('name')}")
        lines.append(f"  现象: {', '.join(item.get('symptoms') or [])}")
        lines.append(f"  触发: {item.get('trigger', '')}")
        lines.append(f"  应对: {item.get('mitigation', '')}")
    return "\n".join(lines)


def record_antibot_event(event: AntiBotEvent) -> None:
    """写入 datas/amazon_antibot.jsonl + crawl_issues.log。"""
    ANTIBOT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = event.to_dict()
    with _lock:
        with open(ANTIBOT_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")

    if event.code in ("robot_check", "captcha"):
        log_captcha("amazon", "bulk", event.message, keyword=event.keyword, url=event.url[:80])
    else:
        log_crawl_issue(
            "amazon",
            "bulk",
            event.severity,
            event.code,
            event.message,
            keyword=event.keyword,
            url=event.url[:80] if event.url else "",
            **event.extra,
        )


def read_recent_antibot_events(limit: int = 50) -> List[dict]:
    if not ANTIBOT_LOG_PATH.exists():
        return []
    lines = ANTIBOT_LOG_PATH.read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines[-limit:]:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def antibot_stats(limit: int = 500) -> Dict[str, int]:
    events = read_recent_antibot_events(limit)
    stats: Dict[str, int] = {}
    for e in events:
        code = e.get("code", "unknown")
        stats[code] = stats.get(code, 0) + 1
    return stats


def backoff_seconds(consecutive_blocks: int, base: float = 30.0, cap: float = 600.0) -> float:
    """指数退避 + 抖动。"""
    if consecutive_blocks <= 0:
        return 0.0
    sec = min(cap, base * (2 ** (consecutive_blocks - 1)))
    return sec + random.uniform(0, min(15.0, sec * 0.2))


def detect_page_antibot(page, *, keyword: str = "", headless: bool = False) -> Optional[AntiBotEvent]:
    """检测当前页面是否触发反爬。"""
    try:
        state = page.evaluate(
            """() => {
                const text = (document.body && document.body.innerText) || '';
                const lower = text.toLowerCase();
                const captcha = !!document.querySelector(
                    'form[action*="validateCaptcha"], #captchacharacters, img[src*="captcha"]'
                );
                const robot = lower.includes('robot check') ||
                    lower.includes('enter the characters') ||
                    lower.includes('type the characters');
                const signin = lower.includes('sign in') &&
                    (lower.includes('email') || lower.includes('password'));
                const unavailable = lower.includes('service unavailable') ||
                    lower.includes('503 -') ||
                    lower.includes('too many requests');
                const title = (document.title || '').toLowerCase();
                const sorry = title.includes('something went wrong') ||
                    (lower.includes('sorry') && lower.includes('something went wrong'));
                const cards = document.querySelectorAll(
                    'div[data-component-type="s-search-result"][data-asin]:not([data-asin=""])'
                ).length;
                const softBlock = (text.length > 500 && cards === 0 &&
                    (lower.includes('amazon') || lower.includes('search'))) || sorry;
                return {
                    captcha, robot, signin, unavailable, sorry, softBlock, cardCount: cards, title: document.title || ''
                };
            }"""
        )
    except Exception as exc:
        return AntiBotEvent(
            code="page_error",
            severity="warn",
            message=str(exc)[:120],
            keyword=keyword,
            headless=headless,
        )

    url = ""
    try:
        url = page.url
    except Exception:
        pass

    if state.get("captcha") or state.get("robot"):
        return AntiBotEvent(
            code="robot_check",
            severity="error",
            message="Robot Check / 图片验证码",
            keyword=keyword,
            url=url,
            headless=headless,
        )
    if state.get("unavailable"):
        return AntiBotEvent(
            code="rate_limit",
            severity="error",
            message="503 / Too Many Requests",
            keyword=keyword,
            url=url,
            headless=headless,
        )
    if state.get("sorry"):
        return AntiBotEvent(
            code="sorry_page",
            severity="error",
            message="Sorry! Something went wrong!（限速/软封）",
            keyword=keyword,
            url=url,
            headless=headless,
            extra={"title": state.get("title", "")},
        )
    if state.get("signin"):
        return AntiBotEvent(
            code="signin_wall",
            severity="warn",
            message="强制登录墙",
            keyword=keyword,
            url=url,
            headless=headless,
        )
    if state.get("softBlock"):
        return AntiBotEvent(
            code="soft_block",
            severity="warn",
            message="软封禁：页面无商品卡片",
            keyword=keyword,
            url=url,
            headless=headless,
            extra={"card_count": 0},
        )
    return None


def detect_html_antibot(
    html: str,
    *,
    url: str = "",
    keyword: str = "",
) -> Optional[AntiBotEvent]:
    """检测 HTTPS 响应 HTML 是否触发反爬（无需 Playwright）。"""
    if not html:
        return AntiBotEvent(
            code="empty_body",
            severity="warn",
            message="空响应体",
            keyword=keyword,
            url=url,
        )

    lower = html.lower()
    card_count = lower.count('data-component-type="s-search-result"') + lower.count("data-asin=")

    captcha = (
        "validatecaptcha" in lower
        or "captchacharacters" in lower
        or 'img src="https://images-na.ssl-images-amazon.com/captcha' in lower
    )
    robot = (
        "robot check" in lower
        or "enter the characters" in lower
        or "type the characters you see" in lower
    )
    unavailable = "service unavailable" in lower or "503 -" in lower or "too many requests" in lower
    sorry = "sorry! something went wrong" in lower or "something went wrong on our end" in lower
    signin = "sign in" in lower and ("email" in lower or "password" in lower)

    if captcha or robot:
        return AntiBotEvent(
            code="robot_check",
            severity="error",
            message="Robot Check / 验证码（HTTPS）",
            keyword=keyword,
            url=url,
        )
    if unavailable:
        return AntiBotEvent(
            code="rate_limit",
            severity="error",
            message="503 / Too Many Requests",
            keyword=keyword,
            url=url,
        )
    if sorry:
        return AntiBotEvent(
            code="sorry_page",
            severity="error",
            message="Sorry! Something went wrong!",
            keyword=keyword,
            url=url,
        )
    if signin and card_count < 3:
        return AntiBotEvent(
            code="signin_wall",
            severity="warn",
            message="强制登录墙",
            keyword=keyword,
            url=url,
        )
    if len(html) > 800 and card_count < 2 and ("amazon" in lower or "/s?" in url):
        return AntiBotEvent(
            code="soft_block",
            severity="warn",
            message="软封禁：页面无商品卡片",
            keyword=keyword,
            url=url,
            extra={"card_count": card_count},
        )
    return None


def wait_with_jitter(base_sec: float, jitter_sec: float = 0.0) -> None:
    delay = base_sec + (random.uniform(0, jitter_sec) if jitter_sec > 0 else 0)
    if delay > 0:
        time.sleep(delay)
