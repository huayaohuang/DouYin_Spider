"""分析模块单元测试。"""
import pandas as pd

from analysis.load_data import _parse_create_time
from analysis.metrics import compute_summary


def test_parse_create_time_unix_seconds():
    ts = pd.Series([1600138260, 1768649257])
    parsed = _parse_create_time(ts)
    assert parsed.notna().all()
    assert parsed.dt.year.min() >= 2020
    assert parsed.dt.hour.nunique() >= 1


def test_compute_summary_empty():
    summary = compute_summary(pd.DataFrame())
    assert summary["work_count"] == 0


def test_compute_summary_with_data():
    df = pd.DataFrame([
        {
            "work_id": "1",
            "title": "爆款视频",
            "digg_count": 10000,
            "comment_count": 100,
            "share_count": 50,
            "follower_count": 100000,
            "topics_list": ["美食", "探店"],
            "publish_hour": 20,
            "engagement": 10150,
        },
        {
            "work_id": "2",
            "title": "普通视频",
            "digg_count": 100,
            "comment_count": 10,
            "share_count": 5,
            "follower_count": 100000,
            "topics_list": ["美食"],
            "publish_hour": 12,
            "engagement": 115,
        },
    ])
    summary = compute_summary(df)
    assert summary["work_count"] == 2
    assert summary["total_digg"] == 10100
    assert len(summary["top_topics"]) >= 1
