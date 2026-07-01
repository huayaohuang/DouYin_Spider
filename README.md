# dianshang_spider

多平台电商与内容数据采集系统，覆盖 **抖音**、**小红书**、**Amazon**，提供 Web 控制台、批量爬取、选题分析与数据质量门禁。

> **声明**：本项目仅供学习与技术研究。请遵守各平台服务条款与当地法律法规，不得用于违法违规用途。

---

## 功能概览

| 平台 | 能力 |
|------|------|
| **抖音** | 关键词/用户/作品/评论/直播搜索，批量选题（1000+），KOL 筛选，企业任务队列 |
| **小红书** | 关键词搜索，预设赛道，批量采集，选题分析 |
| **Amazon** | HTTPS 优先采集，大规模批量（几千条 + ASIN 去重 + 断点续爬），企业情报分析 |

### 两套控制台

| 命令 | 地址 | 说明 |
|------|------|------|
| `python run_dashboard.py` | http://localhost:8501 | 抖音 + 小红书 + 分析 + 报告 |
| `python run_amazon_dashboard.py` | http://localhost:8502 | Amazon 独立控制台（可与 8501 同时运行） |

---

## 环境要求

- Python 3.10+（建议 3.10 / 3.11）
- Node.js 18+（抖音签名 JS 依赖）
- Chrome 浏览器（浏览器模式 / Cookie 同步 / Playwright）
- 可选：本机代理（访问 Amazon 时常用 `http://127.0.0.1:7890`）

### 安装依赖

```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt   # 开发/测试可选
npm install
playwright install chrome
```

### 环境配置

```bash
copy .env.example .env
```

`.env` 主要字段：

| 变量 | 说明 |
|------|------|
| `DY_COOKIES` | 抖音 Cookie（Dashboard → 系统设置 → Cookie 同步） |
| `AMAZON_COOKIE` | Amazon HTTPS Cookie（可选，`python scripts/sync_amazon_cookie.py` 导出） |
| `AMAZON_PROXY` | Amazon 代理，如 `http://127.0.0.1:7890` |

---

## 快速开始

### 1. 抖音 / 小红书控制台

```bash
python run_dashboard.py
```

首次使用：

1. **系统设置 → Cookie 同步**：打开 Chrome 完成抖音验证，自动写入 `.env`
2. **小红书选题**：按页面提示扫码登录（`.xhs_chrome_profile`）
3. **数据采集 / 选题研究**：选择模式后开始爬取

### 2. Amazon 控制台

```bash
# 可选：配置代理与 Cookie
python amazon/run.py login
python scripts/sync_amazon_cookie.py

python run_amazon_dashboard.py
```

Amazon 采集模式：

- `http` — 纯 HTTPS，速度快，需 Cookie + 代理
- `auto` — HTTPS 优先，失败回退浏览器（Dashboard 默认）
- `browser` — Playwright 浏览器

### 3. 命令行（CLI）

```bash
# 抖音 Scrapy
python run_scrapy.py crawl search -a query="关键词" -a require_num=30

# 小红书
python xhs/run.py search -q "平价护肤" -n 30

# Amazon
python amazon/run.py search -q "wireless earbuds" -n 30
python amazon/run.py health
```

---

## 项目结构

```
dianshang_spider/
├── dashboard/           # Streamlit 控制台（抖音/小红书）
│   ├── app.py           # 主控制台入口
│   ├── amazon_app.py    # Amazon 独立控制台
│   └── pages/           # 各功能页面
├── douyin_scrapy/       # 抖音 Scrapy 爬虫
├── douyin/              # 抖音批量选题
├── xhs/                 # 小红书爬虫与分析
├── amazon/              # Amazon 爬虫（HTTP + 浏览器 + 大规模 bulk）
├── analysis/            # 数据分析、KOL、企业宽表
├── enterprise/          # 任务队列 Worker
├── config/              # YAML 配置与示例
├── scripts/             # Cookie 同步、健康检查、上传脚本等
├── datas/               # 抖音/小红书本地数据（git 忽略）
├── Amazon/              # Amazon 本地数据（git 忽略 bulk_runs 等）
├── run_dashboard.py
├── run_amazon_dashboard.py
└── requirements.txt
```

---

## 数据存放位置

| 平台 | 目录 |
|------|------|
| 抖音 | `datas/excel_datas/`、`datas/douyin_bulk_runs/` |
| 小红书 | `datas/xhs/excel_datas/` |
| Amazon 单次 | `Amazon/excel_datas/`、`Amazon/json_datas/` |
| Amazon 大规模 | `Amazon/bulk_runs/<批次名>/master.jsonl` |

Dashboard **数据文件** 页可浏览与下载。

---

## 大规模采集（Amazon）

Dashboard → **企业情报 → 采集中心 → 大规模**：

- 目标条数：100 ~ 10000
- 自动扩展关键词 + ASIN 去重 + 断点续爬
- 同批次名可续爬

配置：`config/amazon_crawl.yaml`（限速、单关键词上限等）

---

## 测试

```bash
python -m pytest tests/ -q
```

---

## 版本更新与上传 GitHub

```bash
git add .
git commit -m "feat: 描述本次改动"
git push
```

国内 push 若超时，先开代理：

```powershell
$env:HTTPS_PROXY="http://127.0.0.1:7890"
git push
```

一键上传脚本（需配置 Token）：

```powershell
copy scripts\upload_to_github.config.example.json scripts\upload_to_github.config.json
# 填写 github_username、github_token
.\scripts\upload_to_github.ps1
```

**勿提交**：`.env`、`config/cookies.json`、Chrome Profile、本地爬取数据（已在 `.gitignore`）。

---

## 常见问题

**抖音搜不到 / 2483 错误**  
→ 系统设置重新同步 Cookie，或降低爬取策略为「安全」。

**Amazon HTTPS 返回空**  
→ 配置 `AMAZON_PROXY`，运行 `python scripts/sync_amazon_cookie.py`，或切换 `auto` 模式。

**大规模未达目标条数**  
→ 关键词重叠导致 ASIN 去重；换更多差异化种子词，用同批次名续爬。

---

## License

仅供学习研究使用。使用本项目产生的任何后果由使用者自行承担。
