"""Amazon 反爬全面探测 — 多场景压测并生成报告。"""
from __future__ import annotations

import json
import tempfile
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from playwright.sync_api import sync_playwright

from amazon.anti_bot import AntiBotEvent, detect_page_antibot, load_antibot_reference
from amazon.api_capture import SearchApiSniffer
from amazon.browser_detail import fetch_product_details_sync
from amazon.browser_search import fetch_search_on_page
from amazon.browser_session import launch_browser_context, resolve_chrome_profile, resolve_marketplace
from amazon.constants import DATA_ROOT, REPORT_DIR
from amazon.dom_extract import parse_search_products_js

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# 探测用关键词（分散品类，降低缓存干扰）
PROBE_KEYWORDS = [
    "usb cable",
    "yoga mat",
    "coffee maker",
    "bluetooth speaker",
    "desk lamp",
]


def probe_page_signals(page, *, headless: bool = False) -> dict:
    """深度采集页面反爬/指纹信号。"""
    try:
        raw = page.evaluate(
            """() => {
                const text = (document.body && document.body.innerText) || '';
                const lower = text.toLowerCase();
                const cards = document.querySelectorAll(
                    'div[data-component-type="s-search-result"][data-asin]:not([data-asin=""])'
                );
                const asins = Array.from(cards).map(c => c.getAttribute('data-asin')).filter(Boolean);
                const prices = document.querySelectorAll('.a-price .a-offscreen');
                const captcha = !!document.querySelector(
                    'form[action*="validateCaptcha"], #captchacharacters, img[src*="captcha"]'
                );
                const robot = lower.includes('robot check') ||
                    lower.includes('enter the characters') ||
                    lower.includes('type the characters');
                const signin = lower.includes('sign in') &&
                    (lower.includes('email') || lower.includes('password'));
                const unavailable = lower.includes('service unavailable') ||
                    lower.includes('503') || lower.includes('too many requests');
                const sorry = lower.includes("sorry") && lower.includes("try again");
                const blocked = lower.includes('access denied') || lower.includes('blocked');
                return {
                    title: document.title || '',
                    url: location.href,
                    cardCount: cards.length,
                    asinCount: asins.length,
                    priceCount: prices.length,
                    textLen: text.length,
                    captcha, robot, signin, unavailable, sorry, blocked,
                    webdriver: navigator.webdriver === true,
                    languages: (navigator.languages || []).slice(0, 3),
                    pluginsLen: navigator.plugins ? navigator.plugins.length : 0,
                    hasChrome: !!window.chrome,
                };
            }"""
        )
        raw["headless_mode"] = headless
        return raw
    except Exception as exc:
        return {"error": str(exc)[:200], "headless_mode": headless}


@dataclass
class ScenarioResult:
    name: str
    description: str
    passed: bool
    duration_sec: float
    antibot_codes: List[str] = field(default_factory=list)
    product_count: int = 0
    signals: Dict[str, Any] = field(default_factory=dict)
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class AmazonAntibotTestSuite:
    """运行多场景反爬探测。"""

    def __init__(self, *, quick: bool = False):
        self.quick = quick
        self.marketplace = resolve_marketplace()
        self.profile = resolve_chrome_profile()
        self.results: List[ScenarioResult] = []

    def run_all(self) -> dict:
        scenarios = [
            self._scenario_baseline_search,
            self._scenario_headless_vs_signals,
            self._scenario_rapid_keywords,
            self._scenario_pagination_stress,
            self._scenario_api_intercept,
            self._scenario_data_quality,
            self._scenario_detail_burst,
            self._scenario_fresh_profile,
        ]
        if not self.quick:
            scenarios.append(self._scenario_deep_pagination)

        for fn in scenarios:
            try:
                self.results.append(fn())
            except Exception as exc:
                self.results.append(
                    ScenarioResult(
                        name=fn.__name__,
                        description="异常",
                        passed=False,
                        duration_sec=0,
                        notes=str(exc)[:200],
                    )
                )
            time.sleep(3 if self.quick else 8)

        return self._build_report()

    def _scenario_baseline_search(self) -> ScenarioResult:
        """基线：headless 搜索 15 条。"""
        t0 = time.time()
        name = "baseline_search_headless"
        keyword = PROBE_KEYWORDS[0]
        count, codes, signals = self._run_search_probe(keyword, 15, headless=True, data_source="auto")
        passed = count >= 10 and "robot_check" not in codes
        return ScenarioResult(
            name=name,
            description="headless + warmed profile 搜索 15 条",
            passed=passed,
            duration_sec=round(time.time() - t0, 2),
            antibot_codes=codes,
            product_count=count,
            signals=signals,
            notes=f"得 {count}/15 条",
        )

    def _scenario_headless_vs_signals(self) -> ScenarioResult:
        """指纹信号：webdriver / plugins / chrome 对象。"""
        t0 = time.time()
        keyword = PROBE_KEYWORDS[1]
        url = f"https://{self.marketplace}/s?k={quote(keyword)}"
        signals = {}
        codes = []
        with sync_playwright() as p:
            ctx = launch_browser_context(p, headless=True, profile_dir=self.profile)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            page.wait_for_timeout(2000)
            signals = probe_page_signals(page, headless=True)
            evt = detect_page_antibot(page, keyword=keyword, headless=True)
            if evt:
                codes.append(evt.code)
            ctx.close()

        # webdriver=true 是已知 Playwright 特征，记录但不判失败
        passed = signals.get("cardCount", 0) > 0 and "robot_check" not in codes
        notes = (
            f"webdriver={signals.get('webdriver')}, "
            f"plugins={signals.get('pluginsLen')}, "
            f"cards={signals.get('cardCount')}"
        )
        return ScenarioResult(
            name="fingerprint_signals",
            description="检测 navigator.webdriver 等浏览器指纹",
            passed=passed,
            duration_sec=round(time.time() - t0, 2),
            antibot_codes=codes,
            product_count=signals.get("asinCount", 0),
            signals=signals,
            notes=notes,
        )

    def _scenario_rapid_keywords(self) -> ScenarioResult:
        """高频：连续 4 个关键词无间隔（压测限速）。"""
        t0 = time.time()
        kws = PROBE_KEYWORDS[: 3 if self.quick else 4]
        total = 0
        codes: List[str] = []
        last_signals = {}
        with sync_playwright() as p:
            ctx = launch_browser_context(p, headless=True, profile_dir=self.profile)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for kw in kws:
                products, evt = fetch_search_on_page(
                    page, kw, 8, self.marketplace, headless=True, check_antibot=True, data_source="auto"
                )
                total += len(products)
                if evt:
                    codes.append(evt.code)
                last_signals = probe_page_signals(page, headless=True)
                # 故意无间隔
            ctx.close()

        passed = total > 0 and codes.count("robot_check") == 0
        return ScenarioResult(
            name="rapid_keywords_no_delay",
            description=f"连续 {len(kws)} 关键词无间隔，每词 8 条",
            passed=passed,
            duration_sec=round(time.time() - t0, 2),
            antibot_codes=list(set(codes)),
            product_count=total,
            signals=last_signals,
            notes=f"共 {total} 条; 触发: {list(set(codes)) or '无'}",
        )

    def _scenario_pagination_stress(self) -> ScenarioResult:
        """翻页压力：单词 60 条。"""
        t0 = time.time()
        keyword = PROBE_KEYWORDS[2]
        target = 30 if self.quick else 60
        count, codes, signals = self._run_search_probe(
            keyword, target, headless=True, data_source="dom"
        )
        shortfall = count < target * 0.6
        if shortfall and "pagination_block" not in codes:
            codes.append("pagination_block")
        passed = count >= 20 and "robot_check" not in codes
        return ScenarioResult(
            name="pagination_stress",
            description=f"单词翻页采集 {target} 条",
            passed=passed,
            duration_sec=round(time.time() - t0, 2),
            antibot_codes=codes,
            product_count=count,
            signals=signals,
            notes=f"得 {count}/{target}",
        )

    def _scenario_deep_pagination(self) -> ScenarioResult:
        """深度翻页：单词 100 条。"""
        t0 = time.time()
        keyword = PROBE_KEYWORDS[3]
        count, codes, signals = self._run_search_probe(keyword, 100, headless=True, data_source="auto")
        return ScenarioResult(
            name="deep_pagination_100",
            description="单词 100 条翻页压力",
            passed=count >= 50,
            duration_sec=round(time.time() - t0, 2),
            antibot_codes=codes,
            product_count=count,
            signals=signals,
            notes=f"得 {count}/100",
        )

    def _scenario_api_intercept(self) -> ScenarioResult:
        """API 拦截：是否能从网络响应解析 ASIN。"""
        t0 = time.time()
        keyword = PROBE_KEYWORDS[0]
        url = f"https://{self.marketplace}/s?k={quote(keyword)}"
        api_count = 0
        endpoints = 0
        codes = []
        with sync_playwright() as p:
            ctx = launch_browser_context(p, headless=True, profile_dir=self.profile)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            sniffer = SearchApiSniffer()
            sniffer.attach(page)
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            page.wait_for_timeout(3000)
            summary = sniffer.summary()
            api_count = summary.get("total_parsed", 0)
            endpoints = len(summary.get("endpoints", []))
            evt = detect_page_antibot(page, keyword=keyword, headless=True)
            if evt:
                codes.append(evt.code)
            ctx.close()

        return ScenarioResult(
            name="api_intercept",
            description="Playwright 网络拦截 /s 相关响应",
            passed=api_count >= 5,
            duration_sec=round(time.time() - t0, 2),
            antibot_codes=codes,
            product_count=api_count,
            signals={"endpoints": endpoints},
            notes=f"API 解析 {api_count} ASIN, {endpoints} 端点",
        )

    def _scenario_data_quality(self) -> ScenarioResult:
        """数据降级：缺价/缺评比例。"""
        t0 = time.time()
        keyword = PROBE_KEYWORDS[4]
        count, codes, signals = self._run_search_probe(keyword, 20, headless=True, data_source="auto")
        missing_price = signals.get("missing_price", 0)
        missing_review = signals.get("missing_review", 0)
        ratio = missing_price / max(count, 1)
        if ratio > 0.5 and "data_quality_drop" not in codes:
            codes.append("data_quality_drop")
        return ScenarioResult(
            name="data_quality",
            description="统计缺价/缺评（sponsored 降级）",
            passed=count >= 10,
            duration_sec=round(time.time() - t0, 2),
            antibot_codes=codes,
            product_count=count,
            signals=signals,
            notes=f"缺价 {missing_price}/{count}, 缺评 {missing_review}/{count}",
        )

    def _scenario_detail_burst(self) -> ScenarioResult:
        """详情连击：5 个 ASIN 间隔 0.5s。"""
        t0 = time.time()
        # 先拿 ASIN
        count, _, _ = self._run_search_probe(PROBE_KEYWORDS[0], 5, headless=True)
        asins = []
        with sync_playwright() as p:
            ctx = launch_browser_context(p, headless=True, profile_dir=self.profile)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            url = f"https://{self.marketplace}/s?k={quote(PROBE_KEYWORDS[0])}"
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2000)
            raw = page.evaluate(parse_search_products_js())
            items = json.loads(raw) if raw else []
            asins = [x.get("asin") for x in items if x.get("asin")][:5]
            ctx.close()

        if not asins:
            return ScenarioResult(
                name="detail_burst",
                description="详情页高频访问",
                passed=False,
                duration_sec=round(time.time() - t0, 2),
                notes="无法获取测试 ASIN",
            )

        products = fetch_product_details_sync(
            asins, headless=True, delay_sec=0.5 if not self.quick else 1.0
        )
        codes = []
        if len(products) < len(asins) // 2:
            codes.append("signin_wall")
        return ScenarioResult(
            name="detail_burst",
            description=f"连续 {len(asins)} 个详情页短间隔",
            passed=len(products) >= max(1, len(asins) // 2),
            duration_sec=round(time.time() - t0, 2),
            antibot_codes=codes,
            product_count=len(products),
            notes=f"成功 {len(products)}/{len(asins)}",
        )

    def _scenario_fresh_profile(self) -> ScenarioResult:
        """冷启动：无历史 Profile（最易触发验证）。"""
        t0 = time.time()
        keyword = "test product"
        codes = []
        signals = {}
        count = 0
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "fresh_profile"
            with sync_playwright() as p:
                ctx = launch_browser_context(p, headless=True, profile_dir=fresh)
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                url = f"https://{self.marketplace}/s?k={quote(keyword)}"
                page.goto(url, wait_until="domcontentloaded", timeout=90000)
                page.wait_for_timeout(2500)
                signals = probe_page_signals(page, headless=True)
                evt = detect_page_antibot(page, keyword=keyword, headless=True)
                if evt:
                    codes.append(evt.code)
                try:
                    raw = page.evaluate(parse_search_products_js())
                    items = json.loads(raw) if raw else []
                    count = len(items)
                except Exception:
                    pass
                ctx.close()

        # 冷 profile 触发验证是预期行为，记录即可
        triggered = bool(codes) or count == 0
        return ScenarioResult(
            name="fresh_profile_cold",
            description="全新 Profile + headless（预期更易触发反爬）",
            passed=True,  # 探测场景：记录现象即成功
            duration_sec=round(time.time() - t0, 2),
            antibot_codes=codes or (["headless_detect"] if count == 0 else []),
            product_count=count,
            signals=signals,
            notes=f"冷启动得 {count} 条; 反爬触发={triggered}",
        )

    def _run_search_probe(
        self,
        keyword: str,
        require_num: int,
        *,
        headless: bool,
        data_source: str = "auto",
    ) -> tuple:
        codes: List[str] = []
        signals: dict = {}
        count = 0
        with sync_playwright() as p:
            ctx = launch_browser_context(p, headless=headless, profile_dir=self.profile)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            products, evt = fetch_search_on_page(
                page,
                keyword,
                require_num,
                self.marketplace,
                headless=headless,
                check_antibot=True,
                data_source=data_source,
            )
            count = len(products)
            if evt:
                codes.append(evt.code)
            signals = probe_page_signals(page, headless=headless)
            missing_price = sum(1 for x in products if not x.get("price"))
            missing_review = sum(1 for x in products if not x.get("review_count"))
            signals["missing_price"] = missing_price
            signals["missing_review"] = missing_review
            ctx.close()
        return count, codes, signals

    def _build_report(self) -> dict:
        triggered = {}
        for r in self.results:
            for c in r.antibot_codes:
                triggered[c] = triggered.get(c, 0) + 1

        report = {
            "suite": "amazon_antibot_full",
            "marketplace": self.marketplace,
            "profile": str(self.profile),
            "quick_mode": self.quick,
            "finished_at": datetime.now().isoformat(timespec="seconds"),
            "scenarios_total": len(self.results),
            "scenarios_passed": sum(1 for r in self.results if r.passed),
            "antibot_triggered": triggered,
            "reference_issues": load_antibot_reference(),
            "results": [r.to_dict() for r in self.results],
            "summary": self._human_summary(triggered),
        }
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        out = REPORT_DIR / f"antibot_full_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["report_path"] = str(out.resolve())
        return report

    def _human_summary(self, triggered: dict) -> List[str]:
        lines = []
        if not triggered:
            lines.append("本次探测未触发硬性反爬（Robot Check/503），当前 IP+Profile 状态良好。")
        else:
            lines.append(f"触发反爬类型: {', '.join(triggered.keys())}")
        for r in self.results:
            if r.antibot_codes:
                lines.append(f"  [{r.name}] {r.antibot_codes} — {r.notes}")
        if any(r.name == "fingerprint_signals" for r in self.results):
            lines.append(
                "Playwright 下 navigator.webdriver 通常为 true，属已知指纹风险点。"
            )
        if triggered.get("data_quality_drop"):
            lines.append("部分商品缺价/缺评属数据降级，非完全封禁，可用 detail 补全。")
        return lines


def run_antibot_test_suite(*, quick: bool = False) -> dict:
    return AmazonAntibotTestSuite(quick=quick).run_all()
