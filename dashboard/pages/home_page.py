"""工作台首页。"""
from datetime import datetime
from pathlib import Path

import streamlit as st

from dashboard.components import render_search_api_limit_callout
from dashboard.constants import (
    BULK_RUNS_DIR,
    DB_PATH,
    EXCEL_DIR,
    MEDIA_DIR,
    PROJECT_ROOT,
    REPORT_DIR,
    SEARCH_SINGLE_KEYWORD_MAX,
    TOPIC_ANALYSIS_MIN_SAMPLE,
    XHS_EXCEL_DIR,
)
from dashboard.theme import feature_card, hero


def _count_files(folder: Path, pattern: str) -> int:
    if not folder.exists():
        return 0
    return len(list(folder.glob(pattern)))


def _count_bulk_works() -> int:
    if not BULK_RUNS_DIR.exists():
        return 0
    best = 0
    for d in BULK_RUNS_DIR.iterdir():
        if not d.is_dir():
            continue
        wm = d / "works_master.jsonl"
        if wm.exists():
            n = sum(1 for ln in wm.read_text(encoding="utf-8").splitlines() if ln.strip())
            best = max(best, n)
    return best


def _cookie_ok() -> bool:
    env_ok = (PROJECT_ROOT / ".env").exists()
    pool_ok = (PROJECT_ROOT / "config" / "cookies.json").exists()
    return env_ok or pool_ok


def render_home_page(on_nav):
    hero(
        "DouYin 内容 Intelligence",
        f"网页全流程操作。单关键词约 {SEARCH_SINGLE_KEYWORD_MAX} 条；选题 {TOPIC_ANALYSIS_MIN_SAMPLE}+ 请用大批量采集。",
    )
    render_search_api_limit_callout()

    bulk_max = _count_bulk_works()
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("抖音 Excel", _count_files(EXCEL_DIR, "*.xlsx"))
    c2.metric("Bulk 最大批次", bulk_max if bulk_max else "—")
    c3.metric("小红书笔记", _count_files(XHS_EXCEL_DIR, "*.xlsx"))
    c4.metric("报告文件", _count_files(REPORT_DIR, "*.*"))
    c5.metric("媒体目录", _count_files(MEDIA_DIR, "*"))
    db_mb = DB_PATH.stat().st_size / 1024 / 1024 if DB_PATH.exists() else 0
    c6.metric("SQLite", f"{db_mb:.1f} MB")

    st.markdown("### 快速开始")
    cols = st.columns(3)
    actions = [
        ("crawl", "📡 数据采集", f"单次搜索 ≤{SEARCH_SINGLE_KEYWORD_MAX} 条；批量 1000+ 在「批量采集」"),
        ("topic", "🔥 选题研究", "快速样本 / 大批量 1000+ / 话题·时段·爆款建议"),
        ("xhs", "📕 小红书选题", "种草笔记 → 收藏比、标签、选题建议"),
        ("kol", "👤 KOL 筛选", "垂类达人 → 条均赞、综合分、推广批量"),
        ("reports", "📊 报告中心", "周报、多品牌横向对比"),
        ("data", "📁 数据管理", "Excel / JSONL / Bulk 批次下载与预览"),
        ("settings", "⚙️ 系统设置", "Cookie 同步、账号池、健康检查"),
    ]
    for i, (key, title, desc) in enumerate(actions):
        with cols[i % 3]:
            feature_card(title, desc)
            if st.button(f"进入 →", key=f"nav_{key}", use_container_width=True):
                on_nav(key)

    st.markdown("---")
    st.markdown("### 推荐演示流程")
    st.markdown(
        f"""
1. **系统设置** → Cookie 同步 → 健康检查  
2. **选题研究 → 大批量选题** → 输入「麻辣烫」目标 **1000** 条（约 30~45 分钟）  
3. 或 **快速样本** 试跑 30 条（单关键词最多 ~{SEARCH_SINGLE_KEYWORD_MAX} 条）  
4. **KOL 筛选** → 推广批量 或 搜索「美食博主」  
5. **报告中心** → 生成周报 / 品牌对比  
        """
    )

    if bulk_max >= TOPIC_ANALYSIS_MIN_SAMPLE:
        st.success(f"已有 bulk 批次最大 **{bulk_max}** 条，可在「选题研究 → 分析已有数据 → 企业批次」直接加载。")

    if not _cookie_ok():
        st.warning("尚未配置 Cookie，请先到 **系统设置** 完成 Cookie 同步或粘贴 DY_COOKIES。")

    st.caption(f"上次刷新：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
