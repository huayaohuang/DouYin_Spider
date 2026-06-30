"""Dashboard 共享 UI 组件。"""
import streamlit as st

from dashboard.constants import SEARCH_SINGLE_KEYWORD_MAX, TOPIC_ANALYSIS_MIN_SAMPLE
from dashboard.services import run_health_check


def render_search_api_limit_callout(compact: bool = False) -> None:
    """单关键词 search API 上限说明（采集 / 选题页共用）。"""
    if compact:
        st.caption(
            f"提示：单关键词搜索最多约 **{SEARCH_SINGLE_KEYWORD_MAX}** 条；"
            f"选题 **{TOPIC_ANALYSIS_MIN_SAMPLE}+** 请用「大批量选题」。"
        )
        return
    st.info(
        f"**抖音 search 单关键词上限约 {SEARCH_SINGLE_KEYWORD_MAX} 条**（平台分页限制）。"
        f"设 1000 通常只能爬到 ~14%。"
        f"需要 **{TOPIC_ANALYSIS_MIN_SAMPLE}~1000 条** 做选题研究 → 请用 **选题研究 → 大批量选题** "
        f"或 **数据采集 → 批量采集 → 选题研究批量**。"
    )


def render_verify_hint(expanded: bool = False):
    with st.expander("遇到人机验证（滑块 / 点选 / 旋转 / 3D / 登录）？", expanded=expanded):
        st.markdown(
            """
**推荐流程（按顺序）：**

1. **系统设置 → Cookie 同步** → 点「同步并测试」（会弹出 Chrome，手动完成验证）
2. 或在 **数据采集 → 关键词搜索** 勾选「使用 Chrome 浏览器搜索」（必须关闭无头模式）
3. 运行 **健康检查**，确认不再显示 `verify_check`

**验证类型说明：**
- **滑块拼图**：拖动滑块对齐缺口
- **点选文字**：按提示顺序点击图中文字
- **旋转/轮盘**：拖动滑块使内外圈对齐
- **3D 物体 / 短信**：需人工完成

**自动过验（实验性）：** 设置 `DOUYIN_AUTO_CAPTCHA=1` 可尝试自动处理滑块/旋转；默认最多 8 轮微调。可通过 `DOUYIN_CAPTCHA_MAX_ATTEMPTS=10` 增加重试。

**说明：** 系统会自动等待最多 120 秒并捕获 Cookie。
            """
        )
        if st.button("打开 Cookie 同步页", key="goto_cookie_sync"):
            st.session_state["nav"] = "settings"
            st.session_state["open_cookie_sync"] = True
            st.rerun()


def render_captcha_recovery(output: str = "") -> bool:
    """爬取失败时根据日志给出人机验证引导。"""
    text = output or ""
    triggers = ("verify_check", "验证码", "2483", "人机验证", "verifycenter")
    if not any(t in text for t in triggers):
        return False
    st.warning("检测到可能的人机验证拦截（verify_check / 2483）")
    render_verify_hint(expanded=True)
    return True


def render_quality_banner(quality: dict):
    if quality.get("ok"):
        st.success(f"数据质量 {quality['score']}/100")
        return
    st.warning(f"数据质量 {quality['score']}/100")
    for issue in quality.get("issues", []):
        st.caption(f"· {issue}")


def render_health_panel(query: str = "美食", compact: bool = False):
    if compact:
        if st.button("运行健康检查", key="sidebar_health"):
            _show_health(query)
    else:
        q = st.text_input("测试关键词", value=query, key="health_query")
        if st.button("开始检查", type="primary", key="health_run"):
            _show_health(q)


def _show_health(query: str):
    with st.spinner("正在检测 Cookie 与 API…"):
        report = run_health_check(query)
    ok = report.get("ok")
    if ok:
        st.success("Cookie 与搜索 API 正常")
    elif report.get("needs_human_verification"):
        st.error("需要完成人机验证（verify_check）")
        render_verify_hint(expanded=True)
    elif report.get("search_block_kind") == "status_2483":
        st.error("Cookie / msToken 不匹配 (2483)，请重新同步 Cookie")
    else:
        st.error("需要更新 Cookie 或降低爬取策略为「安全」")

    c1, c2, c3 = st.columns(3)
    c1.metric("账号池", report.get("cookie_pool_size", 0))
    c2.metric("作品样本", report.get("search_count", 0))
    c3.metric("风控类型", report.get("search_block_kind", "none"))

    st.caption(f"当前账号：{report.get('current_account', '—')}")
    st.caption(report.get("search_message", ""))
    for w in report.get("cookie_warnings", []):
        st.warning(w)

    health = report.get("cookie_pool_health") or []
    if health:
        st.markdown("#### 账号池健康度")
        import pandas as pd

        st.dataframe(
            pd.DataFrame(health),
            hide_index=True,
            use_container_width=True,
            column_config={
                "healthy": st.column_config.CheckboxColumn("健康"),
                "failures": st.column_config.NumberColumn("连续失败"),
                "successes": st.column_config.NumberColumn("成功次数"),
            },
        )
