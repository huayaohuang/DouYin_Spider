"""Dashboard 任务进度：爬虫流式日志 + 分析分步反馈。"""
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _base_env() -> dict:
    import os

    from utils.console_utf8 import patch_subprocess_env

    env = patch_subprocess_env(os.environ.copy())
    root = str(PROJECT_ROOT)
    pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = root if not pythonpath else f"{root}{os.pathsep}{pythonpath}"
    return env


def _parse_scrapy_line(line: str, state: dict, require_num: int) -> Optional[Tuple[float, str]]:
    """从 Scrapy / loguru 日志行解析进度。"""
    text = line.strip()
    if not text:
        return None

    if "Spider opened" in text:
        return 0.08, "爬虫已启动，正在连接抖音…"

    if "搜索成功" in text or "用户搜索成功" in text:
        m = re.search(r"(\d+)\s*条", text)
        n = m.group(1) if m else "?"
        return 0.18, f"搜索接口返回 {n} 条，开始采集…"

    m = re.search(r"scraped (\d+) items", text)
    if m:
        state["collected"] = max(state.get("collected", 0), int(m.group(1)))
        pct = 0.22 + 0.58 * min(state["collected"] / max(require_num, 1), 1.0)
        state["last_pct"] = pct
        return pct, f"已采集 {state['collected']}/{require_num} 条…"

    for pat in (
        r"共采集 (\d+) 个用户",
        r"共采集 (\d+) 条作品",
        r"用户搜索结束，共采集 (\d+)",
        r"搜索结束，共采集 (\d+)",
    ):
        m = re.search(pat, text)
        if m:
            state["collected"] = int(m.group(1))
            state["last_pct"] = 0.82
            return 0.82, f"已采集 {state['collected']} 条，正在导出 Excel…"

    if "已达到 require_num" in text:
        state["collected"] = require_num
        state["last_pct"] = 0.82
        return 0.82, f"已达目标 {require_num} 条，正在导出…"

    if "搜索 API 分页已结束" in text or "单关键词上限" in text:
        m = re.search(r"实际 (\d+) 条", text)
        if m:
            state["collected"] = int(m.group(1))
        state["api_limit_hit"] = True
        return state.get("last_pct", 0.75), "API 分页已达上限（单关键词 ~144 条），正在导出…"

    if "download_work" in text or ("作品" in text and "下载" in text):
        state["collected"] = state.get("collected", 0) + 1
        pct = 0.22 + 0.58 * min(state["collected"] / max(require_num, 1), 1.0)
        state["last_pct"] = pct
        return pct, f"已处理 {state['collected']}/{require_num} 条作品…"

    if "Excel 导出完成" in text or "用户 Excel 导出完成" in text:
        m = re.search(r"共 (\d+) 条", text)
        detail = f"（{m.group(1)} 条）" if m else ""
        state["last_pct"] = 0.94
        return 0.94, f"Excel 写入完成{detail}…"

    if "SQLite 入库完成" in text or "JSONL 导出完成" in text:
        state["last_pct"] = 0.90
        return 0.90, "数据持久化中…"

    if "Spider closed" in text or "finish_reason" in text and "finished" in text:
        state["last_pct"] = 1.0
        return 1.0, "爬取完成"

    if "ERROR" in text or "爬取失败" in text or "未获取到任何" in text:
        state["error"] = text[:120]
        return state.get("last_pct", 0.1), f"异常：{text[:80]}…"

    return None


def _parse_bulk_line(line: str, state: dict) -> Optional[Tuple[float, str]]:
    """解析 douyin.bulk_crawler / run_douyin_bulk 日志。"""
    text = line.strip()
    if not text:
        return None

    target = int(state.get("bulk_target") or state.get("total") or 1000)
    kws_total = int(state.get("bulk_kws_total") or 12)

    m = re.search(r"作品搜索\s*\[([^\]]+)\]\s*require_num=(\d+)", text)
    if m:
        state["bulk_current_kw"] = m.group(1)
        state["bulk_kw_idx"] = state.get("bulk_kw_idx", 0) + 1
        idx = state["bulk_kw_idx"]
        pct = 0.05 + 0.75 * min(idx / max(kws_total, 1), 1.0)
        state["last_pct"] = pct
        return pct, f"关键词 {idx}/{kws_total}：「{m.group(1)}」采集中…"

    if "跳过已完成关键词" in text:
        state["bulk_kw_idx"] = state.get("bulk_kw_idx", 0) + 1
        return state.get("last_pct", 0.1), text.split("|")[-1].strip()[-80:]

    if "已达 target_total" in text or "停止作品采集" in text:
        state["collected"] = target
        state["last_pct"] = 0.82
        return 0.82, f"作品已达目标 {target} 条，正在搜达人…"

    m = re.search(r"达人搜索\s*\[([^\]]+)\]", text)
    if m:
        state["last_pct"] = max(state.get("last_pct", 0.82), 0.86)
        return state["last_pct"], f"达人搜索：「{m.group(1)}」…"

    if "词间休息" in text:
        return state.get("last_pct", 0.2), "词间休息，降低风控…"

    if "[OK]" in text and "作品" in text:
        m2 = re.search(r"作品\s*(\d+)\s*条", text)
        if m2:
            state["collected"] = int(m2.group(1))
        state["last_pct"] = 0.98
        return 0.98, text.strip()[-100:]

    if "数据保存至" in text or "batch_report" in text:
        state["last_pct"] = 0.95
        return 0.95, "正在写入 Excel 与推荐报告…"

    if "verify_check" in text or "同步 Cookie" in text:
        return state.get("last_pct", 0.1), "触发验证，正在同步 Cookie…"

    return None


class TaskProgress:
    """Streamlit 进度条 + 状态文案 + 实时日志面板。"""

    def __init__(
        self,
        container,
        title: str,
        total: int = 30,
        show_log: bool = True,
        log_expanded: bool = True,
        mode: str = "scrapy",
    ):
        self.title = title
        self.total = max(total, 1)
        self.mode = mode
        self.state: dict = {"collected": 0, "last_pct": 0.0, "total": self.total}
        self._lines: List[str] = []
        self._box = container.container()
        with self._box:
            st.markdown(f"**{title}**")
            mc1, mc2, mc3 = st.columns(3)
            self.metric_collected = mc1.empty()
            self.metric_target = mc2.empty()
            self.metric_phase = mc3.empty()
            self._refresh_metrics("准备中…")
            self.bar = st.progress(0, text="准备中…")
            self.caption = st.empty()
            if show_log:
                self.log_expander = st.expander("运行日志（实时）", expanded=log_expanded)
                self._log_area = self.log_expander.empty()
            else:
                self.log_expander = None
                self._log_area = None

    def _refresh_metrics(self, phase: str) -> None:
        c = self.state.get("collected", 0)
        t = self.state.get("bulk_target") or self.total
        self.metric_collected.metric("已采集", c if c else "—")
        self.metric_target.metric("目标", t)
        self.metric_phase.metric("阶段", phase[:12] if phase else "—")

    def on_log_line(self, line: str) -> None:
        self._lines.append(line.rstrip())
        if len(self._lines) > 500:
            self._lines = self._lines[-500:]

        parsed = None
        if self.mode == "bulk":
            parsed = _parse_bulk_line(line, self.state)
        if not parsed:
            parsed = _parse_scrapy_line(line, self.state, self.total)

        if parsed:
            pct, msg = parsed
            self.bar.progress(min(pct, 1.0), text=msg)
            self.caption.caption(msg)
            self._refresh_metrics(msg)

        if self._log_area is not None:
            tail = "\n".join(self._lines[-40:])
            self._log_area.code(tail or "等待日志…", language="text")

    def set_phase(self, pct: float, message: str) -> None:
        pct = min(max(pct, 0.0), 1.0)
        self.state["last_pct"] = pct
        self.bar.progress(pct, text=message)
        self.caption.caption(message)
        self._refresh_metrics(message)

    def finish(self, success: bool, message: str = "") -> None:
        if success:
            self.bar.progress(1.0, text=message or "全部完成")
            self.caption.caption(message or "全部完成")
        else:
            msg = message or self.state.get("error") or "任务失败"
            self.bar.progress(self.state.get("last_pct", 0.0), text=msg)
            self.caption.caption(msg)


def run_subprocess_with_progress(
    cmd: list,
    tracker: TaskProgress,
    mode: str = "scrapy",
) -> Tuple[int, str]:
    """通用流式子进程，逐行更新 tracker。"""
    tracker.mode = mode
    tracker.set_phase(0.03, "启动子进程…")

    proc = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        env=_base_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )

    output_lines: List[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        output_lines.append(line)
        tracker.on_log_line(line)

    proc.wait()
    output = "".join(output_lines)
    if proc.returncode == 0:
        tracker.set_phase(0.98, "任务结束…")
    return proc.returncode, output


def run_scrapy_crawl_with_progress(
    spider: str,
    args: dict,
    tracker: TaskProgress,
) -> Tuple[int, str]:
    """流式运行 Scrapy，逐行更新 tracker。"""
    cmd = [sys.executable, str(PROJECT_ROOT / "run_scrapy.py"), "crawl", spider]
    for key, value in args.items():
        if value is None or value == "":
            continue
        cmd.extend(["-a", f"{key}={value}"])

    tracker.set_phase(0.03, f"启动爬虫 `{spider}`…")
    return run_subprocess_with_progress(cmd, tracker, mode="scrapy")


def run_analysis_steps(
    container,
    title: str,
    steps: List[Tuple[str, Callable]],
) -> object:
    """
    分步执行分析函数并更新进度。
    steps: [(步骤名, callable), ...]，最后一个 callable 的返回值会被返回。
    """
    result = None
    with container.container():
        st.markdown(f"**{title}**")
        bar = st.progress(0, text="准备分析…")
        status = st.empty()
        n = len(steps)
        for i, (label, fn) in enumerate(steps):
            status.markdown(f"步骤 {i + 1}/{n}：{label}")
            bar.progress(i / n, text=label)
            result = fn()
        bar.progress(1.0, text="分析完成")
        status.markdown("分析完成")
    return result
