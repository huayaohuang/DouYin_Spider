# -*- coding: utf-8 -*-
"""小红书 Playwright 会话复用 — bulk 多关键词时避免重复启动 Chrome。"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from playwright.sync_api import Playwright, sync_playwright

from xhs.browser_search import FetchSearchResult, _fetch_on_page, _launch_persistent_context
from xhs.crawl_config import get_xhs_preset


class XhsBrowserSession:
    """同一 Chrome Profile 内连续搜索多个关键词。"""

    def __init__(
        self,
        *,
        headless: bool = False,
        profile_dir: Optional[Path] = None,
        crawl_mode: str = "normal",
    ):
        self.headless = headless
        self.profile_dir = profile_dir
        self.crawl_mode = crawl_mode
        self.preset = get_xhs_preset(crawl_mode)
        self._playwright: Optional[Playwright] = None
        self._context = None
        self._page = None

    def __enter__(self) -> "XhsBrowserSession":
        self._playwright = sync_playwright().start()
        self._context = _launch_persistent_context(
            self._playwright,
            self.profile_dir,
            headless=self.headless,
        )
        self._page = self._context.pages[0] if self._context.pages else self._context.new_page()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._context:
            try:
                self._context.close()
            except Exception:
                pass
        if self._playwright:
            try:
                self._playwright.stop()
            except Exception:
                pass
        self._context = None
        self._page = None
        self._playwright = None

    def fetch(
        self,
        query: str,
        require_num: int = 20,
        sort: str = "general",
    ) -> FetchSearchResult:
        if not self._page:
            raise RuntimeError("XhsBrowserSession 未启动，请使用 with 语句")
        return _fetch_on_page(
            self._page,
            query,
            require_num=require_num,
            sort=sort,
            headless=self.headless,
            preset=self.preset,
        )
