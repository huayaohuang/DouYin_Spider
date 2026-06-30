"""Dashboard 进度解析测试。"""
from dashboard.progress import _parse_scrapy_line


def test_parse_scrapy_scraped_items():
    state = {}
    r = _parse_scrapy_line("scraped 15 items (at 15 items/min)", state, 30)
    assert r is not None
    pct, msg = r
    assert state["collected"] == 15
    assert "15/30" in msg
    assert 0.2 < pct < 0.6


def test_parse_scrapy_excel_done():
    state = {"last_pct": 0.5}
    r = _parse_scrapy_line("Excel 导出完成: foo.xlsx, 共 30 条", state, 30)
    assert r is not None
    assert r[0] >= 0.9
