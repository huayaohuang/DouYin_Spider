"""抖音批量爬取单元测试。"""
import json

from analysis.product_kol_match import analyze_product_kol_campaign
from douyin.bulk_crawler import DouyinBulkConfig, _is_valid_work
from douyin.checkpoint import DouyinBulkCheckpoint


def test_bulk_config_from_yaml_fields():
    cfg = DouyinBulkConfig.from_dict({
        "batch_name": "t1",
        "work_keywords": ["麻辣烫", "美食探店"],
        "target_total": 1000,
        "product_name": "麻辣烫",
    })
    assert cfg.batch_name == "t1"
    assert len(cfg.work_keywords) == 2
    assert cfg.target_total == 1000


def test_checkpoint_work_done():
    cp = DouyinBulkCheckpoint(batch_name="test_douyin_cp")
    cp.mark_work_done("麻辣烫", 50)
    assert cp.is_work_done("麻辣烫")
    assert cp.total_works == 50


def test_is_valid_work_filters_empty():
    assert not _is_valid_work({"work_id": "1", "title": "", "desc": "", "digg_count": 0})
    assert _is_valid_work({"work_id": "1", "title": "好吃", "digg_count": 0})


def test_product_kol_match():
    works = [
        {
            "work_id": "1",
            "title": "广州最好吃的麻辣烫探店",
            "desc": "",
            "digg_count": 10000,
            "comment_count": 200,
            "collect_count": 500,
            "nickname": "美食小王",
            "user_url": "https://www.douyin.com/user/a",
            "follower_count": 50000,
            "topics": ["麻辣烫", "探店"],
        },
        {
            "work_id": "2",
            "title": "今日穿搭",
            "digg_count": 100,
            "nickname": "时尚达人",
            "user_url": "https://www.douyin.com/user/b",
            "follower_count": 100000,
        },
    ]
    r = analyze_product_kol_campaign(works, product_name="麻辣烫")
    assert r["total_works"] == 2
    assert r["product_related_works"] >= 1
    assert len(r["top_kols"]) >= 1
    assert r["top_kols"][0]["nickname"] == "美食小王"
