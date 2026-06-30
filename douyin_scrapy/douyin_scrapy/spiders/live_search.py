from douyin_scrapy.items import LiveItem
from douyin_scrapy.request_builder import build_live_search_request
from douyin_scrapy.response_util import analyze_live_search_response
from douyin_scrapy.spiders.base import DouyinBaseSpider
from utils.data_util import handle_live_info


class LiveSearchSpider(DouyinBaseSpider):
    """关键词搜索直播间。"""

    name = "live_search"

    def __init__(
        self,
        query=None,
        require_num="20",
        excel_name="",
        save_choice="",
        crawl_mode="normal",
        sync_query="",
        *args,
        **kwargs,
    ):
        from douyin_scrapy.crawl_config import build_custom_settings

        self.custom_settings = build_custom_settings(save_choice, crawl_mode)
        super().__init__(sync_query=sync_query or query or "美食", *args, **kwargs)
        if not query:
            raise ValueError("请通过 -a query=... 传入搜索关键词")
        self.query = query
        self.require_num = int(require_num)
        self.excel_name = excel_name or f"live_{query}"
        self.collected = 0

    def start_requests(self):
        yield build_live_search_request(
            self.auth,
            self.query,
            "0",
            "25",
            callback=self.parse_live_search,
            meta={"require_num": self.require_num},
        )

    def parse_live_search(self, response):
        data = self.parse_json_response(response, context="直播搜索")
        if not data:
            return

        result = analyze_live_search_response(data)
        self.log_api_result(result, "直播搜索")

        if not result["ok"] and self.collected == 0:
            recover = self.try_api_recovery(
                response,
                data,
                lambda: build_live_search_request(
                    self.auth,
                    self.query,
                    response.meta.get("offset", "0"),
                    "25",
                    callback=self.parse_live_search,
                    meta=response.meta,
                ),
                sync_query=self.query,
            )
            if recover:
                yield recover
            return

        require_num = response.meta.get("require_num", self.require_num)
        for item in data.get("data") or []:
            if not isinstance(item, dict):
                continue
            item["_search_keyword"] = self.query
            try:
                live_info = handle_live_info(item)
            except Exception as exc:
                self.logger.warning("解析直播条目失败: %s", exc)
                continue
            if not live_info.get("room_id"):
                continue
            self.collected += 1
            self._mark_account_success()
            yield LiveItem(live_info=live_info)
            if self.collected >= require_num:
                return

        if data.get("has_more") == 1 and self.collected < require_num:
            offset = str(int(response.meta.get("offset", "0")) + 25)
            yield build_live_search_request(
                self.auth,
                self.query,
                offset,
                "25",
                callback=self.parse_live_search,
                meta={"require_num": require_num, "offset": offset},
            )
