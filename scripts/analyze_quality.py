import json
import sys
from pathlib import Path

import pandas as pd

PROJECT = Path(__file__).resolve().parents[1]


def analyze(path: Path, label: str) -> pd.DataFrame:
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    df = pd.DataFrame(rows)
    n = len(df)
    price = pd.to_numeric(df["price"], errors="coerce")
    rc = pd.to_numeric(df["review_count"], errors="coerce").fillna(0)
    title_ok = df["title"].astype(str).str.len() > 3
    img_ok = df["image_url"].astype(str).str.startswith("http")

    print("=" * 52)
    print(label)
    print("=" * 52)
    print(f"总条数: {n}  唯一ASIN: {df['asin'].nunique()}")
    print(f"标题:     {title_ok.sum():3d} / {n}  ({title_ok.mean()*100:.1f}%)")
    print(f"价格:     {price.notna().sum():3d} / {n}  ({price.notna().mean()*100:.1f}%)")
    print(f"评分:     {df['rating'].notna().sum():3d} / {n}  ({df['rating'].notna().mean()*100:.1f}%)")
    print(f"评论数:   {(rc > 0).sum():3d} / {n}  ({(rc > 0).mean()*100:.1f}%)")
    print(f"图片链接: {img_ok.sum():3d} / {n}  ({img_ok.mean()*100:.1f}%)")
    if price.notna().any():
        print(f"价格中位数: ${price.median():.2f}")
    print("\n各关键词:")
    for kw, g in df.groupby("search_keyword"):
        tp = (g["title"].astype(str).str.len() > 3).mean() * 100
        pp = pd.to_numeric(g["price"], errors="coerce").notna().mean() * 100
        print(f"  {kw:20s}  {len(g):2d}条  标题{tp:5.1f}%  价格{pp:5.1f}%")
    print("\n样例:")
    for _, r in df.head(2).iterrows():
        t = str(r["title"])[:50]
        print(f"  {r['asin']} | {t} | ${r['price']} | {r['rating']}* | {r['review_count']}评")
    print()
    return df


def main():
    base = PROJECT / "Amazon" / "bulk_runs"
    analyze(base / "quality_retest_dom" / "master.jsonl", "本次复测 (DOM 5词x30=150条)")
    old = base / "live_test_10x30" / "master.jsonl"
    if old.exists():
        analyze(old, "修复前对比 (auto 10词x30=300条)")


if __name__ == "__main__":
    main()
