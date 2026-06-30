"""Amazon 选品分析单元测试。"""
import pandas as pd

from amazon.analysis.product_research import analyze_amazon_products, prepare_products_df


def test_analyze_amazon_products_basic():
    df = pd.DataFrame([
        {"title": "A", "price": 29.99, "rating": 4.5, "review_count": 1200, "brand": "BrandA", "is_prime": True},
        {"title": "B", "price": 39.99, "rating": 4.2, "review_count": 800, "brand": "BrandB", "is_prime": False},
    ])
    result = analyze_amazon_products(prepare_products_df(df), "test")
    assert result["summary"]["product_count"] == 2
    assert result["summary"]["avg_price"] > 0
    assert len(result["insights"]) >= 1
