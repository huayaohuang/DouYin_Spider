"""系统设置：Cookie、账号池、代理、压测。"""
import streamlit as st

from dashboard.components import render_health_panel, render_verify_hint
from dashboard.constants import ENV_PATH
from dashboard.services import (
    default_benchmark_cases,
    load_cookie_pool,
    load_env_cookie,
    load_proxy_settings,
    save_cookie_pool,
    save_env_cookie,
    save_proxy_settings,
    sync_search_cookie,
)
from dashboard.theme import hero


def render_settings_page():
    hero("系统设置", "Cookie 同步、多账号池、代理与健康检查 — 全部在网页完成。")

    if st.session_state.pop("open_health", False):
        st.markdown("#### 快速健康检查")
        render_health_panel(compact=False)
        st.divider()

    if st.session_state.pop("open_cookie_sync", False):
        st.info("请在下方 **Cookie 同步** 标签完成人机验证")

    tab_cookie, tab_pool, tab_proxy, tab_bench, tab_health = st.tabs(
        ["Cookie 同步", "账号池", "网络代理", "吞吐压测", "健康检查"]
    )

    with tab_cookie:
        _render_cookie_sync()
    with tab_pool:
        _render_pool()
    with tab_proxy:
        _render_proxy()
    with tab_bench:
        _render_benchmark()
    with tab_health:
        render_health_panel(compact=False)
        _render_crawl_issues()


def _render_crawl_issues():
    st.markdown("#### 爬虫问题日志")
    st.caption("全平台问题精简记录在 `datas/crawl_issues.log`")
    try:
        from utils.crawl_issue_log import ISSUE_LOG_PATH, read_recent_issues

        lines = read_recent_issues(30)
        if not lines:
            st.info("暂无记录（仅在出错/条数不足/风控时写入）")
        else:
            st.code("\n".join(lines), language=None)
        st.caption(str(ISSUE_LOG_PATH))
    except Exception as exc:
        st.warning(f"无法读取问题日志: {exc}")

    st.caption("Amazon 反爬与数据管理请使用独立控制台：`python run_amazon_dashboard.py`")


def _render_cookie_sync():
    st.markdown(
        """
**浏览器 Cookie 同步** — 自动打开 Chrome，访问抖音搜索页，捕获 Cookie 写入 `.env`。  
弹出窗口后请 **登录并完成滑块/点选/旋转验证码**，系统最多等待 **120 秒**。
        """
    )
    render_verify_hint()
    query = st.text_input("用于触发搜索的关键词", "美食", key="sync_q")
    headless = st.checkbox("无界面模式（不推荐，难以过验证码）", key="sync_headless")
    run_test = st.checkbox("同步后立即测试搜索 5 条", value=True, key="sync_test")
    auto_sync = st.checkbox(
        "浏览器爬取成功后自动回写 Cookie 到 .env",
        value=False,
        key="auto_sync_env",
        help="设置环境变量 DOUYIN_AUTO_SYNC_COOKIE=1 等效；可在 .env 中永久开启",
    )
    if auto_sync:
        import os
        from dotenv import set_key

        set_key(str(ENV_PATH), "DOUYIN_AUTO_SYNC_COOKIE", "1")
        st.caption("已启用 DOUYIN_AUTO_SYNC_COOKIE=1")

    manual = st.text_area(
        "或手动粘贴 Cookie（DY_COOKIES）",
        value=load_env_cookie(),
        height=120,
        key="manual_cookie",
    )

    c1, c2 = st.columns(2)
    with c1:
        if st.button("同步并测试", type="primary", key="sync_go"):
            try:
                with st.spinner("正在打开 Chrome，请在窗口中完成登录/验证码…"):
                    result = sync_search_cookie(
                        query,
                        headless=headless,
                        run_test=run_test,
                    )
                st.success(f"已写入 .env（{result['cookie_len']} 字符）")
                for w in result.get("warnings", []):
                    st.warning(w)
                if result.get("test_ok") is True:
                    st.success("搜索测试通过")
                elif result.get("test_ok") is False:
                    st.error(f"搜索测试失败: {result.get('test_error', '')}")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
                render_verify_hint(expanded=True)
    with c2:
        if st.button("仅保存手动 Cookie", key="save_manual"):
            if not manual.strip():
                st.error("Cookie 不能为空")
            else:
                save_env_cookie(manual.strip())
                st.success("已保存到 .env")


def _render_pool():
    st.markdown("多账号轮换配置，保存至 `config/cookies.json`。")
    try:
        from douyin_scrapy.account_pool import get_pool

        health = get_pool().health_summary()
        if health:
            import pandas as pd

            st.markdown("#### 账号健康状态")
            st.dataframe(pd.DataFrame(health), hide_index=True, use_container_width=True)
            st.caption("连续失败 ≥3 次将冷却 1 小时；详见 `datas/cookie_health.json`")
    except Exception as exc:
        st.caption(f"健康度加载: {exc}")

    accounts = load_cookie_pool()
    if not accounts:
        accounts = [{"name": "main", "cookie": "", "enabled": True}]

    edited = st.data_editor(
        accounts,
        num_rows="dynamic",
        column_config={
            "name": st.column_config.TextColumn("账号名", required=True),
            "cookie": st.column_config.TextColumn("Cookie", width="large"),
            "enabled": st.column_config.CheckboxColumn("启用"),
        },
        use_container_width=True,
        key="pool_editor",
    )

    if st.button("保存账号池", type="primary", key="pool_save"):
        cleaned = [a for a in edited if a.get("cookie")]
        save_cookie_pool(cleaned)
        st.success(f"已保存 {len(cleaned)} 个账号")


def _render_proxy():
    st.markdown("配置 HTTP(S) 代理，写入 `.env`。")
    current = load_proxy_settings()
    http_p = st.text_input("HTTP_PROXY", value=current["HTTP_PROXY"], key="px_http")
    https_p = st.text_input("HTTPS_PROXY", value=current["HTTPS_PROXY"], key="px_https")
    if st.button("保存代理", key="px_save"):
        save_proxy_settings(http_p.strip(), https_p.strip())
        st.success("代理已保存，下次爬取生效")


def _render_benchmark():
    st.markdown("测试当前 Cookie 与限速配置下的采集吞吐（仅 Excel，不下载媒体）。")
    st.warning("压测可能触发风控，建议在「安全」策略下偶尔运行。")
    bench_num = st.number_input("每个压测任务条数", 5, 200, 30, key="bench_num")

    if st.button("运行默认压测套件", type="primary", key="bench_go"):
        from dashboard.crawl_shared import execute_crawl

        cases = default_benchmark_cases()
        results = []
        overall = st.empty()

        for i, (label, args, spider) in enumerate(cases):
            args = dict(args)
            args["require_num"] = str(bench_num)
            tracker_slot = overall.empty()
            try:
                code, output = execute_crawl(
                    spider,
                    args,
                    f"压测 {i + 1}/{len(cases)}：{label}",
                    total=int(bench_num),
                    slot=tracker_slot,
                )
                import re

                m = re.search(r"'item_scraped_count':\s*(\d+)", output)
                items = int(m.group(1)) if m else 0
                results.append({"任务": label, "ok": code == 0, "items": items})
            except Exception as exc:
                results.append({"任务": label, "ok": False, "error": str(exc)})

        overall.empty()
        import pandas as pd

        st.dataframe(
            pd.DataFrame(results),
            use_container_width=True,
            hide_index=True,
        )
