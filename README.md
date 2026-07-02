# dianshang_spider

多平台电商与内容数据采集系统，覆盖 **抖音**、**小红书**、**Amazon**，并提供 Streamlit 可视化控制台、批量爬取、选题分析与企业任务队列。

> 仅供学习与技术研究使用，请遵守各平台服务条款与当地法律法规。

---

## 功能概览

| 平台 | 能力 |
|------|------|
| **抖音** | 关键词 / 用户 / 作品 / 评论 / 直播搜索，批量采集，选题研究，KOL 筛选，Cookie 同步 |
| **小红书** | 关键词搜索，预设赛道，批量采集，笔记分析 |
| **Amazon** | HTTPS 优先商品搜索，大规模批量采集（支持几千条），ASIN 去重，断点续爬，企业情报分析 |

### 控制台

| 命令 | 地址 | 说明 |
|------|------|------|
| `python run_dashboard.py` | http://localhost:8501 | 抖音 + 小红书主控制台 |
| `python run_amazon_dashboard.py` | http://localhost:8502 | Amazon 独立控制台 |

---

## 环境要求

- Python 3.8+
- Node.js 18+（抖音签名 JS）
- Chrome（浏览器模式、Cookie 同步、部分反爬场景）
- 可选：本机代理（访问 Amazon 常用 Clash `7890` 端口）

### 安装

```bash
git clone https://github.com/huayaohuang/dianshang_spider.git
cd dianshang_spider

pip install -r requirements.txt
pip install -r requirements-dev.txt   # 可选，跑测试
npm install
playwright install chromium            # 浏览器模式需要
```

### 环境变量

```bash
copy .env.example .env
```

| 变量 | 说明 |
|------|------|
| `DY_COOKIES` | 抖音 Cookie（Dashboard → 系统设置 → Cookie 同步） |
| `AMAZON_COOKIE` | Amazon Cookie（可选，`python scripts/sync_amazon_cookie.py` 导出） |
| `AMAZON_PROXY` | Amazon 代理，例：`http://127.0.0.1:7890` |

---

## 快速启动

### 主 Dashboard（抖音 / 小红书）

```bash
python run_dashboard.py
```

导航：工作台、数据采集、选题研究、小红书选题、KOL 筛选、报告中心、数据管理、任务队列、系统设置。

首次使用请在 **系统设置 → Cookie 同步** 配置抖音 Cookie。

Windows 也可双击 `start_dashboard.bat`。

### Amazon Dashboard

```bash
python run_amazon_dashboard.py
```

企业情报（看清市场 / 采集中心 / 大规模几千条）、数据文件浏览与下载。

可选：浏览器登录 Amazon 并导出 Cookie（搜索采集通常**不需要**账号登录）：

```bash
python amazon/run.py login
python scripts/sync_amazon_cookie.py
```

---

## 命令行

### 抖音（Scrapy）

```bash
python run_scrapy.py crawl search -a query="麻辣烫" -a require_num=30
python run_scrapy.py crawl user_work -a user_url="https://www.douyin.com/user/..."
```

### 抖音批量

```bash
python run_douyin_bulk.py --config config/douyin_bulk_test.yaml
```

### 小红书

```bash
python xhs/run.py search -q "旅行" -n 30
python xhs/run.py bulk --config config/xhs_bulk.example.yaml
```

### Amazon

```bash
python amazon/run.py search -q "wireless earbuds" -n 30 --fetch-mode http
python amazon/run.py bulk --config config/amazon_bulk.example.yaml
python amazon/run.py health
```

大规模采集（目标几千条、自动扩词、ASIN 去重、断点续爬）：Amazon Dashboard **采集中心 → 大规模**，或调用 `amazon/large_crawl.py`。

---

## 数据目录

| 路径 | 内容 |
|------|------|
| `datas/` | 抖音数据（Excel、JSONL、报告、媒体） |
| `datas/xhs/` | 小红书数据 |
| `Amazon/` | Amazon 数据（`excel_datas/`、`json_datas/`、`bulk_runs/<批次>/master.jsonl`） |

以上目录在 `.gitignore` 中，**不会**上传到 GitHub。

---

## 项目结构

```
dianshang_spider/
├── dashboard/          # Streamlit 控制台
├── douyin_scrapy/      # Scrapy 爬虫
├── douyin/             # 抖音批量 / 选题
├── xhs/                # 小红书
├── amazon/             # Amazon HTTPS / 浏览器 / 大规模采集
├── analysis/           # 数据分析、KOL、企业宽表
├── enterprise/         # 任务队列
├── config/             # YAML 配置
├── scripts/            # Cookie 同步、健康检查等
└── tests/
```

---

## 测试

```bash
python -m pytest tests/ -q
```

---

## 版本更新

```bash
git add .
git commit -m "feat: 你的改动说明"
git push
```

国内网络 push 超时时，先开启代理：

```powershell
$env:HTTPS_PROXY="http://127.0.0.1:7890"
git push
```

发布版本标签：

```bash
git tag -a v1.0.0 -m "release notes"
git push origin v1.0.0
```

---

## 常见问题

**Amazon HTTPS 空结果？**  
设置 `AMAZON_PROXY`，运行 `python scripts/sync_amazon_cookie.py`，或在 Dashboard 选「HTTPS 优先，失败回退浏览器」。

**大规模采集未达目标条数？**  
关键词 ASIN 重叠正常；增加差异化种子词，用**同批次名**续爬。

**抖音 Cookie 失效（2483）？**  
Dashboard **系统设置** 重新同步 Cookie。

---

## License

使用本项目即表示你同意自行承担合规责任。
