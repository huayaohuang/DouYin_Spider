"""KOL 达人筛选页面。"""
import streamlit as st

from analysis.kol_screening import analyze_kol_pool
from analysis.load_data import list_user_excel_files, load_users_from_excel
from analysis.quality import check_users_df
from dashboard.components import render_quality_banner, render_verify_hint
from dashboard.constants import EXCEL_DIR
from dashboard.crawl_shared import (
    execute_crawl,
    render_bulk_crawl_panel,
    render_crawl_mode,
    render_require_num,
    render_save_choice,
    show_crawl_error,
)
from dashboard.progress import run_analysis_steps
from dashboard.theme import hero


def render_kol_page():
    hero("KOL / 达人筛选", "搜索垂类达人，按粉丝层级、条均赞、综合评分筛选投放对象。")

    render_verify_hint()
    tab1, tab2, tab3 = st.tabs(["搜索达人", "分析已有列表", "产品推广批量"])

    with tab1:
        crawl_mode = render_crawl_mode("kol_crawl_mode")
        save_choice = render_save_choice("kol_save")
        c1, c2 = st.columns([2, 1])
        with c1:
            query = st.text_input("达人搜索词", "美食博主", key="kol_q")
        with c2:
            num = render_require_num("达人数量", 30, 1, 500, 5, "kol_n")

        user_fans = st.selectbox(
            "粉丝筛选",
            ["", "1w_10w", "10w_100w"],
            format_func=lambda x: {"": "不限", "1w_10w": "1万~10万", "10w_100w": "10万~100万"}.get(x, x),
            key="kol_fans",
        )

        if st.button("搜索并筛选", type="primary", key="kol_run"):
            excel_name = f"users_{query}"
            progress_area = st.empty()
            args = {
                "query": query,
                "require_num": str(num),
                "save_choice": save_choice,
                "excel_name": excel_name,
                "crawl_mode": crawl_mode,
            }
            if user_fans:
                args["user_fans"] = user_fans
            code, output = execute_crawl(
                "user_search",
                args,
                f"搜索「{query}」达人",
                total=num,
                slot=progress_area,
            )
            path = EXCEL_DIR / f"{excel_name}.xlsx"
            if code != 0 or not path.exists():
                show_crawl_error(output)
                return

            loaded = {}

            def _load():
                loaded["df"] = load_users_from_excel(str(path))
                return loaded["df"]

            def _score():
                analyze_kol_pool(loaded["df"])
                return loaded["df"]

            run_analysis_steps(
                progress_area,
                title="计算达人评分",
                steps=[("读取 Excel", _load), ("条均赞与综合分", _score)],
            )
            progress_area.empty()
            st.session_state["kol_df"] = loaded["df"]
            st.session_state["kol_query"] = query

    with tab2:
        user_files = list_user_excel_files(EXCEL_DIR) or sorted(EXCEL_DIR.glob("users_*.xlsx"))
        if user_files:
            pick = st.selectbox("达人列表", user_files, format_func=lambda p: p.name, key="kol_pick")
            if st.button("加载", key="kol_load"):
                st.session_state["kol_df"] = load_users_from_excel(str(pick))
                st.session_state["kol_query"] = pick.stem.replace("users_", "")
                st.rerun()
        else:
            st.info("暂无 users_*.xlsx")

    with tab3:
        render_bulk_crawl_panel("kol_bulk")

    st.markdown("---")
    st.markdown("### 筛选条件")
    f1, f2, f3, f4 = st.columns(4)
    with f1:
        min_f = st.number_input("最低粉丝", 0, 5_000_000, 10_000, step=5000)
    with f2:
        max_f = st.number_input("最高粉丝", 0, 50_000_000, 30_000_000, step=100000)
    with f3:
        min_avg = st.number_input("最低条均赞", 0, 500_000, 500, step=500)
    with f4:
        min_works = st.number_input("最少作品数", 0, 500, 0)

    if "kol_df" not in st.session_state:
        st.info("示例：搜索「美食博主」→ 调整粉丝区间查看推荐")
        return

    render_quality_banner(check_users_df(st.session_state["kol_df"]))
    result = analyze_kol_pool(
        st.session_state["kol_df"],
        min_followers=min_f,
        max_followers=max_f,
        min_avg_fav=min_avg,
        min_aweme=min_works,
    )

    st.markdown(f"### 结果：{result['total_candidates']} 人中保留 {len(result['filtered'])} 人")
    for rec in result["recommendations"]:
        st.success(rec)

    filtered = result["filtered"]
    if filtered.empty:
        st.warning("无符合条件达人，请放宽筛选")
        return

    st.dataframe(
        filtered[
            [
                "nickname", "follower_tier", "follower_count", "aweme_count",
                "avg_favorited_per_work", "engagement_index", "kol_score", "user_url",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "user_url": st.column_config.LinkColumn("主页", display_text="打开"),
            "kol_score": st.column_config.ProgressColumn("综合分", min_value=0, max_value=100),
        },
    )
    st.scatter_chart(
        filtered,
        x="follower_count",
        y="avg_favorited_per_work",
        color="follower_tier",
        size="kol_score",
    )
