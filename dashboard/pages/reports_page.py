"""报告中心：周报 + 品牌对比。"""
from pathlib import Path

import streamlit as st

from analysis.load_data import load_works_from_excel, prepare_works_df
from analysis.report import generate_report
from dashboard.constants import EXCEL_DIR
from dashboard.theme import hero
from scripts.compare_brands import build_comparison, compare_brands


def _work_excels():
    if not EXCEL_DIR.exists():
        return []
    return sorted(
        [
            p
            for p in EXCEL_DIR.glob("*.xlsx")
            if not p.name.startswith("users_")
            and "对比" not in p.name
            and not p.name.startswith("bench_")
        ],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )


def render_reports_page():
    hero("报告中心", "从已有 Excel 生成竞品周报，或多关键词横向对比。")

    tab_weekly, tab_compare = st.tabs(["竞品周报", "品牌 / 关键词对比"])

    with tab_weekly:
        _render_weekly()
    with tab_compare:
        _render_compare()


def _render_weekly():
    excels = _work_excels()
    if not excels:
        st.info("暂无作品 Excel，请先在「数据采集」或「选题研究」中爬取。")
        return

    pick = st.selectbox("选择数据集", excels, format_func=lambda p: p.name, key="rpt_pick")
    name = st.text_input("报告名称", value=pick.stem, key="rpt_name")

    if st.button("生成周报", type="primary", key="rpt_go"):
        with st.spinner("正在生成 Excel 与图表…"):
            df = prepare_works_df(load_works_from_excel(str(pick)))
            if df.empty:
                st.error("数据集为空")
                return
            summary = generate_report(name, df)
        st.success("周报已生成")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("作品数", summary["work_count"])
        c2.metric("总点赞", f"{summary['total_digg']:,}")
        c3.metric("均赞", f"{summary['avg_digg']:,.0f}")
        c4.metric("爆款率", f"{summary['hit_rate']}%")

        for tip in summary.get("suggestions", []):
            st.markdown(f"· {tip}")

        excel_path = Path(summary["report_excel"])
        if excel_path.exists():
            with open(excel_path, "rb") as f:
                st.download_button("下载周报 Excel", f, file_name=excel_path.name, key="dl_weekly")

        chart_dir = Path(summary.get("chart_dir", ""))
        if chart_dir.exists():
            st.markdown("**图表预览**")
            cols = st.columns(3)
            for i, img in enumerate(sorted(chart_dir.glob("*.png"))[:3]):
                with cols[i % 3]:
                    st.image(str(img), caption=img.name)


def _render_compare():
    excels = _work_excels()
    names_default = [p.stem for p in excels[:3]] if excels else []

    st.markdown("输入要对比的关键词/品牌名（需已有同名 Excel，如 `可口可乐.xlsx`）。")
    text = st.text_input(
        "对比项（空格分隔）",
        value=" ".join(names_default[:2]) if len(names_default) >= 2 else "",
        key="cmp_names",
    )
    skip_individual = st.checkbox("跳过各品牌单独周报", key="cmp_skip")
    days = st.number_input("SQLite 近 N 天（0=不限，优先读 Excel）", 0, 365, 0, key="cmp_days")

    if st.button("生成对比报告", type="primary", key="cmp_go"):
        names = [n.strip() for n in text.split() if n.strip()]
        if len(names) < 2:
            st.error("至少填写 2 个对比项")
            return
        try:
            with st.spinner("正在对比…"):
                out_path = compare_brands(names, days=int(days), skip_individual=skip_individual)
                compare_df = build_comparison(names, days=int(days))
        except FileNotFoundError as exc:
            st.error(str(exc))
            return
        except Exception as exc:
            st.error(f"对比失败：{exc}")
            return

        st.success(f"对比完成：{out_path.name}")
        st.dataframe(compare_df, use_container_width=True, hide_index=True)

        if out_path.exists():
            with open(out_path, "rb") as f:
                st.download_button("下载对比 Excel", f, file_name=out_path.name, key="dl_compare")

        if len(compare_df) >= 2:
            st.bar_chart(compare_df.set_index("品牌/关键词")[["平均点赞", "爆款率(%)"]])
