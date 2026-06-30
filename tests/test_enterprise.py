"""企业级任务队列测试。"""
import json
import tempfile
from pathlib import Path

from enterprise import job_store as js


def test_enqueue_claim_complete(tmp_path, monkeypatch):
    db = tmp_path / "jobs.db"
    monkeypatch.setattr(js, "db_path", lambda: db)

    jid = js.enqueue_job("amazon", "search", {"query": "test", "require_num": 5})
    assert jid == 1

    job = js.claim_next_job("worker-a", lease_sec=60)
    assert job is not None
    assert job.id == jid
    assert job.status == "running"

    js.complete_job(jid, {"ok": True, "count": 5})
    jobs = js.list_jobs(status="success")
    assert len(jobs) == 1
    assert jobs[0].result["count"] == 5


def test_fail_and_retry(tmp_path, monkeypatch):
    db = tmp_path / "jobs.db"
    monkeypatch.setattr(js, "db_path", lambda: db)

    jid = js.enqueue_job("amazon", "search", {"query": "x"}, max_retries=2)
    job = js.claim_next_job("w1", 60)
    js.fail_job(job.id, "network error", retry=True)
    pending = js.list_jobs(status="pending")
    assert len(pending) == 1
    assert pending[0].retry_count == 1


def test_job_stats(tmp_path, monkeypatch):
    db = tmp_path / "jobs.db"
    monkeypatch.setattr(js, "db_path", lambda: db)

    js.enqueue_job("amazon", "search", {"q": 1})
    js.enqueue_job("xhs", "search", {"q": 2})
    stats = js.job_stats()
    assert stats.get("pending", 0) == 2
