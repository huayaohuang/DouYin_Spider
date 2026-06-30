import scrapy

from douyin_scrapy.anti_bot import (
    block_kind,
    detect_block,
    refresh_ms_token,
    reload_auth_from_env,
    should_retry_ms_token,
)
from douyin_scrapy.items import CommentItem, WorkItem
from douyin_scrapy.request_builder import (
    build_comment_list_request,
    build_comment_reply_request,
    load_douyin_auth,
    parse_aweme_id,
)
from douyin_scrapy.response_util import validate_cookie_fields
from utils.crawl_issue_log import (
    log_api_block,
    log_captcha,
    log_crawl_issue,
    log_parse_fail,
)
from utils.data_util import handle_comment_info, handle_work_info


class DouyinBaseSpider(scrapy.Spider):
    custom_settings = {}

    def __init__(self, comment_num="0", reply_num="0", comment_page_size="20", sync_query="美食", *args, **kwargs):
        self.comment_page_size = min(int(comment_page_size or 20), 50)
        self.sync_query = sync_query or "美食"
        super().__init__(*args, **kwargs)
        self.comment_num = int(comment_num or 0)
        self.reply_num = int(reply_num or 0)
        self.collected = 0
        self.comment_collected = 0
        self.auth = load_douyin_auth()
        self._log_cookie_warnings()

    def _log_cookie_warnings(self):
        if not self.auth.cookie_str or not self.auth.cookie_str.strip():
            self.logger.error("DY_COOKIES 为空，请在 .env 中配置登录后的 Cookie")
            log_crawl_issue("douyin", self.name, "error", "cookie_invalid", "DY_COOKIES 为空")
            return

        for warning in validate_cookie_fields(self.auth.cookie or {}):
            self.logger.warning(warning)
            log_crawl_issue("douyin", self.name, "warn", "cookie_invalid", warning)

    def try_recover_blocked_request(self, response, data, rebuild_request):
        """
        风控自动恢复：先刷新 msToken 重试，再重载 .env Cookie 重试。
        rebuild_request: 无参 callable，返回新的 scrapy.Request（需重新签名）。
        返回新 Request 或 None。
        """
        blocked, reason = detect_block(data or {})
        status_code = (data or {}).get("status_code")
        if not blocked and status_code not in (2483, 2484, 2485):
            return None

        if block_kind(data or {}) == "verify_check":
            log_captcha("douyin", self.name, "verify_check 跳过 msToken 重试")
            self.logger.warning(
                "检测到 verify_check（人机验证），跳过 msToken 重试，请使用可见 Chrome 过验"
            )
            return None

        if not should_retry_ms_token(data or {}):
            return None

        stage = response.meta.get("_douyin_recover_stage", 0)
        if stage >= 2:
            return None

        if stage == 0:
            refresh_ms_token(self.auth)
            self.crawler.stats.inc_value("douyin/ms_token_retry")
            self.logger.warning("检测到风控(%s)，已刷新 msToken 并重试", reason or status_code)
        else:
            from douyin_scrapy.account_pool import get_pool
            from douyin_scrapy.crawl_recovery import after_block_failure

            pool = get_pool()
            if pool.rotate(skip_unhealthy=True) and pool.apply_to_auth(self.auth):
                self.crawler.stats.inc_value("douyin/account_rotate")
                self.logger.warning(
                    "已切换 Cookie 账号「%s」并重试",
                    pool.current_name(),
                )
            elif reload_auth_from_env(self.auth):
                self.crawler.stats.inc_value("douyin/cookie_reload")
                self.logger.warning("已从 .env 重载 Cookie 并重试")
            else:
                after_block_failure(self.auth, block_kind(data or {}))
                return None

        new_request = rebuild_request()
        new_request.meta["_douyin_recover_stage"] = stage + 1
        new_request.meta["skip_jitter"] = True
        return new_request

    def try_recover_verify_check(self, response, rebuild_request, sync_query: str):
        """verify_check 时尝试浏览器同步 Cookie 后重试 API（一次）。"""
        if response.meta.get("_tried_cookie_sync"):
            return None
        from douyin_scrapy.crawl_recovery import try_refresh_cookie_for_verify

        self.logger.warning(
            "检测到 verify_check，尝试可见 Chrome 同步 Cookie（query=%s）…",
            sync_query,
        )
        if not try_refresh_cookie_for_verify(self.auth, sync_query):
            return None
        self.crawler.stats.inc_value("douyin/cookie_sync_recover")
        self.logger.info("Cookie 同步完成，重试 API 请求")
        new_request = rebuild_request()
        new_request.meta["_tried_cookie_sync"] = True
        new_request.meta["skip_jitter"] = True
        return new_request

    def try_api_recovery(self, response, data, rebuild_request, sync_query: str = ""):
        """verify_check → Cookie 同步；2483 等 → msToken / 账号轮换。"""
        if block_kind(data or {}) == "verify_check" and sync_query:
            req = self.try_recover_verify_check(response, rebuild_request, sync_query)
            if req:
                return req
        return self.try_recover_blocked_request(response, data, rebuild_request)

    def _mark_account_success(self) -> None:
        if getattr(self, "_account_success_marked", False):
            return
        from douyin_scrapy.account_pool import get_pool

        get_pool().record_success(get_pool().current_name())
        self._account_success_marked = True

    def work_item_from_aweme(self, aweme_data, user_profile=None):
        try:
            if user_profile and "user" in user_profile:
                aweme_data = dict(aweme_data)
                author = dict(aweme_data.get("author", {}))
                author.update(user_profile["user"])
                aweme_data["author"] = author
            work_info = handle_work_info(aweme_data)
        except Exception as exc:
            aweme_id = aweme_data.get("aweme_id", "unknown")
            self.logger.error("解析作品 %s 失败: %s", aweme_id, exc)
            log_parse_fail("douyin", self.name, str(aweme_id), str(exc))
            return None
        return WorkItem(work_info=work_info)

    @staticmethod
    def is_valid_work_info(work_info: dict) -> bool:
        if not work_info or not str(work_info.get("work_id") or "").strip():
            return False
        title = (work_info.get("title") or "").strip()
        desc = (work_info.get("desc") or "").strip()
        digg = int(work_info.get("digg_count") or 0)
        return bool(title or desc) or digg > 0

    def yield_work_item(self, work_item):
        if work_item is None:
            return
        wi = work_item.get("work_info") or {}
        if wi and not self.is_valid_work_info(wi):
            self.logger.debug("跳过空壳作品 work_id=%s", wi.get("work_id"))
            return
        self._mark_account_success()
        self.collected += 1
        yield work_item
        yield from self.yield_comment_requests(work_item["work_info"])

    def yield_comment_requests(self, work_info):
        if self.comment_num <= 0:
            return

        work_url = work_info.get("work_url")
        if not work_url:
            return

        try:
            parse_aweme_id(work_url)
        except ValueError as exc:
            self.logger.warning("无法解析作品 ID，跳过评论: %s", exc)
            return

        count = min(self.comment_page_size, self.comment_num)
        yield build_comment_list_request(
            self.auth,
            work_url,
            "0",
            str(count),
            callback=self.parse_comment_list,
            meta={
                "work_info": work_info,
                "comment_collected": 0,
                "comment_require_num": self.comment_num,
                "reply_num": self.reply_num,
            },
        )

    def parse_comment_list(self, response):
        data = self.parse_json_response(response, context="评论列表")
        if not data:
            return

        status_code = data.get("status_code", 0)
        if status_code not in (None, 0):
            recover = self.try_api_recovery(
                response,
                data,
                lambda: build_comment_list_request(
                    self.auth,
                    response.meta["work_info"]["work_url"],
                    str(response.meta.get("_last_cursor", "0")),
                    str(self.comment_page_size),
                    callback=self.parse_comment_list,
                    meta={
                        k: v
                        for k, v in response.meta.items()
                        if k not in ("_douyin_recover_stage", "skip_jitter", "_tried_cookie_sync")
                    },
                ),
                sync_query=self.sync_query,
            )
            if recover:
                yield recover
                return
            self.logger.warning(
                "作品 %s 评论获取失败 status_code=%s",
                response.meta.get("work_info", {}).get("work_id"),
                status_code,
            )
            log_crawl_issue(
                "douyin",
                self.name,
                "warn",
                "comment_fail",
                f"work={response.meta.get('work_info', {}).get('work_id')} status={status_code}",
            )
            return

        work_info = response.meta["work_info"]
        require_num = response.meta["comment_require_num"]
        collected = response.meta["comment_collected"]
        reply_num = response.meta["reply_num"]
        comments = data.get("comments") or []

        for comment in comments:
            if collected >= require_num:
                break

            collected += 1
            self.comment_collected += 1
            yield CommentItem(
                comment_info=handle_comment_info(comment, work_info, is_reply=False)
            )

            if reply_num > 0 and (comment.get("reply_comment_total") or 0) > 0:
                reply_count = min(self.comment_page_size, reply_num)
                yield build_comment_reply_request(
                    self.auth,
                    comment,
                    work_info.get("work_url"),
                    "0",
                    str(reply_count),
                    callback=self.parse_comment_reply,
                    meta={
                        "work_info": work_info,
                        "parent_comment_id": comment.get("cid", ""),
                        "reply_num": reply_num,
                        "reply_collected": 0,
                    },
                )

        if collected >= require_num:
            return

        if data.get("has_more") == 1 and comments:
            remaining = require_num - collected
            count = min(self.comment_page_size, remaining)
            next_cursor = str(data.get("cursor", 0))
            yield build_comment_list_request(
                self.auth,
                work_info["work_url"],
                next_cursor,
                str(count),
                callback=self.parse_comment_list,
                meta={
                    "work_info": work_info,
                    "comment_collected": collected,
                    "comment_require_num": require_num,
                    "reply_num": reply_num,
                    "_last_cursor": next_cursor,
                },
            )

    def parse_comment_reply(self, response):
        data = self.parse_json_response(response, context="评论回复")
        if not data:
            return

        status_code = data.get("status_code", 0)
        if status_code not in (None, 0):
            self.logger.warning(
                "评论 %s 回复获取失败 status_code=%s",
                response.meta.get("parent_comment_id"),
                status_code,
            )
            return

        work_info = response.meta["work_info"]
        parent_comment_id = response.meta["parent_comment_id"]
        reply_num = response.meta["reply_num"]
        collected = response.meta["reply_collected"]
        comments = data.get("comments") or []

        for comment in comments:
            if collected >= reply_num:
                break

            collected += 1
            self.comment_collected += 1
            yield CommentItem(
                comment_info=handle_comment_info(
                    comment,
                    work_info,
                    is_reply=True,
                    parent_comment_id=parent_comment_id,
                )
            )

        if collected >= reply_num:
            return

        if data.get("has_more") == 1 and comments:
            remaining = reply_num - collected
            count = min(self.comment_page_size, remaining)
            parent_comment = response.meta.get("parent_comment") or {
                "aweme_id": work_info.get("work_id"),
                "cid": parent_comment_id,
            }
            yield build_comment_reply_request(
                self.auth,
                parent_comment,
                work_info.get("work_url"),
                str(data.get("cursor", 0)),
                str(count),
                callback=self.parse_comment_reply,
                meta={
                    "work_info": work_info,
                    "parent_comment_id": parent_comment_id,
                    "parent_comment": parent_comment,
                    "reply_num": reply_num,
                    "reply_collected": collected,
                },
            )

    def parse_json_response(self, response, context="API"):
        if response.status != 200:
            self.logger.error(
                "%s HTTP %s: %s",
                context,
                response.status,
                response.text[:300],
            )
            return None

        try:
            return response.json()
        except ValueError:
            self.logger.error(
                "%s 响应不是合法 JSON (HTTP %s): %s",
                context,
                response.status,
                response.text[:300],
            )
            return None

    def log_api_result(self, result: dict, context: str = "API"):
        if not result:
            return
        level = result.get("level", "info")
        message = result.get("message", "")
        log_fn = getattr(self.logger, level, self.logger.info)
        log_fn("[%s] %s", context, message)

    def closed(self, reason):
        if self.collected > 0:
            msg = f"爬虫结束，共采集 {self.collected} 条作品"
            if self.comment_num > 0:
                msg += f"，{self.comment_collected} 条评论"
            self.logger.info(msg)
            return
        if self.name == "search":
            self.logger.error(
                "搜索未获取到任何作品。可尝试: "
                "python run_scrapy.py crawl search -a query=\"关键词\" "
                "-a use_browser=1 -a headless=0"
            )
        elif self.name == "work":
            self.logger.error("作品爬虫未获取到任何数据，请检查 work_urls 或 Cookie")
        elif self.name == "user_work":
            self.logger.error("用户作品爬虫未获取到任何数据，请检查 user_url 或 Cookie")
