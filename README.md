# dianshang_spider

多平台电商与内容数据采集系统，覆盖 **抖音**、**小红书**、**Amazon**，并提供 Streamlit 可视化控制台、批量爬取、选题分析与企业任务队列。

> 仅供学习与技术研究使用，请遵守各平台服务条款与当地法律法规。严禁用于违法用途。

---

## 功能概览

| 平台 | 能力 |
|------|------|
| **抖音** | 关键词/用户/作品/评论/直播搜索，批量采集，选题研究，KOL 筛选，Cookie 同步 |
| **小红书** | 关键词搜索，预设赛道，批量采集，笔记分析 |
| **Amazon** | HTTPS 优先商品搜索，大规模批量采集（几千条），ASIN 去重，断点续爬，企业情报分析 |

### 控制台

| 命令 | 地址 | 说明 |
|------|------|------|
| `python run_dashboard.py` | http://localhost:8501 | 抖音 + 小红书主控制台 |
| `python run_amazon_dashboard.py` | http://localhost:8502 | Amazon 独立控制台 |

---

## 环境要求

- Python 3.8+
- Node.js 18+（抖音签名 JS 依赖）
- Chrome 浏览器（浏览器模式 / Cookie 同步 / 部分反爬场景）
- 可选：本机代理（访问 Amazon 时常用 Clash `7890` 端口）

### 安装

```bash
git clone https://github.com/huayaohuang/dianshang_spider.git
cd dianshang_spider

pip install -r requirements.txt
pip install -r requirements-dev.txt   # 可选，跑测试用
npm install
playwright install chromium            # 浏览器模式需要
```

### 环境变量

复制模板并填写：

```bash
copy .env.example .env
```

| 变量 | 说明 |
|------|------|
| `DY_COOKIES` | 抖音 Cookie（Dashboard → 系统设置 → Cookie 同步） |
| `AMAZON_COOKIE` | Amazon Cookie（可选，运行 `python scripts/sync_amazon_cookie.py` 导出） |
| `AMAZON_PROXY` | Amazon 代理，例：`http://127.0.0.1:7890` |

---

## 快速启动

### 主 Dashboard（抖音 / 小红书）

```bash
python run_dashboard.py
```

侧边栏导航：工作台、数据采集、选题研究、小红书选题、KOL 筛选、报告中心、数据管理、任务队列、系统设置。

首次使用请先在 **系统设置 → Cookie 同步** 完成抖音 Cookie 配置。

### Amazon Dashboard

```bash
python run_amazon_dashboard.py
```

功能：企业情报（看清市场 / 采集中心 / 大规模几千条）、数据文件浏览下载。

Amazon 登录（可选，搜索采集通常不需要账号登录）：

```bash
python amazon/run.py login
python scripts/sync_amazon_cookie.py
```

---

## 命令行

### 抖音（Scrapy，推荐）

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

大规模采集（目标几千条，自动扩词 + ASIN 去重 + 断点续爬）可在 Amazon Dashboard **采集中心 → 大规模** 中配置，或使用 `amazon/large_crawl.py`。

---

## 数据目录

| 路径 | 内容 |
|------|------|
| `datas/` | 抖音爬取数据（Excel、JSONL、报告、媒体） |
| `datas/xhs/` | 小红书数据 |
| `Amazon/` | Amazon 数据（`excel_datas/`、`json_datas/`、`bulk_runs/<批次>/master.jsonl`） |

以上目录默认在 `.gitignore` 中，**不会**随 Git 上传。

---

## 项目结构

```
dianshang_spider/
├── dashboard/          # Streamlit 控制台（抖音/小红书 + Amazon 独立页）
├── douyin_scrapy/      # Scrapy 爬虫
├── douyin/             # 抖音批量 / 选题
├── xhs/                # 小红书爬虫
├── amazon/             # Amazon HTTPS / 浏览器爬虫、大规模采集
├── analysis/           # 数据分析、企业宽表、KOL
├── enterprise/         # 任务队列
├── config/             # YAML 配置与预设
├── scripts/            # Cookie 同步、健康检查等工具
└── tests/              # 单元测试
```

---

## 测试

```bash
python -m pytest tests/ -q
```

---

## 版本更新与推送

```bash
git add .
git commit -m "feat: 你的改动说明"
git push
```

国内 push 若超时，先开代理：

```powershell
$env:HTTPS_PROXY="http://127.0.0.1:7890"
git push
```

打版本标签：

```bash
git tag -a v1.0.0 -m "release notes"
git push origin v1.0.0
```

---

## 常见问题

**Amazon HTTPS 返回空结果？**  
配置 `AMAZON_PROXY`，运行 `python scripts/sync_amazon_cookie.py` 导出 Cookie，或在 Dashboard 选「HTTPS 优先，失败回退浏览器」。

**大规模采集未达目标条数？**  
不同关键词 ASIN 重叠率高，属正常。增加差异化种子词，用同批次名续爬即可。

**抖音 2483 / Cookie 失效？**  
到 Dashboard **系统设置** 重新同步 Cookie。

---

## License

本项目基于开源爬虫框架扩展开发。使用本项目即表示你同意自行承担合规责任。
