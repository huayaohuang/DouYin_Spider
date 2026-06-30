"""小红书分析模块测试。"""
import pandas as pd

from xhs.analysis.topic_research import analyze_xhs_topic, prepare_notes_df


def test_xhs_topic_research():
    df = pd.DataFrame([
        {
            "title": "学生党平价护肤清单",
            "liked_count": 5000,
            "collected_count": 8000,
            "comment_count": 200,
            "share_count": 100,
            "tags_list": ["护肤", "平价", "学生党"],
            "type": "图文",
        },
        {
            "title": "日常通勤穿搭",
            "liked_count": 2000,
            "collected_count": 1500,
            "comment_count": 50,
            "share_count": 30,
            "tags_list": ["穿搭", "通勤"],
            "type": "图文",
        },
    ])
    result = analyze_xhs_topic(prepare_notes_df(df), "护肤")
    assert result["summary"]["note_count"] == 2
    assert result["summary"]["avg_collected"] > 0
    assert len(result["topic_ideas"]) >= 1
