"""选题爆款研究页面。"""
from pathlib import Path

import pandas as pd
import streamlit as st

from analysis.dqa import run_dqa_gate
from analysis.enterprise_service import make_batch_id, run_enterprise_analysis_from_excel
from analysis.load_data import (
    list_analysis_batches,
    load_works_from_batch,
    load_works_from_excel,
    prepare_works_df,
)
from analysis.topic_research import analyze_topic_research
from dashboard.components import render_quality_banner, render_search_api_limit_callout, render_verify_hint
from dashboard.constants import (
    EXCEL_DIR,
    SEARCH_SINGLE_KEYWORD_MAX,
    TOPIC_ANALYSIS_MIN_SAMPLE,
)
from dashboard.crawl_shared import (
    execute_crawl,
    render_comment_options,
    render_crawl_mode,
    render_require_num,
    render_save_choice,
    render_search_extras,
    render_search_limit_hint,
    render_topic_bulk_panel,
    show_crawl_error,
)
from dashboard.progress import run_analysis_steps
from dashboard.theme import hero


def render_topic_page():
    hero(
        "选题 / 爆款研究",
        "分析话题、标题词、发布时段。单关键词最多约 144 条；1000 条请用「大批量选题」。",
    )

    render_verify_hint()
    render_search_api_limit_callout(compact=True)
    tab_quick, tab_bulk, tab_load = st.tabs(
        ["快速样本（≤144）", "大批量选题（1000+）", "分析已有数据"]
    )

    with tab_quick:
        st.info(
            f"适合快速试跑。**单关键词 API 硬上限约 {SEARCH_SINGLE_KEYWORD_MAX} 条**，"
            f"设 1000 也只能爬到 ~14%。请保存选 **仅 Excel**。"
            f"分析走企业流水线：ODS 清洗 → DQA 门禁 → 宽表 → 选题统计。"
        )
        crawl_mode = render_crawl_mode("topic_crawl_mode")
        save_choice = render_save_choice("topic_save")
        if save_choice in ("all", "media", "media-video", "media-image"):
            st.warning("下载媒体会很慢，选题研究建议选「仅 Excel」。")
        extras = render_search_extras("topic_extra")
        comments = render_comment_options("topic_cmt")

        c1, c2 = st.columns([2, 1])
        with c1:
            keyword = st.text_input("赛道关键词", "麻辣烫", key="topic_kw")
        with c2:
            num = render_require_num(
                "样本量",
                30,
                5,
                2000,
                10,
                "topic_num",
                help=f"单关键词实际上限 {SEARCH_SINGLE_KEYWORD_MAX}",
            )
        render_search_limit_hint(num)

        if st.button("爬取并分析", type="primary", key="topic_run"):
            effective = min(num, SEARCH_SINGLE_KEYWORD_MAX)
            if num > SEARCH_SINGLE_KEYWORD_MAX:
                st.warning(
                    f"已将单次爬取上限设为 {SEARCH_SINGLE_KEYWORD_MAX} 条（API 限制）。"
                    f"如需 {num} 条请用「大批量选题」。"
                )
            args = {
                "query": keyword,
                "require_num": str(effective),
                "sort_type": extras["sort_type"],
                "publish_time": extras["publish_time"],
                "save_choice": save_choice if save_choice != "all" else "excel",
                "excel_name": keyword,
                "crawl_mode": crawl_mode,
                **comments,
            }
            progress_area = st.empty()
            code, output = execute_crawl(
                "search", args, f"爬取「{keyword}」", total=effective, slot=progress_area
            )

            excel_path = EXCEL_DIR / f"{keyword}.xlsx"
            if code != 0 or not excel_path.exists():
                show_crawl_error(output)
                return

            loaded = {}
            batch_id = make_batch_id("topic", keyword)

            def _enterprise_pipeline():
                report, df = run_enterprise_analysis_from_excel(
                    excel_path,
                    batch_id=batch_id,
                    keyword=keyword,
                    product_name=keyword,
                )
                loaded["report"] = report
                loaded["df"] = df
                if report.get("blocked"):
                    raise RuntimeError(
                        "质量门禁阻断: "
                        + "; ".join((report.get("dqa") or {}).get("issues") or ["数据质量不达标"])
                    )
                return df

            run_analysis_steps(
                progress_area,
                title=f"企业分析「{keyword}」",
                steps=[
                    ("ODS 清洗 + DQA 门禁", _enterprise_pipeline),
                    ("DWD 宽表 + 选题统计", lambda: loaded["df"]),
                ],
            )
            progress_area.empty()
            st.session_state["topic_df"] = loaded["df"]
            st.session_state["topic_keyword"] = keyword
            st.session_state["topic_batch_id"] = batch_id
            st.session_state["topic_pipeline_report"] = loaded.get("report")
            got = len(loaded["df"])
            st.success(f"完成：{got} 条作品已入库 batch={batch_id}")
            if got < TOPIC_ANALYSIS_MIN_SAMPLE and num >= TOPIC_ANALYSIS_MIN_SAMPLE:
                st.warning(
                    f"仅爬到 {got}/{num} 条（约 {got / max(num, 1) * 100:.0f}%），"
                    f"这是平台单关键词限制。请用「大批量选题」获取 {TOPIC_ANALYSIS_MIN_SAMPLE}+ 样本。"
                )

    with tab_bulk:
        render_topic_bulk_panel(default_keyword=st.session_state.get("topic_kw", "麻辣烫"))

    with tab_load:
        sub_excel, sub_batch = st.tabs(["Excel 文件", "企业批次（宽表）"])
        with sub_excel:
            excels = sorted(EXCEL_DIR.glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
            excels = [p for p in excels if not p.name.startswith("users_") and "对比" not in p.name]
            if excels:
                pick = st.selectbox("作品数据集", excels, format_func=lambda p: p.name, key="topic_pick")
                if st.button("企业入库并分析", key="topic_load"):
                    batch_id = make_batch_id("excel", pick.stem)
                    with st.spinner("ODS → DQA → ETL → 宽表 …"):
                        report, df = run_enterprise_analysis_from_excel(
                            pick,
                            batch_id=batch_id,
                            keyword=pick.stem,
                            product_name=pick.stem,
                        )
                    if report.get("blocked"):
                        st.error("质量门禁阻断，请检查数据或调低 config/enterprise_data.yaml 阈值")
                        st.json(report.get("dqa"))
                        return
                    st.session_state["topic_df"] = df
                    st.session_state["topic_keyword"] = pick.stem
                    st.session_state["topic_batch_id"] = batch_id
                    st.session_state["topic_pipeline_report"] = report
                    st.rerun()
            else:
                st.info("暂无 Excel，请先用「快速样本」或「大批量选题」")
        with sub_batch:
            batches = list_analysis_batches()
            if batches.empty:
                st.info("暂无企业批次，请先运行「大批量选题」")
            else:
                pick_b = st.selectbox(
                    "已入库批次",
                    batches["batch_id"].tolist(),
                    format_func=lambda b: f"{b} ({batches.loc[batches['batch_id']==b, 'work_count'].iloc[0]} 条)",
                    key="topic_batch_pick",
                )
                if st.button("从宽表加载", key="topic_batch_load"):
                    df = load_works_from_batch(pick_b)
                    st.session_state["topic_df"] = df
                    st.session_state["topic_keyword"] = pick_b
                    st.session_state["topic_batch_id"] = pick_b
                    st.session_state.pop("topic_pipeline_report", None)
                    st.rerun()

    if "topic_df" not in st.session_state:
        st.info("示例：快速样本试跑「麻辣烫」，或大批量选题采集 1000 条后自动分析")
        return

    _render_analysis(st.session_state["topic_df"], st.session_state.get("topic_keyword", ""))


def _render_analysis(df: pd.DataFrame, keyword: str):
    q = run_dqa_gate(df)
    render_quality_banner(q)
    batch_id = st.session_state.get("topic_batch_id")
    if batch_id:
        st.caption(f"企业批次 `{batch_id}` · 分析基于 DWD 宽表")
    report = st.session_state.get("topic_pipeline_report")
    if report and report.get("topic_ideas"):
        with st.expander("流水线选题建议（DWS）", expanded=False):
            for tip in report["topic_ideas"][:5]:
                st.markdown(f"- {tip}")
    n = len(df)
    if n < TOPIC_ANALYSIS_MIN_SAMPLE:
        st.warning(
            f"当前样本 **{n}** 条，低于选题研究建议值 **{TOPIC_ANALYSIS_MIN_SAMPLE}**。"
            f"结论仅供参考，请用「大批量选题」补全样本。"
        )
    elif n >= 1000:
        st.success(f"样本量 {n} 条，满足大规模选题分析要求。")

    result = analyze_topic_research(df, keyword)
    s = result["summary"]

    st.markdown("---")
    st.markdown(f"### 「{keyword}」赛道分析")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("样本", s["work_count"])
    m2.metric("均赞", f"{s['avg_digg']:,.0f}")
    m3.metric("最高赞", f"{s['max_digg']:,}")
    m4.metric("爆款数", s["hit_count"])
    m5.metric("爆款率", f"{s['hit_rate']}%")

    left, right = st.columns(2)
    with left:
        st.subheader("热门话题")
        if result["topic_engagement"]:
            te = pd.DataFrame(result["topic_engagement"])
            st.bar_chart(te.set_index("topic")["avg_digg"])
            st.dataframe(te, use_container_width=True, hide_index=True)
    with right:
        st.subheader("标题高频词")
        if result["title_keywords"]:
            kw = pd.DataFrame(result["title_keywords"])
            st.bar_chart(kw.set_index("word")["count"])

    if result["hourly"] is not None and not result["hourly"].empty:
        st.subheader("发布时段 vs 均赞")
        hourly = result["hourly"]
        st.bar_chart(hourly.set_index("hour_label")[["avg_digg"]])

    st.subheader("选题建议")
    for i, idea in enumerate(result["topic_ideas"], 1):
        st.markdown(f"{i}. **{idea}**")

    st.subheader("爆款 Top 10")
    viral = result["all_works_ranked"].head(10)
    cols = [c for c in ["title", "digg_count", "comment_count", "work_url"] if c in viral.columns]
    st.dataframe(
        viral[cols],
        use_container_width=True,
        hide_index=True,
        column_config={"work_url": st.column_config.LinkColumn("链接", display_text="打开")},
    )
