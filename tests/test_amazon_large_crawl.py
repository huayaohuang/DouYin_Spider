# -*- coding: utf-8 -*-
from amazon.large_crawl_planner import plan_large_crawl


def test_plan_1000_targets():
    plan = plan_large_crawl(1000, ["electronics"], auto_expand=True)
    assert plan["estimated_total"] >= 500
    assert plan["keyword_count"] >= 10
    assert plan["require_num_per_keyword"] <= 48


def test_plan_respects_cap():
    plan = plan_large_crawl(100, ["usb cable"], auto_expand=False)
    assert plan["require_num_per_keyword"] <= 48
