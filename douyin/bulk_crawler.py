# -*- coding: utf-8 -*-
"""抖音大规模批量爬取 — 多关键词作品 + 达人搜索 + 断点续爬 + 去重合并。"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from loguru import logger

from douyin.checkpoint import (
    DouyinBulkCheckpoint,
    bulk_run_dir,
    master_users_jsonl,
    master_works_jsonl,
)
from utils.crawl_issue_log import log_crawl_issue

PROJECT_ROOT = Path(__file__).resolve().parents[1]
JSONL_DIR = PROJECT_ROOT / "datas" / "json_datas"
EXCEL_DIR = PROJECT_ROOT / "datas" / "excel_datas"
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "douyin_bulk_malatang.example.yaml"


@dataclass
class DouyinBulkConfig:
    batch_name: str
    work_keywords: List[str] = field(default_factory=list)
    user_search_keywords: List[str] = field(default_factory=list)
    keyword_file: str = ""
    target_total: int = 1000
    require_num_per_keyword: int = 120
    require_num_per_user_keyword: int = 50
    delay_between_keywords_sec: float = 30.0
    jitter_sec: float = 10.0
    crawl_mode: str = "normal"
    sort_type: str = "1"
    resume: bool = True
    sync_cookie_on_verify: bool = True
    max_retries: int = 1
    user_fans: str = ""
    product_name: str = ""
    product_keywords: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "DouyinBulkConfig":
        work_kws = list(data.get("work_keywords") or data.get("keywords") or [])
        user_kws = list(data.get("user_search_keywords") or [])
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
                work_kws = file_kws or work_kws
        return cls(
            batch_name=data.get("batch_name") or f"douyin_bulk_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            work_keywords=work_kws,
            user_search_keywords=user_kws,
            keyword_file=kf,
            target_total=int(data.get("target_total", 1000)),
            require_num_per_keyword=int(data.get("require_num_per_keyword", 120)),
            require_num_per_user_keyword=int(data.get("require_num_per_user_keyword", 50)),
            delay_between_keywords_sec=float(data.get("delay_between_keywords_sec", 30)),
            jitter_sec=float(data.get("jitter_sec", 10)),
            crawl_mode=str(data.get("crawl_mode", "normal")),
            sort_type=str(data.get("sort_type", "1")),
            resume=bool(data.get("resume", True)),
            sync_cookie_on_verify=bool(data.get("sync_cookie_on_verify", True)),
            max_retries=int(data.get("max_retries", 1)),
            user_fans=str(data.get("user_fans") or ""),
            product_name=str(data.get("product_name") or ""),
            product_keywords=list(data.get("product_keywords") or []),
        )

    @classmethod
    def from_yaml(cls, path: Path) -> "DouyinBulkConfig":
        import yaml

        p = path if path.is_absolute() else PROJECT_ROOT / path
        with open(p, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return cls.from_dict(data)


def _safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", text.strip())[:40] or "kw"


def _run_scrapy(spider: str, args: dict) -> dict:
    cmd = [sys.executable, str(PROJECT_ROOT / "run_scrapy.py"), "crawl", spider]
    for k, v in args.items():
        if v is None or v == "":
            continue
        cmd.extend(["-a", f"{k}={v}"])
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=int(os.getenv("DOUYIN_SCRAPY_KEYWORD_TIMEOUT", "600")),
        )
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b"").decode("utf-8", errors="replace") + (exc.stderr or b"").decode("utf-8", errors="replace")
        return {
            "ok": False,
            "count": 0,
            "elapsed_s": round(time.perf_counter() - t0, 1),
            "blocked": 0,
            "verify_check": False,
            "returncode": -1,
            "log_tail": out[-800:] or "scrapy timeout",
        }
    elapsed = time.perf_counter() - t0
    out = (proc.stdout or "") + (proc.stderr or "")
    m = re.search(r"'item_scraped_count':\s*(\d+)", out)
    count = int(m.group(1)) if m else 0
    blocked = len(re.findall(r"\[风控\]", out))
    verify = "verify_check" in out
    return {
        "ok": proc.returncode == 0 and count > 0,
        "count": count,
        "elapsed_s": round(elapsed, 1),
        "blocked": blocked,
        "verify_check": verify,
        "returncode": proc.returncode,
        "log_tail": out[-800:],
    }


def _latest_jsonl(prefix: str, since: float) -> Optional[Path]:
    if not JSONL_DIR.exists():
        return None
    candidates = [
        p
        for p in JSONL_DIR.glob("*.jsonl")
        if p.stat().st_mtime >= since - 5 and prefix in p.stem
    ]
    if not candidates:
        candidates = [p for p in JSONL_DIR.glob(f"{prefix}*.jsonl")]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _load_jsonl_rows(path: Path) -> List[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        rows.append(obj.get("work_info") or obj.get("user_info") or obj)
    return rows


def _is_valid_work(row: dict) -> bool:
    title = (row.get("title") or "").strip()
    desc = (row.get("desc") or "").strip()
    digg = int(row.get("digg_count") or 0)
    wid = str(row.get("work_id") or "").strip()
    return bool(wid) and (bool(title or desc) or digg > 0)


def _user_row_id(row: dict) -> str:
    return str(row.get("sec_uid") or row.get("uid") or row.get("user_id") or row.get("user_url") or "")


def _append_master(path: Path, rows: List[dict], id_fn, seen: Set[str]) -> int:
    added = 0
    with open(path, "a", encoding="utf-8") as f:
        for row in rows:
            if callable(id_fn):
                rid = id_fn(row)
            else:
                rid = str(row.get(id_fn) or "").strip()
            if not rid or rid in seen:
                continue
            if id_fn == "work_id" and not _is_valid_work(row):
                continue
            seen.add(rid)
            f.write(json.dumps(dict(row), ensure_ascii=False) + "\n")
            added += 1
    return added


def _sleep_between(delay: float, jitter: float) -> None:
    import random

    sec = max(0, delay + random.uniform(0, jitter))
    if sec > 0:
        logger.info("词间休息 {:.0f}s …", sec)
        time.sleep(sec)


def _try_sync_cookie(query: str) -> bool:
    proc = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "sync_search_cookie.py"),
            "--query",
            query,
            "--wait-sec",
            "90",
        ],
        cwd=str(PROJECT_ROOT),
    )
    return proc.returncode == 0


class DouyinBulkCrawler:
    def __init__(self, config: DouyinBulkConfig):
        self.config = config
        if config.crawl_mode == "fast" and config.delay_between_keywords_sec >= 30:
            config.delay_between_keywords_sec = 18.0
            config.jitter_sec = min(config.jitter_sec, 6.0)
        self.checkpoint = DouyinBulkCheckpoint.load(config.batch_name)
        self._work_seen: Set[str] = set()
        self._user_seen: Set[str] = set()
        self._load_existing_ids()

    def _load_existing_ids(self) -> None:
        works_path = master_works_jsonl(self.config.batch_name)
        if works_path.exists():
            for row in _load_jsonl_rows(works_path):
                wid = str(row.get("work_id") or "")
                if wid:
                    self._work_seen.add(wid)
        users_path = master_users_jsonl(self.config.batch_name)
        if users_path.exists():
            for row in _load_jsonl_rows(users_path):
                uid = str(row.get("sec_uid") or row.get("uid") or row.get("user_id") or "")
                if uid:
                    self._user_seen.add(uid)

    def run(self) -> dict:
        cfg = self.config
        if not cfg.work_keywords and not cfg.user_search_keywords:
            raise ValueError("work_keywords 或 user_search_keywords 至少配置一项")

        run_dir = bulk_run_dir(cfg.batch_name)
        works_master = master_works_jsonl(cfg.batch_name)
        users_master = master_users_jsonl(cfg.batch_name)
        keyword_results: List[dict] = []

        # ── 作品批量搜索 ──
        for kw in cfg.work_keywords:
            if len(self._work_seen) >= cfg.target_total:
                logger.info("已达 target_total={}，停止作品采集", cfg.target_total)
                break
            if cfg.resume and self.checkpoint.is_work_done(kw):
                logger.info("跳过已完成关键词: {}", kw)
                continue

            remain = cfg.target_total - len(self._work_seen)
            req = min(cfg.require_num_per_keyword, remain)

            excel_name = f"{cfg.batch_name}_{_safe_name(kw)}"
            since = time.time()
            logger.info("作品搜索 [{}] require_num={}", kw, req)

            result = None
            for attempt in range(cfg.max_retries + 1):
                since = time.time()
                result = _run_scrapy(
                    "search",
                    {
                        "query": kw,
                        "require_num": req,
                        "sort_type": cfg.sort_type,
                        "save_choice": "excel",
                        "excel_name": excel_name,
                        "crawl_mode": cfg.crawl_mode,
                    },
                )

                if not result["ok"] and result.get("verify_check") and cfg.sync_cookie_on_verify:
                    logger.warning("verify_check，尝试同步 Cookie …")
                    if _try_sync_cookie(kw):
                        since = time.time()
                        result = _run_scrapy(
                            "search",
                            {
                                "query": kw,
                                "require_num": req,
                                "sort_type": cfg.sort_type,
                                "save_choice": "excel",
                                "excel_name": excel_name,
                                "crawl_mode": cfg.crawl_mode,
                            },
                        )

                if result.get("ok"):
                    break
                if attempt < cfg.max_retries:
                    logger.warning("「{}」采集失败，15s 后重试 ({}/{})", kw, attempt + 1, cfg.max_retries)
                    time.sleep(15)

            if not result or not result.get("ok"):
                self.checkpoint.mark_fail(kw, result.get("log_tail", "采集失败"))
                self.checkpoint.save()
                keyword_results.append({"keyword": kw, "type": "work", **result, "added": 0})
                log_crawl_issue("douyin", "bulk", "error", "keyword_fail", kw)
                _sleep_between(cfg.delay_between_keywords_sec, cfg.jitter_sec)
                continue

            jsonl = _latest_jsonl(excel_name, since)
            added = 0
            if jsonl and jsonl.exists():
                rows = _load_jsonl_rows(jsonl)
                for row in rows:
                    row["_bulk_keyword"] = kw
                added = _append_master(works_master, rows, "work_id", self._work_seen)

            self.checkpoint.mark_work_done(kw, added)
            if result.get("blocked"):
                self.checkpoint.antibot_hits += result["blocked"]
            self.checkpoint.save()
            keyword_results.append({"keyword": kw, "type": "work", **result, "added": added})
            _sleep_between(cfg.delay_between_keywords_sec, cfg.jitter_sec)

        # ── 达人搜索（可选）──
        for kw in cfg.user_search_keywords:
            if cfg.resume and self.checkpoint.is_user_done(kw):
                continue
            excel_name = f"{cfg.batch_name}_users_{_safe_name(kw)}"
            since = time.time()
            args = {
                "query": kw,
                "require_num": cfg.require_num_per_user_keyword,
                "save_choice": "excel",
                "excel_name": excel_name,
                "crawl_mode": cfg.crawl_mode,
            }
            if cfg.user_fans:
                args["user_fans"] = cfg.user_fans

            logger.info("达人搜索 [{}] require_num={}", kw, cfg.require_num_per_user_keyword)
            result = _run_scrapy("user_search", args)
            if not result["ok"]:
                self.checkpoint.mark_fail(kw, result.get("log_tail", "达人搜索失败"), user=True)
                self.checkpoint.save()
                keyword_results.append({"keyword": kw, "type": "user", **result, "added": 0})
                _sleep_between(cfg.delay_between_keywords_sec, cfg.jitter_sec)
                continue

            jsonl = _latest_jsonl(excel_name, since)
            added = 0
            if jsonl and jsonl.exists():
                rows = _load_jsonl_rows(jsonl)
                for row in rows:
                    row["_bulk_keyword"] = kw
                added = _append_master(users_master, rows, _user_row_id, self._user_seen)

            self.checkpoint.mark_user_done(kw, added)
            self.checkpoint.save()
            keyword_results.append({"keyword": kw, "type": "user", **result, "added": added})
            _sleep_between(cfg.delay_between_keywords_sec, cfg.jitter_sec)

        report = self._finalize(keyword_results, works_master, users_master)
        report_path = run_dir / "batch_report.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report

    def _finalize(self, keyword_results: List[dict], works_master: Path, users_master: Path) -> dict:
        cfg = self.config
        works = _load_jsonl_rows(works_master) if works_master.exists() else []
        users = _load_jsonl_rows(users_master) if users_master.exists() else []

        if works:
            from utils.data_util import save_to_xlsx

            xlsx = EXCEL_DIR / f"{cfg.batch_name}_works.xlsx"
            EXCEL_DIR.mkdir(parents=True, exist_ok=True)
            save_to_xlsx(works, str(xlsx))

        if users:
            from utils.data_util import save_users_to_xlsx

            xlsx = EXCEL_DIR / f"{cfg.batch_name}_users.xlsx"
            save_users_to_xlsx(users, str(xlsx))

        analysis = None
        pipeline_report = None
        if works:
            from analysis.enterprise_config import pipeline_defaults
            from analysis.enterprise_service import run_enterprise_analysis
            from douyin.checkpoint import bulk_run_dir

            ent = pipeline_defaults()
            pipeline_report, _wide = run_enterprise_analysis(
                cfg.batch_name,
                works,
                users,
                batch_name=cfg.batch_name,
                campaign_name=cfg.product_name or cfg.batch_name,
                product_name=cfg.product_name,
                product_keywords=cfg.product_keywords or ([cfg.product_name] if cfg.product_name else []),
                block_on_quality_fail=bool(ent.get("block_on_quality_fail", True)),
                source="bulk",
                source_path=str(works_master),
                save_report_dir=bulk_run_dir(cfg.batch_name),
            )
            analysis = pipeline_report.get("kol_analysis")
            if analysis:
                analysis_path = bulk_run_dir(cfg.batch_name) / "kol_recommendations.json"
                analysis_path.write_text(
                    json.dumps(analysis, ensure_ascii=False, indent=2, default=str),
                    encoding="utf-8",
                )
            pipeline_path = bulk_run_dir(cfg.batch_name) / "pipeline_report.json"
            pipeline_path.write_text(
                json.dumps(pipeline_report, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )

        ok = len(works) >= int(cfg.target_total * 0.8)
        return {
            "ok": ok,
            "batch_name": cfg.batch_name,
            "target_total": cfg.target_total,
            "unique_works": len(works),
            "unique_users": len(users),
            "works_master": str(works_master),
            "users_master": str(users_master) if users_master.exists() else "",
            "keyword_results": keyword_results,
            "kol_analysis": analysis,
            "pipeline_report": pipeline_report,
            "checkpoint": {
                "completed_work_keywords": self.checkpoint.completed_work_keywords,
                "completed_user_keywords": self.checkpoint.completed_user_keywords,
                "failed_keywords": self.checkpoint.failed_keywords,
            },
        }


def run_bulk_from_config(path: Path) -> dict:
    cfg = DouyinBulkConfig.from_yaml(path)
    return DouyinBulkCrawler(cfg).run()
