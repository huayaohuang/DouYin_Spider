"""Amazon 批量与反爬单元测试。"""
from amazon.anti_bot import AntiBotEvent, backoff_seconds, record_antibot_event
from amazon.bulk_crawler import BulkCrawlConfig
from amazon.checkpoint import BulkCheckpoint


def test_bulk_config_from_dict():
    cfg = BulkCrawlConfig.from_dict({
        "batch_name": "t1",
        "keywords": ["a", "b"],
        "require_num_per_keyword": 10,
        "headless": "0",
    })
    assert cfg.batch_name == "t1"
    assert len(cfg.keywords) == 2
    assert cfg.headless is False


def test_checkpoint_mark_done():
    cp = BulkCheckpoint(batch_name="test_cp_unit")
    cp.mark_done("kw1", 5)
    assert cp.is_done("kw1")
    assert cp.total_products == 5


def test_backoff_increases():
    assert backoff_seconds(1) < backoff_seconds(3)


def test_record_antibot_event(tmp_path, monkeypatch):
    from amazon import anti_bot

    monkeypatch.setattr(anti_bot, "ANTIBOT_LOG_PATH", tmp_path / "antibot.jsonl")
    record_antibot_event(
        AntiBotEvent(code="robot_check", severity="error", message="test", keyword="kw")
    )
    assert (tmp_path / "antibot.jsonl").exists()
