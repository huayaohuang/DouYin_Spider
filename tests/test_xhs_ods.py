"""小红书 ODS / DQA / bulk 单元测试。"""
import json
from pathlib import Path

import pandas as pd

from xhs.bulk_crawler import XhsBulkConfig, _load_master_seen, _append_master_jsonl
from xhs.checkpoint import XhsBulkCheckpoint, bulk_run_dir
from xhs.dqa import run_xhs_dqa_gate
from xhs.ods import ingest_ods_notes, is_valid_note_row, normalize_note_row


def test_normalize_note_row():
    row = normalize_note_row({
        "note_id": "abc123",
        "title": "平价护肤清单",
        "liked_count": "1.2万",
        "collected_count": 500,
        "tags": ["护肤", "平价"],
    })
    assert row["note_id"] == "abc123"
    assert row["liked_count"] == 12000
    assert row["tags_str"] == "#护肤 #平价"


def test_ingest_ods_dedup():
    notes = [
        {"note_id": "n1", "title": "A", "liked_count": 10},
        {"note_id": "n1", "title": "A dup", "liked_count": 20},
        {"note_id": "n2", "title": "", "liked_count": 0, "collected_count": 0},
    ]
    result = ingest_ods_notes(notes, batch_id="test_batch", keyword="护肤")
    assert result.stats["duplicate_count"] == 1
    assert result.stats["invalid_count"] == 1
    assert result.stats["output_count"] == 1
    assert result.records[0]["_ods_batch_id"] == "test_batch"


def test_is_valid_note_row():
    assert is_valid_note_row({"note_id": "x", "title": "hi"})
    assert is_valid_note_row({"note_id": "x", "liked_count": 1})
    assert not is_valid_note_row({"note_id": "", "title": "hi"})
    assert not is_valid_note_row({"note_id": "x", "title": "", "liked_count": 0, "collected_count": 0})


def test_xhs_dqa_gate_ok():
    df = pd.DataFrame([
        {"note_id": "n1", "title": "A", "liked_count": 100, "collected_count": 200},
        {"note_id": "n2", "title": "B", "liked_count": 50, "collected_count": 80},
        {"note_id": "n3", "title": "C", "liked_count": 30, "collected_count": 40},
        {"note_id": "n4", "title": "D", "liked_count": 10, "collected_count": 20},
        {"note_id": "n5", "title": "E", "liked_count": 5, "collected_count": 10},
    ])
    gate = run_xhs_dqa_gate(df)
    assert gate["ok"] is True
    assert gate["score"] >= 60


def test_xhs_dqa_gate_blocked_empty():
    gate = run_xhs_dqa_gate(pd.DataFrame())
    assert gate["blocked"] is True


def test_bulk_config_from_dict():
    cfg = XhsBulkConfig.from_dict({
        "batch_name": "demo",
        "keywords": ["护肤", "穿搭"],
        "target_total": 100,
    })
    assert cfg.batch_name == "demo"
    assert len(cfg.keywords) == 2
    assert cfg.target_total == 100


def test_checkpoint_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr("xhs.checkpoint.BULK_RUNS_ROOT", tmp_path)
    cp = XhsBulkCheckpoint(batch_name="t1")
    cp.mark_done("护肤", 10)
    cp.mark_fail("穿搭", "timeout")
    cp.save()

    loaded = XhsBulkCheckpoint.load("t1")
    assert loaded.is_done("护肤")
    assert not loaded.is_done("穿搭")
    assert loaded.failed_keywords["穿搭"] == "timeout"


def test_master_jsonl_dedup_helpers(tmp_path):
    p = tmp_path / "master.jsonl"
    notes = [{"note_id": "a", "title": "1"}, {"note_id": "b", "title": "2"}]
    _append_master_jsonl(p, notes)
    seen = _load_master_seen(p)
    assert seen == {"a", "b"}
    _append_master_jsonl(p, [{"note_id": "c", "title": "3"}])
    assert len(_load_master_seen(p)) == 3
