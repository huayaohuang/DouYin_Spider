"""竞品监控图表生成。"""
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd

matplotlib.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False


def plot_engagement_bar(df: pd.DataFrame, out_path: Path, top_n: int = 15) -> None:
    if df.empty:
        return
    top = df.sort_values("digg_count", ascending=False).head(top_n)
    labels = [
        (str(t)[:18] + "…") if len(str(t)) > 18 else str(t)
        for t in top["title"].fillna("无标题")
    ]

    fig, ax = plt.subplots(figsize=(10, max(4, top_n * 0.35)))
    ax.barh(range(len(top)), top["digg_count"], color="#FE2C55", alpha=0.85)
    ax.set_yticks(range(len(top)))
    ax.set_yticklabels(labels[::-1])
    ax.invert_yaxis()
    ax.set_xlabel("点赞数")
    ax.set_title(f"Top {len(top)} 作品点赞对比")
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def plot_topic_bar(top_topics: list, out_path: Path) -> None:
    if not top_topics:
        return
    names = [t["topic"] for t in top_topics[:10]]
    counts = [t["count"] for t in top_topics[:10]]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(names, counts, color="#25F4EE", alpha=0.85)
    ax.set_ylabel("出现次数")
    ax.set_title("热门话题 Top10")
    plt.xticks(rotation=35, ha="right")
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def plot_hourly_trend(df: pd.DataFrame, out_path: Path) -> None:
    if df.empty or "publish_hour" not in df.columns or df["publish_hour"].isna().all():
        return
    hour_avg = df.groupby("publish_hour")["digg_count"].mean()
    if hour_avg.empty:
        return

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(hour_avg.index, hour_avg.values, marker="o", color="#FE2C55")
    ax.set_xlabel("发布小时")
    ax.set_ylabel("平均点赞")
    ax.set_title("发布时段 vs 平均点赞")
    ax.set_xticks(range(0, 24, 2))
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
