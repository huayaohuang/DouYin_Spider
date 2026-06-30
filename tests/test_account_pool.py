"""账号池健康度测试。"""
import json
import time

import pytest

from douyin_scrapy.account_pool import CookiePool, MAX_FAILURES


def test_pool_health_mark_unhealthy(tmp_path, monkeypatch):
    health_file = tmp_path / "health.json"
    monkeypatch.setattr(
        "douyin_scrapy.account_pool.HEALTH_FILE",
        health_file,
    )
    pool = CookiePool(
        [{"name": "a1", "cookie": "sessionid=abc; msToken=x", "enabled": True}],
        {},
    )
    assert pool.is_healthy("a1") is True
    pool.record_failure("a1", reason="2483")
    assert pool.is_healthy("a1") is True
    for _ in range(MAX_FAILURES):
        pool.record_failure("a1", reason="2483")
    assert pool.is_healthy("a1") is False
    pool.record_success("a1")
    assert pool.is_healthy("a1") is True


def test_pool_rotate_skip_unhealthy(tmp_path, monkeypatch):
    health_file = tmp_path / "health.json"
    monkeypatch.setattr("douyin_scrapy.account_pool.HEALTH_FILE", health_file)
    accounts = [
        {"name": "bad", "cookie": "sessionid=1", "enabled": True},
        {"name": "good", "cookie": "sessionid=2", "enabled": True},
    ]
    pool = CookiePool(accounts, {})
    pool.mark_unhealthy("bad", reason="verify_check", cooldown_sec=3600)
    assert pool.current_name() == "bad"
    assert pool.rotate(skip_unhealthy=True) is True
    assert pool.current_name() == "good"


def test_auto_sync_on_verify_default():
    from douyin_scrapy.crawl_recovery import auto_sync_on_verify_enabled

    assert auto_sync_on_verify_enabled() is True
