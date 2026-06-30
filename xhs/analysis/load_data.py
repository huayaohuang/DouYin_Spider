"""从 Excel 加载笔记供分析模块使用。"""
from pathlib import Path

import pandas as pd

COLUMN_MAP = {
    "笔记id": "note_id",
    "标题": "title",
    "描述": "desc",
    "类型": "type",
    "点赞": "liked_count",
    "收藏": "collected_count",
    "评论": "comment_count",
    "分享": "share_count",
    "标签": "tags",
    "作者": "author_name",
    "作者id": "author_id",
    "粉丝数": "author_fans",
    "链接": "note_url",
}


def load_notes_from_excel(path: str) -> pd.DataFrame:
    df = pd.read_excel(path)
    rename = {k: v for k, v in COLUMN_MAP.items() if k in df.columns}
    df = df.rename(columns=rename)
    if "tags" in df.columns:
        df["tags_list"] = df["tags"].astype(str).apply(
            lambda s: [t.lstrip("#") for t in s.split() if t.strip()]
        )
    return df
