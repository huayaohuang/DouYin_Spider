"""从 Amazon Chrome Profile / .env / 配置文件加载 Cookie，供 HTTPS 请求使用。"""
from __future__ import annotations

import base64
import json
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Dict, Optional

from amazon.browser_session import resolve_chrome_profile
from amazon.constants import PROJECT_ROOT

COOKIE_FILE = PROJECT_ROOT / "config" / "amazon_cookies.txt"
ENV_PATH = PROJECT_ROOT / ".env"


def cookies_to_header(cookies: Dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in cookies.items() if k and v)


def _load_from_env() -> str:
    raw = os.getenv("AMAZON_COOKIE", "").strip()
    if raw:
        return raw
    try:
        from dotenv import load_dotenv

        load_dotenv(ENV_PATH)
        return os.getenv("AMAZON_COOKIE", "").strip()
    except Exception:
        return ""


def _load_from_file() -> str:
    if COOKIE_FILE.exists():
        text = COOKIE_FILE.read_text(encoding="utf-8").strip()
        if text and not text.startswith("#"):
            return text
    legacy = PROJECT_ROOT / "config" / "amazon_cookies.json"
    if legacy.exists():
        try:
            data = json.loads(legacy.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return cookies_to_header(data)
            if isinstance(data, str):
                return data.strip()
        except Exception:
            pass
    return ""


def _get_encryption_key(profile_dir: Path) -> Optional[bytes]:
    local_state = profile_dir / "Local State"
    if not local_state.exists():
        return None
    try:
        import win32crypt

        raw = json.loads(local_state.read_text(encoding="utf-8"))
        encrypted_key = base64.b64decode(raw["os_crypt"]["encrypted_key"])
        return win32crypt.CryptUnprotectData(encrypted_key[5:], None, None, None, 0)[1]
    except Exception:
        return None


def _decrypt_value(encrypted: bytes, key: bytes) -> str:
    import win32crypt
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if encrypted[:3] in (b"v10", b"v11"):
        nonce = encrypted[3:15]
        return AESGCM(key).decrypt(nonce, encrypted[15:], None).decode("utf-8")
    return win32crypt.CryptUnprotectData(encrypted, None, None, None, 0)[1].decode("utf-8")


def _load_from_chrome_profile(profile_dir: Optional[Path] = None) -> str:
    """读取 .amazon_chrome_profile 内 amazon 域 Cookie（Windows）。"""
    profile_dir = profile_dir or resolve_chrome_profile()
    if not profile_dir.exists():
        return ""

    key = _get_encryption_key(profile_dir)
    if not key:
        return ""

    for rel in ("Default/Network/Cookies", "Default/Cookies", "Network/Cookies", "Cookies"):
        db_path = profile_dir / rel.replace("/", os.sep)
        if not db_path.exists():
            continue
        tmp_dir = Path(tempfile.mkdtemp())
        tmp_db = tmp_dir / "Cookies"
        try:
            shutil.copy2(db_path, tmp_db)
            conn = sqlite3.connect(tmp_db)
            rows = conn.execute(
                "SELECT name, encrypted_value FROM cookies "
                "WHERE host_key LIKE '%amazon.%' OR host_key LIKE '%.amazon.com%'"
            ).fetchall()
            conn.close()
            cookies: Dict[str, str] = {}
            for name, enc in rows:
                if not name or not enc:
                    continue
                try:
                    cookies[name] = _decrypt_value(enc, key)
                except Exception:
                    continue
            if cookies:
                return cookies_to_header(cookies)
        except Exception:
            pass
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    return ""


def resolve_amazon_cookie_header(profile_dir: Optional[Path] = None) -> str:
    """优先级: AMAZON_COOKIE → config/amazon_cookies.txt → Chrome Profile。"""
    for loader in (_load_from_env, _load_from_file, lambda: _load_from_chrome_profile(profile_dir)):
        header = loader()
        if header:
            return header
    return ""


def cookie_source_hint() -> str:
    if _load_from_env():
        return "AMAZON_COOKIE(.env)"
    if _load_from_file():
        return "config/amazon_cookies.txt"
    if _load_from_chrome_profile():
        return "Chrome Profile"
    return "未配置"
