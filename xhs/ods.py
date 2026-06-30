# -*- coding: utf-8 -*-
"""小红书 ODS：笔记标准化、去重、血缘标记。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


from xhs.note_parser import parse_count


def is_valid_note_row(row: dict) -> bool:
    """有效笔记：需 note_id 且（有标题或有互动）。"""
    nid = str(row.get("note_id") or "").strip()
    if not nid:
        return False
    title = str(row.get("title") or row.get("desc") or "").strip()
    liked = int(row.get("liked_count") or 0)
    collected = int(row.get("collected_count") or 0)
    return bool(title) or liked > 0 or collected > 0


def normalize_note_row(raw: dict) -> Optional[dict]:
    if not isinstance(raw, dict):
        return None
    note_id = str(raw.get("note_id") or raw.get("id") or "").strip()
    if not note_id:
        return None
    tags = raw.get("tags") or []
    if isinstance(tags, str):
        tags = [t.lstrip("#") for t in tags.split() if t.strip()]
    tags_str = raw.get("tags_str") or ""
    if not tags_str and tags:
        tags_str = " ".join(f"#{t}" for t in tags)
    return {
        "note_id": note_id,
        "title": str(raw.get("title") or "").strip(),
        "desc": str(raw.get("desc") or "").strip(),
        "type": raw.get("type") or "图文",
        "liked_count": parse_count(raw.get("liked_count")),
        "collected_count": parse_count(raw.get("collected_count")),
        "comment_count": parse_count(raw.get("comment_count")),
        "share_count": parse_count(raw.get("share_count")),
        "tags": tags,
        "tags_str": tags_str,
        "publish_time": raw.get("publish_time") or "",
        "author_id": str(raw.get("author_id") or ""),
        "author_name": str(raw.get("author_name") or ""),
        "author_fans": int(raw.get("author_fans") or 0),
        "note_url": raw.get("note_url") or f"https://www.xiaohongshu.com/explore/{note_id}",
        "_source_channel": raw.get("_source_channel") or raw.get("source") or "",
    }


@dataclass
class OdsIngestResult:
    records: List[dict] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)
    lineage: Dict[str, Any] = field(default_factory=dict)


def ingest_ods_notes(
    notes: List[dict],
    *,
    batch_id: str,
    source: str = "crawl",
    source_path: str = "",
    keyword: str = "",
) -> OdsIngestResult:
    """ODS 标准化：过滤空壳、按 note_id 去重、写入血缘字段。"""
    ingested_at = _utc_now_iso()
    seen: set = set()
    out: List[dict] = []
    stats = {
        "input_count": len(notes or []),
        "invalid_count": 0,
        "duplicate_count": 0,
        "output_count": 0,
    }

    for raw in notes or []:
        row = normalize_note_row(raw)
        if not row:
            stats["invalid_count"] += 1
            continue
        nid = row["note_id"]
        if not is_valid_note_row(row):
            stats["invalid_count"] += 1
            continue
        if nid in seen:
            stats["duplicate_count"] += 1
            continue
        seen.add(nid)
        row["_ods_batch_id"] = batch_id
        row["_ods_source"] = source
        row["_ods_source_path"] = source_path
        row["_ods_keyword"] = keyword
        row["_ods_ingested_at"] = ingested_at
        out.append(row)

    stats["output_count"] = len(out)
    lineage = {
        "batch_id": batch_id,
        "source": source,
        "source_path": source_path,
        "keyword": keyword,
        "ingested_at": ingested_at,
    }
    return OdsIngestResult(records=out, stats=stats, lineage=lineage)
