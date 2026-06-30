import json
import os
from datetime import datetime

from loguru import logger
from scrapy.exceptions import DropItem

from douyin_scrapy.items import CommentItem, LiveItem, SocialUserItem, UserItem, WorkItem
from utils.data_util import (
    download_work,
    save_comments_to_xlsx,
    save_lives_to_xlsx,
    save_social_users_to_xlsx,
    save_to_xlsx,
    save_users_to_xlsx,
)


class SqlitePipeline:
    """将爬取结果写入 SQLite，供 analysis 模块生成周报。"""

    def __init__(self, db_enabled):
        self.db_enabled = db_enabled
        self.conn = None
        self.track = ""
        self.spider_name = ""

    @classmethod
    def from_crawler(cls, crawler):
        return cls(db_enabled=crawler.settings.getbool("DOUYIN_SQLITE_ENABLED", True))

    def open_spider(self, spider):
        if not self.db_enabled:
            return
        from analysis.db import connect, init_db

        self.track = getattr(spider, "excel_name", "") or spider.name
        self.spider_name = spider.name
        self.conn = connect()
        init_db(self.conn)

    def process_item(self, item, spider):
        if not self.conn:
            return item

        from analysis.db import upsert_author, upsert_comment, upsert_work

        if isinstance(item, WorkItem):
            upsert_work(self.conn, item["work_info"], self.track, self.spider_name)
        elif isinstance(item, CommentItem):
            upsert_comment(self.conn, item["comment_info"], self.track)
        elif isinstance(item, UserItem):
            upsert_author(self.conn, item["user_info"], self.track)
        elif isinstance(item, SocialUserItem):
            upsert_author(self.conn, item["user_info"], self.track)

        return item

    def close_spider(self, spider):
        if self.conn:
            self.conn.commit()
            self.conn.close()
            logger.info("SQLite 入库完成: track={}", self.track)


class DedupPipeline:
    """按作品 ID 去重，避免分页或重复请求产生脏数据。"""

    def __init__(self):
        self.seen_work_ids = set()

    def process_item(self, item, spider):
        if isinstance(item, WorkItem):
            work_id = item["work_info"].get("work_id")
            if work_id in self.seen_work_ids:
                raise DropItem(f"重复作品: {work_id}")
            self.seen_work_ids.add(work_id)
        return item


class WorkSavePipeline:
    def __init__(self, media_base_path, save_choice):
        self.media_base_path = media_base_path
        self.save_choice = save_choice

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            media_base_path=crawler.settings.get("MEDIA_BASE_PATH"),
            save_choice=crawler.settings.get("DOUYIN_SAVE_CHOICE", "all"),
        )

    def open_spider(self, spider):
        os.makedirs(self.media_base_path, exist_ok=True)

    def process_item(self, item, spider):
        if not isinstance(item, WorkItem):
            return item

        work_info = item["work_info"]
        if self.save_choice in ("all", "media", "media-video", "media-image"):
            try:
                download_work(work_info, self.media_base_path, self.save_choice)
            except Exception as exc:
                logger.error(
                    "作品 {} 媒体下载失败: {}",
                    work_info.get("work_id"),
                    exc,
                )
                try:
                    from utils.crawl_issue_log import log_crawl_issue

                    log_crawl_issue(
                        "douyin",
                        spider.name,
                        "warn",
                        "download_fail",
                        str(work_info.get("work_id")),
                        error=str(exc)[:120],
                    )
                except Exception:
                    pass
        return item


class ExcelExportPipeline:
    def __init__(self, excel_base_path, save_choice, excel_name):
        self.excel_base_path = excel_base_path
        self.save_choice = save_choice
        self.excel_name = excel_name
        self.works = []

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            excel_base_path=crawler.settings.get("EXCEL_BASE_PATH"),
            save_choice=crawler.settings.get("DOUYIN_SAVE_CHOICE", "all"),
            excel_name=crawler.settings.get("DOUYIN_EXCEL_NAME", ""),
        )

    def open_spider(self, spider):
        os.makedirs(self.excel_base_path, exist_ok=True)
        if not self.excel_name:
            self.excel_name = getattr(spider, "excel_name", "") or spider.name

    def process_item(self, item, spider):
        if isinstance(item, WorkItem):
            self.works.append(item["work_info"])
        return item

    def close_spider(self, spider):
        if self.save_choice not in ("all", "excel"):
            return
        if not self.works:
            logger.warning("未采集到任何作品，跳过 Excel 导出")
            return

        works = self.works
        if getattr(spider, "sort_by_likes", False):
            works = sorted(
                works,
                key=lambda w: int(w.get("digg_count") or 0),
                reverse=True,
            )
            logger.info("已按点赞数降序排列作品")

        file_path = os.path.abspath(
            os.path.join(self.excel_base_path, f"{self.excel_name}.xlsx")
        )
        try:
            save_to_xlsx(works, file_path)
            logger.info(f"Excel 导出完成: {file_path}, 共 {len(works)} 条")
        except Exception as exc:
            logger.error("Excel 导出失败: {}", exc)


class CommentExportPipeline:
    def __init__(self, excel_base_path, save_choice, excel_name):
        self.excel_base_path = excel_base_path
        self.save_choice = save_choice
        self.excel_name = excel_name
        self.comments = []

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            excel_base_path=crawler.settings.get("EXCEL_BASE_PATH"),
            save_choice=crawler.settings.get("DOUYIN_SAVE_CHOICE", "all"),
            excel_name=crawler.settings.get("DOUYIN_EXCEL_NAME", ""),
        )

    def open_spider(self, spider):
        os.makedirs(self.excel_base_path, exist_ok=True)
        if not self.excel_name:
            self.excel_name = getattr(spider, "excel_name", "") or spider.name

    def process_item(self, item, spider):
        if isinstance(item, CommentItem):
            self.comments.append(item["comment_info"])
        return item

    def close_spider(self, spider):
        if self.save_choice not in ("all", "excel"):
            return
        if not self.comments:
            return
        file_path = os.path.abspath(
            os.path.join(self.excel_base_path, f"{self.excel_name}_comments.xlsx")
        )
        try:
            save_comments_to_xlsx(self.comments, file_path)
            logger.info(
                "评论 Excel 导出完成: {}, 共 {} 条",
                file_path,
                len(self.comments),
            )
        except Exception as exc:
            logger.error("评论 Excel 导出失败: {}", exc)


class UserExcelPipeline:
    def __init__(self, excel_base_path, save_choice, excel_name):
        self.excel_base_path = excel_base_path
        self.save_choice = save_choice
        self.excel_name = excel_name
        self.users = []

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            excel_base_path=crawler.settings.get("EXCEL_BASE_PATH"),
            save_choice=crawler.settings.get("DOUYIN_SAVE_CHOICE", "all"),
            excel_name=crawler.settings.get("DOUYIN_EXCEL_NAME", ""),
        )

    def open_spider(self, spider):
        os.makedirs(self.excel_base_path, exist_ok=True)
        if not self.excel_name:
            self.excel_name = getattr(spider, "excel_name", "") or spider.name

    def process_item(self, item, spider):
        if isinstance(item, UserItem):
            self.users.append(item["user_info"])
        return item

    def close_spider(self, spider):
        if self.save_choice not in ("all", "excel"):
            return
        if not self.users:
            return
        file_path = os.path.abspath(
            os.path.join(self.excel_base_path, f"{self.excel_name}.xlsx")
        )
        try:
            save_users_to_xlsx(self.users, file_path)
            logger.info("用户 Excel 导出完成: {}, 共 {} 条", file_path, len(self.users))
        except Exception as exc:
            logger.error("用户 Excel 导出失败: {}", exc)


class SocialExcelPipeline:
    def __init__(self, excel_base_path, save_choice, excel_name):
        self.excel_base_path = excel_base_path
        self.save_choice = save_choice
        self.excel_name = excel_name
        self.records = []

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            excel_base_path=crawler.settings.get("EXCEL_BASE_PATH"),
            save_choice=crawler.settings.get("DOUYIN_SAVE_CHOICE", "all"),
            excel_name=crawler.settings.get("DOUYIN_EXCEL_NAME", ""),
        )

    def open_spider(self, spider):
        os.makedirs(self.excel_base_path, exist_ok=True)
        if not self.excel_name:
            self.excel_name = getattr(spider, "excel_name", "") or spider.name

    def process_item(self, item, spider):
        if isinstance(item, SocialUserItem):
            self.records.append(
                {
                    "relation_type": item["relation_type"],
                    "source_user_url": item["source_user_url"],
                    "user_info": item["user_info"],
                }
            )
        return item

    def close_spider(self, spider):
        if self.save_choice not in ("all", "excel"):
            return
        if not self.records:
            return
        file_path = os.path.abspath(
            os.path.join(self.excel_base_path, f"{self.excel_name}.xlsx")
        )
        try:
            save_social_users_to_xlsx(self.records, file_path)
            logger.info(
                "社交关系 Excel 导出完成: {}, 共 {} 条",
                file_path,
                len(self.records),
            )
        except Exception as exc:
            logger.error("社交关系 Excel 导出失败: {}", exc)


class LiveExcelPipeline:
    def __init__(self, excel_base_path, save_choice, excel_name):
        self.excel_base_path = excel_base_path
        self.save_choice = save_choice
        self.excel_name = excel_name
        self.lives = []

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            excel_base_path=crawler.settings.get("EXCEL_BASE_PATH"),
            save_choice=crawler.settings.get("DOUYIN_SAVE_CHOICE", "all"),
            excel_name=crawler.settings.get("DOUYIN_EXCEL_NAME", ""),
        )

    def open_spider(self, spider):
        os.makedirs(self.excel_base_path, exist_ok=True)
        if not self.excel_name:
            self.excel_name = getattr(spider, "excel_name", "") or spider.name

    def process_item(self, item, spider):
        if isinstance(item, LiveItem):
            self.lives.append(item["live_info"])
        return item

    def close_spider(self, spider):
        if self.save_choice not in ("all", "excel"):
            return
        if not self.lives:
            return
        file_path = os.path.abspath(
            os.path.join(self.excel_base_path, f"{self.excel_name}.xlsx")
        )
        try:
            save_lives_to_xlsx(self.lives, file_path)
            logger.info("直播 Excel 导出完成: {}, 共 {} 条", file_path, len(self.lives))
        except Exception as exc:
            logger.error("直播 Excel 导出失败: {}", exc)


class JsonLinesPipeline:
    """将所有 Item 写入 JSON Lines，便于下游 ETL / 入库。"""

    def __init__(self, json_base_path, save_choice, enabled):
        self.json_base_path = json_base_path
        self.save_choice = save_choice
        self.enabled = enabled
        self.file_handle = None
        self.file_path = ""
        self.count = 0

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            json_base_path=crawler.settings.get("JSON_BASE_PATH"),
            save_choice=crawler.settings.get("DOUYIN_SAVE_CHOICE", "all"),
            enabled=crawler.settings.getbool("DOUYIN_JSONL_ENABLED", True),
        )

    def open_spider(self, spider):
        if not self.enabled or self.save_choice == "media":
            return
        os.makedirs(self.json_base_path, exist_ok=True)
        excel_name = getattr(spider, "excel_name", "") or spider.name
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.file_path = os.path.join(
            self.json_base_path, f"{excel_name}_{stamp}.jsonl"
        )
        self.file_handle = open(self.file_path, "w", encoding="utf-8")

    def process_item(self, item, spider):
        if not self.file_handle:
            return item

        record = {"item_type": type(item).__name__, "spider": spider.name}
        record.update(dict(item))
        self.file_handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.count += 1
        return item

    def close_spider(self, spider):
        if self.file_handle:
            self.file_handle.close()
            logger.info("JSONL 导出完成: {}, 共 {} 条", self.file_path, self.count)
