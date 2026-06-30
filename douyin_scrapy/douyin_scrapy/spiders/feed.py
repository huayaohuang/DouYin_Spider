from douyin_scrapy.request_builder import build_feed_request
from douyin_scrapy.response_util import analyze_feed_response
from douyin_scrapy.spiders.base import DouyinBaseSpider


class FeedSpider(DouyinBaseSpider):
    """
    爬取首页推荐视频流。

    用法:
      scrapy crawl feed -a require_num=40 -a refresh_rounds=3
    """

    name = "feed"

    def __init__(
        self,
        require_num="30",
        refresh_rounds="2",
        excel_name="feed",
        save_choice="",
        crawl_mode="normal",
        sync_query="美食",
        *args,
        **kwargs,
    ):
        from douyin_scrapy.crawl_config import build_custom_settings

        self.custom_settings = build_custom_settings(save_choice, crawl_mode)
        super().__init__(sync_query=sync_query, *args, **kwargs)
        self.require_num = int(require_num)
        self.refresh_rounds = int(refresh_rounds)
        self.excel_name = excel_name
        self.collected = 0
        self._seen_ids = set()

    def start_requests(self):
        yield build_feed_request(
            self.auth,
            "20",
            "1",
            callback=self.parse_feed,
            meta={"require_num": self.require_num, "round": 1},
        )

    def parse_feed(self, response):
        data = self.parse_json_response(response, context="推荐流")
        if not data:
            return

        result = analyze_feed_response(data)
        self.log_api_result(result, "推荐流")

        if not result["ok"] and self.collected == 0:
            recover = self.try_api_recovery(
                response,
                data,
                lambda: build_feed_request(
                    self.auth,
                    "20",
                    str(response.meta.get("round", 1)),
                    callback=self.parse_feed,
                    meta=response.meta,
                ),
                sync_query=self.sync_query,
            )
            if recover:
                yield recover
            return

        require_num = response.meta.get("require_num", self.require_num)
        aweme_list = result.get("aweme_list") or []
        if not aweme_list:
            for item in data.get("data") or []:
                if isinstance(item, dict):
                    aweme = item.get("aweme") or item.get("aweme_info")
                    if aweme:
                        aweme_list.append(aweme)

        for aweme in aweme_list:
            aweme_id = aweme.get("aweme_id")
            if not aweme_id or aweme_id in self._seen_ids:
                continue
            self._seen_ids.add(aweme_id)
            work_item = self.work_item_from_aweme(aweme)
            yield from self.yield_work_item(work_item)
            if self.collected >= require_num:
                return

        current_round = int(response.meta.get("round", 1))
        if self.collected < require_num and current_round < self.refresh_rounds:
            next_round = current_round + 1
            yield build_feed_request(
                self.auth,
                "20",
                str(next_round),
                callback=self.parse_feed,
                meta={"require_num": require_num, "round": next_round},
            )
