"""竞品监控指标计算。"""
from collections import Counter
from typing import Any, Dict, List

import pandas as pd


def compute_summary(df: pd.DataFrame) -> Dict[str, Any]:
    if df.empty:
        return {
            "work_count": 0,
            "total_digg": 0,
            "avg_digg": 0,
            "max_digg": 0,
            "avg_comment": 0,
            "hit_count": 0,
            "hit_rate": 0.0,
            "avg_engagement": 0,
            "top_topics": [],
            "best_hour": None,
            "top_works": [],
            "suggestions": ["数据为空，请先运行爬虫采集数据"],
        }

    avg_digg = float(df["digg_count"].mean())
    hit_threshold = avg_digg * 3 if avg_digg > 0 else 0
    hits = df[df["digg_count"] >= hit_threshold] if hit_threshold else df.iloc[0:0]

    topic_counter = Counter()
    for topics in df.get("topics_list", []):
        if isinstance(topics, list):
            topic_counter.update(topics)

    best_hour = None
    if "publish_hour" in df.columns and df["publish_hour"].notna().any():
        hour_avg = df.groupby("publish_hour")["digg_count"].mean()
        if not hour_avg.empty:
            best_hour = int(hour_avg.idxmax())

    top_cols = [c for c in ["work_id", "title", "digg_count", "comment_count", "work_url"] if c in df.columns]
    top_works = (
        df.sort_values("digg_count", ascending=False)
        .head(5)[top_cols]
        .to_dict("records")
    )

    top_topics = [
        {"topic": t, "count": c}
        for t, c in topic_counter.most_common(10)
    ]

    suggestions = _build_suggestions(df, avg_digg, hits, top_topics, best_hour)

    return {
        "work_count": len(df),
        "total_digg": int(df["digg_count"].sum()),
        "avg_digg": round(avg_digg, 1),
        "max_digg": int(df["digg_count"].max()),
        "avg_comment": round(float(df["comment_count"].mean()), 1),
        "hit_count": len(hits),
        "hit_rate": round(len(hits) / len(df) * 100, 1) if len(df) else 0.0,
        "avg_engagement": round(float(df["engagement"].mean()), 1),
        "top_topics": top_topics,
        "best_hour": best_hour,
        "top_works": top_works,
        "suggestions": suggestions,
    }


def _build_suggestions(df, avg_digg, hits, top_topics, best_hour) -> List[str]:
    tips = []
    if len(hits) > 0:
        tips.append(
            f"发现 {len(hits)} 条爆款（点赞 ≥ 均值×3={avg_digg*3:.0f}），建议复盘其标题与话题标签"
        )
    else:
        tips.append("暂无明显爆款，可尝试对标赛道 Top 作品的标题结构与话题组合")

    if top_topics:
        tips.append(f"高频话题「{top_topics[0]['topic']}」出现 {top_topics[0]['count']} 次，可作为下一批选题方向")

    if best_hour is not None:
        tips.append(f"历史数据中 {best_hour}:00 时段发布作品平均点赞最高，建议优先该时段发布")

    if "follower_count" in df.columns and df["follower_count"].max() > 0:
        top = df.sort_values("digg_count", ascending=False).iloc[0]
        rate = top["engagement"] / max(int(top["follower_count"]), 1) * 100
        tips.append(f"最佳作品互动率约 {rate:.2f}%（互动/粉丝），可作为内容质量参考线")

    return tips[:3]
