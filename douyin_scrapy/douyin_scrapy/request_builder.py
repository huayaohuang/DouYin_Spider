import os
import re
import sys
import uuid
from pathlib import Path
from urllib.parse import urlencode

import scrapy
from dotenv import load_dotenv

from builder.auth import DouyinAuth
from builder.header import HeaderBuilder, HeaderType
from builder.params import Params

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DOUYIN_URL = "https://www.douyin.com"


def load_douyin_auth() -> DouyinAuth:
    from douyin_scrapy.account_pool import get_pool

    return get_pool().auth_from_current()


def _base_web_params(params: Params):
    params.add_param("device_platform", "webapp")
    params.add_param("aid", "6383")
    params.add_param("channel", "channel_pc_web")
    params.add_param("update_version_code", "170400")
    params.add_param("pc_client_type", "1")
    params.add_param("version_code", "170400")
    params.add_param("version_name", "17.4.0")
    params.add_param("cookie_enabled", "true")
    params.add_param("screen_width", "1707")
    params.add_param("screen_height", "960")
    params.add_param("browser_language", "zh-CN")
    params.add_param("browser_platform", "Win32")
    params.add_param("browser_name", "Edge")
    params.add_param("browser_version", "125.0.0.0")
    params.add_param("browser_online", "true")
    params.add_param("engine_name", "Blink")
    params.add_param("engine_version", "125.0.0.0")
    params.add_param("os_name", "Windows")
    params.add_param("os_version", "10")
    params.add_param("cpu_core_num", "32")
    params.add_param("device_memory", "8")
    params.add_param("platform", "PC")
    params.add_param("downlink", "10")
    params.add_param("effective_type", "4g")
    params.add_param("round_trip_time", "100")


def _sign_params(params: Params, auth: DouyinAuth, referer: str):
    params.with_web_id(auth, referer)
    if auth.cookie.get("s_v_web_id"):
        params.add_param("verifyFp", auth.cookie["s_v_web_id"])
        params.add_param("fp", auth.cookie["s_v_web_id"])
    params.add_param("msToken", auth.msToken)
    params.sort()
    params.with_a_bogus()


def _make_request(
    auth,
    api_path,
    referer,
    params: Params,
    callback,
    meta=None,
    dont_filter=False,
    ms_token_header=False,
):
    headers = HeaderBuilder().build(HeaderType.GET)
    headers.set_referer(referer)
    if ms_token_header and auth.msToken:
        headers.set_header("X-Ms-Token", auth.msToken)
    query = urlencode(params.get())
    url = f"{DOUYIN_URL}{api_path}?{query}"
    request_meta = {"dont_verify_ssl": True}
    if meta:
        request_meta.update(meta)
    return scrapy.Request(
        url=url,
        headers=headers.get(),
        cookies=auth.cookie,
        callback=callback,
        meta=request_meta,
        dont_filter=dont_filter,
    )


def parse_aweme_id(work_url: str) -> str:
    if "video" in work_url:
        return work_url.split("/")[-1].split("?")[0]
    match = re.findall(r"modal_id=(\d+)", work_url)
    if match:
        return match[0]
    raise ValueError(f"无法从链接解析作品 ID: {work_url}")


def parse_sec_user_id(user_url: str) -> str:
    return user_url.split("/")[-1].split("?")[0]


def build_user_profile_request(auth: DouyinAuth, user_url: str, callback, meta=None):
    sec_user_id = parse_sec_user_id(user_url)
    params = Params()
    _base_web_params(params)
    params.add_param("publish_video_strategy_type", "2")
    params.add_param("source", "channel_pc_web")
    params.add_param("sec_user_id", sec_user_id)
    params.add_param("personal_center_strategy", "1")
    _sign_params(params, auth, user_url)
    meta = dict(meta or {})
    meta.update({"user_url": user_url, "sec_user_id": sec_user_id})
    return _make_request(
        auth,
        "/aweme/v1/web/user/profile/other/",
        user_url,
        params,
        callback,
        meta=meta,
        dont_filter=True,
    )


def build_user_work_request(auth: DouyinAuth, user_url: str, max_cursor: str, callback, meta=None):
    sec_user_id = parse_sec_user_id(user_url)
    params = Params()
    params.add_param("device_platform", "webapp")
    params.add_param("aid", "6383")
    params.add_param("channel", "channel_pc_web")
    params.add_param("sec_user_id", sec_user_id)
    params.add_param("max_cursor", max_cursor)
    params.add_param("locate_query", "false")
    params.add_param("show_live_replay_strategy", "1")
    params.add_param("need_time_list", "1" if max_cursor == "0" else "0")
    params.add_param("time_list_query", "0")
    params.add_param("whale_cut_token", "")
    params.add_param("cut_version", "1")
    params.add_param("count", "18")
    params.add_param("publish_video_strategy_type", "2")
    params.add_param("update_version_code", "170400")
    params.add_param("pc_client_type", "1")
    params.add_param("version_code", "290100")
    params.add_param("version_name", "29.1.0")
    params.add_param("cookie_enabled", "true")
    params.add_param("screen_width", "1707")
    params.add_param("screen_height", "960")
    params.add_param("browser_language", "zh-CN")
    params.add_param("browser_platform", "Win32")
    params.add_param("browser_name", "Edge")
    params.add_param("browser_version", "125.0.0.0")
    params.add_param("browser_online", "true")
    params.add_param("engine_name", "Blink")
    params.add_param("engine_version", "125.0.0.0")
    params.add_param("os_name", "Windows")
    params.add_param("os_version", "10")
    params.add_param("cpu_core_num", "32")
    params.add_param("device_memory", "8")
    params.add_param("platform", "PC")
    params.add_param("downlink", "10")
    params.add_param("effective_type", "4g")
    params.add_param("round_trip_time", "100")
    _sign_params(params, auth, user_url)
    meta = dict(meta or {})
    meta.update({"user_url": user_url, "max_cursor": max_cursor})
    return _make_request(
        auth,
        "/aweme/v1/web/aweme/post/",
        user_url,
        params,
        callback,
        meta=meta,
        dont_filter=True,
    )


def build_work_detail_request(auth: DouyinAuth, work_url: str, callback, meta=None):
    aweme_id = parse_aweme_id(work_url)
    referer = f"https://www.douyin.com/video/{aweme_id}"
    params = Params()
    params.add_param("device_platform", "webapp")
    params.add_param("aid", "6383")
    params.add_param("channel", "channel_pc_web")
    params.add_param("aweme_id", aweme_id)
    params.add_param("update_version_code", "170400")
    params.add_param("pc_client_type", "1")
    params.add_param("version_code", "190500")
    params.add_param("version_name", "19.5.0")
    params.add_param("cookie_enabled", "true")
    params.add_param("screen_width", "1707")
    params.add_param("screen_height", "960")
    params.add_param("browser_language", "zh-CN")
    params.add_param("browser_platform", "Win32")
    params.add_param("browser_name", "Edge")
    params.add_param("browser_version", "125.0.0.0")
    params.add_param("browser_online", "true")
    params.add_param("engine_name", "Blink")
    params.add_param("engine_version", "125.0.0.0")
    params.add_param("os_name", "Windows")
    params.add_param("os_version", "10")
    params.add_param("cpu_core_num", "32")
    params.add_param("device_memory", "8")
    params.add_param("platform", "PC")
    params.add_param("downlink", "4.75")
    params.add_param("effective_type", "4g")
    params.add_param("round_trip_time", "150")
    _sign_params(params, auth, referer)
    meta = dict(meta or {})
    meta.update({"work_url": work_url, "aweme_id": aweme_id})
    return _make_request(
        auth,
        "/aweme/v1/web/aweme/detail/",
        referer,
        params,
        callback,
        meta=meta,
        dont_filter=True,
    )


def build_search_request(
    auth: DouyinAuth,
    query: str,
    offset: str,
    sort_type: str,
    publish_time: str,
    filter_duration: str,
    search_range: str,
    content_type: str,
    callback,
    meta=None,
    search_api="general",
):
    import urllib.parse

    if search_api == "video":
        return build_video_search_request(
            auth,
            query,
            offset,
            sort_type,
            publish_time,
            filter_duration,
            search_range,
            callback,
            meta=meta,
            search_id=(meta or {}).get("search_id", ""),
        )

    referer = (
        f"https://www.douyin.com/search/{urllib.parse.quote(query)}"
        f"?aid={uuid.uuid4()}&type=general"
    )
    params = Params()
    params.add_param("device_platform", "webapp")
    params.add_param("aid", "6383")
    params.add_param("channel", "channel_pc_web")
    params.add_param("search_channel", "aweme_general")
    params.add_param("enable_history", "1")
    params.add_param(
        "filter_selected",
        '{"sort_type":"%s","publish_time":"%s","filter_duration":"%s","search_range":"%s","content_type":"%s"}'
        % (sort_type, publish_time, filter_duration, search_range, content_type),
    )
    params.add_param("keyword", query)
    params.add_param("search_source", "tab_search")
    params.add_param("query_correct_type", "1")
    params.add_param("is_filter_search", "1")
    params.add_param("from_group_id", "")
    params.add_param("offset", offset)
    params.add_param("count", "25")
    params.add_param("need_filter_settings", "1" if offset == "0" else "0")
    params.add_param("list_type", "single")
    params.add_param("update_version_code", "170400")
    params.add_param("pc_client_type", "1")
    params.add_param("version_code", "190600")
    params.add_param("version_name", "19.6.0")
    params.add_param("cookie_enabled", "true")
    params.add_param("screen_width", "1707")
    params.add_param("screen_height", "960")
    params.add_param("browser_language", "zh-CN")
    params.add_param("browser_platform", "Win32")
    params.add_param("browser_name", "Edge")
    params.add_param("browser_version", "125.0.0.0")
    params.add_param("browser_online", "true")
    params.add_param("engine_name", "Blink")
    params.add_param("engine_version", "125.0.0.0")
    params.add_param("os_name", "Windows")
    params.add_param("os_version", "10")
    params.add_param("cpu_core_num", "32")
    params.add_param("device_memory", "8")
    params.add_param("platform", "PC")
    params.add_param("downlink", "10")
    params.add_param("effective_type", "4g")
    params.add_param("round_trip_time", "50")
    _sign_params(params, auth, referer)
    meta = dict(meta or {})
    meta.update(
        {
            "query": query,
            "offset": offset,
            "sort_type": sort_type,
            "publish_time": publish_time,
            "filter_duration": filter_duration,
            "search_range": search_range,
            "content_type": content_type,
            "search_api": "general",
        }
    )
    return _make_request(
        auth,
        "/aweme/v1/web/general/search/single/",
        referer,
        params,
        callback,
        meta=meta,
        dont_filter=True,
        ms_token_header=True,
    )


def build_video_search_request(
    auth: DouyinAuth,
    query: str,
    offset: str,
    sort_type: str,
    publish_time: str,
    filter_duration: str,
    search_range: str,
    callback,
    meta=None,
    search_id: str = "",
):
    import urllib.parse

    referer = (
        f"https://www.douyin.com/search/{urllib.parse.quote(query)}"
        f"?aid={uuid.uuid4()}&type=video"
    )
    params = Params()
    params.add_param("device_platform", "webapp")
    params.add_param("aid", "6383")
    params.add_param("channel", "channel_pc_web")
    params.add_param("search_channel", "aweme_video_web")
    params.add_param("enable_history", "1")
    params.add_param("sort_type", sort_type)
    params.add_param("publish_time", publish_time)
    params.add_param("filter_duration", filter_duration)
    params.add_param("search_range", search_range)
    params.add_param("keyword", query)
    params.add_param("search_source", "normal_search")
    params.add_param("query_correct_type", "1")
    params.add_param("is_filter_search", "1")
    params.add_param("from_group_id", "")
    params.add_param("offset", offset)
    params.add_param("count", "25")
    params.add_param("need_filter_settings", "1" if offset == "0" else "0")
    if search_id:
        params.add_param("search_id", search_id)
    params.add_param("list_type", "single")
    params.add_param("update_version_code", "170400")
    params.add_param("pc_client_type", "1")
    params.add_param("version_code", "170400")
    params.add_param("version_name", "17.4.0")
    params.add_param("cookie_enabled", "true")
    params.add_param("screen_width", "1707")
    params.add_param("screen_height", "960")
    params.add_param("browser_language", "zh-CN")
    params.add_param("browser_platform", "Win32")
    params.add_param("browser_name", "Edge")
    params.add_param("browser_version", "125.0.0.0")
    params.add_param("browser_online", "true")
    params.add_param("engine_name", "Blink")
    params.add_param("engine_version", "125.0.0.0")
    params.add_param("os_name", "Windows")
    params.add_param("os_version", "10")
    params.add_param("cpu_core_num", "32")
    params.add_param("device_memory", "8")
    params.add_param("platform", "PC")
    params.add_param("downlink", "10")
    params.add_param("effective_type", "4g")
    params.add_param("round_trip_time", "50")
    _sign_params(params, auth, referer)
    meta = dict(meta or {})
    meta.update(
        {
            "query": query,
            "offset": offset,
            "sort_type": sort_type,
            "publish_time": publish_time,
            "filter_duration": filter_duration,
            "search_range": search_range,
            "search_api": "video",
            "search_id": search_id,
        }
    )
    return _make_request(
        auth,
        "/aweme/v1/web/search/item/",
        referer,
        params,
        callback,
        meta=meta,
        dont_filter=True,
        ms_token_header=True,
    )


def _work_video_referer(work_url: str) -> str:
    aweme_id = parse_aweme_id(work_url)
    return f"{DOUYIN_URL}/video/{aweme_id}"


def build_comment_list_request(
    auth: DouyinAuth,
    work_url: str,
    cursor: str,
    count: str,
    callback,
    meta=None,
):
    aweme_id = parse_aweme_id(work_url)
    referer = _work_video_referer(work_url)
    params = Params()
    _base_web_params(params)
    params.add_param("aweme_id", aweme_id)
    params.add_param("cursor", cursor)
    params.add_param("count", count)
    params.add_param("item_type", "0")
    params.add_param("whale_cut_token", "")
    params.add_param("cut_version", "1")
    params.add_param("rcFT", "")
    params.add_param("round_trip_time", "0")
    _sign_params(params, auth, referer)
    request_meta = dict(meta or {})
    request_meta.update({"work_url": work_url, "aweme_id": aweme_id})
    return _make_request(
        auth,
        "/aweme/v1/web/comment/list/",
        referer,
        params,
        callback,
        meta=request_meta,
        dont_filter=True,
    )


def build_comment_reply_request(
    auth: DouyinAuth,
    comment: dict,
    work_url: str,
    cursor: str,
    count: str,
    callback,
    meta=None,
):
    aweme_id = comment.get("aweme_id") or parse_aweme_id(work_url)
    comment_id = comment["cid"]
    referer = f"{DOUYIN_URL}/video/{aweme_id}"
    params = Params()
    _base_web_params(params)
    params.add_param("item_id", aweme_id)
    params.add_param("comment_id", comment_id)
    params.add_param("cut_version", "1")
    params.add_param("cursor", cursor)
    params.add_param("count", count)
    params.add_param("item_type", "0")
    params.add_param("round_trip_time", "0")
    _sign_params(params, auth, referer)
    request_meta = dict(meta or {})
    request_meta.update(
        {
            "work_url": work_url,
            "aweme_id": aweme_id,
            "parent_comment": comment,
        }
    )
    return _make_request(
        auth,
        "/aweme/v1/web/comment/list/reply/",
        referer,
        params,
        callback,
        meta=request_meta,
        dont_filter=True,
    )


def build_user_search_request(
    auth: DouyinAuth,
    query: str,
    offset: str,
    count: str,
    callback,
    meta=None,
    douyin_user_fans: str = "",
    douyin_user_type: str = "",
):
    import urllib.parse

    referer = (
        f"https://www.douyin.com/search/{urllib.parse.quote(query)}"
        f"?aid={uuid.uuid4()}&type=user"
    )
    params = Params()
    _base_web_params(params)
    params.add_param("search_channel", "aweme_user_web")
    params.add_param(
        "search_filter_value",
        '{"douyin_user_fans":["%s"],"douyin_user_type":["%s"]}'
        % (douyin_user_fans, douyin_user_type),
    )
    params.add_param("keyword", query)
    params.add_param("search_source", "switch_tab")
    params.add_param("query_correct_type", "1")
    params.add_param("is_filter_search", "1")
    params.add_param("offset", offset)
    params.add_param("count", count)
    params.add_param("need_filter_settings", "1" if offset == "0" else "0")
    params.add_param("list_type", "single")
    params.add_param("round_trip_time", "150")
    _sign_params(params, auth, referer)
    request_meta = dict(meta or {})
    request_meta.update({"query": query, "offset": offset})
    return _make_request(
        auth,
        "/aweme/v1/web/discover/search",
        referer,
        params,
        callback,
        meta=request_meta,
        dont_filter=True,
        ms_token_header=True,
    )


def build_follower_list_request(
    auth: DouyinAuth,
    user_url: str,
    user_id: str,
    sec_user_id: str,
    max_time: str,
    count: str,
    callback,
    meta=None,
):
    referer = f"{DOUYIN_URL}/user/{sec_user_id}"
    params = Params()
    _base_web_params(params)
    params.add_param("user_id", user_id)
    params.add_param("sec_user_id", sec_user_id)
    params.add_param("offset", "0")
    params.add_param("min_time", "0")
    params.add_param("max_time", max_time)
    params.add_param("count", count)
    params.add_param("source_type", "2" if max_time == "0" else "1")
    params.add_param("gps_access", "0")
    params.add_param("address_book_access", "0")
    params.add_param("round_trip_time", "150")
    _sign_params(params, auth, referer)
    request_meta = dict(meta or {})
    request_meta.update(
        {
            "user_url": user_url,
            "user_id": user_id,
            "sec_user_id": sec_user_id,
            "max_time": max_time,
            "list_type": "follower",
        }
    )
    return _make_request(
        auth,
        "/aweme/v1/web/user/follower/list/",
        referer,
        params,
        callback,
        meta=request_meta,
        dont_filter=True,
    )


def build_following_list_request(
    auth: DouyinAuth,
    user_url: str,
    user_id: str,
    sec_user_id: str,
    max_time: str,
    count: str,
    callback,
    meta=None,
):
    referer = f"{DOUYIN_URL}/user/{sec_user_id}"
    params = Params()
    _base_web_params(params)
    params.add_param("user_id", user_id)
    params.add_param("sec_user_id", sec_user_id)
    params.add_param("offset", "0")
    params.add_param("min_time", "0")
    params.add_param("max_time", max_time)
    params.add_param("count", count)
    params.add_param("source_type", "2" if max_time == "0" else "1")
    params.add_param("gps_access", "0")
    params.add_param("address_book_access", "0")
    params.add_param("is_top", "1")
    params.add_param("round_trip_time", "150")
    _sign_params(params, auth, referer)
    request_meta = dict(meta or {})
    request_meta.update(
        {
            "user_url": user_url,
            "user_id": user_id,
            "sec_user_id": sec_user_id,
            "max_time": max_time,
            "list_type": "following",
        }
    )
    return _make_request(
        auth,
        "/aweme/v1/web/user/following/list/",
        referer,
        params,
        callback,
        meta=request_meta,
        dont_filter=True,
    )


def build_live_search_request(
    auth: DouyinAuth,
    query: str,
    offset: str,
    count: str,
    callback,
    meta=None,
):
    import urllib.parse

    referer = (
        f"https://www.douyin.com/search/{urllib.parse.quote(query)}"
        f"?aid={uuid.uuid4()}&type=live"
    )
    params = Params()
    _base_web_params(params)
    params.add_param("search_channel", "aweme_live")
    params.add_param("keyword", query)
    params.add_param("search_source", "normal_search")
    params.add_param("query_correct_type", "1")
    params.add_param("is_filter_search", "0")
    params.add_param("from_group_id", "")
    params.add_param("offset", offset)
    params.add_param("count", count)
    params.add_param("need_filter_settings", "1" if offset == "0" else "0")
    params.add_param("list_type", "single")
    params.add_param("round_trip_time", "50")
    _sign_params(params, auth, referer)
    request_meta = dict(meta or {})
    request_meta.update({"query": query, "offset": offset})
    return _make_request(
        auth,
        "/aweme/v1/web/live/search/",
        referer,
        params,
        callback,
        meta=request_meta,
        dont_filter=True,
        ms_token_header=True,
    )


def build_favorite_list_request(
    auth: DouyinAuth,
    sec_user_id: str,
    max_cursor: str,
    count: str,
    callback,
    meta=None,
):
    referer = f"{DOUYIN_URL}/user/{sec_user_id}?showTab=like"
    params = Params()
    _base_web_params(params)
    params.add_param("sec_user_id", sec_user_id)
    params.add_param("max_cursor", max_cursor)
    params.add_param("min_cursor", "0")
    params.add_param("whale_cut_token", "")
    params.add_param("cut_version", "1")
    params.add_param("count", count)
    params.add_param("publish_video_strategy_type", "2")
    params.add_param("round_trip_time", "100")
    _sign_params(params, auth, referer)
    request_meta = dict(meta or {})
    request_meta.update({"sec_user_id": sec_user_id, "max_cursor": max_cursor})
    return _make_request(
        auth,
        "/aweme/v1/web/aweme/favorite/",
        referer,
        params,
        callback,
        meta=request_meta,
        dont_filter=True,
    )


def build_feed_request(
    auth: DouyinAuth,
    count: str,
    refresh_index: str,
    callback,
    meta=None,
):
    referer = f"{DOUYIN_URL}/"
    params = Params()
    _base_web_params(params)
    params.add_param("module_id", "3003101")
    params.add_param("count", count)
    params.add_param("filterGids", "")
    params.add_param("presented_ids", "")
    params.add_param("refresh_index", refresh_index)
    params.add_param("refer_id", "")
    params.add_param("refer_type", "10")
    params.add_param("awemePcRecRawData", '{"is_client":false}')
    params.add_param("Seo-Flag", "0")
    params.add_param("round_trip_time", "100")
    _sign_params(params, auth, referer)
    request_meta = dict(meta or {})
    request_meta.update({"refresh_index": refresh_index})
    return _make_request(
        auth,
        "/aweme/v1/web/module/feed/",
        referer,
        params,
        callback,
        meta=request_meta,
        dont_filter=True,
    )
