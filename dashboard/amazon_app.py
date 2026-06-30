"""Amazon 独立 Streamlit 控制台 — 与抖音/小红书 Dashboard 分离。"""
import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.constants import AMAZON_PROFILE_DIR
from dashboard.pages.amazon_data_page import render_amazon_data_page
from dashboard.pages.amazon_page import render_amazon_page
from dashboard.theme import inject_theme

st.set_page_config(
    page_title="Amazon Intelligence",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_theme()

AMAZON_NAV = [
    ("intel", "企业情报", "📦"),
    ("data", "数据文件", "📁"),
]

if "amazon_nav" not in st.session_state:
    st.session_state["amazon_nav"] = "intel"


def _go(key: str):
    st.session_state["amazon_nav"] = key
    st.rerun()


with st.sidebar:
    st.markdown("# Amazon Intelligence")
    st.caption("选品 · 竞品 · 定价动作 · 反爬")
    st.divider()

    for key, label, icon in AMAZON_NAV:
        active = st.session_state["amazon_nav"] == key
        if st.button(
            f"{icon}  {label}",
            key=f"amz_nav_{key}",
            use_container_width=True,
            type="primary" if active else "secondary",
        ):
            _go(key)

    st.divider()
    st.markdown("**状态**")
    try:
        from amazon.health import session_health_summary

        h = session_health_summary()
        st.caption(f"采集: {h.get('status', '—')}")
    except Exception:
        pass
    st.caption("遇反爬可在 .env 设置 AMAZON_COOKIE")

    st.divider()
    st.caption("抖音/小红书控制台")
    st.code("python run_dashboard.py", language="bash")
    st.caption("本应用（默认 :8502）")
    st.code("python run_amazon_dashboard.py", language="bash")

page = st.session_state["amazon_nav"]
if page == "data":
    render_amazon_data_page()
else:
    render_amazon_page()
