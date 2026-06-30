# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis.load_data import load_kol_from_batch

BATCH = "malatang_kol_campaign"


def main():
    kol = load_kol_from_batch(BATCH, top_n=25)
    print("=== 麻辣烫合作博主 Top25 ===")
    print(f"共 {len(kol)} 条评分记录\n")

    for i, row in kol.iterrows():
        fc = int(row.get("follower_count") or 0)
        ph = int(row.get("product_hit_works") or 0)
        avg = float(row.get("avg_digg") or 0)
        fit = float(row.get("promotion_fit_score") or 0)
        name = row.get("nickname") or "未知"
        print(f"{i+1:2}. {name}  fit={fit:.1f}  粉丝={fc:,}  产品命中={ph}  均赞={avg:,.0f}")
        url = row.get("user_url") or ""
        if url:
            print(f"    {url}")

    report_path = ROOT / "datas" / "reports" / f"pipeline_{BATCH}.json"
    if report_path.exists():
        r = json.loads(report_path.read_text(encoding="utf-8"))
        ka = r.get("kol_analysis") or {}
        print("\n=== 样本概览 ===")
        print(f"作品总数: {ka.get('total_works')}")
        print(f"产品/美食相关: {ka.get('product_related_works')}")
        print(f"独立作者: {ka.get('unique_authors')}")
        print(f"含麻辣烫内容作者: {ka.get('authors_with_product_content')}")
        for rec in ka.get("recommendations", []):
            print(f"- {rec}")


if __name__ == "__main__":
    main()
