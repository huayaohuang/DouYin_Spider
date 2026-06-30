# -*- coding: utf-8 -*-
from amazon.anti_bot import detect_html_antibot
from amazon.health import run_health_check, session_health_summary
from amazon.html_parser import parse_search_html


SAMPLE_HTML = """
<html><body>
<div data-component-type="s-search-result" data-asin="B0TEST1234">
  <h2><a href="/dp/B0TEST1234"><span class="a-text-normal">Test Earbuds</span></a></h2>
  <span class="a-price"><span class="a-offscreen">$19.99</span></span>
</div>
</body></html>
"""


def test_parse_search_html():
    items = parse_search_html(SAMPLE_HTML)
    assert len(items) == 1
    assert items[0]["asin"] == "B0TEST1234"
    assert "Earbuds" in items[0]["title"]


def test_detect_html_antibot_ok():
    assert detect_html_antibot(SAMPLE_HTML) is None


def test_detect_html_robot():
    evt = detect_html_antibot("<html><body>Robot Check</body></html>")
    assert evt is not None
    assert evt.code == "robot_check"


def test_session_health_summary_no_playwright():
    summary = session_health_summary()
    assert "status" in summary
    assert summary.get("mode") == "https"


def test_fetch_returns_meta_tuple():
    from unittest.mock import patch

    from amazon.http_search import fetch_search_products_http

    with patch("amazon.http_search.fetch_html", return_value=(200, "<html><body></body></html>")):
        products, evt, meta = fetch_search_products_http("test", 5)
    assert products == []
    assert isinstance(meta, dict)
