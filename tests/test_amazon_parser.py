"""Amazon 商品解析单元测试（无需浏览器）。"""
from amazon.product_parser import product_item_from_dom


def test_product_item_from_dom_basic():
    raw = {
        "asin": "B0TEST123",
        "title": "Wireless Earbuds Pro",
        "price_text": "$29.99",
        "rating_text": "4.5 out of 5 stars",
        "review_text": "1,234",
        "brand": "Acme",
        "is_prime": True,
        "product_url": "https://www.amazon.com/dp/B0TEST123",
        "image_url": "https://m.media-amazon.com/images/I/test.jpg",
    }
    item = product_item_from_dom(raw, keyword="earbuds", marketplace="www.amazon.com")
    assert item["asin"] == "B0TEST123"
    assert item["price"] == "29.99"
    assert item["currency"] == "$"
    assert item["rating"] == 4.5
    assert item["review_count"] == 1234
    assert item["is_prime"] is True
    assert item["search_keyword"] == "earbuds"


def test_review_count_from_aria_label():
    raw = {
        "asin": "B0TEST999",
        "title": "Test Product",
        "price_text": "$19.99",
        "rating_text": "4.3 out of 5 stars, 2,567 ratings",
        "review_text": "",
        "product_url": "https://www.amazon.com/dp/B0TEST999",
    }
    item = product_item_from_dom(raw)
    assert item["rating"] == 4.3
    assert item["review_count"] == 2567


def test_product_detail_from_dom():
    from amazon.product_parser import product_detail_from_dom

    raw = {
        "asin": "B0DETAIL01",
        "title": "Detail Product",
        "price_text": "$49.99",
        "list_price_text": "$59.99",
        "rating_text": "4.7 out of 5 stars",
        "review_text": "890 ratings",
        "brand": "Visit the Brand Store",
        "category": "Electronics > Headphones",
        "feature_bullets": ["Noise cancelling", "30h battery"],
        "is_prime": True,
        "product_url": "https://www.amazon.com/dp/B0DETAIL01",
        "image_urls": ["https://example.com/img.jpg"],
    }
    item = product_detail_from_dom(raw)
    assert item["asin"] == "B0DETAIL01"
    assert item["list_price"] == "59.99"
    assert item["review_count"] == 890
    assert item["source"] == "detail"
    assert len(item["feature_bullets"]) == 2
