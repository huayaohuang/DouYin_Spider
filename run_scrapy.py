#!/usr/bin/env python
"""Scrapy 爬虫入口，在项目根目录运行: python run_scrapy.py crawl <spider> [options]"""
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SCRAPY_DIR = PROJECT_ROOT / "douyin_scrapy"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from utils.console_utf8 import configure_utf8_stdio, patch_subprocess_env

configure_utf8_stdio()


def main():
    if not SCRAPY_DIR.exists():
        print(f"Scrapy 项目目录不存在: {SCRAPY_DIR}", file=sys.stderr)
        raise SystemExit(1)

    env = patch_subprocess_env(os.environ.copy())
    pythonpath = env.get("PYTHONPATH", "")
    root = str(PROJECT_ROOT)
    env["PYTHONPATH"] = root if not pythonpath else f"{root}{os.pathsep}{pythonpath}"

    cmd = [sys.executable, "-m", "scrapy", *sys.argv[1:]]
    raise SystemExit(subprocess.call(cmd, cwd=str(SCRAPY_DIR), env=env))


if __name__ == "__main__":
    main()
