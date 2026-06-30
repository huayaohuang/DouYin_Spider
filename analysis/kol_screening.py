"""KOL / 达人筛选分析。"""
from typing import Any, Dict, List

import pandas as pd


def _follower_tier(count: int) -> str:
    if count < 10_000:
        return "尾部 (<1万)"
    if count < 100_000:
        return "腰尾部 (1~10万)"
    if count < 500_000:
        return "腰部 (10~50万)"
    if count < 1_000_000:
        return "中腰部 (50~100万)"
    return "头部 (100万+)"


def _safe_int(val, default=0) -> int:
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def score_kol_row(row: pd.Series) -> Dict[str, Any]:
    followers = _safe_int(row.get("follower_count"))
    aweme = _safe_int(row.get("aweme_count"))
    favorited = _safe_int(row.get("total_favorited"))

    # 用户搜索 API 常不返回作品数；有作品数时用条均赞，否则用获赞/粉丝比
    if aweme > 0:
        avg_fav = round(favorited / aweme, 1)
        index = round(avg_fav / max(followers, 1) * 10_000, 2) if followers else 0
    else:
        avg_fav = round(favorited / max(followers, 1) * 100, 1) if favorited else 0
        index = round(favorited / max(followers, 1), 2) if followers else 0

    fan_score = min(followers / 10_000, 50)
    qual_score = min(index / 2, 30) if aweme > 0 else min(index / 50, 30)
    active_score = min(max(aweme, favorited // max(followers, 1)) / 10, 20)
    total_score = round(min(fan_score + qual_score + active_score, 100), 1)

    verified = str(row.get("is_verified") or "").strip()
    return {
        "nickname": row.get("nickname", ""),
        "user_id": row.get("user_id", ""),
        "user_url": row.get("user_url", ""),
        "follower_count": followers,
        "following_count": _safe_int(row.get("following_count")),
        "aweme_count": aweme,
        "total_favorited": favorited,
        "avg_favorited_per_work": avg_fav,
        "engagement_index": index,
        "follower_tier": _follower_tier(followers),
        "kol_score": total_score,
        "is_verified": verified or "无",
        "signature": row.get("signature", ""),
    }


def analyze_kol_pool(
    df: pd.DataFrame,
    min_followers: int = 0,
    max_followers: int = 10_000_000,
    min_avg_fav: int = 0,
    min_aweme: int = 0,
    top_n: int = 20,
) -> Dict[str, Any]:
    if df.empty:
        return {"filtered": pd.DataFrame(), "tier_stats": {}, "recommendations": []}

    rows = [score_kol_row(row) for _, row in df.iterrows()]
    scored = pd.DataFrame(rows)

    mask = (
        (scored["follower_count"] >= min_followers)
        & (scored["follower_count"] <= max_followers)
        & (scored["avg_favorited_per_work"] >= min_avg_fav)
        & (scored["aweme_count"] >= min_aweme)
    )
    filtered = scored[mask].sort_values("kol_score", ascending=False).head(top_n)

    tier_stats = filtered["follower_tier"].value_counts().to_dict() if not filtered.empty else {}

    recs = []
    if not filtered.empty:
        best = filtered.iloc[0]
        recs.append(
            f"综合推荐：{best['nickname']}（评分 {best['kol_score']}，"
            f"粉丝 {best['follower_count']:,}，条均赞 {best['avg_favorited_per_work']:,.0f}）"
        )
        waist = filtered[
            filtered["follower_tier"].isin(["腰尾部 (1~10万)", "腰部 (10~50万)"])
        ]
        if not waist.empty:
            w = waist.iloc[0]
            recs.append(
                f"性价比达人：{w['nickname']}（万粉均赞指数 {w['engagement_index']}，适合种草投放）"
            )
        head = filtered[filtered["follower_tier"] == "头部 (100万+)"]
        if not head.empty:
            recs.append(f"头部曝光：{head.iloc[0]['nickname']}（适合品牌声量）")
    else:
        recs.append("当前筛选条件下无达人，请放宽粉丝或均赞阈值")

    return {
        "filtered": filtered,
        "tier_stats": tier_stats,
        "recommendations": recs,
        "total_candidates": len(scored),
    }
