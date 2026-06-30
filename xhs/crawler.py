"""小红书搜索爬虫封装。"""
import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional, TYPE_CHECKING

import pandas as pd
from loguru import logger

from utils.crawl_issue_log import log_crawl_issue, log_shortfall
from xhs.browser_search import fetch_search_result_sync
from xhs.constants import REPORT_DIR
from xhs.data_util import (
    default_excel_path,
    default_jsonl_path,
    save_notes_to_jsonl,
    save_notes_to_xlsx,
)
from xhs.dqa import run_xhs_dqa_gate
from xhs.ods import ingest_ods_notes

if TYPE_CHECKING:
    from xhs.browser_session import XhsBrowserSession


class XhsSearchCrawler:
    def __init__(
        self,
        headless: bool = False,
        profile_dir: Optional[Path] = None,
        crawl_mode: str = "normal",
        session: Optional["XhsBrowserSession"] = None,
    ):
        self.headless = headless
        self.profile_dir = profile_dir
        self.crawl_mode = crawl_mode
        self.session = session

    def crawl(
        self,
        query: str,
        require_num: int = 20,
        sort: str = "general",
        excel_name: str = "",
        save_jsonl: bool = True,
        run_dqa: bool = True,
    ) -> dict:
        logger.info("开始爬取小红书搜索「{}」目标 {} 条 (mode={})", query, require_num, self.crawl_mode)

        if self.session is not None:
            fetch_result = self.session.fetch(query, require_num=require_num, sort=sort)
        else:
            fetch_result = fetch_search_result_sync(
                query,
                require_num=require_num,
                headless=self.headless,
                profile_dir=self.profile_dir,
                sort=sort,
                crawl_mode=self.crawl_mode,
            )
        raw_notes = fetch_result.notes

        batch_id = f"xhs_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        ods = ingest_ods_notes(
            raw_notes,
            batch_id=batch_id,
            source="xhs_search",
            keyword=query,
        )
        notes = ods.records

        if not notes:
            log_crawl_issue("xhs", "search", "error", "empty_result", f"关键词={query}")
            logger.error(
                "未获取到笔记。请用 --headless 0 打开 Chrome，"
                "登录 xiaohongshu.com 并完成验证后重试"
            )
            return {
                "ok": False,
                "query": query,
                "count": 0,
                "notes": [],
                "sources": fetch_result.sources,
                "login_required": fetch_result.login_required,
                "elapsed_sec": fetch_result.elapsed_sec,
            }

        dqa_report = None
        if run_dqa:
            dqa_report = run_xhs_dqa_gate(pd.DataFrame(notes))

        excel_path = default_excel_path(excel_name or query)
        save_notes_to_xlsx(notes, excel_path)
        jsonl_path = None
        if save_jsonl:
            jsonl_path = save_notes_to_jsonl(notes, default_jsonl_path(excel_name or query))

        report = {
            "ok": True,
            "query": query,
            "count": len(notes),
            "notes": notes,
            "excel": str(excel_path.resolve()),
            "jsonl": str(jsonl_path.resolve()) if jsonl_path else "",
            "finished_at": datetime.now().isoformat(timespec="seconds"),
            "sources": fetch_result.sources,
            "sort_applied": fetch_result.sort_applied,
            "login_required": fetch_result.login_required,
            "elapsed_sec": fetch_result.elapsed_sec,
            "crawl_mode": self.crawl_mode,
            "ods_stats": ods.stats,
            "dqa": dqa_report,
        }
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        report_path = REPORT_DIR / f"crawl_search_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        report_save = {k: v for k, v in report.items() if k != "notes"}
        report_path.write_text(json.dumps(report_save, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(
            "爬取完成: {} 条 → {} | {:.1f}s | api={} dom={} state={}",
            len(notes),
            excel_path.name,
            fetch_result.elapsed_sec,
            fetch_result.sources.get("api", 0),
            fetch_result.sources.get("dom", 0),
            fetch_result.sources.get("initial_state", 0),
        )
        if len(notes) < require_num:
            log_shortfall("xhs", "search", require_num, len(notes), query=query)
        if dqa_report and dqa_report.get("issues"):
            logger.warning("DQA 提示: {}", "; ".join(dqa_report["issues"]))
        return report
