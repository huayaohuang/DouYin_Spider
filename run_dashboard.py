#!/usr/bin/env python
"""启动可视化演示台: python run_dashboard.py"""
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
app = PROJECT_ROOT / "dashboard" / "app.py"

subprocess.run(
    [sys.executable, "-m", "streamlit", "run", str(app), "--server.headless", "true"],
    cwd=str(PROJECT_ROOT),
)
