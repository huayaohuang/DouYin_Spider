# -*- coding: utf-8 -*-
"""演示：选题研究 + KOL 筛选分析摘要。"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from analysis.kol_screening import analyze_kol_pool
from analysis.load_data import load_users_from_excel, load_works_from_excel, prepare_works_df
from analysis.topic_research import analyze_topic_research

EXCEL_DIR = PROJECT_ROOT / "datas" / "excel_datas"


def main():
    topic_path = EXCEL_DIR / "美食.xlsx"
    kol_path = EXCEL_DIR / "users_美食博主.xlsx"

    print("=== 选题/爆款研究：美食 ===")
    df = prepare_works_df(load_works_from_excel(str(topic_path)))
    r = analyze_topic_research(df, "美食")
    s = r["summary"]
    print(
        f"样本: {s['work_count']} 条 | 均赞: {s['avg_digg']:,.0f} | "
        f"最高: {s['max_digg']:,} | 爆款: {s['hit_count']} ({s['hit_rate']}%)"
    )
    print("Top3 话题:")
    for t in r["topic_engagement"][:3]:
        print(f"  #{t['topic']} 均赞{t['avg_digg']:,.0f} x{t['count']}次")
    print("Top5 标题词:", ", ".join(k["word"] for k in r["title_keywords"][:5]))
    print("选题建议:")
    for i, idea in enumerate(r["topic_ideas"], 1):
        print(f"  {i}. {idea}")
    print("\n爆款 Top3:")
    for _, row in r["all_works_ranked"].head(3).iterrows():
        title = str(row.get("title", ""))[:45]
        print(f"  {title}… | 赞 {row['digg_count']:,}")

    print("\n=== KOL筛选：美食博主 ===")
    kdf = load_users_from_excel(str(kol_path))
    kr = analyze_kol_pool(
        kdf, min_followers=10_000, max_followers=30_000_000, min_avg_fav=500, min_aweme=0
    )
    print(f"候选 {kr['total_candidates']} 人 -> 筛选后 {len(kr['filtered'])} 人")
    for rec in kr["recommendations"]:
        print(f"  * {rec}")
    print("\nTop5 达人:")
    for _, row in kr["filtered"].head(5).iterrows():
        print(
            f"  {row['nickname']} | {row['follower_tier']} | "
            f"粉丝 {row['follower_count']:,} | 条均赞 {row['avg_favorited_per_work']:,.0f} | "
            f"综合分 {row['kol_score']}"
        )


if __name__ == "__main__":
    main()
