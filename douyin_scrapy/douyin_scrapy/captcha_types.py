"""抖音人机验证题型常量与用户提示。"""
from __future__ import annotations

CAPTCHA_SLIDE = "slide"
CAPTCHA_ROTATE = "rotate"
CAPTCHA_CLICK = "click"
CAPTCHA_3D = "3d"
CAPTCHA_SMS = "sms"
CAPTCHA_LOGIN = "login"
CAPTCHA_UNKNOWN = "unknown"

ALL_CAPTCHA_TYPES = (
    CAPTCHA_SLIDE,
    CAPTCHA_ROTATE,
    CAPTCHA_CLICK,
    CAPTCHA_3D,
    CAPTCHA_SMS,
    CAPTCHA_LOGIN,
    CAPTCHA_UNKNOWN,
)

ROTATE_KEYWORDS = (
    "旋转",
    "轮盘",
    "拖动旋转",
    "旋转至",
    "转至正确",
    "rotate",
    "rotation",
)
SLIDE_KEYWORDS = (
    "滑动",
    "滑块",
    "拖动滑块",
    "slide",
    "向右滑动",
    "拼图",
    "缺口",
)
CLICK_KEYWORDS = (
    "点选",
    "依次点击",
    "点击图中",
    "click",
    "请点击",
)
THREE_D_KEYWORDS = ("3d", "3D", "物体", "空间验证")
SMS_KEYWORDS = ("短信验证", "验证码已发送", "输入验证码", "获取验证码")

CAPTCHA_USER_HINTS = {
    CAPTCHA_SLIDE: "拖动滑块，将拼图块移至缺口位置",
    CAPTCHA_ROTATE: "拖动滑块，使内外圈图片对齐",
    CAPTCHA_CLICK: "按提示顺序点击图中文字或物体",
    CAPTCHA_3D: "按提示点击 3D 场景中的物体（需人工）",
    CAPTCHA_SMS: "输入手机短信验证码完成登录",
    CAPTCHA_LOGIN: "扫码或密码登录抖音账号",
    CAPTCHA_UNKNOWN: "按页面提示完成人机验证",
}

CAPTCHA_TYPE_LABELS = {
    CAPTCHA_SLIDE: "滑块拼图",
    CAPTCHA_ROTATE: "旋转轮盘",
    CAPTCHA_CLICK: "点选文字",
    CAPTCHA_3D: "3D 物体",
    CAPTCHA_SMS: "短信验证",
    CAPTCHA_LOGIN: "账号登录",
    CAPTCHA_UNKNOWN: "人机验证",
}

AUTO_ENV_MASTER = "DOUYIN_AUTO_CAPTCHA"
AUTO_ENV_SLIDE = "DOUYIN_AUTO_SLIDE_CAPTCHA"
AUTO_ENV_ROTATE = "DOUYIN_AUTO_ROTATE_CAPTCHA"
