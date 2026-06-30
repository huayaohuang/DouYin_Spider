"""数据管理：文件浏览与下载。"""
import json
from datetime import datetime
from pathlib import Path

import streamlit as st

from dashboard.constants import (
    BULK_RUNS_DIR,
    CRAWL_REPORT_DIR,
    DB_PATH,
    EXCEL_DIR,
    JSON_DIR,
    MEDIA_DIR,
    REPORT_DIR,
    SEARCH_SINGLE_KEYWORD_MAX,
    TOPIC_ANALYSIS_MIN_SAMPLE,
    XHS_EXCEL_DIR,
    XHS_JSON_DIR,
    XHS_REPORT_DIR,
)
from dashboard.theme import hero


def _file_rows(folder: Path, pattern: str, label: str):
    if not folder.exists():
        return
    files = sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        st.caption(f"暂无 {label}")
        return
    st.markdown(f"**{label}** ({len(files)})")
    for p in files[:30]:
        c1, c2, c3 = st.columns([3, 2, 1])
        mtime = datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M")
        size_kb = p.stat().st_size / 1024
        c1.write(p.name)
        c2.caption(f"{mtime} · {size_kb:.1f} KB")
        with open(p, "rb") as f:
            c3.download_button("↓", f, file_name=p.name, key=f"dl_{label}_{p.name}")


def render_data_page():
    hero(
        "数据管理",
        f"浏览下载 Excel / JSONL / Bulk 批次。单关键词搜索上限约 {SEARCH_SINGLE_KEYWORD_MAX} 条。",
    )

    tab_files, tab_bulk, tab_xhs, tab_preview, tab_media = st.tabs(
        ["抖音文件", "Bulk 选题批次", "小红书文件", "数据预览", "媒体目录"]
    )

    with tab_files:
        _file_rows(EXCEL_DIR, "*.xlsx", "作品 / 达人 Excel")
        st.divider()
        _file_rows(JSON_DIR, "*.jsonl", "JSONL")
        st.divider()
        _file_rows(REPORT_DIR, "*.xlsx", "分析报告")
        st.divider()
        _file_rows(CRAWL_REPORT_DIR, "crawl_*.json", "爬虫运行 JSON")

    with tab_bulk:
        st.markdown(
            f"**Bulk 多关键词合并** 可突破单词 ~{SEARCH_SINGLE_KEYWORD_MAX} 条限制，"
            f"适合选题 **{TOPIC_ANALYSIS_MIN_SAMPLE}~1000** 条样本。"
        )
        if not BULK_RUNS_DIR.exists():
            st.info("暂无 bulk 批次，请先在「选题研究 → 大批量选题」或「数据采集 → 批量采集」运行。")
        else:
            batches = sorted(
                [d for d in BULK_RUNS_DIR.iterdir() if d.is_dir()],
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if not batches:
                st.info("bulk 目录为空")
            else:
                for d in batches[:20]:
                    wm = d / "works_master.jsonl"
                    cp = d / "checkpoint.json"
                    br = d / "batch_report.json"
                    n_works = 0
                    if wm.exists():
                        n_works = sum(1 for ln in wm.read_text(encoding="utf-8").splitlines() if ln.strip())
                    c1, c2, c3 = st.columns([3, 2, 2])
                    c1.markdown(f"**{d.name}**")
                    c2.caption(f"{n_works} 条作品")
                    if wm.exists():
                        with open(wm, "rb") as f:
                            c3.download_button("↓ JSONL", f, file_name=wm.name, key=f"bulk_dl_{d.name}")
                    b1, b2 = st.columns(2)
                    if b1.button("加载到选题分析", key=f"bulk_topic_{d.name}", disabled=n_works == 0):
                        from analysis.load_data import load_works_from_jsonl

                        st.session_state["topic_df"] = load_works_from_jsonl(str(wm))
                        st.session_state["topic_keyword"] = d.name.replace("topic_", "").split("_")[0] or d.name
                        st.session_state["nav"] = "topic"
                        st.rerun()
                    if br.exists() and b2.button("查看报告", key=f"bulk_rep_{d.name}"):
                        st.json(json.loads(br.read_text(encoding="utf-8")))
                    st.divider()

    with tab_xhs:
        _file_rows(XHS_EXCEL_DIR, "*.xlsx", "小红书笔记 Excel")
        st.divider()
        _file_rows(XHS_JSON_DIR, "*.jsonl", "小红书 JSONL")
        st.divider()
        _file_rows(XHS_REPORT_DIR, "crawl_*.json", "小红书爬取记录")
        st.divider()
        st.info("Amazon 数据文件已迁移至独立控制台：`python run_amazon_dashboard.py`（默认 http://localhost:8502）")

    with tab_preview:
        excels = sorted(EXCEL_DIR.glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True) if EXCEL_DIR.exists() else []
        if not excels:
            st.info("暂无 Excel")
        else:
            pick = st.selectbox("选择文件预览", excels, format_func=lambda p: p.name, key="data_preview")
            try:
                import pandas as pd

                df = pd.read_excel(pick)
                st.dataframe(df.head(50), use_container_width=True, hide_index=True)
                st.caption(f"共 {len(df)} 行 · {len(df.columns)} 列")
            except Exception as exc:
                st.error(str(exc))

        if DB_PATH.exists():
            st.markdown(f"**SQLite** — `{DB_PATH.name}` ({DB_PATH.stat().st_size / 1024 / 1024:.2f} MB)")

    with tab_media:
        if not MEDIA_DIR.exists() or not any(MEDIA_DIR.iterdir()):
            st.info("暂无媒体文件。采集时选择「Excel + 媒体下载」即可保存视频/图集。")
        else:
            dirs = sorted(MEDIA_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
            st.caption(f"共 {len(dirs)} 个作品目录")
            for d in dirs[:20]:
                if d.is_dir():
                    files = list(d.rglob("*"))
                    st.markdown(f"**{d.name}** — {len(files)} 个文件")

    with st.expander("查看爬虫 JSON 报告详情"):
        reports = sorted(CRAWL_REPORT_DIR.glob("crawl_*.json"), reverse=True) if CRAWL_REPORT_DIR.exists() else []
        if reports:
            pick = st.selectbox("运行记录", reports, format_func=lambda p: p.name, key="json_rpt")
            try:
                data = json.loads(pick.read_text(encoding="utf-8"))
                st.json(data)
            except Exception as exc:
                st.error(str(exc))
        else:
            st.caption("暂无 crawl_*.json")
