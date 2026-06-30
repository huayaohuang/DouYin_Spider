"""Amazon 内部 API 解析单元测试。"""
from amazon.api_parser import parse_search_api_json


def test_parse_nested_asin_json():
    data = {
        "results": [
            {
                "asin": "B0TEST1111",
                "title": {"displayString": "Wireless Earbuds"},
                "price": {"displayPrice": "$29.99"},
                "rating": "4.5 out of 5 stars",
                "reviewCount": "1,234",
                "isPrime": True,
            }
        ]
    }
    items = parse_search_api_json(data)
    assert len(items) == 1
    assert items[0]["asin"] == "B0TEST1111"
    assert "29.99" in items[0]["price_text"]


def test_parse_html_fragment_in_json():
    html = '<div data-asin="B0HTML2222" class="s-result-item"></div>'
    data = {"html": html}
    items = parse_search_api_json(data)
    assert any(x["asin"] == "B0HTML2222" for x in items)


def test_explain_reverse_no_crypto():
    from amazon.api_capture import explain_reverse_engineering_need

    info = explain_reverse_engineering_need()
    assert info["need_crypto_reverse"] is False
    assert len(info["approaches"]) >= 3
