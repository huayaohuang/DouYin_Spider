"""Streamlit 主入口 — 全功能网页控制台。"""
import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.constants import NAV_ITEMS, PROJECT_ROOT, XHS_PROFILE_DIR, SEARCH_SINGLE_KEYWORD_MAX, TOPIC_ANALYSIS_MIN_SAMPLE
from dashboard.pages.crawl_page import render_crawl_page
from dashboard.pages.data_page import render_data_page
from dashboard.pages.enterprise_page import render_enterprise_page
from dashboard.pages.home_page import render_home_page
from dashboard.pages.kol_page import render_kol_page
from dashboard.pages.reports_page import render_reports_page
from dashboard.pages.settings_page import render_settings_page
from dashboard.pages.topic_page import render_topic_page
from dashboard.pages.xhs_page import render_xhs_page
from dashboard.services import load_env_cookie
from dashboard.theme import inject_theme

st.set_page_config(
    page_title="DouYin Intelligence",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_theme()

PAGES = {
    "home": render_home_page,
    "crawl": render_crawl_page,
    "topic": render_topic_page,
    "xhs": render_xhs_page,
    "kol": render_kol_page,
    "reports": render_reports_page,
    "data": render_data_page,
    "enterprise": render_enterprise_page,
    "settings": render_settings_page,
}

if "nav" not in st.session_state:
    st.session_state["nav"] = "home"
elif st.session_state["nav"] == "amazon":
    st.session_state["nav"] = "home"


def _go(key: str):
    st.session_state["nav"] = key
    st.rerun()


with st.sidebar:
    st.markdown("# DouYin Intelligence")
    st.caption("抖音 · 小红书 · 分析 · 报告")
    st.divider()

    for key, label, icon in NAV_ITEMS:
        active = st.session_state["nav"] == key
        if st.button(
            f"{icon}  {label}",
            key=f"navbtn_{key}",
            use_container_width=True,
            type="primary" if active else "secondary",
        ):
            _go(key)

    st.divider()
    cookie_ok = bool(load_env_cookie()) or (PROJECT_ROOT / "config" / "cookies.json").exists()
    xhs_ok = XHS_PROFILE_DIR.exists() and any(XHS_PROFILE_DIR.iterdir())
    st.markdown("**状态**")
    st.markdown(f"抖音 Cookie {'✅' if cookie_ok else '❌ 未配置'}")
    st.markdown(f"小红书登录 {'✅' if xhs_ok else '❌ 需扫码'}")
    st.caption("Amazon 独立控制台 → `python run_amazon_dashboard.py`")
    st.caption("抖音 Cookie → 系统设置 · 小红书 → 小红书选题页")
    st.caption(
        f"单关键词搜索 ≤{SEARCH_SINGLE_KEYWORD_MAX} 条 · "
        f"选题 {TOPIC_ANALYSIS_MIN_SAMPLE}+ →「选题研究·大批量」"
    )

    if st.session_state.get("last_crawl_log"):
        with st.expander("最近爬取日志", expanded=False):
            st.code(st.session_state["last_crawl_log"][-4000:], language="text")

    if st.button("⚡ 健康检查", use_container_width=True, key="sidebar_health"):
        st.session_state["nav"] = "settings"
        st.session_state["open_health"] = True
        st.rerun()

page_fn = PAGES.get(st.session_state["nav"], render_home_page)
if st.session_state["nav"] == "home":
    page_fn(on_nav=_go)
else:
    page_fn()
