# -*- coding: utf-8 -*-
"""通过 API 拉取达人列表并导出 Excel（补全获赞数等字段）。"""
import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

from builder.auth import DouyinAuth
from dy_apis.douyin_api import DouyinAPI
from utils.data_util import handle_user_info, save_users_to_xlsx

EXCEL_DIR = PROJECT_ROOT / "datas" / "excel_datas"


def fetch_kol(query: str, num: int = 20, excel_name: str = "") -> Path:
    load_dotenv(PROJECT_ROOT / ".env")
    auth = DouyinAuth()
    auth.perepare_auth(os.getenv("DY_COOKIES", ""), "", "")

    raw_list = DouyinAPI.search_some_user(auth, query, num)
    users = [handle_user_info(item) for item in raw_list if item.get("user_info") or item.get("sec_uid")]

    name = excel_name or f"users_{query}"
    out = EXCEL_DIR / f"{name}.xlsx"
    EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    save_users_to_xlsx(users, str(out))
    print(f"已保存 {len(users)} 位达人 -> {out}")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("query", nargs="?", default="美食博主")
    parser.add_argument("-n", "--num", type=int, default=20)
    parser.add_argument("--excel-name", default="")
    args = parser.parse_args()
    fetch_kol(args.query, args.num, args.excel_name)
