"""企业数据层与分析流水线测试。"""
import json
import tempfile
from pathlib import Path

import pandas as pd

from analysis.dqa import run_dqa_gate
from analysis.enterprise_service import run_enterprise_analysis
from analysis.etl import ingest_batch
from analysis.ods import ingest_ods_works
from analysis.pipeline import run_batch_analysis_pipeline
from analysis.semantic import match_score
from analysis.wide_table import build_works_wide, load_kol_scores
from analysis.enterprise_db import init_enterprise_db, get_db_path


def test_ods_dedupe_and_filter():
    works = [
        {"work_id": "a", "title": "麻辣烫", "digg_count": 10},
        {"work_id": "a", "title": "重复", "digg_count": 20},
        {"work_id": "b", "title": "", "digg_count": 0},
        {"work_info": {"work_id": "c", "title": "探店", "digg_count": 5}},
    ]
    ods = ingest_ods_works(works, batch_id="t1", source="test")
    assert ods.stats["output_count"] == 2
    assert ods.stats["duplicate_count"] == 1
    assert ods.stats["invalid_count"] == 1
    assert ods.lineage["layer"] == "ods"


def test_dqa_detects_duplicates():
    df = pd.DataFrame([
        {"work_id": "1", "title": "a", "digg_count": 10, "topics_list": ["x"]},
        {"work_id": "1", "title": "b", "digg_count": 20, "topics_list": ["y"]},
    ])
    dqa = run_dqa_gate(df, min_quality_score=80)
    assert any("重复" in i for i in dqa["issues"])


def test_enterprise_service_end_to_end(tmp_path, monkeypatch):
    db_file = tmp_path / "test_ent_svc.db"
    monkeypatch.setenv("DOUYIN_DB_PATH", str(db_file))

    works = [
        {
            "work_id": "w1",
            "title": "麻辣烫探店",
            "digg_count": 5000,
            "comment_count": 50,
            "collect_count": 100,
            "nickname": "A",
            "user_url": "https://www.douyin.com/user/a",
            "topics": ["麻辣烫"],
        }
    ]
    report, df = run_enterprise_analysis(
        "ent_svc_batch",
        works,
        product_name="麻辣烫",
        block_on_quality_fail=False,
    )
    assert report["ok"] is True
    assert len(df) == 1
    assert report.get("ods_stats", {}).get("output_count") == 1


def test_semantic_match_score():
    high = match_score("广州最好吃的麻辣烫探店", ["麻辣烫", "探店", "美食"])
    low = match_score("今日穿搭分享", ["麻辣烫", "探店"])
    assert high > low
    assert 0 <= high <= 1


def test_etl_and_wide_table(tmp_path, monkeypatch):
    db_file = tmp_path / "test_enterprise.db"
    monkeypatch.setenv("DOUYIN_DB_PATH", str(db_file))

    works = [
        {
            "work_id": "w1",
            "title": "麻辣烫探店必吃",
            "desc": "",
            "digg_count": 8000,
            "comment_count": 100,
            "collect_count": 200,
            "share_count": 50,
            "nickname": "美食A",
            "user_url": "https://www.douyin.com/user/a",
            "follower_count": 0,
            "topics": ["麻辣烫", "探店"],
            "_bulk_keyword": "麻辣烫",
        }
    ]
    users = [
        {
            "nickname": "美食A",
            "user_url": "https://www.douyin.com/user/a",
            "follower_count": 80000,
            "aweme_count": 120,
            "total_favorited": 600000,
            "signature": "美食博主",
        }
    ]

    stats = ingest_batch(
        "test_batch",
        works,
        users,
        product_keywords=["麻辣烫"],
        campaign_name="麻辣烫",
    )
    assert stats["work_count"] == 1
    assert stats["author_count"] >= 1

    wide = build_works_wide("test_batch")
    assert len(wide) == 1
    assert wide.iloc[0]["follower_count"] == 80000
    assert bool(wide.iloc[0]["product_hit"]) is True


def test_pipeline_persists_kol_scores(tmp_path, monkeypatch):
    db_file = tmp_path / "test_pipeline.db"
    monkeypatch.setenv("DOUYIN_DB_PATH", str(db_file))

    works = [
        {
            "work_id": "w1",
            "title": "成都麻辣烫测评",
            "digg_count": 12000,
            "comment_count": 300,
            "collect_count": 400,
            "nickname": "吃货B",
            "user_url": "https://www.douyin.com/user/b",
            "follower_count": 60000,
            "topics": ["麻辣烫"],
        },
        {
            "work_id": "w2",
            "title": "穿搭",
            "digg_count": 100,
            "nickname": "时尚C",
            "user_url": "https://www.douyin.com/user/c",
            "follower_count": 90000,
        },
    ]

    report = run_batch_analysis_pipeline(
        "campaign_test",
        works,
        [],
        product_name="麻辣烫",
    )
    assert report["ok"] is True
    assert report["wide_table_rows"] == 2
    assert report.get("kol_analysis")
    assert report["kol_analysis"]["top_kols"][0]["nickname"] == "吃货B"

    kol_df = load_kol_scores("campaign_test")
    assert not kol_df.empty
    assert kol_df.iloc[0]["promotion_fit_score"] is not None


def test_pipeline_quality_block(tmp_path, monkeypatch):
    db_file = tmp_path / "test_block.db"
    monkeypatch.setenv("DOUYIN_DB_PATH", str(db_file))

    bad_works = [
        {"work_id": "x", "title": "", "desc": "", "digg_count": 0},
        {"work_id": "y", "title": "", "desc": "", "digg_count": 0},
    ]
    report = run_batch_analysis_pipeline(
        "bad_batch",
        bad_works,
        [],
        block_on_quality_fail=True,
        min_quality_score=80,
    )
    assert report["blocked"] is True
    assert report["reason"] == "quality_gate"
