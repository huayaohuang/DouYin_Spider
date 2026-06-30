"""Amazon 数据文件浏览与下载。"""
from datetime import datetime
from pathlib import Path

import streamlit as st

from dashboard.constants import AMAZON_EXCEL_DIR, AMAZON_JSON_DIR, AMAZON_REPORT_DIR, PROJECT_ROOT
from dashboard.theme import hero


def _file_rows(folder: Path, pattern: str, label: str):
    if not folder.exists():
        st.caption(f"{label}：目录不存在")
        return
    files = sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        st.caption(f"暂无 {label}")
        return
    st.markdown(f"**{label}** ({len(files)})")
    for p in files[:40]:
        c1, c2, c3 = st.columns([3, 2, 1])
        mtime = datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M")
        size_kb = p.stat().st_size / 1024
        c1.write(p.name)
        c2.caption(f"{mtime} · {size_kb:.1f} KB")
        with open(p, "rb") as f:
            c3.download_button("↓", f, file_name=p.name, key=f"amz_dl_{label}_{p.name}")


def render_amazon_data_page():
    hero("数据文件", "Amazon/ 目录下的 Excel、JSONL 与爬取报告")

    tab_excel, tab_jsonl, tab_report, tab_bulk = st.tabs(
        ["商品 Excel", "JSONL", "爬取报告", "Bulk 批次"]
    )

    with tab_excel:
        _file_rows(AMAZON_EXCEL_DIR, "*.xlsx", "商品 Excel")

    with tab_jsonl:
        _file_rows(AMAZON_JSON_DIR, "*.jsonl", "JSONL")

    with tab_report:
        _file_rows(AMAZON_REPORT_DIR, "crawl_*.json", "爬取记录")
        st.divider()
        _file_rows(AMAZON_REPORT_DIR, "antibot_*.json", "反爬探测报告")

    with tab_bulk:
        bulk_root = PROJECT_ROOT / "amazon" / "bulk_runs"
        if not bulk_root.exists():
            st.info("暂无 bulk 批次，请在「企业情报 → 采集中心」启动批量爬取")
            return
        batches = sorted(
            [d for d in bulk_root.iterdir() if d.is_dir()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for d in batches[:25]:
            master = d / "master.jsonl"
            report = next(d.glob("bulk_report_*.json"), None)
            n = 0
            if master.exists():
                n = sum(1 for ln in master.read_text(encoding="utf-8").splitlines() if ln.strip())
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"**{d.name}** — {n} 条")
            if master.exists():
                with open(master, "rb") as f:
                    c2.download_button("↓ master", f, file_name=master.name, key=f"bulk_{d.name}")
            if report:
                with st.expander("批次报告"):
                    st.json(__import__("json").loads(report.read_text(encoding="utf-8")))
            st.divider()
