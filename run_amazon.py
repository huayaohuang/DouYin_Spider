#!/usr/bin/env python
"""Amazon 爬虫入口（项目根目录运行）。

  python run_amazon.py search -q "wireless earbuds" -n 30
  python run_amazon.py login
"""
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
RUN = PROJECT_ROOT / "amazon" / "run.py"


def main():
    if not RUN.exists():
        print(f"Amazon 模块不存在: {RUN}", file=sys.stderr)
        raise SystemExit(1)
    cmd = [sys.executable, str(RUN), *sys.argv[1:]]
    raise SystemExit(subprocess.call(cmd, cwd=str(PROJECT_ROOT)))


if __name__ == "__main__":
    main()
