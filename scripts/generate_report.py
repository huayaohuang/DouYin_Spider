#!/usr/bin/env python
"""竞品监控周报入口。

示例:
  python scripts/generate_report.py --excel datas/excel_datas/陈瑶.xlsx
  python scripts/generate_report.py --track 陈瑶 --days 30
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from analysis.report import main

if __name__ == "__main__":
    main()
