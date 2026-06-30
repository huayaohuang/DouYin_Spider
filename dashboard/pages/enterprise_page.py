"""企业级任务队列 — Dashboard 页面。"""
import json

import streamlit as st

from dashboard.progress import TaskProgress
from dashboard.theme import hero
from enterprise.job_store import enqueue_job, init_db, job_stats, list_jobs
from enterprise.worker import EnterpriseWorker


def render_enterprise_page():
    hero("企业级任务队列", "SQLite 任务队列 · Worker 消费 · 熔断重试 · 统一问题日志")

    init_db()
    stats = job_stats()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("待处理", stats.get("pending", 0))
    c2.metric("执行中", stats.get("running", 0))
    c3.metric("成功", stats.get("success", 0))
    c4.metric("失败", stats.get("failed", 0))

    tab_enqueue, tab_worker, tab_list = st.tabs(["入队任务", "运行 Worker", "任务列表"])

    with tab_enqueue:
        st.markdown("将爬取任务写入 `datas/enterprise/crawl_jobs.db`，由 Worker 异步执行。")
        platform = st.selectbox("平台", ["douyin", "amazon", "xhs"], key="ent_platform")

        douyin_tasks = {
            "bulk": "批量（多关键词 1000+）",
            "search": "关键词搜索",
            "user_work": "用户作品",
            "work": "指定作品",
            "user_search": "达人搜索",
            "user_social": "粉丝/关注",
            "comment": "深度评论",
            "live_search": "直播搜索",
            "favorite": "收藏列表",
            "feed": "推荐流",
        }
        amazon_tasks = {"search": "搜索", "detail": "详情", "bulk": "批量"}
        xhs_tasks = {"search": "搜索"}

        if platform == "douyin":
            task_type = st.selectbox(
                "任务类型",
                list(douyin_tasks.keys()),
                format_func=lambda k: douyin_tasks[k],
                key="ent_task",
            )
        elif platform == "amazon":
            task_type = st.selectbox("任务类型", list(amazon_tasks.keys()), format_func=lambda k: amazon_tasks[k], key="ent_task")
        else:
            task_type = st.selectbox("任务类型", list(xhs_tasks.keys()), format_func=lambda k: xhs_tasks[k], key="ent_task")

        query = st.text_input("关键词 / 留空", "美食", key="ent_query")
        user_url = st.text_input("用户 URL（user_work/favorite/social）", "", key="ent_user_url")
        work_urls = st.text_input("作品 URL（work/comment，逗号分隔）", "", key="ent_work_urls")
        num = st.number_input("数量 / 目标条数", 1, 5000, 20, key="ent_num")
        priority = st.number_input("优先级", 0, 10, 1, key="ent_pri")
        headless = st.selectbox("Headless", ["1", "0"], key="ent_headless")
        crawl_mode = st.selectbox(
            "爬取策略",
            ["safe", "normal", "benchmark"],
            index=0,
            key="ent_crawl_mode",
        )

        if platform == "douyin" and task_type == "bulk":
            st.markdown("**批量任务**：使用 YAML 配置或下方快速参数")
            bulk_batch = st.text_input("批次名", "malatang_kol_campaign", key="ent_bulk_batch")
            bulk_target = st.number_input("目标作品数", 100, 5000, 1000, key="ent_bulk_target")

        if st.button("入队", type="primary", key="ent_enqueue"):
            payload = {
                "require_num": num,
                "excel_name": (query or user_url or "job").replace(" ", "_")[:40],
                "headless": headless,
                "save_choice": "excel",
                "crawl_mode": crawl_mode,
            }
            if platform == "douyin":
                payload["use_browser"] = "0"
                if task_type == "bulk":
                    payload = {
                        "batch_name": bulk_batch,
                        "target_total": int(bulk_target),
                        "product_name": query or "麻辣烫",
                        "work_keywords": ["麻辣烫", "美食探店", "麻辣烫探店"],
                        "user_search_keywords": ["美食博主", "探店博主"],
                        "require_num_per_keyword": max(80, int(bulk_target) // 8),
                        "resume": True,
                        "crawl_mode": crawl_mode,
                    }
                elif task_type in ("search", "live_search", "user_search"):
                    payload["query"] = query
                if task_type in ("user_work", "favorite", "user_social"):
                    payload["user_url"] = user_url
                if task_type in ("work", "comment"):
                    payload["work_urls"] = work_urls
                if task_type == "comment":
                    payload["comment_num"] = num
                    payload["reply_num"] = 10
                if task_type == "feed":
                    payload["refresh_rounds"] = 2
                if task_type == "user_social":
                    payload["list_type"] = "follower"
            elif platform == "amazon":
                payload["query"] = query
            else:
                payload["query"] = query

            jid = enqueue_job(platform, task_type, payload, priority=priority)
            st.success(f"已入队 job #{jid}")
            st.rerun()

        if st.button("加载示例批量任务", key="ent_batch"):
            from pathlib import Path

            path = Path(__file__).resolve().parents[1] / "config" / "enterprise_jobs.example.json"
            items = json.loads(path.read_text(encoding="utf-8"))
            ids = []
            for item in items:
                p = item["payload"]
                ids.append(
                    enqueue_job(
                        item["platform"],
                        item.get("task_type", "search"),
                        p,
                        priority=int(item.get("priority", 0)),
                    )
                )
            st.success(f"批量入队 {len(ids)} 个: {ids}")
            st.rerun()

    with tab_worker:
        max_jobs = st.number_input("本次最多处理", 1, 50, 3, key="ent_max_jobs")
        if st.button("启动 Worker", type="primary", key="ent_worker_go"):
            progress = st.empty()
            tracker = TaskProgress(
                progress,
                title="企业 Worker 执行中",
                total=int(max_jobs),
                show_log=True,
                log_expanded=True,
                mode="scrapy",
            )
            tracker.on_log_line(f"Worker 启动，最多处理 {max_jobs} 个任务")
            summary = EnterpriseWorker().run_loop(max_jobs=int(max_jobs), max_idle_rounds=1)
            tracker.on_log_line(
                f"完成 processed={summary.get('processed')} success={summary.get('success')}"
            )
            tracker.finish(True, "Worker 执行完毕")
            st.json(summary)
            st.rerun()

    with tab_list:
        status_filter = st.selectbox(
            "状态", ["全部", "pending", "running", "success", "failed"], key="ent_status"
        )
        filt = "" if status_filter == "全部" else status_filter
        jobs = list_jobs(status=filt or None, limit=30)
        if not jobs:
            st.info("暂无任务")
        for j in jobs:
            with st.expander(f"#{j.id} [{j.status}] {j.platform} — {j.payload.get('query', '')}"):
                st.write(f"重试: {j.retry_count}/{j.max_retries}")
                if j.error_message:
                    st.error(j.error_message)
                if j.result:
                    st.success(f"count={j.result.get('count')} → {j.result.get('excel', '')}")

        st.caption("问题明细见 datas/crawl_issues.log")
