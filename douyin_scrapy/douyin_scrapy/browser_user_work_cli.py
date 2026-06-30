"""子进程：浏览器抓取用户作品列表。"""
import argparse
import json
import sys
from pathlib import Path

from douyin_scrapy.browser_user_work import fetch_user_works_sync


def main():
    parser = argparse.ArgumentParser(description="Chrome 浏览器抓取抖音用户作品")
    parser.add_argument("--user-url", required=True)
    parser.add_argument("--max-works", type=int, default=200)
    parser.add_argument("--headless", choices=("0", "1"), default="0")
    parser.add_argument("--profile-dir", default="")
    args = parser.parse_args()

    profile = Path(args.profile_dir) if args.profile_dir else None
    try:
        results = fetch_user_works_sync(
            args.user_url,
            max_works=args.max_works,
            headless=args.headless == "1",
            profile_dir=profile,
        )
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)

    print(json.dumps(results, ensure_ascii=True))


if __name__ == "__main__":
    main()
