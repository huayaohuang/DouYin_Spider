# -*- coding: utf-8 -*-
"""ODS 层：原始爬取数据标准化、去重、血缘标记（企业入库前必经）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def flatten_work_record(raw: Any) -> Optional[dict]:
    """统一 work_info 嵌套与扁平行。"""
    if not isinstance(raw, dict):
        return None
    if isinstance(raw.get("work_info"), dict):
        row = dict(raw["work_info"])
        for k, v in raw.items():
            if k != "work_info" and k not in row:
                row[k] = v
        return row
    return dict(raw)


def is_valid_work_row(row: dict) -> bool:
    """与 Spider 空壳过滤一致：需 work_id 且（有标题或有互动）。"""
    wid = str(row.get("work_id") or "").strip()
    if not wid:
        return False
    title = str(row.get("title") or row.get("desc") or "").strip()
    digg = int(row.get("digg_count") or 0)
    return bool(title) or digg > 0


@dataclass
class OdsIngestResult:
    records: List[dict] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)
    lineage: Dict[str, Any] = field(default_factory=dict)


def ingest_ods_works(
    works: List[dict],
    *,
    batch_id: str,
    source: str = "crawl",
    source_path: str = "",
) -> OdsIngestResult:
    """
    ODS 标准化入库前处理：
    - 扁平化 work_info
    - 过滤空壳
    - 按 work_id 去重（保留首次出现）
    - 写入 _ods_* 血缘字段
    """
    ingested_at = _utc_now_iso()
    seen: set = set()
    out: List[dict] = []
    stats = {
        "input_count": len(works or []),
        "invalid_count": 0,
        "duplicate_count": 0,
        "output_count": 0,
    }

    for raw in works or []:
        row = flatten_work_record(raw)
        if not row:
            stats["invalid_count"] += 1
            continue
        wid = str(row.get("work_id") or "").strip()
        if not wid:
            stats["invalid_count"] += 1
            continue
        if not is_valid_work_row(row):
            stats["invalid_count"] += 1
            continue
        if wid in seen:
            stats["duplicate_count"] += 1
            continue
        seen.add(wid)
        row = dict(row)
        row["_ods_batch_id"] = batch_id
        row["_ods_source"] = source
        row["_ods_source_path"] = source_path
        row["_ods_ingested_at"] = ingested_at
        out.append(row)

    stats["output_count"] = len(out)
    lineage = {
        "batch_id": batch_id,
        "source": source,
        "source_path": source_path,
        "ingested_at": ingested_at,
        "layer": "ods",
    }
    return OdsIngestResult(records=out, stats=stats, lineage=lineage)


def ingest_ods_users(users: List[dict], *, batch_id: str, source: str = "crawl") -> List[dict]:
    """达人 ODS 扁平化 + sec_uid/user_url 去重。"""
    ingested_at = _utc_now_iso()
    seen: set = set()
    out: List[dict] = []
    for raw in users or []:
        row = dict(raw.get("user_info") or raw)
        key = str(row.get("sec_uid") or row.get("user_url") or row.get("uid") or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        row["_ods_batch_id"] = batch_id
        row["_ods_source"] = source
        row["_ods_ingested_at"] = ingested_at
        out.append(row)
    return out
