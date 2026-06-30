"""分析模块测试 — 选题 & KOL。"""
import pandas as pd

from analysis.kol_screening import analyze_kol_pool, score_kol_row
from analysis.topic_research import analyze_topic_research


def test_topic_research():
    df = pd.DataFrame([
        {
            "title": "成都美食探店必吃",
            "digg_count": 100000,
            "comment_count": 1000,
            "share_count": 500,
            "follower_count": 50000,
            "topics_list": ["美食", "探店"],
            "work_type": "视频",
            "publish_hour": 18,
            "engagement": 101500,
        },
        {
            "title": "美食教程简单学",
            "digg_count": 5000,
            "comment_count": 100,
            "share_count": 50,
            "follower_count": 10000,
            "topics_list": ["美食"],
            "work_type": "视频",
            "publish_hour": 12,
            "engagement": 5150,
        },
    ])
    result = analyze_topic_research(df, "美食")
    assert result["summary"]["work_count"] == 2
    assert len(result["topic_ideas"]) >= 1


def test_kol_screening():
    row = pd.Series({
        "nickname": "测试达人",
        "user_id": "test",
        "user_url": "https://example.com",
        "follower_count": 50000,
        "following_count": 200,
        "aweme_count": 100,
        "total_favorited": 500000,
    })
    scored = score_kol_row(row)
    assert scored["avg_favorited_per_work"] == 5000
    assert scored["kol_score"] > 0

    df = pd.DataFrame([row])
    result = analyze_kol_pool(df, min_followers=1000, max_followers=100000)
    assert len(result["filtered"]) == 1
