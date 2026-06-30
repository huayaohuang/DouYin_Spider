"""小红书选题 / 爆款研究 — 针对收藏驱动的互动模型。"""
from collections import Counter
from typing import Any, Dict, List

import pandas as pd

from xhs.constants import ENGAGEMENT_WEIGHTS


def _engagement_score(row: pd.Series) -> float:
    return (
        row.get("liked_count", 0) * ENGAGEMENT_WEIGHTS["liked"]
        + row.get("collected_count", 0) * ENGAGEMENT_WEIGHTS["collected"]
        + row.get("comment_count", 0) * ENGAGEMENT_WEIGHTS["comment"]
        + row.get("share_count", 0) * ENGAGEMENT_WEIGHTS["share"]
    )


def prepare_notes_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ("liked_count", "collected_count", "comment_count", "share_count"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    df["engagement_score"] = df.apply(_engagement_score, axis=1)
    if "tags" in df.columns and "tags_list" not in df.columns:
        df["tags_list"] = df["tags"].apply(
            lambda x: x if isinstance(x, list) else str(x).replace("#", "").split()
        )
    return df


def analyze_xhs_topic(df: pd.DataFrame, keyword: str = "") -> Dict[str, Any]:
    """小红书选题分析包。"""
    df = prepare_notes_df(df)
    if df.empty:
        return {"summary": {"note_count": 0}, "topic_ideas": ["暂无数据"]}

    avg_like = float(df["liked_count"].mean())
    avg_collect = float(df["collected_count"].mean())
    collect_rate = (df["collected_count"] / df["liked_count"].replace(0, 1)).mean()

    hit_threshold = df["engagement_score"].mean() * 2.5
    hits = df[df["engagement_score"] >= hit_threshold]

    tag_stats = Counter()
    for tags in df.get("tags_list", []):
        if isinstance(tags, list):
            tag_stats.update(t for t in tags if t and str(t).lower() != "nan")

    top_tags = [
        {"tag": t, "count": c}
        for t, c in tag_stats.most_common(10)
    ]

    type_mix = df["type"].value_counts().to_dict() if "type" in df.columns else {}

    ideas = []
    if top_tags:
        ideas.append(f"高频标签 #{top_tags[0]['tag']}，建议标题+正文各出现 1 次")
    if avg_collect > avg_like * 0.3:
        ideas.append("该赛道收藏/点赞比高，适合「清单体 / 攻略 / 合集」形式")
    if type_mix.get("图文", 0) > type_mix.get("视频", 0):
        ideas.append("图文笔记占多数，优先做高质量封面+多图排版")
    if len(hits) > 0:
        top = hits.sort_values("engagement_score", ascending=False).iloc[0]
        ideas.append(f"对标爆款：「{str(top.get('title', ''))[:30]}…」")
    if not ideas:
        ideas.append("样本不足，建议采集 30~50 条同关键词笔记")

    return {
        "summary": {
            "note_count": len(df),
            "avg_liked": round(avg_like, 1),
            "avg_collected": round(avg_collect, 1),
            "collect_like_ratio": round(float(collect_rate), 2),
            "hit_count": len(hits),
            "keyword": keyword,
        },
        "top_tags": top_tags,
        "content_type_mix": type_mix,
        "topic_ideas": ideas,
        "top_notes": df.sort_values("engagement_score", ascending=False).head(10),
    }
