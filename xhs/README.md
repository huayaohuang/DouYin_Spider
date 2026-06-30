# 小红书（XHS）采集模块

Playwright + Chrome，**DOM + `__INITIAL_STATE__` 双通道**解析，API 拦截为辅，面向**种草选题**场景。

## 快速开始

```bash
# 1. 首次：可见 Chrome 登录小红书（需过验证码）
python xhs/run.py search -q 平价护肤 -n 20 --headless 0

# 2. 按预设赛道爬（config/topics.yaml）
python xhs/run.py preset -n 美妆护肤 -k 0 --num 30 --analyze

# 3. 多关键词批量（断点续爬 + 去重）
python xhs/run.py bulk -c config/xhs_bulk.example.yaml --analyze

# 4. 列出所有赛道
python xhs/run.py list-presets
```

## 架构

```text
xhs/
  browser_search.py   # Playwright 搜索（三通道采集 + 排序）
  dom_extract.py      # DOM / __INITIAL_STATE__ 解析
  note_parser.py      # API JSON 解析
  ods.py              # ODS 标准化 + note_id 去重
  dqa.py              # 质量门禁（标题/重复/零互动）
  crawler.py          # 单次搜索封装
  bulk_crawler.py     # 多关键词批量 + 断点
  checkpoint.py       # 断点 JSON
  analysis/           # 选题分析（收藏权重 2x）
  config/topics.yaml  # S/A 级赛道关键词
  run.py              # CLI
```

## 采集流程

1. **Playwright** 打开搜索页，监听 `search/notes` API
2. **三通道合并**：API 响应 → `__INITIAL_STATE__.search.feeds` → DOM `section.note-item`
3. **ODS** 过滤空壳、按 `note_id` 去重
4. **DQA** 检查标题缺失率、重复率、零互动占比
5. 导出 Excel / JSONL，报告含各通道命中数

## 输出

| 类型 | 路径 |
|------|------|
| Excel | `datas/xhs/excel_datas/{关键词}.xlsx` |
| JSONL | `datas/xhs/json_datas/` |
| 单次报告 | `datas/xhs/reports/crawl_search_*.json` |
| 批量 master | `datas/xhs/bulk_runs/{batch}/notes_master.xlsx` |
| 断点 | `datas/xhs/bulk_runs/{batch}/checkpoint.json` |

## 批量配置

见 `config/xhs_bulk.example.yaml`：

- `target_total`：去重后目标条数
- `require_num_per_keyword`：每关键词上限
- `resume: true`：断点续爬
- `sort`：`general` / `popular` / `latest`

## 环境

- 复用本机 **Google Chrome**（与抖音相同 Playwright 方案）
- Profile 默认: `.xhs_chrome_profile/`（可用 `XHS_CHROME_PROFILE` 覆盖）

## 与抖音模块对齐

| 能力 | 抖音 | 小红书 |
|------|------|--------|
| 批量多关键词 | `douyin/bulk_crawler.py` | `xhs/bulk_crawler.py` |
| 断点续爬 | checkpoint.json | checkpoint.json |
| ODS 去重 | work_id | note_id |
| DQA 门禁 | analysis/dqa.py | xhs/dqa.py |
| 种草指标 | 点赞为主 | **收藏权重 2x** |
