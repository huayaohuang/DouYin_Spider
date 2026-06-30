from douyin_scrapy.request_builder import build_search_request
from douyin_scrapy.response_util import analyze_search_response
from douyin_scrapy.spiders.base import DouyinBaseSpider


def _run_browser_search_subprocess(query, require_num, headless):
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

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
        "douyin_scrapy.browser_search_cli",
        "--query",
        query,
        "--require-num",
        str(require_num),
        "--headless",
        "1" if headless else "0",
    ]
    profile = env.get("CHROME_USER_DATA", "").strip()
    if profile:
        cmd.extend(["--profile-dir", profile])

    proc = subprocess.run(
        cmd,
        cwd=str(scrapy_dir),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=int(os.getenv("DOUYIN_BROWSER_SEARCH_TIMEOUT", "180")),
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "浏览器搜索子进程失败")
    if not proc.stdout.strip():
        return []
    return json.loads(proc.stdout)


class SearchSpider(DouyinBaseSpider):
    """
    按关键词搜索作品。

    默认：API 优先，被风控时自动切换本机 Chrome 浏览器搜索。
    也可直接使用浏览器: -a use_browser=1 -a headless=0

    用法:
      scrapy crawl search -a query="榴莲" -a require_num=20
      scrapy crawl search -a query="榴莲" -a require_num=20 -a sort_type=1
      scrapy crawl search -a query="榴莲" -a require_num=20 -a sort_by_likes=1
      scrapy crawl search -a query="榴莲" -a require_num=20 -a use_browser=1 -a headless=0
    """

    name = "search"

    def __init__(
        self,
        query=None,
        require_num="20",
        sort_type="0",
        publish_time="0",
        filter_duration="",
        search_range="0",
        content_type="0",
        excel_name="",
        save_choice="",
        use_browser="0",
        headless="0",
        comment_num="0",
        reply_num="0",
        sort_by_likes="0",
        crawl_mode="normal",
        *args,
        **kwargs,
    ):
        from douyin_scrapy.crawl_config import build_custom_settings

        self.custom_settings = build_custom_settings(save_choice, crawl_mode)
        super().__init__(comment_num=comment_num, reply_num=reply_num, *args, **kwargs)
        if not query:
            raise ValueError("请通过 -a query=... 传入搜索关键词")
        self.query = query
        self.require_num = int(require_num)
        self.sort_type = sort_type
        self.publish_time = publish_time
        self.filter_duration = filter_duration
        self.search_range = search_range
        self.content_type = content_type
        self.excel_name = excel_name or query
        self.use_browser = str(use_browser).lower() in ("1", "true", "yes")
        self.headless = str(headless).lower() in ("1", "true", "yes")
        self.sort_by_likes = str(sort_by_likes).lower() in ("1", "true", "yes")
        self.crawl_mode = crawl_mode or "normal"
        self._tried_video_fallback = False
        self._tried_browser_fallback = False

    def start_requests(self):
        if self.use_browser:
            self.logger.info("use_browser=1，使用本机 Chrome 浏览器搜索")
            yield from self._yield_browser_items()
            return

        yield build_search_request(
            self.auth,
            self.query,
            "0",
            self.sort_type,
            self.publish_time,
            self.filter_duration,
            self.search_range,
            self.content_type,
            callback=self.parse_search,
            meta={"require_num": self.require_num},
            search_api="general",
        )

    def _should_browser_fallback(self, result, response):
        if self._tried_browser_fallback or self.use_browser:
            return False
        nil_type = result.get("nil_type")
        if nil_type == "verify_check":
            return True
        if "2483" in result.get("message", ""):
            return True
        return False

    def _yield_browser_items(self, force_visible: bool = False):
        headless = False if force_visible else self.headless
        try:
            self.logger.info(
                "正在启动本机 Google Chrome 搜索（headless=%s）..."
                " 首次使用请在浏览器中登录抖音；有验证码请手动完成",
                headless,
            )
            aweme_list = _run_browser_search_subprocess(
                self.query, self.require_num, headless
            )
        except Exception as exc:
            self.logger.error("浏览器搜索失败: %s", exc)
            self.logger.error(
                "可尝试: python run_scrapy.py crawl search -a query=\"%s\" "
                "-a use_browser=1 -a headless=0",
                self.query,
            )
            return

        if not aweme_list:
            self.logger.error(
                "浏览器搜索未获取到数据。请使用 -a headless=0 打开可见 Chrome，"
                "登录 www.douyin.com 并完成验证码后重试"
            )
            return

        self.logger.info("浏览器搜索获取到 %s 条作品", len(aweme_list))
        for aweme in aweme_list:
            work_item = self.work_item_from_aweme(aweme)
            yield from self.yield_work_item(work_item)

    def _rebuild_search_request(self, response):
        meta = {
            k: v
            for k, v in response.meta.items()
            if k not in ("_douyin_recover_stage", "skip_jitter")
        }
        meta.setdefault("require_num", self.require_num)
        return build_search_request(
            self.auth,
            meta.get("query", self.query),
            meta.get("offset", "0"),
            meta.get("sort_type", self.sort_type),
            meta.get("publish_time", self.publish_time),
            meta.get("filter_duration", self.filter_duration),
            meta.get("search_range", self.search_range),
            meta.get("content_type", self.content_type),
            callback=self.parse_search,
            meta=meta,
            search_api=meta.get("search_api", "general"),
        )

    def parse_search(self, response):
        data = self.parse_json_response(response, context="搜索")
        if not data:
            return

        api_label = "综合搜索" if response.meta.get("search_api") == "general" else "视频搜索"
        result = analyze_search_response(data)
        self.log_api_result(result, api_label)

        if not result["ok"]:
            if result.get("nil_type") == "verify_check":
                recover = self.try_recover_verify_check(
                    response,
                    lambda: self._rebuild_search_request(response),
                    self.query,
                )
                if recover:
                    yield recover
                    return
                if not self._tried_browser_fallback:
                    self._tried_browser_fallback = True
                    self.logger.warning(
                        "verify_check：Cookie 同步未恢复，切换可见 Chrome 浏览器搜索"
                    )
                    yield from self._yield_browser_items(force_visible=True)
                return

            recover = self.try_api_recovery(
                response,
                data,
                lambda: self._rebuild_search_request(response),
                sync_query=self.query,
            )
            if recover:
                yield recover
                return

            if (
                response.meta.get("search_api") == "general"
                and not self._tried_video_fallback
            ):
                self._tried_video_fallback = True
                self.logger.warning("综合搜索被风控拦截，正在尝试视频搜索接口...")
                yield build_search_request(
                    self.auth,
                    self.query,
                    "0",
                    self.sort_type,
                    self.publish_time,
                    self.filter_duration,
                    self.search_range,
                    self.content_type,
                    callback=self.parse_search,
                    meta={"require_num": response.meta.get("require_num", self.require_num)},
                    search_api="video",
                )
                return

            if self._should_browser_fallback(result, response):
                self._tried_browser_fallback = True
                self.logger.warning(
                    "API 搜索失败，自动切换本机 Chrome 浏览器搜索（headless=%s）",
                    self.headless,
                )
                yield from self._yield_browser_items(
                    force_visible=result.get("nil_type") == "verify_check"
                )
            return

        require_num = response.meta.get("require_num", self.require_num)
        items = data.get("data") or data.get("aweme_list") or []
        self._mark_account_success()

        for item in items:
            aweme_info = item.get("aweme_info") if isinstance(item, dict) else None
            if not aweme_info and isinstance(item, dict) and item.get("aweme_id"):
                aweme_info = item
            if not aweme_info:
                self.logger.warning(
                    "跳过无法解析的搜索条目: %s",
                    list(item.keys()) if isinstance(item, dict) else type(item),
                )
                continue

            work_item = self.work_item_from_aweme(aweme_info)
            yield from self.yield_work_item(work_item)
            if self.collected >= require_num:
                self.logger.info("已达到 require_num=%s，停止搜索", require_num)
                return

        if data.get("has_more") == 1 and self.collected < require_num and items:
            next_offset = str(int(response.meta["offset"]) + len(items))
            search_id = response.headers.get("X-Tt-Logid", b"").decode("utf-8", errors="ignore")
            next_meta = {
                "require_num": require_num,
                "search_id": search_id or response.meta.get("search_id", ""),
            }
            yield build_search_request(
                self.auth,
                response.meta["query"],
                next_offset,
                response.meta["sort_type"],
                response.meta["publish_time"],
                response.meta["filter_duration"],
                response.meta["search_range"],
                response.meta.get("content_type", self.content_type),
                callback=self.parse_search,
                meta=next_meta,
                search_api=response.meta.get("search_api", "general"),
            )
        elif self.collected == 0:
            self.logger.warning("搜索分页结束，仍未获取到任何作品")
        elif self.collected < require_num:
            self.logger.warning(
                "搜索 API 分页已结束：关键词「%s」实际 %s 条，目标 %s 条。"
                "单关键词上限约 120~144 条，需 %s 条请使用 bulk 多关键词（run_douyin_bulk / Dashboard 大批量选题）",
                self.query,
                self.collected,
                require_num,
                require_num,
            )
