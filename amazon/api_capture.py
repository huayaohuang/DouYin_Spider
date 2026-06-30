"""Playwright 拦截 Amazon 搜索内部 API。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urlparse

from amazon.api_parser import merge_api_raw_items, parse_search_api_body

# Amazon 搜索页常见内部接口（无需独立签名，依赖浏览器 Cookie/会话）
SEARCH_API_PATTERNS = (
    "/s/query",
    "/s/query?",
    "/search/suggest",
    "/gp/product/ajax",
    "graphql",
    "amazon.com/s?",
)


@dataclass
class ApiCaptureEvent:
    url: str
    method: str
    status: int
    content_type: str
    parsed: List[dict] = field(default_factory=list)
    body_preview: str = ""


class SearchApiSniffer:
    """挂载到 Playwright page，自动收集搜索相关 API 响应。"""

    def __init__(self):
        self.events: List[ApiCaptureEvent] = []
        self._all_raw: List[dict] = []

    def attach(self, page) -> None:
        def on_response(response):
            try:
                url = response.url
                if not _is_search_api_url(url):
                    return
                if response.status >= 400:
                    return
                ctype = response.headers.get("content-type", "")
                body = response.text()
                if not body or len(body) < 20:
                    return
                parsed = parse_search_api_body(body, ctype)
                if not parsed:
                    return
                evt = ApiCaptureEvent(
                    url=url,
                    method=response.request.method,
                    status=response.status,
                    content_type=ctype,
                    parsed=parsed,
                    body_preview=body[:200],
                )
                self.events.append(evt)
                self._all_raw.extend(parsed)
            except Exception:
                pass

        page.on("response", on_response)

    def drain_products(self) -> List[dict]:
        return merge_api_raw_items(self._all_raw)

    def clear(self) -> None:
        self.events.clear()
        self._all_raw.clear()

    def summary(self) -> dict:
        endpoints = []
        for e in self.events:
            endpoints.append({
                "url": e.url,
                "method": e.method,
                "status": e.status,
                "parsed_count": len(e.parsed),
                "content_type": e.content_type,
            })
        products = self.drain_products()
        return {
            "endpoints": endpoints,
            "total_parsed": len(products),
            "sample_products": products[:5],
        }


def _is_search_api_url(url: str) -> bool:
    low = url.lower()
    if "amazon." not in low:
        return False
    path = urlparse(url).path.lower()
    if any(p in path or p in low for p in SEARCH_API_PATTERNS):
        return True
    # 部分站点用 ajax 拉取搜索结果块
    if "/s?" in low and ("ajax" in low or "query" in low):
        return True
    return False


def explain_reverse_engineering_need() -> dict:
    """
    说明本项目 Amazon 爬取是否需要「逆向」。
    返回结构化结论，供 CLI / Dashboard 展示。
    """
    return {
        "need_crypto_reverse": False,
        "summary": (
            "Amazon 搜索爬取不需要像抖音 a_bogus 那样的密码学逆向。"
            "推荐路径是 Playwright 复用真实 Chrome 会话；"
            "可选地拦截浏览器内部 /s/query 等 API 提升解析效率。"
        ),
        "approaches": [
            {
                "name": "DOM 解析（当前默认）",
                "reverse_level": "无",
                "pros": ["实现简单", "页面可见即可解析", "不易因 API 字段变更失效"],
                "cons": ["需滚动/翻页", "大量爬取更易触发 Robot Check"],
            },
            {
                "name": "内部 API 拦截（本模块 api 模式）",
                "reverse_level": "低",
                "pros": ["结构化 JSON/HTML 片段", "比纯 DOM 少滚动", "仍用浏览器 Cookie，无需破解签名"],
                "cons": ["接口路径/字段可能变更", "仍需浏览器环境"],
            },
            {
                "name": "纯 HTTP 重放 API",
                "reverse_level": "高",
                "pros": ["速度最快"],
                "cons": ["需逆向 session token/csrf/anti-bot 参数", "维护成本高", "未实现"],
            },
            {
                "name": "官方 Product Advertising API",
                "reverse_level": "无（合规）",
                "pros": ["稳定合规"],
                "cons": ["需 Amazon 联盟账号", "有配额与字段限制", "未接入"],
            },
        ],
        "recommendation": "大规模爬取：login 养 profile → bulk 模式 + api/auto 数据源 + 限速；无需密码学逆向。",
    }
