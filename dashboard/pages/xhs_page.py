"""小红书选题研究页面。"""
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard.constants import PROJECT_ROOT, XHS_EXCEL_DIR, XHS_PROFILE_DIR
from dashboard.crawl_shared import render_require_num, show_crawl_error
from dashboard.progress import TaskProgress, run_analysis_steps
from dashboard.theme import hero
from dashboard.xhs_runner import run_xhs_search_streaming
from xhs.analysis.load_data import load_notes_from_excel
from xhs.analysis.topic_research import analyze_xhs_topic, prepare_notes_df
from xhs.presets import list_niches

SORT_LABELS = {
    "general": "综合",
    "popular": "最多点赞",
    "latest": "最新",
}


def render_xhs_page():
    hero(
        "小红书 · 选题研究",
        "种草向笔记采集：收藏权重更高，适合美妆、穿搭、家居、探店等赛道。",
    )

    _render_login_banner()

    tab1, tab2, tab3, tab4 = st.tabs(["关键词搜索", "预设赛道", "分析已有数据", "批量采集"])

    with tab1:
        _render_search_tab()
    with tab2:
        _render_preset_tab()
    with tab3:
        _render_load_tab()
    with tab4:
        _render_bulk_tab()

    if "xhs_result" not in st.session_state:
        st.info("示例：搜索「平价护肤」「小个子穿搭」→ 爬取 20~30 条 → 查看收藏比与选题建议")
        return

    _render_analysis(
        st.session_state["xhs_result"],
        st.session_state.get("xhs_keyword", ""),
    )


def _render_login_banner():
    profile_ok = XHS_PROFILE_DIR.exists() and any(XHS_PROFILE_DIR.iterdir())
    if profile_ok:
        st.success("小红书 Chrome Profile 已就绪（`.xhs_chrome_profile`）")
    else:
        st.warning(
            "首次使用请勾选「可见 Chrome」爬取一次，在弹出窗口中 **扫码登录** 小红书；"
            "或命令行运行 `python xhs/run.py login`"
        )


def _render_search_tab():
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        keyword = st.text_input("搜索关键词", "平价护肤", key="xhs_kw")
    with c2:
        num = render_require_num("笔记数量", 20, 5, 500, 5, "xhs_num")
    with c3:
        sort = st.selectbox(
            "排序",
            list(SORT_LABELS.keys()),
            format_func=lambda k: SORT_LABELS[k],
            key="xhs_sort",
        )

    headless = st.checkbox(
        "无界面模式（headless，未登录时会失败）",
        value=False,
        key="xhs_headless",
    )

    if st.button("爬取并分析", type="primary", key="xhs_run"):
        _do_crawl(keyword, num, sort, headless=headless)


def _render_preset_tab():
    niches = list_niches()
    if not niches:
        st.info("未找到 xhs/config/topics.yaml")
        return

    names = [n["name"] for n in niches]
    pick = st.selectbox("赛道", names, key="xhs_niche")
    niche = next(n for n in niches if n["name"] == pick)
    st.caption(f"等级 {niche['tier']} · 角度：{'、'.join(niche['angles'][:3])}")

    keywords = niche["keywords"]
    kw = st.selectbox("关键词", keywords, key="xhs_preset_kw")
    num = render_require_num("笔记数量", 20, 5, 500, 5, "xhs_preset_n")
    headless = st.checkbox("无界面模式", value=False, key="xhs_preset_hl")

    if st.button("爬取该赛道", type="primary", key="xhs_preset_go"):
        _do_crawl(kw, num, "general", headless=headless, excel_name=f"{pick}_{kw}")


def _render_bulk_tab():
    st.caption("多关键词去重合并，支持断点续爬。配置见 `config/xhs_bulk.example.yaml`")
    batch = st.text_input("批次名", "xhs_dashboard_bulk", key="xhs_bulk_batch")
    kws_raw = st.text_area(
        "关键词（每行一个）",
        "平价护肤\n早C晚A\n敏感肌护肤",
        height=120,
        key="xhs_bulk_kws",
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        target = st.number_input("目标条数", 100, 20, 500, 20, key="xhs_bulk_target")
    with c2:
        per_kw = st.number_input("每词上限", 60, 10, 120, 10, key="xhs_bulk_per")
    with c3:
        resume = st.checkbox("断点续爬", value=True, key="xhs_bulk_resume")
    headless = st.checkbox("无界面模式", value=False, key="xhs_bulk_hl")

    if st.button("开始批量爬取", type="primary", key="xhs_bulk_go"):
        keywords = [ln.strip() for ln in kws_raw.splitlines() if ln.strip()]
        if not keywords:
            st.error("请至少输入一个关键词")
            return
        from xhs.bulk_crawler import XhsBulkConfig, XhsBulkCrawler

        cfg = XhsBulkConfig(
            batch_name=batch,
            keywords=keywords,
            target_total=int(target),
            require_num_per_keyword=int(per_kw),
            resume=resume,
            headless=headless,
        )
        with st.spinner(f"批量爬取中（{len(keywords)} 个关键词）…"):
            report = XhsBulkCrawler(cfg).run()
        if not report.get("ok"):
            st.error("批量爬取未获得有效数据")
            return
        st.success(
            f"完成 {report['total_notes']} 条 → {Path(report['master_excel']).name}"
        )
        dqa = report.get("dqa") or {}
        st.metric("质量分", dqa.get("score", "-"))
        excel_path = report.get("master_excel", "")
        if excel_path:
            df = prepare_notes_df(load_notes_from_excel(excel_path))
            st.session_state["xhs_result"] = analyze_xhs_topic(df, batch)
            st.session_state["xhs_keyword"] = batch
            st.rerun()


def _render_load_tab():
    excels = sorted(XHS_EXCEL_DIR.glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True) if XHS_EXCEL_DIR.exists() else []
    if not excels:
        st.info("暂无小红书 Excel，请先在「关键词搜索」爬取")
        return
    pick = st.selectbox("笔记 Excel", excels, format_func=lambda p: p.name, key="xhs_load_pick")
    if st.button("加载分析", key="xhs_load_btn"):
        df = prepare_notes_df(load_notes_from_excel(str(pick)))
        st.session_state["xhs_result"] = analyze_xhs_topic(df, pick.stem)
        st.session_state["xhs_keyword"] = pick.stem
        st.rerun()


def _do_crawl(keyword: str, num: int, sort: str, headless: bool, excel_name: str = ""):
    progress = st.empty()
    tracker = TaskProgress(
        progress,
        title=f"小红书爬取「{keyword}」",
        total=num,
        show_log=True,
        log_expanded=True,
        mode="scrapy",
    )
    if not headless:
        tracker.caption.caption("若出现登录页，请在 Chrome 中扫码完成登录")

    report, log = run_xhs_search_streaming(
        keyword,
        require_num=num,
        sort=sort,
        headless=headless,
        excel_name=excel_name or keyword,
        tracker=tracker,
    )
    st.session_state["last_crawl_log"] = log[-12000:] if log else ""

    if not report.get("ok"):
        tracker.finish(False, "爬取失败")
        st.error("未获取到笔记，请使用可见 Chrome 并完成登录")
        show_crawl_error(log)
        return

    tracker.set_phase(0.75, f"已采集 {report.get('count', 0)} 条，正在分析…")

    excel_path = report.get("excel", "")
    loaded = {}

    def _load():
        loaded["df"] = prepare_notes_df(load_notes_from_excel(excel_path))
        return loaded["df"]

    def _analyze():
        loaded["result"] = analyze_xhs_topic(loaded["df"], keyword)
        return loaded["result"]

    run_analysis_steps(
        progress,
        title=f"分析「{keyword}」",
        steps=[
            ("读取 Excel", _load),
            ("种草指标与选题", _analyze),
        ],
    )
    progress.empty()

    st.session_state["xhs_result"] = loaded["result"]
    st.session_state["xhs_keyword"] = keyword
    st.success(f"完成：{report['count']} 条笔记 → {Path(excel_path).name}")
    st.rerun()


def _render_analysis(result: dict, keyword: str):
    s = result["summary"]
    st.markdown("---")
    st.markdown(f"### 「{keyword}」小红书选题分析")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("笔记数", s.get("note_count", 0))
    m2.metric("均赞", f"{s.get('avg_liked', 0):,.0f}")
    m3.metric("均收藏", f"{s.get('avg_collected', 0):,.0f}")
    m4.metric("收藏/赞比", s.get("collect_like_ratio", 0))
    m5.metric("爆款数", s.get("hit_count", 0))

    if s.get("collect_like_ratio", 0) >= 0.3:
        st.success("收藏/赞比偏高 → 种草属性强，适合清单体、攻略、合集类笔记")

    left, right = st.columns(2)
    with left:
        st.subheader("内容类型")
        mix = result.get("content_type_mix") or {}
        if mix:
            st.bar_chart(pd.Series(mix))
    with right:
        st.subheader("高频标签")
        tags = result.get("top_tags") or []
        if tags:
            tdf = pd.DataFrame(tags)
            st.bar_chart(tdf.set_index("tag")["count"])

    st.subheader("选题建议")
    for i, idea in enumerate(result.get("topic_ideas") or [], 1):
        st.markdown(f"{i}. **{idea}**")

    top = result.get("top_notes")
    if top is not None and not top.empty:
        st.subheader("种草 Top 10（按互动分）")
        show = top.copy()
        cols = [c for c in ["title", "type", "liked_count", "collected_count", "author_name", "note_url"] if c in show.columns]
        st.dataframe(
            show[cols],
            use_container_width=True,
            hide_index=True,
            column_config={
                "note_url": st.column_config.LinkColumn("链接", display_text="打开"),
                "title": st.column_config.TextColumn("标题", width="large"),
            },
        )

    excel_path = XHS_EXCEL_DIR / f"{keyword}.xlsx"
    if not excel_path.exists():
        for p in XHS_EXCEL_DIR.glob("*.xlsx"):
            if keyword in p.stem:
                excel_path = p
                break
    if excel_path.exists():
        with open(excel_path, "rb") as f:
            st.download_button("下载 Excel", f, file_name=excel_path.name, key="xhs_dl_excel")
