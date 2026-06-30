"""从 Amazon Chrome Profile 导出 Cookie 到 .env 的 AMAZON_COOKIE。"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv, set_key

from amazon.cookie_loader import (
    COOKIE_FILE,
    _load_from_chrome_profile,
    cookie_source_hint,
    cookies_to_header,
    resolve_amazon_cookie_header,
)


def _save_to_env(header: str, source: str):
    if not header:
        raise ValueError("Cookie 为空，请先运行: python amazon/run.py login")
    env_path = ROOT / ".env"
    load_dotenv(env_path)
    set_key(str(env_path), "AMAZON_COOKIE", header)
    COOKIE_FILE.parent.mkdir(parents=True, exist_ok=True)
    COOKIE_FILE.write_text(header + "\n", encoding="utf-8")
    print(f"来源: {source}")
    print(f"已写入 .env → AMAZON_COOKIE")
    print(f"备份: {COOKIE_FILE}")
    print(f"字段数: {len([p for p in header.split(';') if '=' in p])}")


def main():
    parser = argparse.ArgumentParser(description="导出 Amazon Cookie 供 HTTPS 采集使用")
    parser.add_argument("--check", action="store_true", help="仅检查当前 Cookie 来源")
    args = parser.parse_args()

    if args.check:
        header = resolve_amazon_cookie_header()
        print(f"来源: {cookie_source_hint()}")
        print(f"长度: {len(header)}")
        return

    header = _load_from_chrome_profile()
    if not header:
        print("未能从 .amazon_chrome_profile 读取 Cookie。")
        print("请先运行: python amazon/run.py login")
        print("登录后在 Amazon 搜索页随便搜一次，再重试本脚本。")
        raise SystemExit(1)
    _save_to_env(header, "Chrome Profile (.amazon_chrome_profile)")


if __name__ == "__main__":
    main()
