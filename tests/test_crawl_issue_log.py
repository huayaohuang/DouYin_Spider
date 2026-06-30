"""crawl_issues.log 单元测试。"""
from pathlib import Path

from utils import crawl_issue_log as cil


def test_log_crawl_issue_writes_line(tmp_path, monkeypatch):
    log_file = tmp_path / "crawl_issues.log"
    monkeypatch.setattr(cil, "ISSUE_LOG_PATH", log_file)
    cil.log_crawl_issue("amazon", "search", "warn", "shortfall", "目标100实得16", require=100, got=16)
    text = log_file.read_text(encoding="utf-8")
    assert "amazon" in text
    assert "shortfall" in text
    assert "目标100实得16" in text


def test_log_shortfall_skips_when_enough(tmp_path, monkeypatch):
    log_file = tmp_path / "crawl_issues.log"
    monkeypatch.setattr(cil, "ISSUE_LOG_PATH", log_file)
    cil.log_shortfall("douyin", "search", 10, 10)
    assert not log_file.exists()
