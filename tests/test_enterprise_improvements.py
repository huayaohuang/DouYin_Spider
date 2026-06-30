"""企业化改进模块测试。"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "douyin_scrapy"))

from analysis.quality import check_users_df, check_works_df
from douyin_scrapy.crawl_config import build_custom_settings, get_preset_settings


def test_safe_preset_slower_than_benchmark():
    safe = get_preset_settings("safe")
    bench = get_preset_settings("benchmark")
    assert safe["DOWNLOAD_DELAY"] >= bench["DOWNLOAD_DELAY"]


def test_build_custom_settings_save_choice():
    s = build_custom_settings(save_choice="excel", crawl_mode="safe")
    assert s["DOUYIN_SAVE_CHOICE"] == "excel"
    assert s["DOWNLOAD_DELAY"] >= 2


def test_quality_detects_bad_hour():
    df = pd.DataFrame({
        "digg_count": [100, 200],
        "title": ["a", "b"],
        "publish_hour": [0, 0],
        "topics_list": [[], []],
        "create_time": pd.to_datetime(["2024-01-01", "2024-01-02"]),
    })
    q = check_works_df(df)
    assert not q["ok"]
    assert any("0 点" in i for i in q["issues"])


def test_quality_users_zero_favorited():
    df = pd.DataFrame({"follower_count": [1000], "total_favorited": [0]})
    q = check_users_df(df)
    assert q["score"] < 100
