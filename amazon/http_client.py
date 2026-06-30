"""Amazon HTTPS 请求客户端（不启动浏览器）。"""
from __future__ import annotations

import os
import time
from typing import Optional, Tuple

import requests
from requests.exceptions import ProxyError, RequestException

from amazon.browser_session import resolve_marketplace
from amazon.constants import PROJECT_ROOT
from amazon.cookie_loader import resolve_amazon_cookie_header

try:
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
except Exception:
    pass

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
    # 不声明 br，避免未安装 brotli 时响应无法解压导致解析为空
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Cache-Control": "max-age=0",
}


def _session_trust_env() -> bool:
    if os.getenv("AMAZON_BYPASS_PROXY", "").strip().lower() in ("1", "true", "yes"):
        return False
    if os.getenv("AMAZON_USE_SYSTEM_PROXY", "").strip().lower() in ("1", "true", "yes"):
        return True
    # 默认走系统代理（国内访问 Amazon 常需代理）；代理不可用时由 fetch 重试直连
    return True


def build_session() -> requests.Session:
    session = requests.Session()
    session.trust_env = _session_trust_env()
    session.headers.update(DEFAULT_HEADERS)
    cookie = resolve_amazon_cookie_header()
    if cookie:
        session.headers["Cookie"] = cookie
    proxy = os.getenv("AMAZON_PROXY", "").strip()
    if proxy:
        session.proxies.update({"http": proxy, "https": proxy})
    return session


def _decode_response(resp: requests.Response) -> str:
    if not resp.content:
        return ""
    encoding = resp.encoding or resp.apparent_encoding or "utf-8"
    try:
        return resp.content.decode(encoding, errors="replace")
    except Exception:
        return resp.text or ""


def fetch_html(
    url: str,
    *,
    session: Optional[requests.Session] = None,
    timeout: float = 45.0,
    retries: int = 2,
    delay_sec: float = 1.0,
) -> Tuple[int, str]:
    """GET 页面 HTML，返回 (status_code, text)。"""
    sess = session or build_session()
    last_exc: Optional[Exception] = None
    tried_no_proxy = False

    for attempt in range(retries + 1):
        try:
            resp = sess.get(url, timeout=timeout, allow_redirects=True)
            html = _decode_response(resp)
            if resp.status_code == 200 and html and "<html" not in html.lower()[:500]:
                # 疑似压缩/编码异常，重试一次
                if attempt < retries:
                    time.sleep(delay_sec)
                    continue
            return resp.status_code, html
        except ProxyError as exc:
            last_exc = exc
            if not tried_no_proxy and sess.trust_env:
                sess.trust_env = False
                sess.proxies.clear()
                tried_no_proxy = True
                continue
        except RequestException as exc:
            last_exc = exc
        if attempt < retries:
            time.sleep(delay_sec * (attempt + 1))
    raise last_exc or RuntimeError("request failed")


def probe_https(marketplace: Optional[str] = None) -> dict:
    """轻量连通探测，供 Dashboard 健康检查使用。"""
    marketplace = marketplace or resolve_marketplace()
    url = f"https://{marketplace}/"
    try:
        status, html = fetch_html(url, timeout=20, retries=1)
        ok = status == 200 and len(html) > 500
        blocked = "robot check" in html.lower() or "captcha" in html.lower()
        has_cookie = bool(resolve_amazon_cookie_header())
        detail = f"HTTP {status}"
        if blocked:
            detail += " · 疑似反爬"
        elif not has_cookie:
            detail += " · 无 Cookie"
        return {
            "ok": ok and not blocked,
            "status_code": status,
            "blocked": blocked,
            "has_cookie": has_cookie,
            "detail": detail,
        }
    except ProxyError:
        return {
            "ok": False,
            "status_code": 0,
            "blocked": False,
            "detail": "代理不可用(127.0.0.1:7890?)；设 AMAZON_BYPASS_PROXY=1 或启动代理",
        }
    except Exception as exc:
        return {"ok": False, "status_code": 0, "blocked": False, "detail": str(exc)[:120]}
