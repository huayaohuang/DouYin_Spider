from douyin_scrapy.request_builder import build_work_detail_request
from douyin_scrapy.response_util import analyze_work_detail_response
from douyin_scrapy.spiders.base import DouyinBaseSpider


class WorkSpider(DouyinBaseSpider):
    """
    爬取指定作品链接列表。

    用法:
      scrapy crawl work -a work_urls="https://www.douyin.com/video/123,https://www.douyin.com/video/456"
    """

    name = "work"

    def __init__(
        self,
        work_urls=None,
        excel_name="works",
        save_choice="",
        comment_num="0",
        reply_num="0",
        sync_query="美食",
        *args,
        **kwargs,
    ):
        if save_choice:
            self.custom_settings = {"DOUYIN_SAVE_CHOICE": save_choice}
        super().__init__(comment_num=comment_num, reply_num=reply_num, *args, **kwargs)
        if not work_urls:
            raise ValueError("请通过 -a work_urls=... 传入作品链接，多个链接用英文逗号分隔")
        self.work_urls = [url.strip() for url in work_urls.split(",") if url.strip()]
        self.excel_name = excel_name
        self.sync_query = sync_query or "美食"
        self.collected = 0

    def start_requests(self):
        for work_url in self.work_urls:
            yield build_work_detail_request(
                self.auth,
                work_url,
                callback=self.parse_work_detail,
                meta={"work_url": work_url},
            )

    def _rebuild_work_request(self, response):
        return build_work_detail_request(
            self.auth,
            response.meta["work_url"],
            callback=self.parse_work_detail,
            meta={
                k: v
                for k, v in response.meta.items()
                if k not in ("_douyin_recover_stage", "skip_jitter", "_tried_cookie_sync")
            },
        )

    def parse_work_detail(self, response):
        data = self.parse_json_response(response, context="作品详情")
        if not data:
            return

        result = analyze_work_detail_response(data)
        self.log_api_result(result, f"作品 {response.meta.get('work_url', '')}")

        if not result["ok"]:
            recover = self.try_api_recovery(
                response,
                data,
                lambda: self._rebuild_work_request(response),
                sync_query=self.sync_query,
            )
            if recover:
                yield recover
            return

        aweme_detail = data.get("aweme_detail")
        work_item = self.work_item_from_aweme(aweme_detail)
        yield from self.yield_work_item(work_item)
