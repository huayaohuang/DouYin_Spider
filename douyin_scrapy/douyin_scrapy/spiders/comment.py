"""深度评论爬取：单/多作品、大量评论 + 回复。"""
from douyin_scrapy.request_builder import (
    build_comment_list_request,
    build_work_detail_request,
    parse_aweme_id,
)
from douyin_scrapy.spiders.base import DouyinBaseSpider


class CommentSpider(DouyinBaseSpider):
    """
    专用于评论深度采集（不下载作品媒体）。

    用法:
      scrapy crawl comment -a work_urls="https://www.douyin.com/video/123" -a comment_num=500 -a reply_num=20
    """

    name = "comment"

    def __init__(
        self,
        work_urls=None,
        comment_num="200",
        reply_num="10",
        comment_page_size="20",
        excel_name="comments",
        save_choice="excel",
        sync_query="美食",
        *args,
        **kwargs,
    ):
        if save_choice:
            self.custom_settings = {"DOUYIN_SAVE_CHOICE": save_choice}
        super().__init__(
            comment_num=comment_num,
            reply_num=reply_num,
            comment_page_size=comment_page_size,
            sync_query=sync_query,
            *args,
            **kwargs,
        )
        if not work_urls:
            raise ValueError("请通过 -a work_urls=... 传入作品链接")
        self.work_urls = [u.strip() for u in work_urls.replace("\n", ",").split(",") if u.strip()]
        self.excel_name = excel_name
        self._pending_works = list(self.work_urls)

    def start_requests(self):
        for work_url in self.work_urls:
            yield build_work_detail_request(
                self.auth,
                work_url,
                callback=self.parse_work_bootstrap,
                meta={"work_url": work_url},
            )

    def parse_work_bootstrap(self, response):
        data = self.parse_json_response(response, context="作品详情(评论)")
        if not data:
            return

        recover = self.try_api_recovery(
            response,
            data,
            lambda: build_work_detail_request(
                self.auth,
                response.meta["work_url"],
                callback=self.parse_work_bootstrap,
                meta={"work_url": response.meta["work_url"]},
            ),
            sync_query=self.sync_query,
        )
        if recover:
            yield recover
            return

        aweme = data.get("aweme_detail") or {}
        work_url = response.meta["work_url"]
        work_info = {
            "work_id": aweme.get("aweme_id") or parse_aweme_id(work_url),
            "work_url": work_url,
            "work_title": aweme.get("desc") or "",
        }
        yield from self.yield_comment_requests(work_info)

    def yield_work_item(self, work_item):
        """评论爬虫不产出作品 Item。"""
        return

    def closed(self, reason):
        self.logger.info("评论爬取结束，共 %s 条评论/回复", self.comment_collected)
