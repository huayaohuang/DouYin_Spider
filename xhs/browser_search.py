"""Playwright 搜索小红书笔记 — DOM + INITIAL_STATE 为主，API 拦截为辅。"""
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote

from playwright.sync_api import Playwright, sync_playwright

from xhs.crawl_config import get_xhs_preset
from xhs.dom_extract import merge_flat_note, notes_from_initial_state, parse_dom_notes_js
from xhs.note_parser import extract_notes_from_search_payload, note_item_from_search

XHS_ROOT = Path(__file__).resolve().parent
DEFAULT_PROFILE = XHS_ROOT.parent / ".xhs_chrome_profile"

SEARCH_API_HINTS = ("search/notes", "search_notes", "/api/sns/web/")


@dataclass
class FetchSearchResult:
    notes: List[dict] = field(default_factory=list)
    sources: Dict[str, int] = field(default_factory=lambda: {
        "api": 0,
        "initial_state": 0,
        "dom": 0,
    })
    login_required: bool = False
    sort_applied: str = "general"
    elapsed_sec: float = 0.0


def resolve_chrome_profile() -> Path:
    custom = os.getenv("XHS_CHROME_PROFILE", "").strip() or os.getenv("CHROME_USER_DATA", "").strip()
    return Path(custom) if custom else DEFAULT_PROFILE


def _launch_persistent_context(playwright: Playwright, profile_dir: Optional[Path], *, headless: bool):
    profile_dir = profile_dir or resolve_chrome_profile()
    profile_dir.mkdir(parents=True, exist_ok=True)
    launch_kwargs = dict(
        user_data_dir=str(profile_dir),
        headless=headless,
        args=["--disable-blink-features=AutomationControlled"],
        viewport={"width": 1536, "height": 864},
        ignore_default_args=["--enable-automation"],
    )
    last_err = None
    for channel in ("chrome", None):
        try:
            if channel:
                return playwright.chromium.launch_persistent_context(channel=channel, **launch_kwargs)
            return playwright.chromium.launch_persistent_context(**launch_kwargs)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"无法启动 Chrome: {last_err}")


def _merge_notes(
    collected: list,
    seen_ids: set,
    items: list,
    require_num: int,
    source: str,
    source_stats: dict,
) -> None:
    for raw in items:
        if len(collected) >= require_num:
            break
        if not isinstance(raw, dict):
            continue
        if raw.get("note_id") and "note_card" not in raw and "model_type" not in raw:
            note = merge_flat_note(raw)
        else:
            note = note_item_from_search(raw)
        if not note or not note.get("note_id"):
            continue
        if note["note_id"] in seen_ids:
            continue
        seen_ids.add(note["note_id"])
        note["_source_channel"] = source
        collected.append(note)
        source_stats[source] = source_stats.get(source, 0) + 1


def _read_initial_state(page) -> list:
    try:
        raw = page.evaluate(
            """() => {
                const s = window.__INITIAL_STATE__ || {};
                return JSON.stringify(s);
            }"""
        )
        if not raw:
            return []
        return notes_from_initial_state(json.loads(raw))
    except Exception:
        return []


def _read_dom_notes(page) -> list:
    try:
        items = page.evaluate(parse_dom_notes_js())
        return [merge_flat_note(x) for x in (items or []) if x.get("note_id")]
    except Exception:
        return []


def _needs_login(page) -> bool:
    try:
        return page.evaluate(
            """() => {
                const t = document.body.innerText || '';
                return (t.includes('登录') && t.includes('扫码')) || !!document.querySelector('[class*="login"]');
            }"""
        )
    except Exception:
        return False


def _collect_fallback_channels(page, collected, seen_ids, require_num, source_stats):
    """API 不足时再读 INITIAL_STATE / DOM。"""
    if len(collected) >= require_num:
        return
    _merge_notes(collected, seen_ids, _read_initial_state(page), require_num, "initial_state", source_stats)
    if len(collected) >= require_num:
        return
    _merge_notes(collected, seen_ids, _read_dom_notes(page), require_num, "dom", source_stats)


def _try_sort_tab(page, sort: str, wait_ms: int) -> bool:
    labels = {
        "popular": ["最多点赞", "最多赞", "最热"],
        "latest": ["最新", "最新发布"],
        "general": [],
    }.get(sort, [])
    for label in labels:
        try:
            loc = page.get_by_text(label, exact=False).first
            if loc.is_visible(timeout=1200):
                loc.click(timeout=2000)
                page.wait_for_timeout(wait_ms)
                return True
        except Exception:
            continue
    return False


def _fetch_on_page(
    page,
    query: str,
    *,
    require_num: int,
    sort: str,
    headless: bool,
    preset: dict,
) -> FetchSearchResult:
    t0 = time.perf_counter()
    collected: list = []
    seen_ids: set = set()
    source_stats = {"api": 0, "initial_state": 0, "dom": 0}
    login_required = False
    sort_applied = sort
    poll_ms = int(preset.get("poll_wait_ms", 1200))
    scroll_ms = int(preset.get("scroll_wait_ms", 1400))
    login_wait_sec = int(preset.get("login_wait_sec", 60))
    guest_fail_sec = int(preset.get("guest_fail_sec", 15))

    def on_response(response):
        if len(collected) >= require_num:
            return
        url = response.url
        if not any(h in url for h in SEARCH_API_HINTS):
            return
        try:
            if response.status != 200:
                return
            data = response.json()
            items = extract_notes_from_search_payload(data)
            _merge_notes(collected, seen_ids, items, require_num, "api", source_stats)
        except Exception:
            pass

    page.on("response", on_response)
    try:
        search_url = (
            f"https://www.xiaohongshu.com/search_result"
            f"?keyword={quote(query)}&source=web_search_result_notes"
        )
        page.goto(search_url, wait_until="domcontentloaded", timeout=60000)

        try:
            page.wait_for_selector("section.note-item", timeout=8000)
        except Exception:
            pass

        if not headless and _needs_login(page):
            login_required = True
            print(
                f"\n>>> 请在 Chrome 窗口中扫码登录小红书，等待最多 {login_wait_sec} 秒…\n",
                flush=True,
            )

        if headless and not login_required:
            max_poll_rounds = max(guest_fail_sec * 1000 // poll_ms, 6)
        else:
            max_poll_rounds = max(login_wait_sec * 1000 // poll_ms, 8)

        for _ in range(max_poll_rounds):
            if len(collected) >= require_num:
                break
            page.wait_for_timeout(poll_ms)
            if source_stats.get("api", 0) == 0:
                _collect_fallback_channels(page, collected, seen_ids, require_num, source_stats)
            if headless and not login_required and len(collected) == 0 and (time.perf_counter() - t0) >= guest_fail_sec:
                break

        if sort != "general" and len(collected) < require_num:
            if _try_sort_tab(page, sort, poll_ms):
                page.wait_for_timeout(poll_ms)
                _collect_fallback_channels(page, collected, seen_ids, require_num, source_stats)
            else:
                sort_applied = "general"

        max_scroll = max(8, require_num // 3 + 5)
        stall_rounds = 0
        prev_count = len(collected)
        for i in range(max_scroll):
            if len(collected) >= require_num:
                break
            page.mouse.wheel(0, 2600)
            wait = scroll_ms if i < 3 else min(scroll_ms + 200, 1800)
            page.wait_for_timeout(wait)
            if source_stats.get("api", 0) == 0 or len(collected) < require_num * 0.6:
                _collect_fallback_channels(page, collected, seen_ids, require_num, source_stats)
            if len(collected) == prev_count:
                stall_rounds += 1
                if stall_rounds >= 3:
                    break
            else:
                stall_rounds = 0
                prev_count = len(collected)

        return FetchSearchResult(
            notes=collected[:require_num],
            sources=source_stats,
            login_required=login_required,
            sort_applied=sort_applied,
            elapsed_sec=round(time.perf_counter() - t0, 2),
        )
    finally:
        try:
            page.remove_listener("response", on_response)
        except Exception:
            pass


def fetch_search_result_sync(
    query: str,
    require_num: int = 20,
    headless: bool = False,
    profile_dir: Path = None,
    sort: str = "general",
    login_wait_sec: int = None,
    crawl_mode: str = "normal",
    page=None,
) -> FetchSearchResult:
    preset = get_xhs_preset(crawl_mode)
    if login_wait_sec is not None:
        preset = {**preset, "login_wait_sec": login_wait_sec}

    if page is not None:
        return _fetch_on_page(
            page, query,
            require_num=require_num, sort=sort, headless=headless, preset=preset,
        )

    with sync_playwright() as p:
        context = _launch_persistent_context(p, profile_dir, headless=headless)
        pg = context.pages[0] if context.pages else context.new_page()
        try:
            return _fetch_on_page(
                pg, query,
                require_num=require_num, sort=sort, headless=headless, preset=preset,
            )
        finally:
            context.close()


def fetch_search_notes_sync(
    query: str,
    require_num: int = 20,
    headless: bool = False,
    profile_dir: Path = None,
    sort: str = "general",
    login_wait_sec: int = 90,
    crawl_mode: str = "normal",
) -> list:
    return fetch_search_result_sync(
        query,
        require_num=require_num,
        headless=headless,
        profile_dir=profile_dir,
        sort=sort,
        login_wait_sec=login_wait_sec,
        crawl_mode=crawl_mode,
    ).notes
