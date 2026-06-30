"""子进程入口（勿 import dy_util/builder.auth，避免 subprocess 冲突）

python -m douyin_scrapy.browser_search_cli --query 美食 --require-num 20
"""
import argparse
import json
import sys
from pathlib import Path

# Playwright 必须在任何会 patch subprocess 的模块之前导入
from douyin_scrapy.browser_search import fetch_search_results_sync


def main():
    parser = argparse.ArgumentParser(description="Chrome 浏览器搜索抖音作品")
    parser.add_argument("--query", required=True)
    parser.add_argument("--require-num", type=int, default=20)
    parser.add_argument("--headless", choices=("0", "1"), default="0")
    parser.add_argument(
        "--profile-dir",
        default="",
        help="Chrome 用户数据目录，默认 .douyin_chrome_profile 或 CHROME_USER_DATA",
    )
    args = parser.parse_args()

    profile = Path(args.profile_dir) if args.profile_dir else None
    try:
        results = fetch_search_results_sync(
            args.query,
            require_num=args.require_num,
            headless=args.headless == "1",
            profile_dir=profile,
        )
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)

    print(json.dumps(results, ensure_ascii=True))


if __name__ == "__main__":
    main()
