<p align="center">
  <a href="https://github.com/cv-cat/Douyin_Spider" target="_blank" align="center" alt="Go to Douyin_Spider Website">
    <picture>
      <img width="220" src="./author/logo.jpg" alt="Douyin_Spider logo">
    </picture>
  </a>
</p>
<div align="center">
    <a href="https://www.python.org/">
        <img src="https://img.shields.io/badge/python-3.7%2B-blue" alt="Python 3.7+">
    </a>
    <a href="https://nodejs.org/zh-cn/">
        <img src="https://img.shields.io/badge/nodejs-18%2B-blue" alt="NodeJS 18+">
    </a>
</div>

# 🎶DouYin_Spider

**✨ 专业的抖音数据采集与交互解决方案，支持数据爬取、直播间监听、私信收发等功能**

大模型时代，自动化是每个开发者都绕不开的课题。
当你想让 AI Agent 真正落地到抖音——自动处理私信、感知直播间动态、驱动内容互动——第一道墙往往不是模型能力，而是**平台通信能力的缺失**。

本项目做的事很简单：把这道墙拆掉。

**⚠️ 严禁用于发布不良信息、违法内容！本项目仅供学习与技术研究使用，如有侵权请联系作者删除，后果自负。**

## 🌟 功能特性

- ✅ **多维度数据采集**
  - 用户主页信息 / 作品详情
  - 评论区数据（含多级回复）
  - 智能搜索（视频 / 用户 / 直播）
  - 关注 / 粉丝列表
  - 消息通知 / 收藏列表 / 推荐流
- 🎙️ **直播间实时监听**
  - 弹幕消息 / 礼物（含送礼对象）/ 进场 / 关注 / 点赞 / 房间热度
  - 直播间发送弹幕消息
  - 直播间点赞
- 💬 **抖音私信收发**
  - WebSocket 实时接收私信（文本 / 表情包 / 语音 / 图片 / 分享视频）
  - 主动发送私信
  - 创建 / 查询会话列表
- 🤝 **互动操作**
  - 点赞视频
  - 发布评论 / 回复评论
  - 收藏 / 移动 / 取消收藏作品
- 🚀 **高性能架构**
  - 自动重试机制 / 断线重连
- 🔒 **安全稳定**
  - 抖音最新 API 适配
  - 异常处理机制
  - proxy 代理
- 🎨 **便捷管理**
  - 结构化目录存储
  - 格式化输出（JSON / EXCEL / MEDIA）

## 🎨效果图
### 处理后的所有用户
![image](https://github.com/cv-cat/DouYin_Spider/assets/94289429/3f3ff858-c443-4a68-bae6-1d16ef43011d)
### 某个用户所有的视频\图集
![image](https://github.com/cv-cat/DouYin_Spider/assets/94289429/fa6f5e65-7e3c-4abf-b140-cd20c33d3b43)
### 某个视频\图集具体的内容
![image](https://github.com/cv-cat/DouYin_Spider/assets/94289429/16cfc027-6186-4914-bca4-901f886a9b82)
### 某个直播时的具体弹幕发言和礼物数据
![image](https://github.com/cv-cat/DouYin_Spider/assets/94289429/e2cde1f1-6309-44fe-8aa3-bca2821bf30d)
### 保存的excel
![image](https://github.com/user-attachments/assets/5dfd8fb4-7597-4f54-af6a-9ab8ba766b7c)



## 🛠️ 快速开始
### ⛳运行环境
- Python 3.7+
- Node.js 18+

### 🎯安装依赖
```
pip install -r requirements.txt
npm install
```

> Scrapy 爬虫依赖 Node.js 模块生成 `a_bogus` 签名，请确保 `npm install` 成功后再运行 `run_scrapy.py`。

### 🎨配置文件
这里以小红书的cookie获取为例

注意.env文件有两个变量，一个是打开www.douyin.com这个域名获取的，另一个是打开live.douyin.com这个域名获取的，第一个用于爬虫，第二个用于直播间监听

配置文件在项目根目录.env文件中，将下图自己的登录cookie放入其中，cookie获取➡️在浏览器f12打开控制台，点击网络，点击fetch，找一个接口点开
![image](https://github.com/user-attachments/assets/6a7e4ecb-0432-4581-890a-577e0eae463d)

复制cookie到.env文件中（注意！登录抖音后的cookie才是有效的，不登陆没有用）
![image](https://github.com/user-attachments/assets/60291f3f-9b69-423f-8b11-167278d44639)



### 🚀运行项目

**数据爬取（推荐 Scrapy 版本）**

```bash
# 查看可用 Spider
python run_scrapy.py list

# 爬取用户全部作品
python run_scrapy.py crawl user_work -a user_url="https://www.douyin.com/user/MS4wLjAB..."

# 搜索关键词（API 被风控时自动切本机 Chrome；或直接浏览器模式）
python run_scrapy.py crawl search -a query="榴莲" -a require_num=20
python run_scrapy.py crawl search -a query="榴莲" -a require_num=20 -a use_browser=1 -a headless=0

# 同步搜索 Cookie（可选）
python scripts/sync_search_cookie.py --query 美食

# 爬取指定作品链接（多个用英文逗号分隔）
python run_scrapy.py crawl work -a work_urls="https://www.douyin.com/video/123"

# 同时爬取评论（每个作品 comment_num 条一级评论，reply_num 条二级回复）
python run_scrapy.py crawl work -a work_urls="https://www.douyin.com/video/123" -a comment_num=20 -a reply_num=5
python run_scrapy.py crawl search -a query="榴莲" -a require_num=10 -a comment_num=10 -a reply_num=3

# 仅导出 Excel，不下载媒体
python run_scrapy.py crawl search -a query="榴莲" -a require_num=10 -a save_choice=excel

# 按最多点赞搜索（sort_type: 0综合 1最多点赞 2最新发布）
python run_scrapy.py crawl search -a query="榴莲" -a require_num=20 -a sort_type=1
python run_scrapy.py crawl search -a query="榴莲" -a require_num=20 -a sort_by_likes=1

# 搜索用户
python run_scrapy.py crawl user_search -a query="美食博主" -a require_num=20

# 爬取粉丝/关注列表
python run_scrapy.py crawl user_social -a user_url="https://www.douyin.com/user/MS4w..." -a list_type=follower -a require_num=100
python run_scrapy.py crawl user_social -a user_url="https://www.douyin.com/user/MS4w..." -a list_type=following -a require_num=50

# Docker 运行
docker build -t douyin-spider .
docker run --env-file .env douyin-spider crawl search -a query=美食 -a require_num=5

# 单元测试
pip install -r requirements-dev.txt
pytest tests/ -q
```

### 📊 竞品监控周报（数据分析）

```bash
# 从 Excel 生成
python scripts/generate_report.py --excel datas/excel_datas/陈瑶.xlsx

# 品牌对比
python scripts/compare_brands.py 百事可乐 可口可乐
```

### 🖥️ 可视化演示台（免命令行）

```bash
pip install streamlit
python run_dashboard.py
# 或双击 start_dashboard.bat
```

浏览器打开 http://localhost:8501 — 支持数据采集、品牌对比、周报生成、文件下载。

**数据爬取（脚本模式，兼容保留）**

```
python main.py
```

**直播 / 私信（仍使用原模块，未迁移至 Scrapy）**

```
# 直播间监听（弹幕 / 礼物 / 点赞等）
python dy_live/server.py

# 抖音私信实时接收
python dy_apis/douyin_recv_msg.py
```

### 🗝️注意事项
- **数据爬取** 已迁移至 Scrapy（`douyin_scrapy/`），入口为 `run_scrapy.py`；搜索支持 **API + 本机 Chrome 自动回退**；`main.py` 保留作脚本模式兼容
- `dy_apis/douyin_api.py` 仍供直播、私信、互动等模块使用
- `dy_live/server.py` 包含直播间 WebSocket 监听逻辑
- `dy_apis/douyin_recv_msg.py` 包含抖音私信 WebSocket 实时接收逻辑
- Scrapy 参数 `save_choice`: `all`（默认）/ `excel` / `media` / `media-video` / `media-image`
- Scrapy 参数 `comment_num`: 每个作品爬取的一级评论数量，`0` 表示不爬评论（默认）
- Scrapy 参数 `reply_num`: 每条一级评论爬取的二级回复数量，`0` 表示不爬回复（默认）
- 评论导出文件：`datas/excel_datas/{excel_name}_comments.xlsx`
- JSONL 导出：`datas/json_datas/{excel_name}_{时间戳}.jsonl`（所有 Item 类型）
- 代理：设置环境变量 `HTTP_PROXY` / `HTTPS_PROXY` 即可
- `sort_type`：`0` 综合 / `1` 最多点赞 / `2` 最新发布；`sort_by_likes=1` 导出前按点赞数重排

### 📐 Scrapy 架构（面试向）

```
run_scrapy.py
  └── douyin_scrapy/
        ├── spiders/          # search, work, user_work, user_search, user_social
        ├── request_builder.py # 签名请求构造 (a_bogus + msToken)
        ├── middlewares.py    # 代理、风控日志、TLS
        ├── pipelines.py      # 去重 → 媒体 → Excel/JSONL
        ├── browser_search.py # Playwright Chrome 搜索回退
        └── response_util.py  # API 响应分析与 Cookie 校验
```

| Spider | 数据类型 | 典型场景 |
|--------|----------|----------|
| `search` | 作品 | 关键词搜索，支持排序/评论/浏览器回退 |
| `work` | 作品 | 指定 URL 批量爬取 |
| `user_work` | 作品 | 用户主页全部作品 |
| `user_search` | 用户 | 关键词搜用户 |
| `user_social` | 用户关系 | 粉丝/关注列表 |

**反爬策略：** Cookie 登录态 → 请求签名 → 限速/AutoThrottle → msToken 自动刷新 → Cookie 重载 → API 失败切 Chrome → 风控中间件日志提示

**反爬 / 稳定性（可配置）：**

| 机制 | 说明 |
|------|------|
| 请求签名 | Node `a_bogus` + msToken + verifyFp |
| 限速 | DOWNLOAD_DELAY + AutoThrottle + 请求随机抖动 |
| msToken 刷新 | 检测到 2483 等风控时自动刷新 msToken 并重签请求 |
| Cookie 重载 | 刷新 msToken 仍失败时，从 `.env` 重载 DY_COOKIES |
| 浏览器回退 | 搜索 API 失败 → 视频 API → 本机 Chrome |
| 代理 | `HTTP_PROXY` / `HTTPS_PROXY`；媒体下载设 `DY_USE_PROXY=1` |
| 统计 | 爬虫结束时输出风控拦截 / 重试次数 |

**数据分析：** SQLite 自动入库 → `scripts/generate_report.py` 生成竞品监控周报（指标 + 图表 + 运营建议）

**数据管道：** DedupPipeline 去重 → SqlitePipeline 入库 → WorkSavePipeline 媒体下载 → Excel/JSONL 导出


## 🍥日志
   
| 日期       | 说明                                   |
| -------- | ------------------------------------ |
| 23/10/05 | - 项目完成。 |
| 23/10/17 | - 首次提交。 |
| 23/10/18 | - 监听直播间弹幕和礼物。 |
| 23/10/21 | - 新增搜索智能排序和限制时间。 |
| 23/10/21 | - 新增可视化界面到release v1.1.0。 |
| 23/10/25 | - 新增issue提出的输出直播间消息时包括用户等级。 |
| 23/10/28 | - 遇到验证码请手动点击！Fix Some Bugs。 |
| 23/11/11 | - 修复了很多很多大家的bug~~，关于v.dy格式的url正在处理 |
| 23/12/22 | - 修复了直播间监控 |
| 25/06/07 | - 开放所有之前闭源的代码，包括数据爬取和直播间监听 |
| 26/04/09 | - 修复直播间礼物信息接收（含送礼对象）；新增直播间点赞、直播间发弹幕；新增抖音私信实时接收（WebSocket）与主动发送功能 |

## 🤝 欢迎贡献 PR

本项目欢迎任何形式的贡献！如果你有新功能想法、Bug 修复或文档改进，欢迎提交 PR。

- Fork 本仓库并在新分支上开发
- 保持代码风格与现有代码一致
- PR 描述中请简要说明改动内容和目的
- 也欢迎通过 [Issue](https://github.com/cv-cat/DouYin_Spider/issues) 提出建议或报告问题

## 🧸额外说明
1. 感谢star⭐和follow📰！不时更新
2. 作者的联系方式在主页里，有问题可以随时联系我
3. 可以关注下作者的其他项目，欢迎 PR 和 issue
4. 感谢赞助！如果此项目对您有帮助，请作者喝一杯奶茶~~ （开心一整天😊😊）
5. thank you~~~

<div align="center">
  <img src="./author/wx_pay.png" width="400px" alt="微信赞赏码"> 
  <img src="./author/zfb_pay.jpg" width="400px" alt="支付宝收款码">
</div>


## 📈 Star 趋势
<a href="https://www.star-history.com/#cv-cat/DouYin_Spider&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=cv-cat/DouYin_Spider&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=cv-cat/DouYin_Spider&type=Date" />
   <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=cv-cat/DouYin_Spider&type=Date" />
 </picture>
</a>


## 🍔 交流群

如果你对爬虫和 AI Agent 感兴趣，请加作者主页 wx 通过邀请加入群聊

ps: 请加群4、17、18，人满或者过期 issue | wx 提醒

| group14 | group17 | group18 |
|:--:|:--:|:--:|
| <img width="280" alt="group14" src="https://github.com/user-attachments/assets/4ff4e202-7fc2-42f7-910a-e12d55456bd1" /> | <img width="280" alt="group17" src="https://github.com/user-attachments/assets/6406398d-a4c7-4b08-a92c-496ea10a4440" /> | <img width="280" alt="group18" src="https://github.com/user-attachments/assets/57f6a18c-d9d0-4343-b2eb-c32e1e991115" /> |



