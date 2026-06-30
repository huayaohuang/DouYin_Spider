"""抖音选题 / 爆款研究分析。"""
import re
from collections import Counter
from typing import Any, Dict, List

import pandas as pd

from analysis.metrics import compute_summary


def _extract_title_keywords(titles: pd.Series, top_n: int = 15) -> List[Dict[str, Any]]:
    """从标题提取 2~6 字中文词频（轻量，无需 jieba）。"""
    counter = Counter()
    for title in titles.dropna().astype(str):
        for word in re.findall(r"[\u4e00-\u9fff]{2,6}", title):
            if word in ("视频", "抖音", "作品", "发布", "今天", "真的", "可以", "不是"):
                continue
            counter[word] += 1
    return [{"word": w, "count": c} for w, c in counter.most_common(top_n)]


def _topic_engagement(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """每个话题的平均点赞。"""
    stats = {}
    for _, row in df.iterrows():
        topics = row.get("topics_list") or []
        if not isinstance(topics, list):
            continue
        digg = int(row.get("digg_count") or 0)
        for t in topics:
            if not t:
                continue
            if t not in stats:
                stats[t] = {"topic": t, "count": 0, "total_digg": 0}
            stats[t]["count"] += 1
            stats[t]["total_digg"] += digg
    result = []
    for t, s in stats.items():
        result.append({
            "topic": t,
            "count": s["count"],
            "avg_digg": round(s["total_digg"] / s["count"], 1),
            "total_digg": s["total_digg"],
        })
    result.sort(key=lambda x: x["avg_digg"], reverse=True)
    return result[:15]


def _content_type_mix(df: pd.DataFrame) -> Dict[str, int]:
    if "work_type" not in df.columns:
        return {}
    return df["work_type"].value_counts().to_dict()


def _build_topic_ideas(summary: dict, topic_eng: List[dict], keywords: List[dict]) -> List[str]:
    ideas = []
    if topic_eng:
        top = topic_eng[0]
        ideas.append(
            f"优先尝试话题 #{top['topic']}（样本内均赞 {top['avg_digg']:,.0f}，出现 {top['count']} 次）"
        )
    if summary.get("top_works"):
        title = summary["top_works"][0].get("title", "")[:40]
        ideas.append(f"对标爆款标题结构：「{title}…」")
    if keywords:
        words = "、".join(k["word"] for k in keywords[:5])
        ideas.append(f"标题高频词可组合使用：{words}")
    if summary.get("best_hour") is not None:
        ideas.append(f"建议在 {summary['best_hour']}:00 前后发布，样本内该时段均赞更高")
    if not ideas:
        ideas.append("样本不足，建议将采集量提高到 30~50 条后重新分析")
    return ideas


def analyze_topic_research(df: pd.DataFrame, keyword: str = "") -> Dict[str, Any]:
    """完整选题研究分析包。"""
    summary = compute_summary(df)
    topic_eng = _topic_engagement(df)
    keywords = _extract_title_keywords(df.get("title", pd.Series(dtype=str)))
    content_mix = _content_type_mix(df)
    ideas = _build_topic_ideas(summary, topic_eng, keywords)

    viral_df = df[df["digg_count"] >= summary["avg_digg"] * 3].sort_values(
        "digg_count", ascending=False
    ) if summary["avg_digg"] > 0 else df.iloc[0:0]

    hourly = None
    if "publish_hour" in df.columns and df["publish_hour"].notna().any():
        valid = df[df["publish_hour"].notna()].copy()
        valid["publish_hour"] = valid["publish_hour"].astype(int)
        grouped = (
            valid.groupby("publish_hour")["digg_count"]
            .agg(avg_digg="mean", count="count")
            .reset_index()
            .sort_values("publish_hour")
        )
        grouped["avg_digg"] = grouped["avg_digg"].round(0)
        grouped["hour_label"] = grouped["publish_hour"].apply(lambda h: f"{h:02d}:00")
        hourly = grouped

    return {
        "keyword": keyword,
        "summary": summary,
        "topic_engagement": topic_eng,
        "title_keywords": keywords,
        "content_type_mix": content_mix,
        "topic_ideas": ideas,
        "viral_works": viral_df.head(10),
        "hourly": hourly,
        "all_works_ranked": df.sort_values("digg_count", ascending=False),
    }
