"""第4周系统测试脚本

覆盖范围：
1. 历史搜索记录库统计
2. 参数归一化与异常输入容错
3. 薪资统计与空数据边界
4. 图表与Word/PDF导出链路
5. AI评测结果文件汇总
"""

from __future__ import annotations

import json
import sqlite3
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path

from ai_analyzer import _normalize_search_args
from analyzer import clean_salary_data, compute_stats, jobs_to_dataframe, trend_comparison
from models import JobListing, SearchConfig
from reporter import export_to_docx, export_to_pdf, generate_all_charts


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = DATA / "week4_test_results.json"


def result(name: str, passed: bool, detail: dict | str) -> dict:
    return {
        "name": name,
        "passed": passed,
        "detail": detail,
    }


def test_history_db() -> dict:
    db = DATA / "search_history.db"
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM searches ORDER BY id").fetchall()

    job_total = 0
    jobs_by_source = Counter()
    regions = Counter()
    platforms = Counter()
    chat_total = 0
    nonzero_salary = []

    for row in rows:
        platforms[row["platforms"]] += 1
        if row["job_count"] > 0:
            nonzero_salary.append(row["mean_salary"])
        jobs = json.loads(row["jobs_json"] or "[]")
        job_total += len(jobs)
        for job in jobs:
            jobs_by_source[job.get("source", "未知")] += 1
            regions[job.get("location", "未知")] += 1
        chat_total += len(json.loads(row["chat_messages_json"] or "[]"))

    conn.close()

    detail = {
        "history_rows": len(rows),
        "job_snapshots": job_total,
        "chat_messages": chat_total,
        "platforms": dict(platforms),
        "jobs_by_source": dict(jobs_by_source),
        "top_regions": regions.most_common(5),
        "avg_mean_salary_nonzero": round(statistics.mean(nonzero_salary), 2),
        "job_count_range": [
            min(row["job_count"] for row in rows),
            max(row["job_count"] for row in rows),
        ],
    }
    passed = len(rows) >= 10 and job_total >= 500 and chat_total >= 20
    return result("历史记录库抽样", passed, detail)


def test_normalization() -> dict:
    cases = [
        (
            {"region": "北京市", "experience": "3年以上", "education": "本科", "keywords": "Java"},
            {"region": "北京", "experience": "3-5年", "education": "本科", "keywords": "Java"},
        ),
        (
            {"region": "上海市", "experience": "不限", "education": "硕士", "keywords": "数据分析"},
            {"region": "上海", "experience": "经验不限", "education": "硕士", "keywords": "数据分析"},
        ),
        (
            {"region": "不存在城市", "experience": "火星经验", "education": "小学", "keywords": "测试"},
            {"region": "全国", "experience": "经验不限", "education": "学历不限", "keywords": "测试"},
        ),
    ]
    outputs = []
    passed = True
    for raw, expected in cases:
        actual = _normalize_search_args(raw)
        outputs.append({"raw": raw, "actual": actual, "expected": expected})
        passed = passed and actual == expected
    return result("搜索参数归一化", passed, outputs)


def make_jobs() -> list[JobListing]:
    return [
        JobListing("Java后端开发", "A公司", "北京", 20, 30, "3-5年", "本科", "100-499人", "互联网/IT", "脚本测试"),
        JobListing("Java后端开发", "B公司", "北京", 25, 40, "3-5年", "本科", "1000-9999人", "互联网/IT", "脚本测试"),
        JobListing("Java架构师", "C公司", "北京", 40, 60, "5-10年", "本科", "1000-9999人", "互联网/IT", "脚本测试"),
        JobListing("Python开发", "D公司", "上海", 18, 28, "1-3年", "本科", "100-499人", "互联网/IT", "脚本测试"),
        JobListing("数据分析师", "E公司", "上海", 16, 26, "1-3年", "硕士", "500-999人", "金融", "脚本测试"),
        JobListing("机械工程师", "F公司", "武汉", 9, 15, "3-5年", "大专", "100-499人", "制造业", "脚本测试"),
    ]


def test_analysis_and_export() -> list[dict]:
    jobs = make_jobs()
    config = SearchConfig(keywords="脚本测试岗位", industry="综合", region="全国")
    df = clean_salary_data(jobs_to_dataframe(jobs))
    summary = trend_comparison(df, config)
    charts = generate_all_charts(df)

    output_dir = DATA / "test_outputs"
    output_dir.mkdir(exist_ok=True)
    docx_path = export_to_docx(
        df,
        summary,
        charts,
        str(output_dir / "week4_script_export.docx"),
        ai_text="脚本测试结论：系统可根据薪资分位数生成保守、均衡、激进三类建议。",
    )
    pdf_path = export_to_pdf(
        df,
        summary,
        charts,
        str(output_dir / "week4_script_export.pdf"),
        ai_text="脚本测试结论：系统可根据薪资分位数生成保守、均衡、激进三类建议。",
    )

    analysis_detail = {
        "rows": len(df),
        "overall": {
            "count": summary["overall"].count,
            "mean": summary["overall"].mean,
            "median": summary["overall"].median,
            "p25": summary["overall"].p25,
            "p75": summary["overall"].p75,
        },
        "by_experience": [
            {"name": item.dimension_value, "count": item.count, "mean": item.mean}
            for item in summary["by_experience"]
        ],
        "chart_files": {
            key: {"path": path, "exists": Path(path).exists(), "size": Path(path).stat().st_size}
            for key, path in charts.items()
            if path
        },
    }
    export_detail = {
        "docx": {"path": docx_path, "exists": Path(docx_path).exists(), "size": Path(docx_path).stat().st_size},
        "pdf": {"path": pdf_path, "exists": Path(pdf_path).exists(), "size": Path(pdf_path).stat().st_size},
    }

    empty_df = jobs_to_dataframe([])
    empty_summary = trend_comparison(empty_df, config)
    invalid = compute_stats([None, "abc", 10, 20], "异常", "混合值")

    return [
        result("薪资统计分析链路", summary["overall"].count == 6 and summary["overall"].mean == 27.2, analysis_detail),
        result(
            "图表与报告导出链路",
            Path(docx_path).exists() and Path(pdf_path).exists() and len(charts) >= 4,
            export_detail,
        ),
        result(
            "空数据与异常数值边界",
            len(empty_df) == 0 and empty_summary["overall"].count == 0 and invalid.count == 2 and invalid.mean == 15.0,
            {
                "empty_count": empty_summary["overall"].count,
                "invalid_values_count": invalid.count,
                "invalid_values_mean": invalid.mean,
            },
        ),
    ]


def test_ai_eval_file() -> dict:
    path = DATA / "eval_results.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    groups = {}
    for row in rows:
        key = "ENHANCED" if "ENHANCED" in row["prompt_label"] else "BASELINE"
        groups.setdefault(key, []).append(row)
    detail = {}
    for key, values in groups.items():
        detail[key] = {
            "count": len(values),
            "avg_elapsed": round(statistics.mean(row["elapsed"] for row in values), 2),
            "avg_word_count": round(statistics.mean(row["metrics"]["word_count"] for row in values), 1),
            "section_completeness": sorted({row["metrics"]["section_completeness"] for row in values}),
            "strategy_levels": sorted({row["metrics"]["strategy_levels"] for row in values}),
        }
    passed = (
        detail.get("BASELINE", {}).get("count") == 3
        and detail.get("ENHANCED", {}).get("count") == 3
        and detail["ENHANCED"]["section_completeness"] == ["5/5"]
        and detail["ENHANCED"]["strategy_levels"] == [3]
    )
    return result("AI评测结果汇总", passed, detail)


def main() -> None:
    DATA.mkdir(exist_ok=True)
    tests = [
        test_history_db(),
        test_normalization(),
        *test_analysis_and_export(),
        test_ai_eval_file(),
    ]
    passed = sum(1 for item in tests if item["passed"])
    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "summary": {
            "total": len(tests),
            "passed": passed,
            "failed": len(tests) - passed,
            "pass_rate": round(passed / len(tests) * 100, 1),
        },
        "tests": tests,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload["summary"], ensure_ascii=False, indent=2))
    print(f"结果已保存：{OUT}")


if __name__ == "__main__":
    main()
