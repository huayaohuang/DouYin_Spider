# -*- coding: utf-8 -*-
"""Cookie / API 健康检查（部署前或 Dashboard 故障排查用）。"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

from douyin_scrapy.account_pool import get_pool
from douyin_scrapy.captcha_helper import classify_api_block
from douyin_scrapy.response_util import analyze_search_response, validate_cookie_fields
from dy_apis.douyin_api import DouyinAPI


def run_health_check(query: str = "美食") -> dict:
    load_dotenv(PROJECT_ROOT / ".env")
    pool = get_pool()
    auth = pool.auth_from_current()
    result = {
        "cookie_pool_size": pool.size,
        "current_account": pool.current_name(),
        "cookie_pool_health": pool.health_summary(),
        "cookie_warnings": validate_cookie_fields(auth.cookie or {}),
        "search_ok": False,
        "search_message": "",
        "search_count": 0,
        "search_block_kind": "none",
        "needs_human_verification": False,
        "user_search_count": 0,
    }

    if not auth.cookie_str:
        result["search_message"] = "DY_COOKIES 为空，请配置 .env 或 config/cookies.json"
        result["ok"] = False
        return result

    try:
        users = DouyinAPI.search_some_user(auth, query, 3)
        result["user_search_count"] = len(users)
    except Exception as exc:
        result["user_search_error"] = str(exc)

    try:
        raw = DouyinAPI.search_general_work(auth, query, "1", "0", "0")
        analysis = analyze_search_response(raw)
        kind = classify_api_block(raw)
        result["search_block_kind"] = kind
        result["needs_human_verification"] = kind == "verify_check"
        count = analysis.get("count", 0)
        result["search_count"] = count
        if analysis.get("ok"):
            result["search_ok"] = True
            result["search_message"] = f"搜索「{query}」返回 {count} 条作品（sort=最多点赞）"
        elif kind == "verify_check":
            result["search_message"] = (
                "触发 verify_check：请在可见 Chrome 中完成滑块/点选/旋转等验证，"
                "然后运行 scripts/sync_search_cookie.py --query 关键词"
            )
        elif kind == "status_2483":
            result["search_message"] = (
                "msToken 与 Cookie 不匹配(2483)，请运行 sync_search_cookie.py 重新同步"
            )
        else:
            result["search_message"] = analysis.get("message") or "搜索返回 0 条"
    except Exception as exc:
        result["search_message"] = f"搜索异常: {exc}"

    result["ok"] = result["search_ok"] and not result["cookie_warnings"]
    return result


def main():
    import argparse

    parser = argparse.ArgumentParser(description="DouYin 爬虫健康检查")
    parser.add_argument("--query", default="美食")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    report = run_health_check(args.query)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("=== 健康检查 ===")
        print(f"账号池: {report['cookie_pool_size']} 个，当前: {report['current_account']}")
        for w in report.get("cookie_warnings", []):
            print(f"  警告: {w}")
        print(f"达人搜索样本: {report.get('user_search_count', 0)} 人")
        print(f"作品搜索: {report['search_message']}")
        print(f"状态: {'OK' if report.get('ok') else '需要更新 Cookie 或降低 crawl_mode=safe'}")
    raise SystemExit(0 if report.get("ok") else 1)


if __name__ == "__main__":
    main()
