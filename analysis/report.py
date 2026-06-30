"""竞品监控周报：汇总指标 + Excel 报告 + 图表。"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
from loguru import logger

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.load_data import (
    load_comments_from_db,
    load_works_from_db,
    load_works_from_excel,
    prepare_works_df,
)
from analysis.metrics import compute_summary
from analysis.visualize import plot_engagement_bar, plot_hourly_trend, plot_topic_bar

REPORT_DIR = PROJECT_ROOT / "datas" / "reports"


def _write_report_excel(name: str, summary: dict, df: pd.DataFrame, out_path: Path) -> None:
    wb = openpyxl.Workbook()

    ws = wb.active
    ws.title = "概览"
    ws.append(["竞品监控周报", name])
    ws.append(["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    ws.append([])
    ws.append(["指标", "数值"])
    for key, label in [
        ("work_count", "作品数"),
        ("total_digg", "总点赞"),
        ("avg_digg", "平均点赞"),
        ("max_digg", "最高点赞"),
        ("avg_comment", "平均评论"),
        ("hit_count", "爆款数"),
        ("hit_rate", "爆款率(%)"),
        ("avg_engagement", "平均互动"),
        ("best_hour", "最佳发布小时"),
    ]:
        ws.append([label, summary.get(key, "")])

    ws.append([])
    ws.append(["运营建议"])
    for tip in summary.get("suggestions", []):
        ws.append([tip])

    ws2 = wb.create_sheet("爆款Top5")
    ws2.append(["排名", "作品ID", "标题", "点赞", "评论", "链接"])
    for i, w in enumerate(summary.get("top_works", []), 1):
        ws2.append([
            i,
            w.get("work_id", ""),
            w.get("title", ""),
            w.get("digg_count", 0),
            w.get("comment_count", 0),
            w.get("work_url", ""),
        ])

    ws3 = wb.create_sheet("热门话题")
    ws3.append(["话题", "出现次数"])
    for t in summary.get("top_topics", []):
        ws3.append([t["topic"], t["count"]])

    ws4 = wb.create_sheet("作品明细")
    if not df.empty:
        export_cols = [
            c for c in [
                "work_id", "title", "digg_count", "comment_count",
                "share_count", "collect_count", "nickname", "work_url", "create_time",
            ]
            if c in df.columns
        ]
        ws4.append(export_cols)
        for _, row in df.sort_values("digg_count", ascending=False).iterrows():
            ws4.append([row.get(c, "") for c in export_cols])

    wb.save(out_path)


def generate_report(
    name: str,
    df: pd.DataFrame,
    comments_df: pd.DataFrame = None,
    output_dir: Path = None,
) -> dict:
    output_dir = output_dir or REPORT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    chart_dir = output_dir / f"{name}_charts"
    chart_dir.mkdir(parents=True, exist_ok=True)

    df = prepare_works_df(df)
    summary = compute_summary(df)

    if comments_df is not None and not comments_df.empty:
        summary["comment_count_total"] = len(comments_df)
        summary["comment_samples"] = comments_df["content"].head(5).tolist()

    stamp = datetime.now().strftime("%Y%m%d")
    excel_path = output_dir / f"{name}_weekly_{stamp}.xlsx"
    _write_report_excel(name, summary, df, excel_path)

    plot_engagement_bar(df, chart_dir / "top_works.png")
    plot_topic_bar(summary.get("top_topics", []), chart_dir / "topics.png")
    plot_hourly_trend(df, chart_dir / "hourly.png")

    summary["report_excel"] = str(excel_path.resolve())
    summary["chart_dir"] = str(chart_dir.resolve())

    logger.info("周报已生成: {}", excel_path)
    logger.info("图表目录: {}", chart_dir)
    return summary


def main():
    parser = argparse.ArgumentParser(description="抖音竞品监控周报")
    parser.add_argument("--track", default="", help="SQLite 中的 track 名称（通常等于 excel_name）")
    parser.add_argument("--excel", default="", help="直接从 Excel 生成（无需 SQLite）")
    parser.add_argument("--name", default="", help="报告名称，默认用 track 或 Excel 文件名")
    parser.add_argument("--days", type=int, default=0, help="仅分析近 N 天入库数据，0=不限")
    args = parser.parse_args()

    if args.excel:
        df = load_works_from_excel(args.excel)
        name = args.name or Path(args.excel).stem
        comments_df = pd.DataFrame()
    elif args.track:
        df = load_works_from_db(track=args.track, days=args.days)
        df = prepare_works_df(df)
        name = args.name or args.track
        comments_df = load_comments_from_db(track=args.track, days=args.days)
    else:
        parser.error("请指定 --track 或 --excel")

    if df.empty:
        logger.error("没有可分析的数据")
        raise SystemExit(1)

    summary = generate_report(name, df, comments_df)
    print("\n=== 竞品监控摘要 ===")
    print(f"作品数: {summary['work_count']}")
    print(f"总点赞: {summary['total_digg']}  均赞: {summary['avg_digg']}")
    print(f"爆款数: {summary['hit_count']}  爆款率: {summary['hit_rate']}%")
    for tip in summary.get("suggestions", []):
        print(f"· {tip}")
    print(f"\n报告: {summary['report_excel']}")


if __name__ == "__main__":
    main()
