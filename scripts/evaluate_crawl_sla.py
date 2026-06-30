# -*- coding: utf-8 -*-
"""采集 SLA 评估：数量、速度、字段完整度、分析可用性、风控。

用法:
  # 评估已有 JSONL + 爬取报告
  python scripts/evaluate_crawl_sla.py --jsonl datas/json_datas/美食_100_fix_20260616_150314.jsonl \\
      --report datas/reports/crawl_search_20260616_151603.json --target 1000

  # 评估后自动跑选题分析
  python scripts/evaluate_crawl_sla.py --jsonl ... --analyze --keyword 美食
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

from analysis.quality import check_works_df
from analysis.load_data import prepare_works_df
from analysis.topic_research import analyze_topic_research

# ── 1000 条分析场景的 SLA 阈值 ──────────────────────────────────────────────
SLA = {
    "target_count": 1000,
    "min_count_ratio": 0.95,          # 至少达到目标的 95%
    "min_items_per_min": 5.0,         # 速度下限（normal 模式实测约 7~8）
    "good_items_per_min": 10.0,
    "max_elapsed_minutes": 180,       # 1000 条应在 3 小时内完成
    "min_quality_score": 80,          # analysis/quality.py 评分
    "min_unique_ratio": 0.99,
    "field_thresholds": {
        "title": 0.98,
        "work_url": 0.98,
        "digg_count": 0.90,         # 搜索 API 偶有 0 赞
        "comment_count": 0.85,
        "topics_list": 0.60,          # 搜索接口常缺话题
        "create_time": 0.85,
        "nickname": 0.95,
    },
    "max_blocked_per_1000": 10,
    "min_analysis_sample": 500,       # 选题分析建议样本量
}


def load_works_jsonl(path: Path) -> pd.DataFrame:
    rows: List[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        wi = obj.get("work_info") or obj
        rows.append(wi)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if "topics" in df.columns and "topics_list" not in df.columns:
        df["topics_list"] = df["topics"].apply(
            lambda x: x if isinstance(x, list) else ([] if not x else [str(x)])
        )
    return prepare_works_df(df)


def field_completeness(df: pd.DataFrame) -> Dict[str, float]:
    n = len(df)
    if n == 0:
        return {}

    def _rate(col: str, predicate) -> float:
        if col not in df.columns:
            return 0.0
        return round(predicate(df[col]) / n, 4)

    return {
        "title": _rate("title", lambda s: s.fillna("").astype(str).str.strip().ne("").sum()),
        "work_url": _rate("work_url", lambda s: s.fillna("").astype(str).str.startswith("http").sum()),
        "digg_count": _rate(
            "digg_count",
            lambda s: (pd.to_numeric(s, errors="coerce").fillna(0) >= 0).sum(),
        ),
        "digg_nonzero": _rate(
            "digg_count",
            lambda s: (pd.to_numeric(s, errors="coerce").fillna(0) > 0).sum(),
        ),
        "comment_count": _rate(
            "comment_count",
            lambda s: pd.to_numeric(s, errors="coerce").notna().sum(),
        ),
        "topics_list": _rate(
            "topics_list",
            lambda s: sum(
                1
                for t in s
                if t and (isinstance(t, list) and len(t) > 0 or str(t) not in ("[]", ""))
            ),
        ),
        "create_time": _rate("create_time", lambda s: pd.to_numeric(s, errors="coerce").notna().sum()
                             if s.dtype == object else s.notna().sum()),
        "nickname": _rate("nickname", lambda s: s.fillna("").astype(str).str.strip().ne("").sum()),
        "follower_count": _rate(
            "follower_count",
            lambda s: (pd.to_numeric(s, errors="coerce").fillna(0) > 0).sum(),
        ),
    }


def load_crawl_report(path: Optional[Path]) -> Dict[str, Any]:
    if not path or not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate(
    df: pd.DataFrame,
    report: Dict[str, Any],
    target: int = 1000,
    keyword: str = "",
) -> Dict[str, Any]:
    n = len(df)
    unique = df["work_id"].nunique() if "work_id" in df.columns else n
    unique_ratio = unique / n if n else 0

    completeness = field_completeness(df)
    quality = check_works_df(df)

    items = report.get("item_scraped_count", n)
    elapsed = float(report.get("elapsed_seconds", 0) or 0)
    ipm = round(items / elapsed * 60, 2) if elapsed > 0 else 0
    blocked = int(report.get("douyin_blocked", 0) or 0)

    # 外推 1000 条预估
    est_elapsed_min = round(elapsed / max(items, 1) * target / 60, 1) if items else None

    checks: List[Dict[str, Any]] = []

    def add(name: str, passed: bool, detail: str, weight: str = "required"):
        checks.append({"name": name, "pass": passed, "detail": detail, "weight": weight})

    min_count = int(target * SLA["min_count_ratio"])
    add(
        "数量达标",
        n >= min_count,
        f"{n}/{target} 条（要求 ≥{min_count}）",
    )
    add(
        "去重率",
        unique_ratio >= SLA["min_unique_ratio"],
        f"唯一 work_id {unique}/{n} ({unique_ratio:.1%})",
    )
    add(
        "质量评分",
        quality["score"] >= SLA["min_quality_score"],
        f"score={quality['score']} issues={quality.get('issues', [])}",
    )

    for field, threshold in SLA["field_thresholds"].items():
        key = "digg_nonzero" if field == "digg_count" else field
        rate = float(completeness.get(key, completeness.get(field, 0)))
        add(
            f"字段·{field}",
            rate >= threshold,
            f"{rate:.1%}（要求 ≥{threshold:.0%}）",
            weight="required" if field in ("title", "work_url", "digg_count") else "optional",
        )

    if elapsed > 0 and items > 0:
        add(
            "采集速度",
            ipm >= SLA["min_items_per_min"],
            f"{ipm} 条/分钟（要求 ≥{SLA['min_items_per_min']}）",
        )
        add(
            "1000条耗时预估",
            (est_elapsed_min or 999) <= SLA["max_elapsed_minutes"],
            f"约 {est_elapsed_min} 分钟（要求 ≤{SLA['max_elapsed_minutes']} 分钟）",
        )

    blocked_scaled = blocked * (1000 / max(items, 1))
    add(
        "风控事件",
        blocked_scaled <= SLA["max_blocked_per_1000"],
        f"blocked={blocked}（折算 1000 条约 {blocked_scaled:.0f}）",
    )

    analysis_ok = n >= SLA["min_analysis_sample"]
    add(
        "分析样本量",
        analysis_ok,
        f"{n} 条（选题分析建议 ≥{SLA['min_analysis_sample']}）",
        weight="recommended",
    )

    required_pass = all(c["pass"] for c in checks if c["weight"] == "required")
    all_pass = all(c["pass"] for c in checks)

    analysis_preview = None
    if n >= 30:
        try:
            ar = analyze_topic_research(df, keyword)
            s = ar["summary"]
            analysis_preview = {
                "work_count": s["work_count"],
                "avg_digg": s["avg_digg"],
                "hit_count": s["hit_count"],
                "hit_rate": s["hit_rate"],
                "top_topics": ar["topic_engagement"][:5],
                "topic_ideas": ar["topic_ideas"][:3],
            }
        except Exception as exc:
            analysis_preview = {"error": str(exc)}

    return {
        "target": target,
        "actual_count": n,
        "unique_count": unique,
        "completeness": completeness,
        "quality": quality,
        "speed": {
            "items_scraped": items,
            "elapsed_seconds": elapsed,
            "items_per_minute": ipm,
            "est_1000_minutes": est_elapsed_min,
            "crawl_mode": report.get("crawl_mode", "unknown"),
            "blocked": blocked,
        },
        "checks": checks,
        "sla_pass_required": required_pass,
        "sla_pass_all": all_pass,
        "analysis_preview": analysis_preview,
    }


def print_report(result: Dict[str, Any]) -> None:
    print("=" * 62)
    print(f"采集 SLA 评估报告（目标 {result['target']} 条）")
    print("=" * 62)
    print(f"实际条数: {result['actual_count']}  唯一: {result['unique_count']}")
    print(f"质量评分: {result['quality']['score']}/100")
    if result["quality"].get("issues"):
        for iss in result["quality"]["issues"]:
            print(f"  ! {iss}")

    sp = result["speed"]
    if sp.get("elapsed_seconds"):
        print(
            f"速度: {sp['items_per_minute']} 条/分钟 | "
            f"耗时 {sp['elapsed_seconds']:.0f}s | "
            f"1000条预估 ~{sp.get('est_1000_minutes')} 分钟 | "
            f"模式 {sp.get('crawl_mode')} | 风控 {sp.get('blocked', 0)}"
        )

    print("\n字段完整度:")
    for k, v in result["completeness"].items():
        print(f"  {k:16s} {v:.1%}")

    print("\nSLA 检查项:")
    for c in result["checks"]:
        mark = "OK" if c["pass"] else "FAIL"
        print(f"  [{mark}] {c['name']}: {c['detail']}")

    verdict = "达标" if result["sla_pass_required"] else "未达标"
    print(f"\n结论: 【{verdict}】（必检项 {'全部通过' if result['sla_pass_required'] else '存在失败'}）")

    prev = result.get("analysis_preview")
    if prev and "error" not in prev:
        print("\n选题分析预览:")
        print(
            f"  样本 {prev['work_count']} | 均赞 {prev['avg_digg']:,.0f} | "
            f"爆款 {prev['hit_count']} ({prev['hit_rate']}%)"
        )
        if prev.get("top_topics"):
            print("  Top 话题:", ", ".join(f"#{t['topic']}" for t in prev["top_topics"][:3]))
        for i, idea in enumerate(prev.get("topic_ideas", []), 1):
            print(f"  {i}. {idea}")


def main():
    parser = argparse.ArgumentParser(description="评估爬取结果是否满足 1000 条分析 SLA")
    parser.add_argument("--jsonl", required=True, help="JSONL 数据文件")
    parser.add_argument("--report", default="", help="datas/reports/crawl_*.json")
    parser.add_argument("--target", type=int, default=1000)
    parser.add_argument("--keyword", default="")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--output", default="", help="写入 JSON 报告路径")
    args = parser.parse_args()

    jsonl = Path(args.jsonl)
    if not jsonl.is_absolute():
        jsonl = PROJECT_ROOT / jsonl

    report_path = Path(args.report) if args.report else None
    if report_path and not report_path.is_absolute():
        report_path = PROJECT_ROOT / report_path

    df = load_works_jsonl(jsonl)
    report = load_crawl_report(report_path)
    result = evaluate(df, report, target=args.target, keyword=args.keyword or jsonl.stem)

    if args.output:
        out = Path(args.output)
        if not out.is_absolute():
            out = PROJECT_ROOT / out
        out.write_text(
            json.dumps(result, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        print(f"report written: {out}")

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        print_report(result)

    raise SystemExit(0 if result["sla_pass_required"] else 1)


if __name__ == "__main__":
    main()
