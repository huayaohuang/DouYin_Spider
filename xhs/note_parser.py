"""小红书搜索 API 响应 → 统一笔记结构。"""
import re
from typing import Any, Dict, List, Optional


def parse_count(val) -> int:
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return int(val)
    s = str(val).strip().replace(",", "")
    if not s or s == "赞":
        return 0
    m = re.match(r"^([\d.]+)\s*([万千wWkK]?)$", s)
    if not m:
        try:
            return int(float(s))
        except ValueError:
            return 0
    num = float(m.group(1))
    unit = m.group(2)
    if unit in ("万", "w", "W"):
        num *= 10000
    elif unit in ("千", "k", "K"):
        num *= 1000
    return int(num)


def _note_card_from_item(item: dict) -> Optional[dict]:
    if not isinstance(item, dict):
        return None
    if item.get("model_type") == "note" and item.get("note_card"):
        return item
    if item.get("note_card"):
        return item
    if item.get("id") and (item.get("title") or item.get("display_title")):
        return {"id": item.get("id"), "note_card": item}
    return None


def extract_notes_from_search_payload(data: dict) -> List[dict]:
    """从 search/notes API JSON 提取原始 item 列表。"""
    if not isinstance(data, dict):
        return []
    root = data.get("data") or data
    items = root.get("items") or root.get("notes") or []
    if not isinstance(items, list):
        return []
    return [it for it in items if _note_card_from_item(it)]


def note_item_from_search(item: dict) -> Optional[Dict[str, Any]]:
    """单条搜索结果 → 扁平笔记 dict。"""
    wrapper = _note_card_from_item(item)
    if not wrapper:
        return None

    note_id = str(wrapper.get("id") or wrapper.get("note_id") or "")
    card = wrapper.get("note_card") or wrapper
    if not note_id:
        note_id = str(card.get("note_id") or card.get("id") or "")

    user = card.get("user") or {}
    interact = card.get("interact_info") or card.get("interactInfo") or {}
    note_type_raw = card.get("type") or card.get("note_type") or "normal"
    note_type = "视频" if str(note_type_raw).lower() in ("video", "2") else "图文"

    title = (
        card.get("display_title")
        or card.get("title")
        or card.get("desc")
        or ""
    )
    desc = card.get("desc") or card.get("description") or ""

    tags = []
    for t in card.get("tag_list") or card.get("tagList") or []:
        if isinstance(t, dict):
            name = t.get("name") or t.get("tag_name") or ""
            if name:
                tags.append(name.lstrip("#"))
        elif isinstance(t, str):
            tags.append(t.lstrip("#"))

    author_id = user.get("user_id") or user.get("userid") or user.get("id") or ""
    author_name = user.get("nickname") or user.get("nick_name") or ""
    xsec_token = wrapper.get("xsec_token") or card.get("xsec_token") or ""
    note_url = f"https://www.xiaohongshu.com/explore/{note_id}"
    if xsec_token:
        note_url += f"?xsec_token={xsec_token}"

    return {
        "note_id": note_id,
        "title": title.strip(),
        "desc": desc.strip(),
        "type": note_type,
        "liked_count": parse_count(interact.get("liked_count") or interact.get("likedCount")),
        "collected_count": parse_count(
            interact.get("collected_count") or interact.get("collectedCount")
        ),
        "comment_count": parse_count(
            interact.get("comment_count") or interact.get("commentCount")
        ),
        "share_count": parse_count(interact.get("shared_count") or interact.get("shareCount")),
        "tags": tags,
        "tags_str": " ".join(f"#{t}" for t in tags),
        "publish_time": card.get("time") or card.get("create_time") or "",
        "author_id": str(author_id),
        "author_name": author_name,
        "author_fans": parse_count(user.get("fans") or user.get("fans_count")),
        "note_url": note_url,
    }
