from douyin_scrapy.items import SocialUserItem
from douyin_scrapy.request_builder import (
    build_follower_list_request,
    build_following_list_request,
    build_user_profile_request,
)
from douyin_scrapy.response_util import analyze_social_list_response
from douyin_scrapy.spiders.base import DouyinBaseSpider
from utils.data_util import handle_user_info


class UserSocialSpider(DouyinBaseSpider):
    """
    爬取指定用户的粉丝或关注列表。

    用法:
      scrapy crawl user_social -a user_url="https://www.douyin.com/user/MS4w..." -a list_type=follower -a require_num=100
      scrapy crawl user_social -a user_url="..." -a list_type=following -a require_num=50
    """

    name = "user_social"

    def __init__(
        self,
        user_url=None,
        list_type="follower",
        require_num="100",
        excel_name="",
        save_choice="",
        *args,
        **kwargs,
    ):
        if save_choice:
            self.custom_settings = {"DOUYIN_SAVE_CHOICE": save_choice}
        super().__init__(*args, **kwargs)
        if not user_url:
            raise ValueError("请通过 -a user_url=... 传入用户主页链接")
        if list_type not in ("follower", "following"):
            raise ValueError("list_type 只能是 follower 或 following")
        self.user_url = user_url
        self.list_type = list_type
        self.require_num = int(require_num)
        suffix = "followers" if list_type == "follower" else "following"
        self.excel_name = excel_name or f"{user_url.split('/')[-1].split('?')[0]}_{suffix}"
        self.collected = 0

    def start_requests(self):
        yield build_user_profile_request(
            self.auth,
            self.user_url,
            callback=self.parse_user_profile,
        )

    def parse_user_profile(self, response):
        data = self.parse_json_response(response, context="用户资料")
        if not data or data.get("status_code") not in (None, 0) or "user" not in data:
            self.logger.error("获取用户资料失败，请检查 user_url 或 Cookie")
            return

        user = data["user"]
        uid = str(user.get("uid", ""))
        sec_uid = user.get("sec_uid", "")
        if not uid or not sec_uid:
            self.logger.error("用户资料缺少 uid/sec_uid")
            return

        builder = (
            build_follower_list_request
            if self.list_type == "follower"
            else build_following_list_request
        )
        yield builder(
            self.auth,
            self.user_url,
            uid,
            sec_uid,
            "0",
            "20",
            callback=self.parse_social_list,
            meta={"require_num": self.require_num},
        )

    def parse_social_list(self, response):
        data = self.parse_json_response(response, context=self.list_type)
        if not data:
            return

        result = analyze_social_list_response(data, self.list_type)
        self.log_api_result(result, self.list_type)

        if not result["ok"] and self.collected == 0:
            return

        require_num = response.meta.get("require_num", self.require_num)
        key = "followers" if self.list_type == "follower" else "followings"
        users = data.get(key) or []

        for raw_user in users:
            try:
                user_info = handle_user_info(raw_user)
            except Exception as exc:
                self.logger.warning("解析用户失败: %s", exc)
                continue
            if not user_info.get("sec_uid"):
                continue
            self.collected += 1
            yield SocialUserItem(
                user_info=user_info,
                relation_type=self.list_type,
                source_user_url=self.user_url,
            )
            if self.collected >= require_num:
                self.logger.info("已达到 require_num=%s", require_num)
                return

        # 首屏可能 followers/followings 为空但 has_more=1，仍需用 min_time 翻页
        if data.get("has_more") == 1 and self.collected < require_num:
            next_cursor = data.get("min_time") or data.get("max_time") or 0
            builder = (
                build_follower_list_request
                if self.list_type == "follower"
                else build_following_list_request
            )
            yield builder(
                self.auth,
                response.meta["user_url"],
                response.meta["user_id"],
                response.meta["sec_user_id"],
                str(next_cursor),
                "20",
                callback=self.parse_social_list,
                meta={"require_num": require_num},
            )

    def closed(self, reason):
        if self.collected > 0:
            self.logger.info(
                "社交关系爬取结束，共采集 %s 条 %s",
                self.collected,
                self.list_type,
            )
        else:
            self.logger.error(
                "未获取到 %s 数据，请检查 user_url、list_type 或 Cookie",
                self.list_type,
            )
