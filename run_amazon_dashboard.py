#!/usr/bin/env python
"""启动 Amazon 独立控制台（默认端口 8502，可与抖音 Dashboard 8501 同时运行）。"""
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
app = PROJECT_ROOT / "dashboard" / "amazon_app.py"
port = "8502"
if len(sys.argv) > 1:
    port = sys.argv[1]

print(f"Amazon Intelligence → http://localhost:{port}")
print("按 Ctrl+C 可正常停止服务\n")
try:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(app),
            "--server.headless",
            "true",
            "--server.port",
            port,
        ],
        cwd=str(PROJECT_ROOT),
    )
except KeyboardInterrupt:
    print("\nAmazon Dashboard 已停止")
