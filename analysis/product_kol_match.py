# -*- coding: utf-8 -*-
"""产品推广场景：从作品样本中挖掘匹配达人（如麻辣烫 × 美食博主）。"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

from analysis.kol_screening import _follower_tier, score_kol_row
from analysis.semantic import match_score


def _text_blob(row: dict) -> str:
    parts = [
        str(row.get("title") or ""),
        str(row.get("desc") or ""),
        str(row.get("signature") or ""),
    ]
    topics = row.get("topics") or row.get("topics_list") or []
    if isinstance(topics, list):
        parts.extend(str(t) for t in topics)
    return " ".join(parts).lower()


def _product_hits(text: str, keywords: Sequence[str]) -> List[str]:
    hits = []
    for kw in keywords:
        if kw and kw.lower() in text:
            hits.append(kw)
    return hits


def _niche_hits(text: str, niche: Sequence[str]) -> List[str]:
    return _product_hits(text, niche)


def extract_authors_from_works(works: List[dict]) -> pd.DataFrame:
    """按作者聚合作品样本。"""
    stats: Dict[str, dict] = defaultdict(
        lambda: {
            "nickname": "",
            "user_url": "",
            "user_id": "",
            "sec_uid": "",
            "follower_count": 0,
            "work_count": 0,
            "total_digg": 0,
            "total_comment": 0,
            "total_collect": 0,
            "product_hit_works": 0,
            "product_keywords_hit": Counter(),
            "sample_titles": [],
            "bulk_keywords": Counter(),
        }
    )

    for w in works:
        key = str(w.get("user_url") or w.get("sec_uid") or w.get("nickname") or w.get("work_id"))
        s = stats[key]
        s["nickname"] = w.get("nickname") or s["nickname"]
        s["user_url"] = w.get("user_url") or s["user_url"]
        s["user_id"] = w.get("user_id") or s["user_id"]
        s["work_count"] += 1
        s["total_digg"] += int(w.get("digg_count") or 0)
        s["total_comment"] += int(w.get("comment_count") or 0)
        s["total_collect"] += int(w.get("collect_count") or 0)
        fc = int(w.get("follower_count") or 0)
        if fc > s["follower_count"]:
            s["follower_count"] = fc
        bk = w.get("_bulk_keyword") or ""
        if bk:
            s["bulk_keywords"][bk] += 1
        title = (w.get("title") or w.get("desc") or "")[:60]
        if title and len(s["sample_titles"]) < 3:
            s["sample_titles"].append(title)

    rows = []
    for key, s in stats.items():
        s["author_key"] = key
        rows.append(s)
    return pd.DataFrame(rows)


def score_author_for_product(
    row: pd.Series,
    product_keywords: Sequence[str],
    niche_keywords: Sequence[str],
    product_hit_works: int = 0,
    product_kw_counter: Optional[Counter] = None,
    *,
    use_semantic: bool = False,
    semantic_score: Optional[float] = None,
) -> Dict[str, Any]:
    wc = int(row.get("work_count") or 0)
    avg_digg = round(int(row.get("total_digg") or 0) / max(wc, 1), 1)
    avg_collect = round(int(row.get("total_collect") or 0) / max(wc, 1), 1)
    followers = int(row.get("follower_count") or 0)

    product_rate = round(product_hit_works / max(wc, 1), 3)
    niche_score = min(product_rate * 35, 35)
    engagement_score = min(avg_digg / 5000, 25) + min(avg_collect / 2000, 15)
    volume_score = min(wc * 3, 15)
    follower_score = min(followers / 50_000, 5) if followers else 2

    if semantic_score is None and use_semantic:
        blob = _text_blob(row.to_dict())
        titles = " ".join(row.get("sample_titles") or [])
        semantic_score = match_score(f"{blob} {titles}", list(product_keywords) + list(niche_keywords))
    semantic_bonus = min(float(semantic_score or 0) * 20, 20) if use_semantic else 0

    fit_score = round(
        min(niche_score + engagement_score + volume_score + follower_score + semantic_bonus, 100),
        1,
    )

    top_product_kws = []
    if product_kw_counter:
        top_product_kws = [k for k, _ in product_kw_counter.most_common(3)]

    kol = score_kol_row(row) if followers > 0 else {}

    return {
        "nickname": row.get("nickname", ""),
        "user_url": row.get("user_url", ""),
        "follower_count": followers,
        "follower_tier": _follower_tier(followers) if followers else "未知",
        "work_count_in_sample": wc,
        "avg_digg": avg_digg,
        "avg_collect": avg_collect,
        "product_relevance_rate": product_rate,
        "product_hit_works": product_hit_works,
        "top_product_keywords": top_product_kws,
        "promotion_fit_score": fit_score,
        "semantic_score": round(float(semantic_score or 0), 4) if use_semantic else None,
        "kol_score": kol.get("kol_score"),
        "sample_titles": row.get("sample_titles") or [],
        "bulk_keywords": dict(row.get("bulk_keywords") or {}),
    }


def analyze_product_kol_campaign(
    works: List[dict],
    users_df_data: Optional[List[dict]] = None,
    product_name: str = "麻辣烫",
    product_keywords: Optional[List[str]] = None,
    niche_keywords: Optional[List[str]] = None,
    top_n: int = 20,
    min_product_hits: int = 1,
    use_semantic: bool = False,
) -> Dict[str, Any]:
    """完整业务分析：1000 条作品中找适合推广 product_name 的达人。"""
    product_keywords = product_keywords or [product_name, "麻辣烫", "麻辣"]
    niche_keywords = niche_keywords or ["美食", "探店", "吃货", "种草", "推荐"]

    # 作品级产品相关统计
    product_works = []
    author_product: Dict[str, int] = defaultdict(int)
    author_kw: Dict[str, Counter] = defaultdict(Counter)

    for w in works:
        text = _text_blob(w)
        ph = _product_hits(text, product_keywords)
        nh = _niche_hits(text, niche_keywords)
        if ph or nh:
            w_copy = dict(w)
            w_copy["_product_hits"] = ph
            w_copy["_niche_hits"] = nh
            product_works.append(w_copy)
        key = str(w.get("user_url") or w.get("nickname") or "")
        if ph and key:
            author_product[key] += 1
            for k in ph:
                author_kw[key][k] += 1

    authors_df = extract_authors_from_works(works)
    if authors_df.empty:
        return {
            "product_name": product_name,
            "total_works": 0,
            "product_related_works": 0,
            "recommendations": ["样本为空，请先运行 bulk 采集"],
            "top_kols": [],
        }

    scored = []
    for _, row in authors_df.iterrows():
        key = str(row.get("user_url") or row.get("nickname") or "")
        ph = author_product.get(key, 0)
        sc = score_author_for_product(
            row,
            product_keywords,
            niche_keywords,
            product_hit_works=ph,
            product_kw_counter=author_kw.get(key),
            use_semantic=use_semantic,
        )
        if ph >= min_product_hits or _niche_hits(_text_blob(row.to_dict()), niche_keywords):
            sc["has_product_content"] = ph >= min_product_hits
            scored.append(sc)

    ranked = sorted(scored, key=lambda x: x["promotion_fit_score"], reverse=True)
    top_kols = ranked[:top_n]

    # 合并 user_search 达人池
    if users_df_data:
        user_rows = [score_kol_row(pd.Series(u)) for u in users_df_data]
        for u in user_rows[:5]:
            sig = str(u.get("signature") or "")
            if any(kw in sig for kw in product_keywords):
                top_kols.append(
                    {
                        "nickname": u["nickname"],
                        "user_url": u["user_url"],
                        "follower_count": u["follower_count"],
                        "follower_tier": u["follower_tier"],
                        "promotion_fit_score": u["kol_score"],
                        "kol_score": u["kol_score"],
                        "source": "user_search",
                        "signature": sig[:80],
                    }
                )

    recs = []
    if top_kols:
        best = top_kols[0]
        recs.append(
            f"首推达人：{best['nickname']}（推广匹配分 {best['promotion_fit_score']}，"
            f"样本内 {best.get('product_hit_works', 0)} 条含「{product_name}」相关内容）"
        )
        waist = [k for k in top_kols if "1~10万" in k.get("follower_tier", "") or "10~50万" in k.get("follower_tier", "")]
        if waist:
            recs.append(
                f"种草性价比：{waist[0]['nickname']}（粉丝 {waist[0]['follower_count']:,}，"
                f"样本均赞 {waist[0].get('avg_digg', 0):,.0f}）"
            )
        recs.append(
            f"样本共 {len(works)} 条作品，其中 {len(product_works)} 条与产品/美食垂类相关，"
            f"可优先联系有 product_hit 的达人做「{product_name}」探店/测评。"
        )
    else:
        recs.append(f"未发现明显「{product_name}」相关内容达人，建议扩大 work_keywords 或降低 min_product_hits")

    return {
        "product_name": product_name,
        "product_keywords": list(product_keywords),
        "total_works": len(works),
        "product_related_works": len(product_works),
        "unique_authors": len(authors_df),
        "authors_with_product_content": sum(1 for k in author_product.values() if k >= min_product_hits),
        "recommendations": recs,
        "top_kols": top_kols,
        "top_product_works": sorted(
            product_works,
            key=lambda x: int(x.get("digg_count") or 0),
            reverse=True,
        )[:10],
    }
