"""解析抖音 API 响应，生成可读的错误说明。"""

VERIFY_CHECK_HINT = (
    "抖音搜索接口触发风控(verify_check)。"
    "请在浏览器登录 www.douyin.com，手动搜索关键词并完成验证码，"
    "然后从 Network 里 general/search/single 或 search/item 请求复制完整 Cookie。"
    "作品详情(user_work/work) 通常不受此限制，可先改用: "
    "python run_scrapy.py crawl work -a work_urls=\"https://www.douyin.com/video/...\""
)

NIL_TYPE_MESSAGES = {
    "verify_check": VERIFY_CHECK_HINT,
    "invalid_keyword": "搜索关键词无效或被拒绝。",
    "hit_shark": "请求被抖音安全策略拦截(hit_shark)，请降低频率或更换 Cookie。",
    "empty_search_result": "搜索无结果（关键词可能没有匹配作品）。",
}


def analyze_search_response(data: dict) -> dict:
    """分析搜索接口 JSON，返回 {ok, level, message, nil_type, count}。"""
    if not isinstance(data, dict):
        return {
            "ok": False,
            "level": "error",
            "message": "响应不是 JSON 对象",
            "nil_type": None,
            "count": 0,
        }

    status_code = data.get("status_code", 0)
    items = data.get("data") or data.get("aweme_list") or []
    if items is None:
        items = []
    count = len(items)

    nil_info = data.get("search_nil_info") or {}
    nil_type = nil_info.get("search_nil_type") or nil_info.get("search_nil_item")

    if status_code not in (None, 0):
        if status_code == 2483:
            hint = (
                "搜索 msToken 失效或与 Cookie 不匹配(status_code=2483)。"
                "请运行: python scripts/sync_search_cookie.py --query 你的关键词 --test"
            )
        else:
            hint = f"搜索 API 返回 status_code={status_code}，请检查 Cookie 是否有效"
        return {
            "ok": False,
            "level": "error",
            "message": hint,
            "nil_type": nil_type,
            "count": count,
        }

    if count > 0:
        return {
            "ok": True,
            "level": "info",
            "message": f"搜索成功，本页 {count} 条",
            "nil_type": nil_type,
            "count": count,
        }

    if nil_type:
        hint = NIL_TYPE_MESSAGES.get(nil_type, f"搜索无数据，search_nil_type={nil_type}")
        level = "error" if nil_type == "verify_check" else "warning"
        return {
            "ok": False,
            "level": level,
            "message": hint,
            "nil_type": nil_type,
            "count": 0,
        }

    return {
        "ok": False,
        "level": "warning",
        "message": "搜索 API 返回空列表，未给出具体原因",
        "nil_type": nil_type,
        "count": 0,
    }


def analyze_work_detail_response(data: dict) -> dict:
    if not isinstance(data, dict):
        return {"ok": False, "level": "error", "message": "响应不是 JSON 对象"}

    status_code = data.get("status_code", 0)
    if status_code not in (None, 0):
        return {
            "ok": False,
            "level": "error",
            "message": f"作品详情 API 返回 status_code={status_code}，作品可能不存在或 Cookie 无效",
        }

    if data.get("aweme_detail"):
        return {"ok": True, "level": "info", "message": "作品详情获取成功"}

    return {
        "ok": False,
        "level": "error",
        "message": "响应中缺少 aweme_detail，作品可能已删除、链接无效或 Cookie 无权访问",
    }


def analyze_user_works_response(data: dict) -> dict:
    if not isinstance(data, dict):
        return {"ok": False, "level": "error", "message": "响应不是 JSON 对象"}

    status_code = data.get("status_code", 0)
    if status_code not in (None, 0):
        return {
            "ok": False,
            "level": "error",
            "message": f"用户作品 API 返回 status_code={status_code}，请检查 user_url 或 Cookie",
        }

    aweme_list = data.get("aweme_list")
    if aweme_list is None and "aweme_list" not in data:
        return {
            "ok": False,
            "level": "error",
            "message": "响应中缺少 aweme_list 字段，Cookie 可能无效或用户不存在",
        }

    count = len(aweme_list or [])
    if count == 0 and data.get("has_more") != 1:
        return {
            "ok": False,
            "level": "warning",
            "message": "用户作品列表为空（用户可能没有公开作品，或接口被限制）",
        }

    return {"ok": True, "level": "info", "message": f"获取到 {count} 条作品"}


def validate_cookie_fields(cookie: dict) -> list:
    """返回 Cookie 缺失字段的警告列表。"""
    warnings = []
    if not cookie:
        warnings.append("DY_COOKIES 为空，请在 .env 中配置登录后的 Cookie")
        return warnings

    if "sessionid" not in cookie:
        warnings.append("Cookie 缺少 sessionid，请使用登录后的 Cookie")

    if "s_v_web_id" not in cookie:
        warnings.append(
            "Cookie 缺少 s_v_web_id(设备指纹)，建议从 www.douyin.com 的 API 请求中复制完整 Cookie"
        )

    if "msToken" not in cookie:
        warnings.append(
            "Cookie 缺少 msToken，程序会自动生成；若搜索失败，请从浏览器搜索请求的 Cookie 中补充 msToken"
        )

    return warnings


def analyze_user_search_response(data: dict) -> dict:
    if not isinstance(data, dict):
        return {"ok": False, "level": "error", "message": "响应不是 JSON 对象"}

    status_code = data.get("status_code", 0)
    if status_code not in (None, 0):
        return {
            "ok": False,
            "level": "error",
            "message": f"用户搜索 API 返回 status_code={status_code}，请检查 Cookie",
        }

    user_list = data.get("user_list") or []
    count = len(user_list)
    if count > 0:
        return {"ok": True, "level": "info", "message": f"用户搜索成功，本页 {count} 条"}

    return {
        "ok": False,
        "level": "warning",
        "message": "用户搜索返回空列表",
    }


def analyze_social_list_response(data: dict, list_type: str = "follower") -> dict:
    if not isinstance(data, dict):
        return {"ok": False, "level": "error", "message": "响应不是 JSON 对象"}

    status_code = data.get("status_code", 0)
    if status_code not in (None, 0):
        status_msg = data.get("status_msg") or ""
        hint = status_msg
        if status_code == 2096:
            hint = status_msg or "该用户已隐藏粉丝/关注列表（隐私设置）"
        return {
            "ok": False,
            "level": "error",
            "message": f"{list_type} 列表 API 返回 status_code={status_code}"
            + (f"：{hint}" if hint else "，请确认 Cookie 有效且目标用户未隐藏列表"),
        }

    key = "followers" if list_type == "follower" else "followings"
    users = data.get(key) or []
    count = len(users)
    if count > 0 or data.get("has_more") == 1:
        return {"ok": True, "level": "info", "message": f"获取到 {count} 条{list_type}记录"}

    return {
        "ok": False,
        "level": "warning",
        "message": f"{list_type} 列表为空或用户已隐藏",
    }


def analyze_live_search_response(data: dict) -> dict:
    if not isinstance(data, dict):
        return {"ok": False, "level": "error", "message": "响应不是 JSON 对象"}
    status_code = data.get("status_code", 0)
    if status_code not in (None, 0):
        return {
            "ok": False,
            "level": "error",
            "message": f"直播搜索 API 返回 status_code={status_code}",
        }
    items = data.get("data") or []
    count = len(items)
    if count > 0 or data.get("has_more") == 1:
        return {"ok": True, "level": "info", "message": f"直播搜索本页 {count} 条"}
    return {"ok": False, "level": "warning", "message": "直播搜索无结果"}


def analyze_favorite_response(data: dict) -> dict:
    if not isinstance(data, dict):
        return {"ok": False, "level": "error", "message": "响应不是 JSON 对象"}
    status_code = data.get("status_code", 0)
    if status_code not in (None, 0):
        return {
            "ok": False,
            "level": "error",
            "message": f"收藏列表 API 返回 status_code={status_code}（需登录且为本人或有权限）",
        }
    aweme_list = data.get("aweme_list") or []
    count = len(aweme_list)
    if count > 0 or data.get("has_more") == 1:
        return {"ok": True, "level": "info", "message": f"收藏本页 {count} 条"}
    return {"ok": False, "level": "warning", "message": "收藏列表为空"}


def analyze_feed_response(data: dict) -> dict:
    if not isinstance(data, dict):
        return {"ok": False, "level": "error", "message": "响应不是 JSON 对象"}
    status_code = data.get("status_code", 0)
    if status_code not in (None, 0):
        return {
            "ok": False,
            "level": "error",
            "message": f"推荐流 API 返回 status_code={status_code}",
        }
    aweme_list = []
    for item in data.get("data") or []:
        if isinstance(item, dict):
            aweme = item.get("aweme") or item.get("aweme_info")
            if aweme:
                aweme_list.append(aweme)
    if not aweme_list:
        aweme_list = data.get("aweme_list") or []
    count = len(aweme_list)
    if count > 0:
        return {"ok": True, "level": "info", "message": f"推荐流本页 {count} 条", "aweme_list": aweme_list}
    return {"ok": False, "level": "warning", "message": "推荐流无数据"}
