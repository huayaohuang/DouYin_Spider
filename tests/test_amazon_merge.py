"""商品合并与 enrich 测试。"""
from amazon.product_parser import enrich_product, item_completeness, upsert_products


def test_enrich_fills_empty_fields():
    a = {"asin": "B0TEST1234", "title": "", "price": "", "rating": None}
    b = {"asin": "B0TEST1234", "title": "Earbuds", "price": "29.99", "rating": 4.5}
    out = enrich_product(a, b)
    assert out["title"] == "Earbuds"
    assert out["price"] == "29.99"
    assert out["rating"] == 4.5


def test_upsert_enriches_existing_asin():
    collected = [{"asin": "B0AAAA1111", "title": "", "price": ""}]
    seen = {"B0AAAA1111"}
    items = [{"asin": "B0AAAA1111", "title": "Hub", "price": "19.99", "rating": 4.2}]
    n = upsert_products(items, collected, seen, 10)
    assert n == 1
    assert collected[0]["title"] == "Hub"
    assert len(collected) == 1


def test_api_shell_does_not_block_dom():
    """模拟：先空 ASIN，后 DOM  enrich。"""
    collected = []
    seen = set()
    shell = [{"asin": "B0BBBB2222", "title": "", "price": ""}]
    dom = [{"asin": "B0BBBB2222", "title": "Speaker", "price": "49.99", "review_count": 100}]
    upsert_products(shell, collected, seen, 10)
    upsert_products(dom, collected, seen, 10)
    assert collected[0]["title"] == "Speaker"
    assert collected[0]["price"] == "49.99"


def test_completeness_score():
    assert item_completeness({"title": "x", "price": "1"}) > item_completeness({"asin": "B0X"})
