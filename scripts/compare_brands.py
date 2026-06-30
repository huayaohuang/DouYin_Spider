"""多品牌 / 多艺人横向对比报告。"""
import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import List

import openpyxl
import pandas as pd
from loguru import logger

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.load_data import load_works_from_db, load_works_from_excel, prepare_works_df
from analysis.metrics import compute_summary
from analysis.report import REPORT_DIR, generate_report

EXCEL_DIR = PROJECT_ROOT / "datas" / "excel_datas"


def _load_brand_data(name: str, days: int = 0) -> pd.DataFrame:
    excel_path = EXCEL_DIR / f"{name}.xlsx"
    if excel_path.exists():
        logger.info("从 Excel 加载: {}", excel_path)
        return load_works_from_excel(str(excel_path))
    df = load_works_from_db(track=name, days=days)
    if not df.empty:
        logger.info("从 SQLite 加载 track={}", name)
        return prepare_works_df(df)
    raise FileNotFoundError(
        f"未找到「{name}」的数据，请先爬取:\n"
        f'  python run_scrapy.py crawl search -a query="{name}" -a require_num=30 -a save_choice=excel'
    )


def build_comparison(names: List[str], days: int = 0) -> pd.DataFrame:
    rows = []
    for name in names:
        df = _load_brand_data(name, days=days)
        df = prepare_works_df(df)
        s = compute_summary(df)
        rows.append({
            "品牌/关键词": name,
            "作品数": s["work_count"],
            "总点赞": s["total_digg"],
            "平均点赞": s["avg_digg"],
            "最高点赞": s["max_digg"],
            "平均评论": s["avg_comment"],
            "爆款数": s["hit_count"],
            "爆款率(%)": s["hit_rate"],
            "平均互动": s["avg_engagement"],
            "Top1话题": s["top_topics"][0]["topic"] if s["top_topics"] else "",
            "最佳发布时": f"{s['best_hour']}:00" if s.get("best_hour") is not None else "",
        })
    return pd.DataFrame(rows)


def _write_compare_excel(names: List[str], compare_df: pd.DataFrame, summaries: dict, out_path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "横向对比"
    ws.append(["品牌对比报告", " vs ".join(names)])
    ws.append(["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    ws.append([])

    headers = list(compare_df.columns)
    ws.append(headers)
    for _, row in compare_df.iterrows():
        ws.append([row[c] for c in headers])

    ws.append([])
    ws.append(["结论摘要"])
    if len(compare_df) >= 2:
        by_digg = compare_df.sort_values("总点赞", ascending=False)
        by_avg = compare_df.sort_values("平均点赞", ascending=False)
        by_hit = compare_df.sort_values("爆款率(%)", ascending=False)
        ws.append([f"总点赞领先: {by_digg.iloc[0]['品牌/关键词']} ({int(by_digg.iloc[0]['总点赞']):,})"])
        ws.append([f"均赞领先: {by_avg.iloc[0]['品牌/关键词']} ({by_avg.iloc[0]['平均点赞']})"])
        ws.append([f"爆款率领先: {by_hit.iloc[0]['品牌/关键词']} ({by_hit.iloc[0]['爆款率(%)']}%)"])

    for name in names:
        ws2 = wb.create_sheet(name[:31])
        s = summaries[name]
        ws2.append(["指标", "数值"])
        for k, label in [
            ("work_count", "作品数"), ("total_digg", "总点赞"), ("avg_digg", "平均点赞"),
            ("hit_rate", "爆款率(%)"), ("best_hour", "最佳发布小时"),
        ]:
            ws2.append([label, s.get(k, "")])
        ws2.append([])
        ws2.append(["爆款 Top5"])
        ws2.append(["标题", "点赞", "链接"])
        for w in s.get("top_works", []):
            ws2.append([w.get("title", ""), w.get("digg_count", 0), w.get("work_url", "")])

    wb.save(out_path)


def compare_brands(names: List[str], days: int = 0, skip_individual: bool = False) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    summaries = {}
    dfs = {}

    for name in names:
        df = _load_brand_data(name, days=days)
        dfs[name] = prepare_works_df(df)
        summaries[name] = compute_summary(dfs[name])
        if not skip_individual:
            generate_report(name, dfs[name])

    compare_df = build_comparison(names, days=days)
    stamp = datetime.now().strftime("%Y%m%d")
    label = "_vs_".join(names[:2]) if len(names) == 2 else "multi"
    out_path = REPORT_DIR / f"对比_{label}_{stamp}.xlsx"
    _write_compare_excel(names, compare_df, summaries, out_path)

    print("\n=== 品牌对比 ===")
    print(compare_df.to_string(index=False))
    print(f"\n对比报告: {out_path.resolve()}")
    return out_path


def main():
    parser = argparse.ArgumentParser(description="抖音品牌/关键词横向对比")
    parser.add_argument(
        "names",
        nargs="+",
        help="品牌或关键词，如: 百事可乐 可口可乐",
    )
    parser.add_argument("--days", type=int, default=0, help="SQLite 近 N 天数据")
    parser.add_argument("--skip-individual", action="store_true", help="不生成各品牌单独周报")
    args = parser.parse_args()
    compare_brands(args.names, days=args.days, skip_individual=args.skip_individual)


if __name__ == "__main__":
    main()
