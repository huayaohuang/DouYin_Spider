"""Amazon 企业情报中心 — 看清市场 / 盯住对手 / 指导动作 / 反爬。"""
from pathlib import Path

import pandas as pd
import streamlit as st

from amazon.analysis.enterprise_intel import run_enterprise_analysis
from amazon.analysis.load_data import load_products_from_excel
from amazon.analysis.product_research import prepare_products_df
from amazon.constants import DEFAULT_PROFILE
from amazon.presets import list_niches
from amazon.crawl_config import single_keyword_cap, target_total_cap
from dashboard.amazon_runner import run_amazon_detail, run_amazon_large_crawl, run_amazon_search
from amazon.large_crawl_planner import plan_large_crawl
from dashboard.constants import AMAZON_EXCEL_DIR, PROJECT_ROOT
from dashboard.progress import run_analysis_steps
from dashboard.theme import hero

FETCH_MODE_LABELS = {
    "http": "HTTPS 请求",
    "auto": "HTTPS 优先，失败回退浏览器（推荐）",
    "browser": "仅浏览器（需 Chrome Profile）",
}


def _fetch_mode_select(key: str, default: str = "http") -> str:
    options = list(FETCH_MODE_LABELS.keys())
    return st.selectbox(
        "采集模式",
        options,
        index=options.index(default),
        format_func=lambda k: FETCH_MODE_LABELS[k],
        key=key,
    )


def render_amazon_page():
    hero(
        "Amazon · 企业情报中心",
        "选品调研 · 竞品监控 · 定价/广告/改品动作建议 · 全链路反爬",
    )
    _render_status_bar()

    tab_market, tab_comp, tab_action, tab_crawl, tab_antibot = st.tabs([
        "看清市场",
        "盯住对手",
        "指导动作",
        "采集中心",
        "反爬中心",
    ])

    with tab_market:
        _render_market_tab()
    with tab_comp:
        _render_competitor_tab()
    with tab_action:
        _render_action_tab()
    with tab_crawl:
        _render_crawl_hub()
    with tab_antibot:
        _render_antibot_center()

    if "amazon_enterprise" in st.session_state:
        _render_enterprise_dashboard(st.session_state["amazon_enterprise"])


def _render_status_bar():
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        try:
            from amazon.health import session_health_summary

            h = session_health_summary()
            st.metric("采集通道", h.get("status", "—"))
        except Exception:
            st.metric("采集通道", "—")
    with c2:
        profile_ok = DEFAULT_PROFILE.exists() and any(DEFAULT_PROFILE.iterdir())
        st.metric("浏览器 Profile", "可选" if profile_ok else "未配置")
    with c3:
        try:
            from amazon.anti_bot import antibot_stats

            hits = sum(antibot_stats().values())
            st.metric("反爬事件(近)", hits)
        except Exception:
            st.metric("反爬事件", "—")
    with c4:
        excels = len(list(AMAZON_EXCEL_DIR.glob("*.xlsx"))) if AMAZON_EXCEL_DIR.exists() else 0
        st.metric("本地 Excel", excels)


def _render_market_tab():
    st.markdown("#### 选品 · 类目 · 趋势")
    st.caption("关键词搜索抓取类目样本 → 价格带 / 品牌集中度 / 评论生命周期")

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        keyword = st.text_input("调研关键词", "electronics", key="amz_mkt_kw")
        st.caption("amazon.com 请用英文；中文赛道名如「电子数码」会自动转成 electronics")
    with c2:
        num = st.number_input(
            "样本量",
            min_value=10,
            max_value=single_keyword_cap(),
            value=50,
            step=10,
            key="amz_mkt_n",
            help=f"单词 HTTPS 上限约 {single_keyword_cap()}；更多请用「采集中心→大规模」",
        )
    with c3:
        marketplace = st.text_input("站点", "www.amazon.com", key="amz_mkt_mp")

    fetch_mode = _fetch_mode_select("amz_mkt_mode", default="auto")
    st.caption(
        "默认 HTTPS 优先；无 Cookie 时 Amazon 常返回空页。"
        "先运行 `python scripts/sync_amazon_cookie.py`，或选「HTTPS 优先回退浏览器」。"
    )

    niches = list_niches()
    if niches:
        with st.expander("预设赛道快捷选词"):
            names = [n["name"] for n in niches]
            pick = st.selectbox("赛道", names, key="amz_mkt_niche")
            niche = next(n for n in niches if n["name"] == pick)
            st.caption("、".join(niche["keywords"][:6]))

    if st.button("采集并分析市场", type="primary", key="amz_mkt_go"):
        _run_enterprise_crawl(keyword, num, fetch_mode=fetch_mode, marketplace=marketplace)


def _render_competitor_tab():
    st.markdown("#### 价格 · 排名 · Listing · 评论")
    st.caption("配置我方 ASIN 与竞品 ASIN，对比价格带与评论领先者")

    col1, col2 = st.columns(2)
    with col1:
        my_asins = st.text_area("我方 ASIN（每行一个）", "", height=80, key="amz_my_asins")
    with col2:
        watch_asins = st.text_area(
            "竞品 ASIN（留空则用样本 Top 评论）",
            "",
            height=80,
            key="amz_watch_asins",
        )

    excels = sorted(AMAZON_EXCEL_DIR.glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True) if AMAZON_EXCEL_DIR.exists() else []
    if excels:
        pick = st.selectbox("基于已有 Excel 分析", excels, format_func=lambda p: p.name, key="amz_comp_excel")
        if st.button("刷新竞品情报", key="amz_comp_refresh"):
            df = prepare_products_df(load_products_from_excel(str(pick)))
            ent = run_enterprise_analysis(
                df,
                pick.stem,
                watch_asins=_parse_asins(watch_asins),
                my_asins=_parse_asins(my_asins),
            )
            ent["_df"] = df
            st.session_state["amazon_enterprise"] = ent
            st.session_state["amazon_keyword"] = pick.stem
            st.session_state["amz_watch_list"] = _parse_asins(watch_asins)
            st.session_state["amz_my_list"] = _parse_asins(my_asins)
            st.rerun()
    else:
        st.info("请先在「看清市场」或「采集中心」获取数据")

    st.markdown("##### ASIN 详情深挖")
    asin_text = st.text_input("详情 ASIN", "B0D1XD1ZV3", key="amz_comp_detail_asin")
    if st.button("抓取 Listing 详情", key="amz_comp_detail_go"):
        items = _parse_asins(asin_text.replace(",", "\n"))
        if not items:
            st.error("请输入 ASIN")
            return
        report, log = run_amazon_detail(items, fetch_mode="auto")
        if report.get("ok"):
            st.success(f"详情 {report.get('count')} 条 → {Path(report.get('excel', '')).name}")
        else:
            st.error("详情失败")
            st.code(log[-4000:] if log else "")


def _render_action_tab():
    st.markdown("#### 定价 · 补货 · 广告 · 改品 · 投诉")
    c1, c2 = st.columns(2)
    with c1:
        cogs = st.number_input("单件成本 (USD)", 0.0, 500.0, 12.0, 0.5, key="amz_cogs")
    with c2:
        margin = st.slider("目标毛利率 %", 10, 60, 30, key="amz_margin")

    ent = st.session_state.get("amazon_enterprise")
    if not ent:
        st.info("请先在「看清市场」完成一次采集分析")
        return

    if st.button("重新生成动作建议", key="amz_action_regen"):
        df = ent.get("_df")
        if df is not None:
            st.session_state["amazon_enterprise"] = run_enterprise_analysis(
                df,
                ent.get("keyword", ""),
                watch_asins=st.session_state.get("amz_watch_list"),
                my_asins=st.session_state.get("amz_my_list"),
                target_margin_pct=margin,
                cogs_usd=cogs,
            )
            st.rerun()

    actions = ent.get("actions") or {}
    _render_action_sections(actions)


def _render_crawl_hub():
    st.markdown("#### 企业级采集")
    sub1, sub2, sub3 = st.tabs(["关键词搜索", "大规模（几千条）", "加载历史"])

    with sub1:
        kw = st.text_input("关键词", "usb c cable", key="amz_hub_kw")
        n = st.number_input(
            "条数",
            min_value=10,
            max_value=single_keyword_cap(),
            value=50,
            step=10,
            key="amz_hub_n",
        )
        fetch_mode = _fetch_mode_select("amz_hub_mode", default="auto")
        if st.button("搜索爬取", key="amz_hub_search"):
            _run_enterprise_crawl(kw, int(n), fetch_mode=fetch_mode)

    with sub2:
        st.markdown("##### 目标总量采集（推荐 500~5000 条）")
        st.caption(
            "Amazon 单个关键词最多约 48 条；系统自动 **多关键词 + 断点续爬 + ASIN 去重 + 限速**。"
            "中断后同批次名可继续。"
        )
        cap = target_total_cap()
        target = st.number_input(
            "目标总条数（去重后）",
            min_value=100,
            max_value=cap,
            value=1000,
            step=100,
            key="amz_large_target",
        )
        kws = st.text_area(
            "种子关键词（每行一个，英文）",
            "electronics\nwireless earbuds\npower bank\nusb hub",
            height=120,
            key="amz_large_kws",
        )
        auto_expand = st.checkbox("自动扩展长尾关键词", value=True, key="amz_large_expand")
        c1, c2, c3 = st.columns(3)
        with c1:
            batch = st.text_input("批次名（续爬用同名）", "large_electronics", key="amz_large_batch")
        with c2:
            delay = st.number_input("词间延迟(秒)", 10, 120, 30, key="amz_large_delay")
        with c3:
            fetch_mode = st.selectbox(
                "模式",
                ["http", "auto", "browser"],
                format_func=lambda x: {"http": "HTTPS", "auto": "HTTPS优先", "browser": "浏览器"}[x],
                key="amz_large_mode",
            )

        keywords = [ln.strip() for ln in kws.splitlines() if ln.strip()]
        if keywords:
            plan = plan_large_crawl(int(target), keywords, auto_expand=auto_expand)
            st.info(
                f"计划：{plan['keyword_count']} 个词 × 每词 {plan['require_num_per_keyword']} 条 "
                f"≈ 预计 {plan['estimated_total']} 条（去重后可能略少）"
            )
            for note in plan.get("notes") or []:
                st.caption(f"· {note}")

        if st.button("启动大规模采集", type="primary", key="amz_large_go"):
            if not keywords:
                st.error("请填写至少一个关键词")
                return
            est_min = max(5, int(target) * 2 // 60)
            with st.spinner(f"大规模采集中（约 {est_min}~{est_min * 3} 分钟，可关闭页面后看 bulk_runs 目录）…"):
                report, log = run_amazon_large_crawl(
                    target_total=int(target),
                    keywords=keywords,
                    batch_name=batch,
                    fetch_mode=fetch_mode,
                    auto_expand=auto_expand,
                )
            if report.get("ok") or report.get("total_products", 0) > 0:
                reached = report.get("reached_target", False)
                total = report.get("unique_asins", report.get("total_products", 0))
                if reached:
                    st.success(f"完成 {total} 条（已达目标）→ {report.get('master_jsonl', '')}")
                else:
                    st.warning(
                        f"部分完成 {total}/{int(target)} 条（去重）。"
                        f"反爬 {report.get('antibot_hits', 0)} 次。"
                        "可增加种子词后用同批次名续爬。"
                    )
                    st.caption(report.get("hint", ""))
                if report.get("plan", {}).get("notes"):
                    for note in report["plan"]["notes"]:
                        st.caption(note)
            else:
                st.warning(f"部分完成 / 反爬 {report.get('antibot_hits', 0)} 次")
                with st.expander("日志"):
                    st.code(log[-8000:] if log else "")

    with sub3:
        excels = sorted(AMAZON_EXCEL_DIR.glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True) if AMAZON_EXCEL_DIR.exists() else []
        if not excels:
            st.info("暂无 Excel")
            return
        pick = st.selectbox("Excel", excels, format_func=lambda p: p.name, key="amz_hub_load")
        if st.button("加载企业分析", key="amz_hub_load_btn"):
            df = prepare_products_df(load_products_from_excel(str(pick)))
            ent = run_enterprise_analysis(df, pick.stem)
            ent["_df"] = df
            st.session_state["amazon_enterprise"] = ent
            st.session_state["amazon_keyword"] = pick.stem
            st.rerun()


def _render_antibot_center():
    st.markdown("#### 反爬体系")
    st.caption(
        "检测 → 记录 → 退避 → 恢复 | "
        "模块：`anti_bot` · `rate_limiter` · `browser_session` · `antibot_suite`"
    )

    try:
        from amazon.anti_bot import (
            antibot_stats,
            read_recent_antibot_events,
            summarize_antibot_reference,
        )

        stats = antibot_stats()
        if stats:
            st.bar_chart(pd.Series(stats))
        else:
            st.info("暂无反爬事件记录")

        with st.expander("常见 8 类反爬与应对", expanded=True):
            st.code(summarize_antibot_reference())

        events = read_recent_antibot_events(30)
        if events:
            st.subheader("最近事件")
            edf = pd.DataFrame(events)
            cols = [c for c in ("ts", "code", "severity", "keyword", "message") if c in edf.columns]
            st.dataframe(edf[cols], use_container_width=True, hide_index=True)
    except Exception as exc:
        st.error(f"反爬模块加载失败: {exc}")

    st.markdown("##### 架构要点")
    st.markdown("""
| 层级 | 能力 |
|------|------|
| 采集前 | Chrome Profile 登录态、令牌桶 `RateLimiter`、词间 jitter |
| 采集中 | `detect_page_antibot`、DOM/API 双通道、`data_source=auto` |
| 命中后 | `record_antibot_event` → `datas/amazon_antibot.jsonl` |
| 恢复 | 指数退避 `backoff_seconds`、连续封禁暂停 `block_pause_sec` |
| 企业 | ODS 去重、`dqa` 门禁、Bulk 断点 `checkpoint.json` |
    """)

    cfg_path = PROJECT_ROOT / "config" / "amazon_antibot.yaml"
    if cfg_path.exists():
        with st.expander("配置文件"):
            st.code(cfg_path.read_text(encoding="utf-8")[:3000])


def _run_enterprise_crawl(keyword: str, num: int, fetch_mode: str = "auto", marketplace: str = ""):
    progress = st.empty()
    with progress.container():
        st.markdown(f"**采集「{keyword}」** ({num} 条 · {FETCH_MODE_LABELS.get(fetch_mode, fetch_mode)})")
        bar = st.progress(0.1, text="HTTPS 请求采集中…")

    report, log = run_amazon_search(
        keyword, require_num=num, fetch_mode=fetch_mode,
        excel_name=keyword, marketplace=marketplace,
    )
    if not report.get("ok"):
        bar.progress(0.1, text="失败")
        hint = report.get("hint") or "可切换采集模式，或运行 python scripts/sync_amazon_cookie.py"
        st.error(f"采集失败：{hint}")
        if report.get("query_note"):
            st.info(report["query_note"])
        if report.get("error_reason"):
            st.caption(
                f"原因: {report['error_reason']} · "
                f"搜索词: {report.get('search_query', keyword)} · "
                f"Cookie: {report.get('cookie_source', '—')}"
            )
        with st.expander("日志"):
            st.code(log[-6000:] if log else "")
        return

    bar.progress(0.6, text="企业分析…")
    excel_path = report.get("excel", "")
    loaded = {}

    def _load():
        loaded["df"] = prepare_products_df(load_products_from_excel(excel_path))
        return loaded["df"]

    def _analyze():
        loaded["ent"] = run_enterprise_analysis(loaded["df"], keyword)
        loaded["ent"]["_df"] = loaded["df"]
        return loaded["ent"]

    run_analysis_steps(
        progress,
        title=f"企业分析「{keyword}」",
        steps=[("ODS 加载", _load), ("市场/竞品/动作", _analyze)],
    )
    progress.empty()
    st.session_state["amazon_enterprise"] = loaded["ent"]
    st.session_state["amazon_keyword"] = keyword
    if report.get("query_note"):
        st.info(report["query_note"])
    st.success(f"{report['count']} 条 → {Path(excel_path).name}")
    st.rerun()


def _render_enterprise_dashboard(ent: dict):
    st.markdown("---")
    kw = ent.get("keyword", st.session_state.get("amazon_keyword", ""))
    st.markdown(f"### 企业情报 · {kw}")

    dqa = ent.get("dqa") or {}
    ms = (ent.get("market") or {}).get("summary") or {}
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("样本", ms.get("product_count", 0))
    m2.metric("均价", f"${ms.get('avg_price', 0):.2f}")
    m3.metric("中位价", f"${ms.get('median_price', 0):.2f}")
    m4.metric("竞争度", ms.get("competition_level", "—"))
    m5.metric("Prime%", f"{(ms.get('prime_ratio') or 0) * 100:.0f}%")
    m6.metric("DQA", dqa.get("score", "—"))

    if dqa.get("issues"):
        for issue in dqa["issues"]:
            st.warning(issue)

    left, right = st.columns(2)
    with left:
        st.subheader("看清市场")
        lifecycle = (ent.get("market") or {}).get("review_lifecycle") or {}
        if lifecycle:
            st.bar_chart(pd.Series(lifecycle))
        for tip in (ent.get("market") or {}).get("opportunities") or []:
            st.markdown(f"- {tip}")
    with right:
        st.subheader("盯住对手")
        for alert in (ent.get("competitor") or {}).get("alerts") or []:
            st.markdown(f"- {alert}")
        comps = (ent.get("competitor") or {}).get("competitors") or []
        if comps:
            cdf = pd.DataFrame(comps)
            show_cols = [c for c in ("asin", "price", "rating", "review_count", "is_prime") if c in cdf.columns]
            st.dataframe(cdf[show_cols].head(8), hide_index=True, use_container_width=True)

    _render_action_sections(ent.get("actions") or {})


def _render_action_sections(actions: dict):
    st.subheader("指导动作")
    areas = [
        ("定价", "pricing", "💰"),
        ("补货", "replenishment", "📦"),
        ("广告", "advertising", "📣"),
        ("改品", "product_improvement", "🔧"),
        ("投诉/合规", "complaints_compliance", "⚖️"),
    ]
    cols = st.columns(len(areas))
    for col, (label, key, icon) in zip(cols, areas):
        with col:
            st.markdown(f"**{icon} {label}**")
            for line in (actions.get(key) or [])[:4]:
                st.caption(f"· {line}")

    matrix = actions.get("priority_matrix") or []
    if matrix:
        st.markdown("##### 优先级矩阵")
        mdf = pd.DataFrame(matrix)
        st.dataframe(mdf, hide_index=True, use_container_width=True)


def _parse_asins(text: str) -> list:
    if not text:
        return []
    out = []
    for part in text.replace(",", "\n").splitlines():
        p = part.strip().upper()
        if len(p) == 10 and p.isalnum():
            out.append(p)
    return out
