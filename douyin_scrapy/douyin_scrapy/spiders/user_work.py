import json
import os
import subprocess
import sys
from pathlib import Path

from douyin_scrapy.request_builder import build_user_profile_request, build_user_work_request
from douyin_scrapy.response_util import analyze_user_works_response
from douyin_scrapy.spiders.base import DouyinBaseSpider


def _run_browser_user_work_subprocess(user_url, max_works, headless):
    project_root = Path(__file__).resolve().parents[3]
    scrapy_dir = project_root / "douyin_scrapy"
    env = os.environ.copy()
    pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        str(project_root) if not pythonpath else f"{str(project_root)}{os.pathsep}{pythonpath}"
    )
    cmd = [
        sys.executable,
        "-m",
        "douyin_scrapy.browser_user_work_cli",
        "--user-url",
        user_url,
        "--max-works",
        str(max_works),
        "--headless",
        "1" if headless else "0",
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(scrapy_dir),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "浏览器用户作品子进程失败")
    if not proc.stdout.strip():
        return []
    return json.loads(proc.stdout)


class UserWorkSpider(DouyinBaseSpider):
    """
    爬取指定用户的全部作品。
    API 失败时可自动切换 Chrome 抓取（-a use_browser=1）。

    用法:
      scrapy crawl user_work -a user_url="https://www.douyin.com/user/MS4wLjAB..."
      scrapy crawl user_work -a user_url="..." -a use_browser=1 -a headless=0
    """

    name = "user_work"

    def __init__(
        self,
        user_url=None,
        excel_name="",
        save_choice="",
        comment_num="0",
        reply_num="0",
        use_browser="0",
        headless="0",
        max_works="200",
        sync_query="美食",
        *args,
        **kwargs,
    ):
        if save_choice:
            self.custom_settings = {"DOUYIN_SAVE_CHOICE": save_choice}
        super().__init__(comment_num=comment_num, reply_num=reply_num, *args, **kwargs)
        if not user_url:
            raise ValueError("请通过 -a user_url=... 传入用户主页链接")
        self.user_url = user_url
        self.excel_name = excel_name or user_url.split("/")[-1].split("?")[0]
        self.use_browser = str(use_browser).lower() in ("1", "true", "yes")
        self.headless = str(headless).lower() in ("1", "true", "yes")
        self.max_works = int(max_works or 200)
        self.sync_query = sync_query or "美食"
        self._tried_browser_fallback = False
        self.collected = 0

    def start_requests(self):
        if self.use_browser:
            self.logger.info("use_browser=1，使用 Chrome 抓取用户作品")
            yield from self._yield_browser_items()
            return

        yield build_user_profile_request(
            self.auth,
            self.user_url,
            callback=self.parse_user_profile,
        )

    def _yield_browser_items(self, force_visible: bool = False):
        headless = False if force_visible else self.headless
        try:
            aweme_list = _run_browser_user_work_subprocess(
                self.user_url, self.max_works, headless
            )
        except Exception as exc:
            self.logger.error("浏览器用户作品抓取失败: %s", exc)
            return

        if not aweme_list:
            self.logger.error("浏览器未获取到用户作品，请使用 -a headless=0 完成登录/验证")
            return

        self.logger.info("浏览器获取到 %s 条用户作品", len(aweme_list))
        for aweme in aweme_list:
            work_item = self.work_item_from_aweme(aweme)
            yield from self.yield_work_item(work_item)

    def parse_user_profile(self, response):
        data = self.parse_json_response(response, context="用户资料")
        if not data:
            return

        if data.get("status_code") not in (None, 0) or "user" not in data:
            recover = self.try_api_recovery(
                response,
                data,
                lambda: build_user_profile_request(
                    self.auth,
                    self.user_url,
                    callback=self.parse_user_profile,
                ),
                sync_query=self.sync_query,
            )
            if recover:
                yield recover
                return
            self.logger.error(
                "获取用户资料失败 status_code=%s，请检查 user_url 或 Cookie",
                data.get("status_code"),
            )
            if not self._tried_browser_fallback:
                self._tried_browser_fallback = True
                yield from self._yield_browser_items(force_visible=True)
            return

        user_profile = data
        yield build_user_work_request(
            self.auth,
            self.user_url,
            "0",
            callback=self.parse_user_works,
            meta={"user_profile": user_profile},
        )

    def _rebuild_user_work_request(self, response):
        meta = {
            k: v
            for k, v in response.meta.items()
            if k not in ("_douyin_recover_stage", "skip_jitter", "_tried_cookie_sync")
        }
        return build_user_work_request(
            self.auth,
            self.user_url,
            response.meta.get("max_cursor", "0"),
            callback=self.parse_user_works,
            meta=meta,
        )

    def parse_user_works(self, response):
        data = self.parse_json_response(response, context="用户作品")
        if not data:
            return

        result = analyze_user_works_response(data)
        self.log_api_result(result, "用户作品")

        if not result["ok"] and self.collected == 0:
            recover = self.try_api_recovery(
                response,
                data,
                lambda: build_user_work_request(
                    self.auth,
                    self.user_url,
                    "0",
                    callback=self.parse_user_works,
                    meta=response.meta,
                ),
                sync_query=self.sync_query,
            )
            if recover:
                yield recover
                return
            if not self._tried_browser_fallback:
                self._tried_browser_fallback = True
                self.logger.warning("用户作品 API 失败，切换 Chrome 浏览器抓取")
                yield from self._yield_browser_items(force_visible=True)
            return

        user_profile = response.meta.get("user_profile")
        aweme_list = data.get("aweme_list") or []
        for aweme in aweme_list:
            work_item = self.work_item_from_aweme(aweme, user_profile)
            yield from self.yield_work_item(work_item)

        if data.get("has_more") == 1 and aweme_list:
            next_cursor = str(data["max_cursor"])
            yield build_user_work_request(
                self.auth,
                self.user_url,
                next_cursor,
                callback=self.parse_user_works,
                meta={**response.meta, "max_cursor": next_cursor},
            )
        elif self.collected == 0:
            self.logger.warning("用户 %s 未获取到任何作品", self.user_url)
