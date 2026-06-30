"""数据质量检查（个人项目版 DQA）。"""
from typing import Any, Dict, List

import pandas as pd


def check_works_df(df: pd.DataFrame) -> Dict[str, Any]:
    """检查作品数据集质量，返回 issues + score。"""
    issues: List[str] = []
    if df.empty:
        return {"score": 0, "issues": ["数据集为空"], "ok": False}

    n = len(df)
    if "digg_count" in df.columns:
        zero_digg = int((df["digg_count"] <= 0).sum())
        if zero_digg > n * 0.3:
            issues.append(f"{zero_digg}/{n} 条点赞为 0，可能采集不完整")

    if "title" in df.columns:
        empty_title = int(df["title"].fillna("").astype(str).str.strip().eq("").sum())
        if empty_title > 0:
            issues.append(f"{empty_title} 条缺少标题")

    if "publish_hour" in df.columns:
        hour = df["publish_hour"].dropna()
        if not hour.empty and hour.nunique() == 1 and int(hour.iloc[0]) == 0:
            issues.append("发布时间可能解析错误（全部落在 0 点）")

    if "topics_list" in df.columns:
        no_topic = sum(
            1 for t in df["topics_list"] if not t or (isinstance(t, list) and len(t) == 0)
        )
        if no_topic > n * 0.5:
            issues.append(f"{no_topic}/{n} 条无话题标签")

    if "create_time" in df.columns:
        bad_time = df["create_time"].isna().sum()
        if bad_time > n * 0.2:
            issues.append(f"{bad_time} 条上传时间缺失或无效")

    score = max(0, 100 - len(issues) * 20)
    return {
        "score": score,
        "issues": issues,
        "ok": len(issues) == 0,
        "row_count": n,
    }


def check_users_df(df: pd.DataFrame) -> Dict[str, Any]:
    issues: List[str] = []
    if df.empty:
        return {"score": 0, "issues": ["达人列表为空"], "ok": False}

    n = len(df)
    if "follower_count" in df.columns and (df["follower_count"] <= 0).all():
        issues.append("全部粉丝数为 0")

    if "total_favorited" in df.columns:
        zero_fav = int((df["total_favorited"] <= 0).sum())
        if zero_fav > n * 0.5:
            issues.append(
                f"{zero_fav}/{n} 条获赞为 0（user_search 接口常缺字段，建议用 API 补全）"
            )

    score = max(0, 100 - len(issues) * 25)
    return {"score": score, "issues": issues, "ok": len(issues) == 0, "row_count": n}
