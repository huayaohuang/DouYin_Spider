"""Amazon 企业情报分析测试。"""
import pandas as pd

from amazon.analysis.enterprise_intel import (
    analyze_competitor_landscape,
    analyze_market_visibility,
    generate_action_playbook,
    run_enterprise_analysis,
)
from amazon.dqa import run_amazon_dqa_gate
from amazon.ods import ingest_ods_products


def _sample_df():
    return pd.DataFrame([
        {"asin": "B000000001", "title": "Earbuds Pro", "price": 29.99, "rating": 4.5, "review_count": 3200, "brand": "BrandA", "is_prime": True},
        {"asin": "B000000002", "title": "Earbuds Lite", "price": 19.99, "rating": 4.2, "review_count": 800, "brand": "BrandB", "is_prime": True},
        {"asin": "B000000003", "title": "Earbuds Mini", "price": 15.99, "rating": 3.8, "review_count": 200, "brand": "BrandC", "is_prime": False},
        {"asin": "B000000004", "title": "Earbuds Max", "price": 49.99, "rating": 4.7, "review_count": 5000, "brand": "BrandA", "is_prime": True},
        {"asin": "B000000005", "title": "Earbuds Sport", "price": 24.99, "rating": 4.1, "review_count": 1200, "brand": "BrandD", "is_prime": True},
    ])


def test_ods_dedup():
    rows = [
        {"asin": "B000000001", "title": "A", "price": 10},
        {"asin": "B000000001", "title": "A dup", "price": 11},
        {"asin": "B000000002", "title": "B", "price": 20},
    ]
    r = ingest_ods_products(rows, batch_id="t1", keyword="earbuds")
    assert r.stats["duplicate_count"] == 1
    assert r.stats["output_count"] == 2


def test_market_visibility():
    m = analyze_market_visibility(_sample_df(), "earbuds")
    assert m["summary"]["product_count"] == 5
    assert m["summary"]["competition_level"] in ("温和", "中等", "激烈")
    assert len(m["opportunities"]) >= 1


def test_competitor_landscape():
    c = analyze_competitor_landscape(_sample_df(), watch_asins=["B000000001", "B000000004"])
    assert c["summary"]["competitor_count"] == 2
    assert len(c["competitors"]) >= 2


def test_action_playbook():
    df = _sample_df()
    market = analyze_market_visibility(df)
    comp = analyze_competitor_landscape(df)
    actions = generate_action_playbook(df, market, comp, cogs_usd=8.0)
    assert len(actions["pricing"]) >= 1
    assert len(actions["priority_matrix"]) >= 3


def test_enterprise_analysis():
    ent = run_enterprise_analysis(_sample_df(), "earbuds", cogs_usd=10.0)
    assert ent["dqa"]["ok"]
    assert "market" in ent and "competitor" in ent and "actions" in ent
