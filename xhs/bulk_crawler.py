# -*- coding: utf-8 -*-
"""小红书多关键词批量爬取 — 断点续爬 + 去重合并 + DQA。"""
from __future__ import annotations

import json
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import pandas as pd
from loguru import logger

from utils.crawl_issue_log import log_crawl_issue
from xhs.checkpoint import (
    XhsBulkCheckpoint,
    bulk_run_dir,
    master_notes_excel,
    master_notes_jsonl,
)
from xhs.constants import PROJECT_ROOT
from xhs.crawl_config import get_xhs_preset
from xhs.browser_session import XhsBrowserSession
from xhs.crawler import XhsSearchCrawler
from xhs.data_util import save_notes_to_jsonl, save_notes_to_xlsx
from xhs.dqa import run_xhs_dqa_gate
from xhs.ods import ingest_ods_notes

DEFAULT_CONFIG = PROJECT_ROOT / "config" / "xhs_bulk.example.yaml"


@dataclass
class XhsBulkConfig:
    batch_name: str
    keywords: List[str] = field(default_factory=list)
    keyword_file: str = ""
    target_total: int = 200
    require_num_per_keyword: int = 40
    delay_between_keywords_sec: float = 15.0
    jitter_sec: float = 5.0
    sort: str = "general"
    resume: bool = True
    headless: bool = False
    block_on_quality_fail: bool = False
    crawl_mode: str = "normal"
    max_retries: int = 1

    @classmethod
    def from_dict(cls, data: dict) -> "XhsBulkConfig":
        kws = list(data.get("keywords") or [])
        kf = (data.get("keyword_file") or "").strip()
        if kf:
            kpath = Path(kf)
            if not kpath.is_absolute():
                kpath = PROJECT_ROOT / kpath
            if kpath.exists():
                file_kws = [
                    ln.strip()
                    for ln in kpath.read_text(encoding="utf-8").splitlines()
                    if ln.strip() and not ln.strip().startswith("#")
                ]
                kws = file_kws or kws
        return cls(
            batch_name=data.get("batch_name") or f"xhs_bulk_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            keywords=kws,
            keyword_file=kf,
            target_total=int(data.get("target_total", 200)),
            require_num_per_keyword=int(data.get("require_num_per_keyword", 40)),
            delay_between_keywords_sec=float(data.get("delay_between_keywords_sec", 15)),
            jitter_sec=float(data.get("jitter_sec", 5)),
            sort=str(data.get("sort", "general")),
            resume=bool(data.get("resume", True)),
            headless=bool(data.get("headless", False)),
            block_on_quality_fail=bool(data.get("block_on_quality_fail", False)),
            crawl_mode=str(data.get("crawl_mode", "normal")),
            max_retries=int(data.get("max_retries", 1)),
        )

    @classmethod
    def from_yaml(cls, path: Path) -> "XhsBulkConfig":
        import yaml

        p = path if path.is_absolute() else PROJECT_ROOT / path
        with open(p, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return cls.from_dict(data)


def _safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", text.strip())[:40] or "kw"


def _load_master_seen(path: Path) -> Set[str]:
    seen: Set[str] = set()
    if not path.exists():
        return seen
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
            nid = str(row.get("note_id") or "").strip()
            if nid:
                seen.add(nid)
        except json.JSONDecodeError:
            continue
    return seen


def _append_master_jsonl(path: Path, notes: List[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    added = 0
    with open(path, "a", encoding="utf-8") as f:
        for n in notes:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
            added += 1
    return added


class XhsBulkCrawler:
    def __init__(self, config: XhsBulkConfig):
        self.config = config
        self.cp = XhsBulkCheckpoint.load(config.batch_name)
        self.master_path = master_notes_jsonl(config.batch_name)
        self._seen = _load_master_seen(self.master_path) if config.resume else set()
        preset = get_xhs_preset(config.crawl_mode)
        if config.delay_between_keywords_sec == 15.0 and preset.get("keyword_delay_sec"):
            config.delay_between_keywords_sec = float(preset["keyword_delay_sec"])
        if config.jitter_sec == 5.0 and preset.get("jitter_sec"):
            config.jitter_sec = float(preset["jitter_sec"])

    def _crawl_keyword(self, session: Optional[XhsBrowserSession], kw: str, need: int) -> dict:
        crawler = XhsSearchCrawler(
            headless=self.config.headless,
            crawl_mode=self.config.crawl_mode,
            session=session,
        )
        return crawler.crawl(
            query=kw,
            require_num=need,
            sort=self.config.sort,
            excel_name=f"{self.config.batch_name}_{_safe_name(kw)}",
            save_jsonl=True,
            run_dqa=False,
        )

    def run(self) -> Dict[str, Any]:
        cfg = self.config
        if not cfg.keywords:
            raise ValueError("keywords 为空，请在 YAML 或 keyword_file 中配置")

        run_dir = bulk_run_dir(cfg.batch_name)
        preset = get_xhs_preset(cfg.crawl_mode)
        reuse = bool(preset.get("reuse_browser", True))
        logger.info(
            "小红书批量爬取 batch={} 目标={} 关键词数={} mode={} reuse_browser={}",
            cfg.batch_name,
            cfg.target_total,
            len(cfg.keywords),
            cfg.crawl_mode,
            reuse,
        )

        keyword_stats: List[dict] = []

        def _run_loop(session: Optional[XhsBrowserSession]) -> None:
            nonlocal keyword_stats
            for i, kw in enumerate(cfg.keywords):
                if len(self._seen) >= cfg.target_total:
                    logger.info("已达目标 {} 条，停止", cfg.target_total)
                    break
                if cfg.resume and self.cp.is_done(kw):
                    logger.info("[{}/{}] 跳过已完成: {}", i + 1, len(cfg.keywords), kw)
                    continue

                need = min(cfg.require_num_per_keyword, cfg.target_total - len(self._seen))
                logger.info("[{}/{}] 爬取「{}」目标 {} 条", i + 1, len(cfg.keywords), kw, need)

                report = None
                last_err = ""
                for attempt in range(cfg.max_retries + 1):
                    try:
                        report = self._crawl_keyword(session, kw, need)
                    except Exception as exc:
                        last_err = str(exc)
                        report = {"ok": False, "error": last_err}
                    if report.get("ok"):
                        break
                    if attempt < cfg.max_retries:
                        logger.warning("「{}」失败，{}s 后重试 ({}/{})", kw, 5, attempt + 1, cfg.max_retries)
                        time.sleep(5)

                if not report or not report.get("ok"):
                    err = (report or {}).get("error") or last_err or "empty_result"
                    self.cp.mark_fail(kw, err)
                    self.cp.save()
                    log_crawl_issue("xhs", "bulk", "error", "keyword_fail", f"{kw}: {err}")
                    keyword_stats.append({"keyword": kw, "ok": False, "count": 0, "error": err[:200]})
                    continue

                notes = report.get("notes") or []
                new_notes = [n for n in notes if n.get("note_id") not in self._seen]
                for n in new_notes:
                    self._seen.add(n["note_id"])
                added = _append_master_jsonl(self.master_path, new_notes)
                self.cp.mark_done(kw, added)
                self.cp.save()

                keyword_stats.append({
                    "keyword": kw,
                    "ok": True,
                    "count": report.get("count", 0),
                    "new_count": added,
                    "sources": report.get("sources"),
                    "elapsed_sec": report.get("elapsed_sec"),
                    "dqa_score": (report.get("dqa") or {}).get("score"),
                })

                if i < len(cfg.keywords) - 1 and len(self._seen) < cfg.target_total:
                    delay = cfg.delay_between_keywords_sec + random.uniform(0, cfg.jitter_sec)
                    logger.info("关键词间隔 {:.1f}s", delay)
                    time.sleep(delay)

        if reuse and len(cfg.keywords) > 1:
            with XhsBrowserSession(
                headless=cfg.headless,
                crawl_mode=cfg.crawl_mode,
            ) as session:
                _run_loop(session)
        else:
            _run_loop(None)

        return self._finalize(run_dir, keyword_stats)

    def _finalize(self, run_dir: Path, keyword_stats: List[dict]) -> Dict[str, Any]:
        cfg = self.config
        all_notes: List[dict] = []
        if self.master_path.exists():
            for line in self.master_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line:
                    try:
                        all_notes.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass

        ods = ingest_ods_notes(
            all_notes,
            batch_id=cfg.batch_name,
            source="xhs_bulk",
            source_path=str(self.master_path),
        )
        notes = ods.records[: cfg.target_total]
        excel_path = master_notes_excel(cfg.batch_name)
        save_notes_to_xlsx(notes, excel_path)

        df = pd.DataFrame(notes)
        dqa = run_xhs_dqa_gate(df)
        if cfg.block_on_quality_fail and dqa.get("blocked"):
            logger.warning("DQA 未通过: {}", dqa.get("issues"))

        report = {
            "ok": len(notes) > 0,
            "batch_name": cfg.batch_name,
            "target_total": cfg.target_total,
            "total_notes": len(notes),
            "unique_note_ids": len({n["note_id"] for n in notes}),
            "keywords_completed": len(self.cp.completed_keywords),
            "keywords_failed": len(self.cp.failed_keywords),
            "master_jsonl": str(self.master_path.resolve()),
            "master_excel": str(excel_path.resolve()),
            "checkpoint": str(self.cp.path().resolve()),
            "ods_stats": ods.stats,
            "dqa": dqa,
            "keyword_stats": keyword_stats,
            "finished_at": datetime.now().isoformat(timespec="seconds"),
        }
        report_path = run_dir / "bulk_report.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(
            "批量完成: {} 条（{} 关键词）→ {}",
            len(notes),
            len(self.cp.completed_keywords),
            excel_path.name,
        )
        return report


def run_xhs_bulk(config_path: Optional[Path] = None, **overrides) -> Dict[str, Any]:
    path = config_path or DEFAULT_CONFIG
    cfg = XhsBulkConfig.from_yaml(path)
    for k, v in overrides.items():
        if hasattr(cfg, k) and v is not None:
            setattr(cfg, k, v)
    return XhsBulkCrawler(cfg).run()
