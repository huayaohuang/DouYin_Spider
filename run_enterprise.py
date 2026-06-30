#!/usr/bin/env python
"""企业级爬虫 CLI：任务入队 + Worker 消费。

示例:
  python run_enterprise.py enqueue -p amazon -q "laptop" -n 20
  python run_enterprise.py enqueue -p douyin -q "美食" -n 30 --priority 1
  python run_enterprise.py batch config/enterprise_jobs.example.json
  python run_enterprise.py worker --max-jobs 5
  python run_enterprise.py status
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from enterprise.job_store import enqueue_job, init_db, job_stats, list_jobs
from enterprise.worker import EnterpriseWorker


def cmd_enqueue(args):
    init_db()
    payload = {
        "query": args.query,
        "require_num": args.num,
        "excel_name": args.excel_name or args.query,
        "headless": args.headless,
        "save_choice": args.save_choice,
        "crawl_mode": args.crawl_mode,
        "use_browser": args.use_browser,
        "comment_num": args.comment_num,
        "no_jsonl": args.no_jsonl,
    }
    job_id = enqueue_job(
        args.platform,
        args.task,
        payload,
        priority=args.priority,
        max_retries=args.max_retries,
    )
    print(f"已入队 job #{job_id} [{args.platform}/{args.task}] query={args.query} n={args.num}")
    return 0


def cmd_batch(args):
    init_db()
    path = Path(args.file)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list):
        raise SystemExit("batch 文件必须是 JSON 数组")
    ids = []
    for item in items:
        platform = item["platform"]
        task_type = item.get("task_type", "search")
        payload = item.get("payload") or item
        payload = {k: v for k, v in payload.items() if k not in ("platform", "task_type", "priority", "max_retries")}
        jid = enqueue_job(
            platform,
            task_type,
            payload,
            priority=int(item.get("priority", 0)),
            max_retries=int(item.get("max_retries", 3)),
        )
        ids.append(jid)
    print(f"批量入队 {len(ids)} 个任务: {ids}")
    return 0


def cmd_worker(args):
    worker = EnterpriseWorker(worker_id=args.worker_id or None)
    if args.once:
        worker.run_once()
        print("单任务模式完成")
        return 0
    summary = worker.run_loop(
        max_jobs=args.max_jobs,
        max_idle_rounds=args.idle_rounds,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_status(args):
    init_db()
    stats = job_stats()
    print("=== 任务队列状态 ===")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    jobs = list_jobs(status=args.status, limit=args.limit)
    for j in jobs:
        print(
            f"#{j.id} [{j.status}] {j.platform}/{j.task_type} "
            f"retry={j.retry_count}/{j.max_retries} "
            f"payload={json.dumps(j.payload, ensure_ascii=False)[:80]}"
        )
        if j.error_message:
            print(f"    error: {j.error_message[:120]}")
        if j.result:
            print(f"    result: count={j.result.get('count', '?')} excel={j.result.get('excel', '')[:60]}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="企业级爬虫任务队列")
    sub = parser.add_subparsers(dest="command")

    p_enq = sub.add_parser("enqueue", help="入队单个任务")
    p_enq.add_argument("-p", "--platform", required=True, choices=["douyin", "xhs", "amazon"])
    p_enq.add_argument("-t", "--task", default="search")
    p_enq.add_argument("-q", "--query", required=True)
    p_enq.add_argument("-n", "--num", type=int, default=20)
    p_enq.add_argument("--excel-name", default="")
    p_enq.add_argument("--headless", default="1", help="amazon/xhs: 1|0")
    p_enq.add_argument("--save-choice", default="excel")
    p_enq.add_argument("--crawl-mode", default="safe")
    p_enq.add_argument("--use-browser", default="0")
    p_enq.add_argument("--comment-num", default="0")
    p_enq.add_argument("--no-jsonl", action="store_true")
    p_enq.add_argument("--priority", type=int, default=0)
    p_enq.add_argument("--max-retries", type=int, default=3)
    p_enq.set_defaults(func=cmd_enqueue)

    p_batch = sub.add_parser("batch", help="批量入队 JSON 文件")
    p_batch.add_argument("file", nargs="?", default="config/enterprise_jobs.example.json", help="JSON 数组文件路径")
    p_batch.set_defaults(func=cmd_batch)

    p_worker = sub.add_parser("worker", help="启动 Worker 消费队列")
    p_worker.add_argument("--worker-id", default="")
    p_worker.add_argument("--max-jobs", type=int, default=0, help="最多处理 N 个任务后退出")
    p_worker.add_argument("--idle-rounds", type=int, default=0, help="连续空闲 N 轮后退出")
    p_worker.add_argument("--once", action="store_true", help="只处理一个任务")
    p_worker.set_defaults(func=cmd_worker)

    p_status = sub.add_parser("status", help="查看队列状态")
    p_status.add_argument("--status", default="", help="按状态过滤")
    p_status.add_argument("--limit", type=int, default=20)
    p_status.set_defaults(func=cmd_status)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        raise SystemExit(0)
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
