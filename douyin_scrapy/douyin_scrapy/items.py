import scrapy


class WorkItem(scrapy.Item):
    work_info = scrapy.Field()


class CommentItem(scrapy.Item):
    comment_info = scrapy.Field()


class UserItem(scrapy.Item):
    user_info = scrapy.Field()


class SocialUserItem(scrapy.Item):
    """粉丝/关注列表中的用户"""
    user_info = scrapy.Field()
    relation_type = scrapy.Field()  # follower | following
    source_user_url = scrapy.Field()


class LiveItem(scrapy.Item):
    live_info = scrapy.Field()
