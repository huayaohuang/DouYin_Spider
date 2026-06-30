"""从页面 DOM / __INITIAL_STATE__ 提取笔记（API 常返回空 items 时的主路径）。"""
import re
from typing import Any, Dict, List

from xhs.note_parser import note_item_from_search, parse_count


def notes_from_initial_state(state) -> List[dict]:
    """解析 window.__INITIAL_STATE__.search.feeds。"""
    if not state:
        return []
    import json

    if isinstance(state, str):
        try:
            state = json.loads(state)
        except json.JSONDecodeError:
            return []

    search = state.get("search") or {}
    feeds = search.get("feeds") or {}
    if isinstance(feeds, dict):
        feeds = feeds.get("_value") or feeds.get("value") or []
    if not isinstance(feeds, list):
        return []

    notes = []
    for item in feeds:
        if not isinstance(item, dict):
            continue
        model = item.get("model_type") or item.get("modelType")
        if model and model not in ("note", "rec_query", "hot_query"):
            if model != "note":
                continue
        note = note_item_from_search(item)
        if note:
            notes.append(note)
    return notes


def parse_dom_notes_js() -> str:
    """返回在浏览器内执行的 DOM 提取脚本。"""
    return """
    () => {
        const out = [];
        const seen = new Set();
        const sections = document.querySelectorAll('section.note-item');
        sections.forEach(sec => {
            if (sec.classList.contains('query-note-item')) return;
            const link = sec.querySelector('a[href*="/explore/"]');
            if (!link) return;
            const m = link.href.match(/\\/explore\\/([a-f0-9]+)/i);
            if (!m || seen.has(m[1])) return;
            seen.add(m[1]);
            const titleEl = sec.querySelector('.title') || sec.querySelector('[class*="title"]');
            const nameEl = sec.querySelector('.author-wrapper .name, .author .name, .name');
            const likeEl = sec.querySelector('.like-wrapper .count, .count');
            const collectEl = sec.querySelector('.collect-wrapper .count');
            const parseNum = (t) => {
                if (!t) return 0;
                t = String(t).trim();
                if (t.includes('万')) return Math.round(parseFloat(t) * 10000);
                if (t.includes('千')) return Math.round(parseFloat(t) * 1000);
                const n = parseInt(t.replace(/[^0-9]/g, ''), 10);
                return isNaN(n) ? 0 : n;
            };
            out.push({
                note_id: m[1],
                title: (titleEl && titleEl.innerText || '').trim().slice(0, 500),
                desc: '',
                type: sec.querySelector('span.count, .play-icon') ? '视频' : '图文',
                liked_count: parseNum(likeEl && likeEl.innerText),
                collected_count: parseNum(collectEl && collectEl.innerText),
                comment_count: 0,
                share_count: 0,
                tags: [],
                tags_str: '',
                author_name: (nameEl && nameEl.innerText || '').trim(),
                author_id: '',
                author_fans: 0,
                note_url: link.href,
            });
        });
        return out;
    }
    """


def merge_flat_note(raw: dict) -> Dict[str, Any]:
    """统一 DOM / 半结构化 dict。"""
    note_id = str(raw.get("note_id") or raw.get("id") or "")
    liked = raw.get("liked_count", 0)
    if isinstance(liked, str):
        liked = parse_count(liked)
    collected = raw.get("collected_count", 0)
    if isinstance(collected, str):
        collected = parse_count(collected)
    return {
        "note_id": note_id,
        "title": str(raw.get("title") or "").strip(),
        "desc": str(raw.get("desc") or "").strip(),
        "type": raw.get("type") or "图文",
        "liked_count": int(liked or 0),
        "collected_count": int(collected or 0),
        "comment_count": int(raw.get("comment_count") or 0),
        "share_count": int(raw.get("share_count") or 0),
        "tags": raw.get("tags") or [],
        "tags_str": raw.get("tags_str") or "",
        "publish_time": raw.get("publish_time") or "",
        "author_id": str(raw.get("author_id") or ""),
        "author_name": str(raw.get("author_name") or ""),
        "author_fans": int(raw.get("author_fans") or 0),
        "note_url": raw.get("note_url") or f"https://www.xiaohongshu.com/explore/{note_id}",
    }
