"""爬虫表单与执行（全 Spider 共用）。"""
from typing import Dict, Tuple

import pandas as pd
import streamlit as st

from dashboard.bulk_runner import run_bulk_with_progress
from dashboard.constants import (
    CRAWL_MODES,
    SAVE_CHOICES,
    SEARCH_SINGLE_KEYWORD_MAX,
    TOPIC_ANALYSIS_MIN_SAMPLE,
)
from dashboard.progress import TaskProgress, run_scrapy_crawl_with_progress


def render_require_num(
    label: str = "数量",
    default: int = 30,
    min_val: int = 1,
    max_val: int = 5000,
    step: int = 10,
    key: str = "req_n",
    help: str = "",
) -> int:
    """自定义爬取条数（各 Tab 通用）。"""
    return int(
        st.number_input(
            label,
            min_value=min_val,
            max_value=max_val,
            value=default,
            step=step,
            key=key,
            help=help or f"范围 {min_val}~{max_val}",
        )
    )


def render_crawl_mode(key: str = "crawl_mode") -> str:
    labels = list(CRAWL_MODES.keys())
    mode = st.selectbox(
        "爬取策略",
        labels,
        index=0,
        format_func=lambda m: CRAWL_MODES[m],
        key=key,
    )
    try:
        from douyin_scrapy.crawl_config import get_preset_hint

        hint = get_preset_hint(mode)
        if hint:
            st.caption(hint)
    except ImportError:
        pass
    return mode


def render_save_choice(key: str = "save_choice") -> str:
    keys = list(SAVE_CHOICES.keys())
    return st.selectbox(
        "保存方式",
        keys,
        index=0,
        format_func=lambda k: SAVE_CHOICES[k],
        key=key,
        help="选「Excel + 媒体」会显著变慢，适合少量样本",
    )


def render_comment_options(key_prefix: str = "c", *, deep: bool = False) -> Dict[str, str]:
    with_comments = st.checkbox("抓取评论", value=False, key=f"{key_prefix}_comments")
    if not with_comments:
        return {"comment_num": "0", "reply_num": "0"}
    c1, c2 = st.columns(2)
    max_comment = 1000 if deep else 50
    with c1:
        comment_num = st.number_input(
            "每作品评论数",
            1,
            max_comment,
            200 if deep else 10,
            key=f"{key_prefix}_cn",
        )
    with c2:
        reply_num = st.number_input("每条回复数", 0, 50 if deep else 20, 5 if deep else 0, key=f"{key_prefix}_rn")
    out = {"comment_num": str(comment_num), "reply_num": str(reply_num)}
    if deep:
        out["comment_page_size"] = "20"
    return out


def render_browser_options(key_prefix: str = "b") -> Dict[str, str]:
    use_browser = st.checkbox(
        "使用 Chrome 浏览器搜索",
        value=False,
        key=f"{key_prefix}_browser",
        help="API 被风控或需验证码时启用；会弹出本机 Chrome",
    )
    headless = "0"
    if use_browser:
        headless = "1" if st.checkbox("无界面模式（不推荐）", key=f"{key_prefix}_headless") else "0"
    return {
        "use_browser": "1" if use_browser else "0",
        "headless": headless,
    }


def render_search_extras(key_prefix: str = "s") -> Dict[str, str]:
    c1, c2 = st.columns(2)
    with c1:
        sort_type = st.selectbox(
            "排序",
            ["0", "1", "2"],
            index=1,
            format_func=lambda x: {"0": "综合", "1": "最多点赞", "2": "最新发布"}[x],
            key=f"{key_prefix}_sort",
        )
    with c2:
        publish_time = st.selectbox(
            "发布时间",
            ["0", "1", "7", "182"],
            index=0,
            format_func=lambda x: {"0": "不限", "1": "一天内", "7": "一周内", "182": "半年内"}[x],
            key=f"{key_prefix}_ptime",
        )
    return {"sort_type": sort_type, "publish_time": publish_time}


def execute_crawl(
    spider: str,
    args: dict,
    title: str,
    total: int = 30,
    slot=None,
    log_expanded: bool = True,
) -> Tuple[int, str]:
    """在 Streamlit 容器中执行爬虫并返回 (code, output)。"""
    progress_area = slot if slot is not None else st.empty()
    tracker = TaskProgress(
        progress_area,
        title=title,
        total=max(total, 1),
        show_log=True,
        log_expanded=log_expanded,
        mode="scrapy",
    )
    code, output = run_scrapy_crawl_with_progress(spider, args, tracker)
    if code == 0:
        tracker.finish(True, "爬取完成")
    else:
        tracker.finish(False, "爬取失败，请查看日志或系统设置中同步 Cookie")
    st.session_state["last_crawl_log"] = output[-12000:] if output else ""
    return code, output


def show_crawl_error(output: str):
    log = output or st.session_state.get("last_crawl_log", "")
    with st.expander("错误日志", expanded=True):
        st.code(log[-12000:] if log else "无输出", language="text")


def render_search_limit_hint(require_num: int, key: str = "search_limit_hint") -> None:
    """单关键词 search 上限提示。"""
    if require_num <= SEARCH_SINGLE_KEYWORD_MAX:
        st.caption(
            f"单关键词 API 上限约 **{SEARCH_SINGLE_KEYWORD_MAX}** 条；"
            f"选题分析建议样本 ≥ **{TOPIC_ANALYSIS_MIN_SAMPLE}** 条请用「大批量选题」。"
        )
    else:
        st.warning(
            f"已设 **{require_num}** 条，但单关键词最多约 **{SEARCH_SINGLE_KEYWORD_MAX}** 条（约 {SEARCH_SINGLE_KEYWORD_MAX / require_num:.0%}）。"
            f"请改用 **「大批量选题」** Tab 多关键词合并采集（预计最多 {SEARCH_SINGLE_KEYWORD_MAX} 条，完成率约 {SEARCH_SINGLE_KEYWORD_MAX / require_num * 100:.0f}%）。"
        )


def render_topic_bulk_panel(default_keyword: str = "麻辣烫", key_prefix: str = "topic_bulk") -> None:
    """选题研究：多关键词 bulk → 1000+ 样本，完成后返回 session 可分析。"""
    from douyin.topic_bulk import build_topic_bulk_config, expand_topic_keywords

    st.markdown(
        f"围绕赛道词自动扩展 **{len(expand_topic_keywords(default_keyword))}** 个搜索词，"
        f"合并去重后可达 **1000+** 条（突破单词 ~{SEARCH_SINGLE_KEYWORD_MAX} 条上限）。"
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        keyword = st.text_input("赛道核心词", default_keyword, key=f"{key_prefix}_seed")
    with c2:
        target = render_require_num(
            "目标样本量",
            1000,
            200,
            5000,
            100,
            f"{key_prefix}_target",
            help=f"建议 ≥ {TOPIC_ANALYSIS_MIN_SAMPLE}；1000 条约需 10+ 个搜索词",
        )
    with c3:
        per_kw = render_require_num(
            "每词条数",
            120,
            30,
            SEARCH_SINGLE_KEYWORD_MAX,
            10,
            f"{key_prefix}_per_kw",
            help=f"单词上限 {SEARCH_SINGLE_KEYWORD_MAX}",
        )

    expanded = expand_topic_keywords(keyword)
    with st.expander(f"将使用的搜索词（{len(expanded)} 个）", expanded=False):
        st.code("\n".join(expanded), language="text")

    extra = st.text_input("额外搜索词（逗号分隔，可选）", "", key=f"{key_prefix}_extra")
    crawl_mode = st.selectbox(
        "爬取策略",
        list(CRAWL_MODES.keys()),
        format_func=lambda m: CRAWL_MODES[m],
        key=f"{key_prefix}_mode",
    )
    resume = st.checkbox("断点续爬", value=True, key=f"{key_prefix}_resume")

    if st.button("启动大批量选题采集", type="primary", key=f"{key_prefix}_go"):
        extra_kws = [x.strip() for x in extra.replace("，", ",").split(",") if x.strip()]
        cfg = build_topic_bulk_config(
            keyword,
            target_total=target,
            require_num_per_keyword=per_kw,
            extra_keywords=extra_kws,
            crawl_mode=crawl_mode,
            resume=resume,
        )
        progress_area = st.empty()
        tracker = TaskProgress(
            progress_area,
            title=f"选题 bulk「{keyword}」目标 {target} 条",
            total=target,
            show_log=True,
            log_expanded=True,
            mode="bulk",
        )
        tracker.state["bulk_kws_total"] = len(cfg["work_keywords"])
        tracker.state["bulk_target"] = target

        code, output, report = run_bulk_with_progress(cfg, tracker)
        st.session_state["last_crawl_log"] = output[-12000:] if output else ""

        works_n = int(report.get("unique_works") or 0)
        if code == 0 and works_n > 0:
            tracker.finish(True, f"完成：{works_n} 条作品")
            st.session_state["topic_bulk_report"] = report
            st.session_state["topic_bulk_keyword"] = keyword
            wm = report.get("works_master", "")
            if wm:
                from analysis.load_data import load_works_from_jsonl

                st.session_state["topic_df"] = load_works_from_jsonl(wm)
                st.session_state["topic_keyword"] = keyword
            st.session_state["nav"] = "topic"
            st.success(f"已采集 {works_n} 条，正在跳转选题分析…")
            st.rerun()
        else:
            tracker.finish(False, "采集未达目标或中断")
            show_crawl_error(output)


def render_bulk_crawl_panel(key_prefix: str = "bulk") -> None:
    """产品推广 / 大规模批量采集面板（多关键词 → 1000+）。"""
    st.markdown(
        "多关键词循环采集，自动去重合并，支持断点续爬与达人推广匹配分析。"
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        product = st.text_input("推广产品", "麻辣烫", key=f"{key_prefix}_product")
        batch = st.text_input("批次名", "malatang_kol_campaign", key=f"{key_prefix}_batch")
    with c2:
        target = render_require_num("目标作品总数", 1000, 100, 5000, 100, f"{key_prefix}_target")
        per_kw = render_require_num("每关键词条数", 120, 10, 500, 10, f"{key_prefix}_per_kw")
    with c3:
        per_user = render_require_num("每达人词人数", 40, 5, 200, 5, f"{key_prefix}_per_user")
        delay = st.number_input("词间间隔(秒)", 5, 120, 25, key=f"{key_prefix}_delay")

    c4, c5 = st.columns(2)
    with c4:
        resume = st.checkbox("断点续爬", value=True, key=f"{key_prefix}_resume")
        crawl_mode = st.selectbox(
            "爬取策略",
            list(CRAWL_MODES.keys()),
            format_func=lambda m: CRAWL_MODES[m],
            key=f"{key_prefix}_mode",
        )
    with c5:
        user_fans = st.selectbox(
            "达人粉丝段",
            ["", "1w_10w", "10w_100w", "100w_"],
            format_func=lambda x: {"": "不限", "1w_10w": "1万~10万", "10w_100w": "10万~100万", "100w_": "100万+"}.get(x, x),
            key=f"{key_prefix}_fans",
        )

    kws = st.text_area(
        "作品搜索词（每行一个）",
        "麻辣烫\n麻辣烫探店\n麻辣烫推荐\n杨国福麻辣烫\n张亮麻辣烫\n美食探店\n美食vlog\n吃货日常",
        height=140,
        key=f"{key_prefix}_kws",
    )
    user_kws = st.text_input(
        "达人搜索词（逗号分隔）",
        "美食博主,麻辣烫博主,探店博主,吃货博主",
        key=f"{key_prefix}_user_kws",
    )
    product_kws = st.text_input(
        "产品匹配关键词（逗号分隔）",
        "麻辣烫,杨国福,张亮麻辣烫,探店",
        key=f"{key_prefix}_pkws",
    )

    if st.button("启动批量采集", type="primary", key=f"{key_prefix}_go"):
        work_keywords = [ln.strip() for ln in kws.splitlines() if ln.strip()]
        if not work_keywords:
            st.error("请至少填写一个作品搜索词")
            return

        user_search_keywords = [x.strip() for x in user_kws.replace("，", ",").split(",") if x.strip()]
        product_keywords = [x.strip() for x in product_kws.replace("，", ",").split(",") if x.strip()]

        cfg = {
            "batch_name": batch,
            "product_name": product,
            "product_keywords": product_keywords or [product],
            "target_total": target,
            "require_num_per_keyword": per_kw,
            "require_num_per_user_keyword": per_user,
            "delay_between_keywords_sec": float(delay),
            "work_keywords": work_keywords,
            "user_search_keywords": user_search_keywords,
            "user_fans": user_fans,
            "resume": resume,
            "crawl_mode": crawl_mode,
            "sync_cookie_on_verify": True,
        }

        progress_area = st.empty()
        tracker = TaskProgress(
            progress_area,
            title=f"批量采集「{product}」目标 {target} 条",
            total=target,
            show_log=True,
            log_expanded=True,
            mode="bulk",
        )
        tracker.state["bulk_kws_total"] = len(work_keywords)
        tracker.state["bulk_target"] = target

        code, output, report = run_bulk_with_progress(cfg, tracker)
        st.session_state["last_crawl_log"] = output[-12000:] if output else ""

        if code == 0 and report.get("unique_works", 0) > 0:
            tracker.finish(True, f"完成：{report.get('unique_works')} 条作品")
            m1, m2, m3 = st.columns(3)
            m1.metric("作品", report.get("unique_works", 0))
            m2.metric("达人", report.get("unique_users", 0))
            m3.metric("目标", target)
            ka = report.get("kol_analysis") or {}
            for rec in ka.get("recommendations", []):
                st.success(rec)
            top = ka.get("top_kols") or []
            if top:
                st.subheader("推广匹配 Top 达人")
                st.dataframe(pd.DataFrame(top[:20]), use_container_width=True, hide_index=True)
        else:
            tracker.finish(False, "批量采集未达目标或中断")
            show_crawl_error(output)
