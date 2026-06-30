from douyin_scrapy.request_builder import (
    build_favorite_list_request,
    parse_sec_user_id,
)
from douyin_scrapy.response_util import analyze_favorite_response
from douyin_scrapy.spiders.base import DouyinBaseSpider


class FavoriteSpider(DouyinBaseSpider):
    """
    爬取用户收藏/喜欢列表（通常为登录用户本人）。

    用法:
      scrapy crawl favorite -a user_url="https://www.douyin.com/user/MS4w..." -a require_num=50
    """

    name = "favorite"

    def __init__(
        self,
        user_url=None,
        require_num="50",
        excel_name="",
        save_choice="",
        sync_query="美食",
        *args,
        **kwargs,
    ):
        if save_choice:
            self.custom_settings = {"DOUYIN_SAVE_CHOICE": save_choice}
        super().__init__(sync_query=sync_query, *args, **kwargs)
        if not user_url:
            raise ValueError("请通过 -a user_url=... 传入用户主页（收藏需本人 Cookie）")
        self.user_url = user_url
        self.sec_user_id = parse_sec_user_id(user_url)
        self.require_num = int(require_num)
        self.excel_name = excel_name or f"favorite_{self.sec_user_id[:12]}"
        self.collected = 0

    def start_requests(self):
        yield build_favorite_list_request(
            self.auth,
            self.sec_user_id,
            "0",
            "18",
            callback=self.parse_favorite,
            meta={"require_num": self.require_num},
        )

    def parse_favorite(self, response):
        data = self.parse_json_response(response, context="收藏列表")
        if not data:
            return

        result = analyze_favorite_response(data)
        self.log_api_result(result, "收藏")

        if not result["ok"] and self.collected == 0:
            recover = self.try_api_recovery(
                response,
                data,
                lambda: build_favorite_list_request(
                    self.auth,
                    self.sec_user_id,
                    "0",
                    "18",
                    callback=self.parse_favorite,
                    meta=response.meta,
                ),
                sync_query=self.sync_query,
            )
            if recover:
                yield recover
            return

        require_num = response.meta.get("require_num", self.require_num)
        for aweme in data.get("aweme_list") or []:
            work_item = self.work_item_from_aweme(aweme)
            yield from self.yield_work_item(work_item)
            if self.collected >= require_num:
                return

        if data.get("has_more") == 1 and self.collected < require_num:
            yield build_favorite_list_request(
                self.auth,
                self.sec_user_id,
                str(data.get("max_cursor", 0)),
                "18",
                callback=self.parse_favorite,
                meta={"require_num": require_num},
            )
