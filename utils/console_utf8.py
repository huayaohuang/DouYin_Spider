# -*- coding: utf-8 -*-
"""控制台 UTF-8：修复 Windows 下 loguru / print / Scrapy 中文乱码。"""
from __future__ import annotations

import os
import sys
from typing import MutableMapping, Optional


def configure_utf8_stdio(*, force: bool = False) -> None:
    """将 stdout/stderr 设为 UTF-8，并在 Windows 上尝试切换控制台代码页为 65001。"""
    if os.environ.get("DOUYIN_UTF8_CONFIGURED") == "1" and not force:
        return
    os.environ["DOUYIN_UTF8_CONFIGURED"] = "1"
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None:
            continue
        enc = (getattr(stream, "encoding", None) or "").lower()
        if not force and enc in ("utf-8", "utf8", "cp65001"):
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass


def patch_subprocess_env(env: Optional[MutableMapping[str, str]] = None) -> dict:
    """子进程环境：保证 Python 子进程 stdin/stdout 使用 UTF-8。"""
    import os as _os

    patched = dict(env if env is not None else _os.environ)
    patched.setdefault("PYTHONIOENCODING", "utf-8")
    patched.setdefault("PYTHONUTF8", "1")
    return patched
