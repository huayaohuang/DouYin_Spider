import json
import os
import re
import time
import openpyxl
import requests
from loguru import logger
from retry import retry

from utils.console_utf8 import configure_utf8_stdio

configure_utf8_stdio()


def _request_proxies():
    """媒体下载代理：默认直连 CDN；设置 DY_USE_PROXY=1 时使用 HTTP_PROXY。"""
    if os.getenv("DY_USE_PROXY", "").lower() not in ("1", "true", "yes"):
        return {"http": None, "https": None}
    proxy = (
        os.getenv("HTTPS_PROXY")
        or os.getenv("https_proxy")
        or os.getenv("HTTP_PROXY")
        or os.getenv("http_proxy")
    )
    if not proxy:
        return {"http": None, "https": None}
    return {"http": proxy, "https": proxy}


def norm_str(str):
    new_str = re.sub(r'[\\/:*?"<>| ]+', "", str).replace('\n', '').replace('\r', '')
    return new_str

def norm_text(text):
    ILLEGAL_CHARACTERS_RE = re.compile(r'[\000-\010]|[\013-\014]|[\016-\037]')
    text = ILLEGAL_CHARACTERS_RE.sub(r'', text)
    return text


def timestamp_to_str(timestamp):
    time_local = time.localtime(timestamp / 1000)
    dt = time.strftime("%Y-%m-%d %H:%M:%S", time_local)
    return dt



def _url_from_media(obj):
    if not isinstance(obj, dict):
        return ''
    url_list = obj.get('url_list') or []
    return url_list[0] if url_list else ''


def _extract_image_urls(images):
    urls = []
    if not isinstance(images, list):
        return urls
    for img in images:
        if isinstance(img, str) and img:
            urls.append(img)
        elif isinstance(img, dict):
            url = _url_from_media(img)
            if not url:
                download_list = img.get('download_url_list') or []
                url = download_list[0] if download_list else ''
            if url:
                urls.append(url)
    return urls


def _work_title_from_aweme(data: dict) -> str:
    """浏览器搜索拦截的作品可能无 desc，仅有 preview_title 等字段。"""
    for key in ("desc", "preview_title", "title"):
        val = data.get(key)
        if val and str(val).strip():
            return str(val).strip()
    share = data.get("share_info") or {}
    if isinstance(share, dict):
        for key in ("share_title", "share_desc"):
            val = share.get(key)
            if val and str(val).strip():
                return str(val).strip()
    return ""


def handle_work_info(data):
    author = data.get("author") or {}
    sec_uid = author.get("sec_uid", "")
    user_url = f'https://www.douyin.com/user/{sec_uid}' if sec_uid else ""
    user_desc = author.get('signature', '未知')
    following_count = author.get('following_count', '未知')
    follower_count = author.get('follower_count', '未知')
    total_favorited = author.get('total_favorited', '未知')
    aweme_count = author.get('aweme_count', '未知')
    user_id = author.get('unique_id', '未知')
    user_age = author.get('user_age', '未知')
    gender = author.get('gender', '未知')
    if gender == 1:
        gender = '男'
    elif gender == 0:
        gender = '女'
    else:
        gender = '未知'
    try:
        ip_location = data['user']['ip_location']
    except:
        ip_location = '未知'
    aweme_id = data.get('aweme_id', '')
    nickname = author.get('nickname', '未知')
    author_avatar = _url_from_media(author.get('avatar_thumb', {}))

    video = data.get('video') or {}
    video_cover = _url_from_media(video.get('cover')) or _url_from_media(video.get('origin_cover'))
    video_addr = _url_from_media(video.get('play_addr'))

    image_urls = _extract_image_urls(data.get('images'))
    if not video_cover and image_urls:
        video_cover = image_urls[0]

    title = _work_title_from_aweme(data)
    desc = title
    stats = data.get('statistics') or {}
    admire_count = stats.get('admire_count', 0)
    digg_count = stats.get('digg_count', 0)
    commnet_count = stats.get('comment_count', 0)
    collect_count = stats.get('collect_count', 0)
    share_count = stats.get('share_count', 0)
    create_time = data.get('create_time', 0)

    text_extra = data['text_extra'] if 'text_extra' in data else []
    text_extra = text_extra if text_extra else []
    topics = []
    for item in text_extra:
        hashtag_name = item['hashtag_name'] if 'hashtag_name' in item else ''
        if hashtag_name:
            topics.append(hashtag_name)

    work_type = '未知'
    aweme_type = data.get('aweme_type')
    if aweme_type == 68 or (image_urls and not video_addr):
        work_type = '图集'
    elif aweme_type == 0 or video_addr:
        work_type = '视频'

    return {
        'work_id': aweme_id,
        'work_url': f'https://www.douyin.com/video/{aweme_id}',
        'work_type': work_type,
        'title': title,
        'desc': desc,
        'admire_count': admire_count,
        'digg_count': digg_count,
        'comment_count': commnet_count,
        'collect_count': collect_count,
        'share_count': share_count,
        'video_addr': video_addr,
        'images': image_urls,
        'topics': topics,
        'create_time': create_time,
        'video_cover': video_cover,
        'user_url': user_url,
        'user_id': user_id,
        'nickname': nickname,
        'author_avatar': author_avatar,
        'user_desc': user_desc,
        'following_count': following_count,
        'follower_count': follower_count,
        'total_favorited': total_favorited,
        'aweme_count': aweme_count,
        'user_age': user_age,
        'gender': gender,
        'ip_location': ip_location
    }


def save_to_xlsx(datas, file_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    headers = ['作品id', '作品url', '作品类型', '作品标题', '描述', 'admire数量', '点赞数量', '评论数量', '收藏数量', '分享数量', '视频地址url', '图片地址url列表', '标签', '上传时间', '视频封面url', '用户主页url', '用户id', '昵称', '头像url', '用户描述', '关注数量', '粉丝数量', '作品被赞和收藏数量', '作品数量', '用户年龄', '性别', 'ip归属地']
    ws.append(headers)
    for data in datas:
        data = {k: norm_text(str(v)) for k, v in data.items()}
        ws.append(list(data.values()))
    wb.save(file_path)
    logger.info(f'数据保存至 {file_path}')


def handle_comment_info(comment, work_info=None, is_reply=False, parent_comment_id=''):
    user = comment.get('user') or {}
    work_info = work_info or {}
    create_time = comment.get('create_time')
    return {
        'work_id': comment.get('aweme_id') or work_info.get('work_id', ''),
        'work_url': work_info.get('work_url', ''),
        'work_title': work_info.get('title', ''),
        'comment_id': comment.get('cid', ''),
        'parent_comment_id': parent_comment_id,
        'is_reply': '是' if is_reply else '否',
        'content': comment.get('text', ''),
        'digg_count': comment.get('digg_count', 0),
        'reply_count': comment.get('reply_comment_total', 0),
        'create_time': timestamp_to_str(create_time) if create_time else '',
        'user_id': user.get('unique_id') or user.get('uid', ''),
        'nickname': user.get('nickname', ''),
        'sec_uid': user.get('sec_uid', ''),
        'ip_location': comment.get('ip_label', '') or user.get('ip_location', ''),
    }


def handle_live_info(item: dict) -> dict:
    """解析直播搜索 API 条目。"""
    lives = item.get("lives") or item.get("live") or item
    author = lives.get("author") or {}
    if not author and isinstance(lives.get("owner"), dict):
        author = lives["owner"]
    room_id = str(
        lives.get("room_id")
        or lives.get("web_rid")
        or lives.get("id_str")
        or lives.get("id")
        or ""
    )
    title = lives.get("title") or lives.get("room_title") or item.get("title") or ""
    user_count = lives.get("user_count") or lives.get("viewer_count") or 0
    cover = ""
    cover_obj = lives.get("cover") or lives.get("room_cover") or {}
    if isinstance(cover_obj, dict):
        urls = cover_obj.get("url_list") or []
        cover = urls[0] if urls else ""
    sec_uid = author.get("sec_uid") or ""
    nickname = author.get("nickname") or ""
    live_url = f"https://live.douyin.com/{room_id}" if room_id else ""
    return {
        "room_id": room_id,
        "title": norm_text(str(title)),
        "user_count": user_count,
        "nickname": nickname,
        "sec_uid": sec_uid,
        "uid": author.get("uid") or author.get("id") or "",
        "cover_url": cover,
        "live_url": live_url,
        "search_keyword": item.get("_search_keyword", ""),
    }


def save_lives_to_xlsx(datas, file_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    headers = [
        "直播间ID", "标题", "在线人数", "主播昵称", "sec_uid", "uid",
        "直播链接", "封面", "搜索关键词",
    ]
    ws.append(headers)
    for data in datas:
        ws.append([
            data.get("room_id", ""),
            data.get("title", ""),
            data.get("user_count", 0),
            data.get("nickname", ""),
            data.get("sec_uid", ""),
            data.get("uid", ""),
            data.get("live_url", ""),
            data.get("cover_url", ""),
            data.get("search_keyword", ""),
        ])
    wb.save(file_path)
    logger.info(f"直播数据保存至 {file_path}")


def save_comments_to_xlsx(datas, file_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    headers = [
        '作品id', '作品url', '作品标题', '评论id', '父评论id', '是否回复',
        '评论内容', '点赞数', '回复数', '评论时间', '用户id', '昵称', 'sec_uid', 'ip归属地',
    ]
    ws.append(headers)
    for data in datas:
        row = [
            data.get('work_id', ''),
            data.get('work_url', ''),
            data.get('work_title', ''),
            data.get('comment_id', ''),
            data.get('parent_comment_id', ''),
            data.get('is_reply', ''),
            norm_text(str(data.get('content', ''))),
            data.get('digg_count', 0),
            data.get('reply_count', 0),
            data.get('create_time', ''),
            data.get('user_id', ''),
            data.get('nickname', ''),
            data.get('sec_uid', ''),
            data.get('ip_location', ''),
        ]
        ws.append(row)
    wb.save(file_path)
    logger.info(f'评论数据保存至 {file_path}')

def download_media(path, name, url, type):
    if type == 'image':
        content = requests.get(url, proxies=_request_proxies(), timeout=30).content
        with open(path + '/' + name + '.jpg', mode="wb") as f:
            f.write(content)
    elif type == 'video':
        res = requests.get(url, stream=True, proxies=_request_proxies(), timeout=60)
        size = 0
        chunk_size = 1024 * 1024
        with open(path + '/' + name + '.mp4', mode="wb") as f:
            for data in res.iter_content(chunk_size=chunk_size):
                f.write(data)
                size += len(data)


def save_wrok_detail(work, path):
    with open(f'{path}/detail.txt', mode="w", encoding="utf-8") as f:
        # 逐行输出到txt里
        f.write(f"作品id: {work['work_id']}\n")
        f.write(f"作品url: {work['work_url']}\n")
        f.write(f"作品类型: {work['work_type']}\n")
        f.write(f"作品标题: {work['title']}\n")
        f.write(f"描述: {work['desc']}\n")
        f.write(f"admire数量: {work['admire_count']}\n")
        f.write(f"点赞数量: {work['digg_count']}\n")
        f.write(f"评论数量: {work['comment_count']}\n")
        f.write(f"收藏数量: {work['collect_count']}\n")
        f.write(f"分享数量: {work['share_count']}\n")
        f.write(f"视频地址url: {work['video_addr']}\n")
        f.write(f"图片地址url列表: {', '.join(work['images'])}\n")
        f.write(f"标签: {', '.join(work['topics'])}\n")
        f.write(f"上传时间: {timestamp_to_str(work['create_time'])}\n")
        f.write(f"视频封面url: {work['video_cover']}\n")
        f.write(f"用户主页url: {work['user_url']}\n")
        f.write(f"用户id: {work['user_id']}\n")
        f.write(f"昵称: {work['nickname']}\n")
        f.write(f"头像url: {work['author_avatar']}\n")
        f.write(f"用户描述: {work['user_desc']}\n")
        f.write(f"关注数量: {work['following_count']}\n")
        f.write(f"粉丝数量: {work['follower_count']}\n")
        f.write(f"作品被赞和收藏数量: {work['total_favorited']}\n")
        f.write(f"作品数量: {work['aweme_count']}\n")
        f.write(f"用户年龄: {work['user_age']}\n")
        f.write(f"用户性别: {work['gender']}\n")
        f.write(f"ip归属地: {work['ip_location']}\n")


@retry(tries=3, delay=1)
def download_work(work_info, path, save_choice):
    work_id = work_info['work_id']
    user_id = work_info['user_id']
    title = work_info['title']
    title = norm_str(title)[:40]
    nickname = work_info['nickname']
    nickname = norm_str(nickname)[:20]
    if title.strip() == '':
        title = f'无标题'
    save_path = f'{path}/{nickname}_{user_id}/{title}_{work_id}'
    check_and_create_path(save_path)
    with open(f'{save_path}/info.json', mode='w', encoding='utf-8') as f:
        f.write(json.dumps(work_info) + '\n')
    work_type = work_info['work_type']
    save_wrok_detail(work_info, save_path)
    if work_type == '图集' and save_choice in ['media', 'media-image', 'all']:
        for img_index, img_url in enumerate(work_info['images']):
            if img_url:
                download_media(save_path, f'image_{img_index}', img_url, 'image')
    elif work_type == '视频' and save_choice in ['media', 'media-video', 'all']:
        if work_info.get('video_cover'):
            download_media(save_path, 'cover', work_info['video_cover'], 'image')
        if work_info.get('video_addr'):
            download_media(save_path, 'video', work_info['video_addr'], 'video')
    logger.info("作品 {} 下载完成，保存路径: {}", work_id, save_path)
    return save_path


def _normalize_user_dict(data):
    if not isinstance(data, dict):
        return {}
    if "user_info" in data:
        return data["user_info"]
    if "user" in data:
        return data["user"]
    return data


def handle_user_info(data):
    user = _normalize_user_dict(data)
    sec_uid = user.get("sec_uid", "")
    gender = user.get("gender", -1)
    if gender == 1:
        gender_text = "男"
    elif gender == 0:
        gender_text = "女"
    else:
        gender_text = "未知"
    avatar = _url_from_media(user.get("avatar_thumb", {})) or _url_from_media(
        user.get("avatar_larger", {})
    )
    return {
        "uid": user.get("uid", ""),
        "user_id": user.get("unique_id") or user.get("short_id") or user.get("uid", ""),
        "sec_uid": sec_uid,
        "user_url": f"https://www.douyin.com/user/{sec_uid}" if sec_uid else "",
        "nickname": user.get("nickname", ""),
        "signature": user.get("signature", ""),
        "avatar_url": avatar,
        "follower_count": user.get("follower_count", 0),
        "following_count": user.get("following_count", 0),
        "total_favorited": user.get("total_favorited", 0),
        "aweme_count": user.get("aweme_count", 0),
        "gender": gender_text,
        "ip_location": user.get("ip_location", ""),
        "is_verified": user.get("custom_verify", "") or user.get("enterprise_verify_reason", ""),
    }


def save_users_to_xlsx(datas, file_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    headers = [
        "uid", "抖音号", "sec_uid", "主页url", "昵称", "签名", "头像url",
        "粉丝数", "关注数", "获赞数", "作品数", "性别", "ip归属地", "认证信息",
    ]
    ws.append(headers)
    for data in datas:
        ws.append([
            data.get("uid", ""),
            data.get("user_id", ""),
            data.get("sec_uid", ""),
            data.get("user_url", ""),
            norm_text(str(data.get("nickname", ""))),
            norm_text(str(data.get("signature", ""))),
            data.get("avatar_url", ""),
            data.get("follower_count", 0),
            data.get("following_count", 0),
            data.get("total_favorited", 0),
            data.get("aweme_count", 0),
            data.get("gender", ""),
            data.get("ip_location", ""),
            norm_text(str(data.get("is_verified", ""))),
        ])
    wb.save(file_path)
    logger.info(f"用户数据保存至 {file_path}")


def save_social_users_to_xlsx(datas, file_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    headers = [
        "关系类型", "来源用户url", "uid", "抖音号", "sec_uid", "主页url", "昵称",
        "签名", "粉丝数", "关注数", "获赞数", "作品数", "性别", "ip归属地",
    ]
    ws.append(headers)
    for data in datas:
        user = data.get("user_info") or data
        ws.append([
            data.get("relation_type", user.get("relation_type", "")),
            data.get("source_user_url", user.get("source_user_url", "")),
            user.get("uid", ""),
            user.get("user_id", ""),
            user.get("sec_uid", ""),
            user.get("user_url", ""),
            norm_text(str(user.get("nickname", ""))),
            norm_text(str(user.get("signature", ""))),
            user.get("follower_count", 0),
            user.get("following_count", 0),
            user.get("total_favorited", 0),
            user.get("aweme_count", 0),
            user.get("gender", ""),
            user.get("ip_location", ""),
        ])
    wb.save(file_path)
    logger.info(f"社交关系数据保存至 {file_path}")


def check_and_create_path(path):
    if not os.path.exists(path):
        os.makedirs(path)
