"""Amazon Playwright 浏览器会话（搜索/详情共用）。"""
import os
from pathlib import Path
from typing import Optional

from playwright.sync_api import BrowserContext, Playwright

from amazon.constants import DEFAULT_PROFILE

try:
    from dotenv import load_dotenv
    from amazon.constants import PROJECT_ROOT as _ROOT

    load_dotenv(_ROOT / ".env")
except Exception:
    pass

DEFAULT_VERIFY_WAIT_SEC = 120


def resolve_chrome_profile() -> Path:
    custom = os.getenv("AMAZON_CHROME_PROFILE", "").strip() or os.getenv("CHROME_USER_DATA", "").strip()
    return Path(custom) if custom else DEFAULT_PROFILE


def resolve_marketplace() -> str:
    from amazon.constants import DEFAULT_MARKETPLACE

    return os.getenv("AMAZON_MARKETPLACE", DEFAULT_MARKETPLACE).strip() or DEFAULT_MARKETPLACE


def resolve_proxy() -> Optional[dict]:
    """Playwright 代理配置，读取 AMAZON_PROXY 或系统 HTTP(S)_PROXY。"""
    proxy_url = os.getenv("AMAZON_PROXY", "").strip()
    if not proxy_url:
        proxy_url = os.getenv("HTTPS_PROXY", "").strip() or os.getenv("HTTP_PROXY", "").strip()
    if not proxy_url:
        return None
    if "://" not in proxy_url:
        proxy_url = f"http://{proxy_url}"
    return {"server": proxy_url}


def launch_browser_context(
    p: Playwright,
    *,
    headless: bool = False,
    profile_dir: Optional[Path] = None,
    locale: str = "en-US",
    proxy: Optional[dict] = None,
) -> BrowserContext:
    profile_dir = profile_dir or resolve_chrome_profile()
    profile_dir.mkdir(parents=True, exist_ok=True)
    proxy_cfg = proxy if proxy is not None else resolve_proxy()
    kwargs = dict(
        user_data_dir=str(profile_dir),
        headless=headless,
        args=["--disable-blink-features=AutomationControlled"],
        viewport={"width": 1536, "height": 864},
        locale=locale,
    )
    if proxy_cfg:
        kwargs["proxy"] = proxy_cfg
    try:
        return p.chromium.launch_persistent_context(channel="chrome", **kwargs)
    except Exception:
        return p.chromium.launch_persistent_context(**kwargs)


def needs_human_action(page) -> dict:
    try:
        return page.evaluate(
            """() => {
                const text = (document.body && document.body.innerText) || '';
                const captcha = !!document.querySelector(
                    'form[action*="validateCaptcha"], #captchacharacters, img[src*="captcha"]'
                );
                const robot = text.includes('Robot Check') || text.includes('Enter the characters');
                return { captcha, robot, signin: text.includes('Sign in') && text.includes('email') };
            }"""
        )
    except Exception:
        return {"captcha": False, "robot": False, "signin": False}


def print_verify_banner(wait_sec: int = DEFAULT_VERIFY_WAIT_SEC) -> None:
    print(
        f"\n>>> 若出现 Amazon 验证码 / Robot Check，请在 Chrome 窗口手动完成（最多 {wait_sec}s）\n",
        flush=True,
    )
