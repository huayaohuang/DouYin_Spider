from douyin_scrapy.items import UserItem
from douyin_scrapy.request_builder import build_user_search_request
from douyin_scrapy.response_util import analyze_user_search_response
from douyin_scrapy.spiders.base import DouyinBaseSpider
from utils.data_util import handle_user_info


class UserSearchSpider(DouyinBaseSpider):
    """
    按关键词搜索抖音用户。

    用法:
      scrapy crawl user_search -a query="美食博主" -a require_num=20
      scrapy crawl user_search -a query="美食博主" -a require_num=20 -a user_fans=1w_10w
    """

    name = "user_search"

    def __init__(
        self,
        query=None,
        require_num="20",
        user_fans="",
        user_type="",
        excel_name="",
        save_choice="",
        crawl_mode="normal",
        *args,
        **kwargs,
    ):
        from douyin_scrapy.crawl_config import build_custom_settings

        self.custom_settings = build_custom_settings(save_choice, crawl_mode)
        super().__init__(*args, **kwargs)
        if not query:
            raise ValueError("请通过 -a query=... 传入搜索关键词")
        self.query = query
        self.require_num = int(require_num)
        self.user_fans = user_fans
        self.user_type = user_type
        self.excel_name = excel_name or f"users_{query}"
        self.crawl_mode = crawl_mode or "normal"
        self.collected = 0

    def start_requests(self):
        yield build_user_search_request(
            self.auth,
            self.query,
            "0",
            "25",
            callback=self.parse_user_search,
            meta={"require_num": self.require_num},
            douyin_user_fans=self.user_fans,
            douyin_user_type=self.user_type,
        )

    def parse_user_search(self, response):
        data = self.parse_json_response(response, context="用户搜索")
        if not data:
            return

        result = analyze_user_search_response(data)
        self.log_api_result(result, "用户搜索")

        if not result["ok"] and self.collected == 0:
            recover = self.try_api_recovery(
                response,
                data,
                lambda: build_user_search_request(
                    self.auth,
                    response.meta["query"],
                    response.meta.get("offset", "0"),
                    "25",
                    callback=self.parse_user_search,
                    meta={
                        k: v
                        for k, v in response.meta.items()
                        if k not in ("_douyin_recover_stage", "skip_jitter", "_tried_cookie_sync")
                    },
                    douyin_user_fans=self.user_fans,
                    douyin_user_type=self.user_type,
                ),
                sync_query=self.query,
            )
            if recover:
                yield recover
            return

        require_num = response.meta.get("require_num", self.require_num)
        for item in data.get("user_list") or []:
            try:
                user_info = handle_user_info(item)
            except Exception as exc:
                self.logger.warning("解析用户失败: %s", exc)
                continue
            if not user_info.get("sec_uid"):
                continue
            self.collected += 1
            self._mark_account_success()
            yield UserItem(user_info=user_info)
            if self.collected >= require_num:
                self.logger.info("已达到 require_num=%s，停止搜索", require_num)
                return

        if data.get("has_more") == 1 and self.collected < require_num:
            next_offset = str(int(response.meta["offset"]) + len(data.get("user_list") or []))
            yield build_user_search_request(
                self.auth,
                response.meta["query"],
                next_offset,
                "25",
                callback=self.parse_user_search,
                meta={"require_num": require_num},
                douyin_user_fans=self.user_fans,
                douyin_user_type=self.user_type,
            )

    def closed(self, reason):
        if self.collected > 0:
            self.logger.info("用户搜索结束，共采集 %s 个用户", self.collected)
        else:
            self.logger.error("用户搜索未获取到任何数据，请检查 query 或 Cookie")
