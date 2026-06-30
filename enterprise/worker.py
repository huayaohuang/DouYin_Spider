"""企业级 Worker — 从队列取任务并执行。"""
from __future__ import annotations

import socket
import time
import uuid
from typing import Optional

from loguru import logger

from enterprise.config import load_enterprise_config
from enterprise.executors import run_job
from enterprise.job_store import (
    claim_next_job,
    complete_job,
    fail_job,
    init_db,
    is_platform_open,
    job_stats,
)
from utils.crawl_issue_log import log_crawl_issue


def resolve_worker_id(custom: str = "") -> str:
    if custom:
        return custom
    host = socket.gethostname().split(".")[0]
    return f"{host}-{uuid.uuid4().hex[:8]}"


class EnterpriseWorker:
    def __init__(self, worker_id: Optional[str] = None):
        cfg = load_enterprise_config()
        self.worker_id = resolve_worker_id(worker_id or cfg["worker"]["worker_id"])
        self.poll_interval = float(cfg["worker"]["poll_interval_sec"])
        self.lease_sec = int(cfg["worker"]["job_lease_sec"])
        self.max_retries = int(cfg["worker"]["max_retries"])

    def run_once(self) -> bool:
        """处理一个任务，有任务返回 True。"""
        init_db()
        job = claim_next_job(self.worker_id, self.lease_sec)
        if not job:
            return False

        if is_platform_open(job.platform):
            fail_job(
                job.id,
                f"平台 {job.platform} 熔断中，暂缓执行",
                retry=True,
            )
            log_crawl_issue(
                job.platform,
                job.task_type,
                "warn",
                "circuit_open",
                "熔断暂停",
                job_id=job.id,
            )
            return True

        logger.info(
            "Worker {} 执行任务 #{} {} / {}",
            self.worker_id,
            job.id,
            job.platform,
            job.task_type,
        )
        try:
            result = run_job(job.platform, job.task_type, job.payload)
            complete_job(job.id, result)
            logger.info("任务 #{} 成功: count={}", job.id, result.get("count", "?"))
        except Exception as exc:
            err = str(exc)
            logger.error("任务 #{} 失败: {}", job.id, err[:200])
            log_crawl_issue(
                job.platform,
                job.task_type,
                "error",
                "job_fail",
                err[:120],
                job_id=job.id,
                worker=self.worker_id,
            )
            fail_job(job.id, err, retry=job.retry_count + 1 < job.max_retries)
        return True

    def run_loop(self, *, max_jobs: int = 0, max_idle_rounds: int = 0) -> dict:
        """
        持续消费队列。
        max_jobs: 0 表示不限
        max_idle_rounds: 连续空闲 N 轮后退出，0 表示不限
        """
        processed = 0
        idle_rounds = 0
        while True:
            if max_jobs and processed >= max_jobs:
                break
            had = self.run_once()
            if had:
                processed += 1
                idle_rounds = 0
            else:
                idle_rounds += 1
                if max_idle_rounds and idle_rounds >= max_idle_rounds:
                    break
                time.sleep(self.poll_interval)

        stats = job_stats()
        return {"processed": processed, "stats": stats, "worker_id": self.worker_id}
