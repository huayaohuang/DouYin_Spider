"""数据采集中心 — 全部 Spider + 批量采集。"""
import streamlit as st

from dashboard.components import render_captcha_recovery, render_search_api_limit_callout, render_verify_hint
from dashboard.constants import EXCEL_DIR, SEARCH_SINGLE_KEYWORD_MAX
from dashboard.crawl_shared import (
    execute_crawl,
    render_browser_options,
    render_bulk_crawl_panel,
    render_comment_options,
    render_crawl_mode,
    render_require_num,
    render_save_choice,
    render_search_extras,
    render_search_limit_hint,
    render_topic_bulk_panel,
    show_crawl_error,
)
from dashboard.theme import hero


def render_crawl_page():
    hero(
        "数据采集",
        f"关键词单次最多 ~{SEARCH_SINGLE_KEYWORD_MAX} 条；1000+ 请用「批量采集」中的选题/推广批量。",
    )
    render_search_api_limit_callout(compact=True)

    tabs = st.tabs(
        [
            "关键词搜索",
            "指定作品",
            "用户作品",
            "深度评论",
            "达人搜索",
            "粉丝/关注",
            "直播搜索",
            "收藏列表",
            "推荐流",
            "批量采集 1000+",
        ]
    )
    with tabs[0]:
        _render_search()
    with tabs[1]:
        _render_work()
    with tabs[2]:
        _render_user_work()
    with tabs[3]:
        _render_comment()
    with tabs[4]:
        _render_user_search()
    with tabs[5]:
        _render_social()
    with tabs[6]:
        _render_live_search()
    with tabs[7]:
        _render_favorite()
    with tabs[8]:
        _render_feed()
    with tabs[9]:
        sub_topic, sub_kol = st.tabs(["选题研究批量", "推广/KOL 批量"])
        with sub_topic:
            render_topic_bulk_panel(default_keyword="麻辣烫", key_prefix="crawl_topic_bulk")
        with sub_kol:
            render_bulk_crawl_panel("crawl_bulk")


def _render_search():
    st.markdown(
        f"按关键词搜索作品。**单关键词 API 上限约 {SEARCH_SINGLE_KEYWORD_MAX} 条**，更多请用「批量采集 → 选题研究批量」。"
    )
    render_verify_hint()
    c1, c2 = st.columns([2, 1])
    with c1:
        query = st.text_input("关键词", "美食", key="hub_search_q")
    with c2:
        num = render_require_num(
            "作品数量",
            30,
            1,
            2000,
            10,
            "hub_search_n",
            help=f"实际上限 {SEARCH_SINGLE_KEYWORD_MAX} 条/关键词",
        )
    render_search_limit_hint(num)

    c3, c4 = st.columns(2)
    with c3:
        crawl_mode = render_crawl_mode("hub_search_mode")
        excel_name = st.text_input("Excel 文件名", value="", placeholder="留空=关键词", key="hub_search_xl")
    with c4:
        save_choice = render_save_choice("hub_search_save")
        if save_choice in ("all", "media", "media-video", "media-image"):
            st.caption("下载媒体较慢，大批量建议选「仅 Excel」。")
        extras = render_search_extras("hub_search")

    browser = render_browser_options("hub_search")
    comments = render_comment_options("hub_search")

    if st.button("开始爬取", type="primary", key="hub_search_go"):
        effective = min(num, SEARCH_SINGLE_KEYWORD_MAX)
        if num > SEARCH_SINGLE_KEYWORD_MAX:
            st.warning(
                f"已将本次爬取上限设为 {SEARCH_SINGLE_KEYWORD_MAX} 条。"
                f"如需 {num} 条请用「批量采集 → 选题研究批量」。"
            )
        sc = save_choice if save_choice not in ("all",) else "excel"
        args = {
            "query": query,
            "require_num": str(effective),
            "save_choice": sc,
            "excel_name": excel_name or query,
            "crawl_mode": crawl_mode,
            **extras,
            **browser,
            **comments,
        }
        progress = st.empty()
        code, output = execute_crawl("search", args, f"搜索「{query}」", total=effective, slot=progress)
        path = EXCEL_DIR / f"{excel_name or query}.xlsx"
        if code == 0 and path.exists():
            from analysis.load_data import load_works_from_excel, prepare_works_df

            df = prepare_works_df(load_works_from_excel(str(path)))
            st.success(f"已保存：{path.name}（{len(df)} 条）")
            if num > len(df):
                st.info(
                    f"目标 {num} 条，实际 {len(df)} 条（约 {len(df)/max(num,1)*100:.0f}%）— 单关键词平台限制。"
                )
            st.session_state["last_excel"] = str(path)
        else:
            render_captcha_recovery(output)
            show_crawl_error(output)


def _render_work():
    st.markdown("粘贴一个或多个作品链接（英文逗号分隔）。")
    urls = st.text_area(
        "作品 URL",
        placeholder="https://www.douyin.com/video/123\nhttps://www.douyin.com/video/456",
        height=100,
        key="hub_work_urls",
    )
    excel_name = st.text_input("Excel 文件名", "works", key="hub_work_xl")
    save_choice = render_save_choice("hub_work_save")
    comments = render_comment_options("hub_work")

    if st.button("爬取作品", type="primary", key="hub_work_go"):
        clean = ",".join(u.strip() for u in urls.replace("\n", ",").split(",") if u.strip())
        if not clean:
            st.error("请填写至少一个作品链接")
            return
        count = len([u for u in clean.split(",") if u])
        progress = st.empty()
        args = {
            "work_urls": clean,
            "excel_name": excel_name,
            "save_choice": save_choice,
            **comments,
        }
        code, output = execute_crawl("work", args, f"爬取 {count} 个作品", total=count, slot=progress)
        if code == 0:
            st.success(f"完成，Excel：{excel_name}.xlsx")
        else:
            show_crawl_error(output)


def _render_user_work():
    st.markdown("爬取指定用户主页下的全部作品（API 失败可自动切换 Chrome）。")
    user_url = st.text_input(
        "用户主页 URL",
        placeholder="https://www.douyin.com/user/MS4wLjAB...",
        key="hub_uw_url",
    )
    c1, c2 = st.columns(2)
    with c1:
        excel_name = st.text_input("Excel 文件名", value="", placeholder="留空=用户 ID", key="hub_uw_xl")
        max_works = render_require_num("最多作品数", 200, 1, 2000, 20, "hub_uw_max")
    with c2:
        save_choice = render_save_choice("hub_uw_save")
        comments = render_comment_options("hub_uw")
    browser = render_browser_options("hub_uw")

    if st.button("爬取用户作品", type="primary", key="hub_uw_go"):
        if not user_url.strip():
            st.error("请填写用户主页链接")
            return
        progress = st.empty()
        args = {
            "user_url": user_url.strip(),
            "excel_name": excel_name,
            "save_choice": save_choice,
            "max_works": str(max_works),
            **comments,
            **browser,
        }
        code, output = execute_crawl("user_work", args, "爬取用户主页作品", total=max_works, slot=progress)
        if code == 0:
            st.success("用户作品爬取完成")
        else:
            render_captcha_recovery(output)
            show_crawl_error(output)


def _render_comment():
    st.markdown("**深度评论**：专爬评论/回复，支持单作品最多 1000 条评论。")
    urls = st.text_area("作品 URL（可多行）", height=100, key="hub_comment_urls")
    c1, c2, c3 = st.columns(3)
    with c1:
        comment_num = render_require_num("每作品评论数", 300, 10, 1000, 50, "hub_comment_n")
    with c2:
        reply_num = render_require_num("每条回复数", 10, 0, 50, 5, "hub_comment_r")
    with c3:
        excel_name = st.text_input("Excel 前缀", "comments", key="hub_comment_xl")
    save_choice = render_save_choice("hub_comment_save")

    if st.button("开始深度评论爬取", type="primary", key="hub_comment_go"):
        clean = ",".join(u.strip() for u in urls.replace("\n", ",").split(",") if u.strip())
        if not clean:
            st.error("请填写作品链接")
            return
        progress = st.empty()
        args = {
            "work_urls": clean,
            "comment_num": str(comment_num),
            "reply_num": str(reply_num),
            "comment_page_size": "20",
            "excel_name": excel_name,
            "save_choice": save_choice,
        }
        code, output = execute_crawl("comment", args, "深度评论爬取", total=comment_num, slot=progress)
        if code == 0:
            st.success(f"评论已导出：{excel_name}_comments.xlsx")
        else:
            show_crawl_error(output)


def _render_user_search():
    st.markdown("按关键词搜索抖音达人账号。")
    c1, c2 = st.columns([2, 1])
    with c1:
        query = st.text_input("达人搜索词", "美食博主", key="hub_us_q")
    with c2:
        num = render_require_num("达人数量", 20, 1, 500, 5, "hub_us_n")

    c3, c4 = st.columns(2)
    with c3:
        crawl_mode = render_crawl_mode("hub_us_mode")
        excel_name = st.text_input("Excel 文件名", value="", placeholder="留空=users_关键词", key="hub_us_xl")
    with c4:
        save_choice = render_save_choice("hub_us_save")
        user_fans = st.selectbox(
            "粉丝筛选",
            ["", "0_1k", "1k_1w", "1w_10w", "10w_100w", "100w_"],
            format_func=lambda x: {
                "": "不限",
                "0_1k": "<1千",
                "1k_1w": "1千~1万",
                "1w_10w": "1万~10万",
                "10w_100w": "10万~100万",
                "100w_": ">100万",
            }.get(x, x),
            key="hub_us_fans",
        )

    if st.button("搜索达人", type="primary", key="hub_us_go"):
        name = excel_name or f"users_{query}"
        progress = st.empty()
        args = {
            "query": query,
            "require_num": str(num),
            "save_choice": save_choice,
            "excel_name": name,
            "crawl_mode": crawl_mode,
        }
        if user_fans:
            args["user_fans"] = user_fans
        code, output = execute_crawl("user_search", args, f"搜索「{query}」达人", total=num, slot=progress)
        path = EXCEL_DIR / f"{name}.xlsx"
        if code == 0 and path.exists():
            st.success(f"已保存：{path.name}")
        else:
            show_crawl_error(output)


def _render_social():
    st.markdown("爬取某用户的粉丝列表或关注列表。")
    st.info(
        "多数个人账号会返回 2096（隐私设置，列表不可见），属平台限制。"
        "企业/品牌等公开列表账号可正常爬取；首屏可能为空，程序会自动翻页。"
    )
    user_url = st.text_input("用户主页 URL", key="hub_soc_url")
    c1, c2, c3 = st.columns(3)
    with c1:
        list_type = st.selectbox(
            "列表类型",
            ["follower", "following"],
            format_func=lambda x: "粉丝" if x == "follower" else "关注",
            key="hub_soc_type",
        )
    with c2:
        num = render_require_num("数量", 100, 10, 2000, 50, "hub_soc_n")
    with c3:
        save_choice = render_save_choice("hub_soc_save")
    excel_name = st.text_input("Excel 文件名", value="", placeholder="留空=自动", key="hub_soc_xl")

    if st.button("爬取社交关系", type="primary", key="hub_soc_go"):
        if not user_url.strip():
            st.error("请填写用户主页链接")
            return
        progress = st.empty()
        args = {
            "user_url": user_url.strip(),
            "list_type": list_type,
            "require_num": str(num),
            "save_choice": save_choice,
            "excel_name": excel_name,
        }
        code, output = execute_crawl(
            "user_social",
            args,
            f"爬取{'粉丝' if list_type == 'follower' else '关注'}",
            total=num,
            slot=progress,
        )
        if code == 0:
            st.success("社交关系爬取完成")
        else:
            show_crawl_error(output)


def _render_live_search():
    st.markdown("按关键词搜索**正在直播**的直播间。")
    c1, c2 = st.columns([2, 1])
    with c1:
        query = st.text_input("直播关键词", "美食", key="hub_live_q")
    with c2:
        num = render_require_num("直播间数量", 20, 1, 500, 5, "hub_live_n")
    excel_name = st.text_input("Excel 文件名", value="", placeholder="留空=live_关键词", key="hub_live_xl")
    save_choice = render_save_choice("hub_live_save")
    crawl_mode = render_crawl_mode("hub_live_mode")

    if st.button("搜索直播", type="primary", key="hub_live_go"):
        name = excel_name or f"live_{query}"
        progress = st.empty()
        args = {
            "query": query,
            "require_num": str(num),
            "excel_name": name,
            "save_choice": save_choice,
            "crawl_mode": crawl_mode,
        }
        code, output = execute_crawl("live_search", args, f"直播搜索「{query}」", total=num, slot=progress)
        if code == 0:
            st.success(f"已保存：{name}.xlsx")
        else:
            show_crawl_error(output)


def _render_favorite():
    st.markdown("爬取用户**收藏/喜欢**列表（需登录用户本人 Cookie）。")
    user_url = st.text_input(
        "用户主页 URL",
        placeholder="https://www.douyin.com/user/MS4w...",
        key="hub_fav_url",
    )
    num = render_require_num("收藏数量", 50, 1, 1000, 10, "hub_fav_n")
    excel_name = st.text_input("Excel 文件名", value="", placeholder="留空=自动", key="hub_fav_xl")
    save_choice = render_save_choice("hub_fav_save")

    if st.button("爬取收藏", type="primary", key="hub_fav_go"):
        if not user_url.strip():
            st.error("请填写用户主页")
            return
        progress = st.empty()
        args = {
            "user_url": user_url.strip(),
            "require_num": str(num),
            "excel_name": excel_name,
            "save_choice": save_choice,
        }
        code, output = execute_crawl("favorite", args, "爬取收藏列表", total=num, slot=progress)
        if code == 0:
            st.success("收藏列表爬取完成")
        else:
            show_crawl_error(output)


def _render_feed():
    st.markdown("爬取抖音首页**推荐视频流**（需有效登录 Cookie）。")
    c1, c2 = st.columns(2)
    with c1:
        num = render_require_num("作品数量", 40, 10, 1000, 10, "hub_feed_n")
    with c2:
        rounds = render_require_num("刷新轮次", 3, 1, 20, 1, "hub_feed_r")
    excel_name = st.text_input("Excel 文件名", "feed", key="hub_feed_xl")
    save_choice = render_save_choice("hub_feed_save")
    crawl_mode = render_crawl_mode("hub_feed_mode")

    if st.button("爬取推荐流", type="primary", key="hub_feed_go"):
        progress = st.empty()
        args = {
            "require_num": str(num),
            "refresh_rounds": str(rounds),
            "excel_name": excel_name,
            "save_choice": save_choice,
            "crawl_mode": crawl_mode,
        }
        code, output = execute_crawl("feed", args, "推荐流爬取", total=num, slot=progress)
        if code == 0:
            st.success(f"已保存：{excel_name}.xlsx")
        else:
            show_crawl_error(output)
