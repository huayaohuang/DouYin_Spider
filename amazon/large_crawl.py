# -*- coding: utf-8 -*-
"""大规模采集入口：目标 N 条 → 自动规划 → Bulk 执行。"""
from __future__ import annotations

import math
from typing import List, Optional

from amazon.bulk_crawler import AmazonBulkCrawler, BulkCrawlConfig
from amazon.checkpoint import BulkCheckpoint
from amazon.crawl_config import load_crawl_config, target_total_cap
from amazon.large_crawl_planner import expand_keywords, plan_large_crawl


def run_large_crawl(
    target_total: int,
    keywords: List[str],
    *,
    batch_name: str = "",
    marketplace: str = "www.amazon.com",
    niche_name: str = "",
    auto_expand: bool = True,
    fetch_mode: str = "http",
    resume: bool = True,
    delay_between_keywords_sec: Optional[float] = None,
    requests_per_min: Optional[float] = None,
) -> dict:
    cap = target_total_cap()
    target_total = max(1, min(int(target_total), cap))
    plan = plan_large_crawl(
        target_total,
        keywords,
        marketplace=marketplace,
        niche_name=niche_name,
        auto_expand=auto_expand,
    )
    cfg_yaml = load_crawl_config().get("bulk") or {}
    large_cfg = load_crawl_config().get("large_crawl") or {}
    max_rounds = int(large_cfg.get("max_expand_rounds", 5))
    dedup_factor = float(plan.get("dedup_yield_factor", 0.55))

    if not batch_name:
        from datetime import datetime

        batch_name = f"large_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    def _make_config(kw_list: List[str]) -> BulkCrawlConfig:
        return BulkCrawlConfig(
            batch_name=batch_name,
            keywords=kw_list,
            marketplace=marketplace,
            require_num_per_keyword=plan["require_num_per_keyword"],
            target_total=target_total,
            fetch_mode=fetch_mode,
            resume=resume,
            delay_between_keywords_sec=float(
                delay_between_keywords_sec
                if delay_between_keywords_sec is not None
                else cfg_yaml.get("delay_between_keywords_sec", 30)
            ),
            requests_per_min=float(
                requests_per_min if requests_per_min is not None else cfg_yaml.get("requests_per_min", 15)
            ),
            merge_master_jsonl=True,
        )

    all_keywords = list(plan["keywords"])
    report = AmazonBulkCrawler(_make_config(all_keywords)).run()
    report["plan"] = plan

    cp = BulkCheckpoint.load(batch_name)
    seeds = plan.get("seed_keywords") or keywords
    round_idx = 0

    while (
        auto_expand
        and target_total > 0
        and not cp.reached_target()
        and round_idx < max_rounds
    ):
        round_idx += 1
        need = target_total - cp.total_products
        if need <= 0:
            break
        exclude = {k.lower() for k in cp.completed_keywords}
        need_kws = max(3, math.ceil(need / (plan["require_num_per_keyword"] * dedup_factor)))
        extra = expand_keywords(list(seeds), need_kws, exclude=exclude)
        extra = [k for k in extra if k.lower() not in exclude]
        if not extra:
            break
        all_keywords.extend(extra)
        report = AmazonBulkCrawler(_make_config(extra)).run()
        cp = BulkCheckpoint.load(batch_name)

    report["plan"] = plan
    report["reached_target"] = cp.reached_target()
    report["partial"] = target_total > 0 and cp.total_products < target_total
    report["unique_asins"] = len(cp.seen_asins)
    report["total_products"] = cp.total_products
    report["expand_rounds"] = round_idx
    if report["partial"]:
        report["ok"] = cp.total_products > 0
        report["hint"] = (
            f"已采 {cp.total_products}/{target_total} 条（去重）。"
            "可增加更多差异化种子词后，用同批次名续爬。"
        )
    return report
