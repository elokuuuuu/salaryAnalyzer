"""
分析工具 — 包装 analyzer.py

MCP 工具: analyze_salary_data, compare_salaries
"""
import json
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp.types import Tool, TextContent

logger = logging.getLogger(__name__)

# ── 跨工具共享状态：缓存最近一次分析结果（供 report 复用）──
_STATE = {"last_analysis_result": None}


def get_last_analysis_result():
    """返回最近一次 analyze_salary_data 的完整结果 dict（无则 None）"""
    return _STATE["last_analysis_result"]


ANALYSIS_TOOLS = [
    Tool(
        name="analyze_salary_data",
        description=(
            "对搜索到的岗位薪资数据进行多维度统计分析。"
            "分析维度包括：整体分布（均值、中位数、P25/P75/P90、最值）"
            "以及按经验、学历、公司规模、城市的分组对比。"
            "结果可直接用于薪资报告或AI分析，也可以传给 generate_salary_report 生成文档。"
        ),
        input_schema={
            "type": "object",
            "properties": {
                "jobs_json": {
                    "type": "string",
                    "description": (
                        "search_jobs 返回的 jobs 数组 JSON 字符串（即 jobs 字段值）。"
                        "可选：不传或传空时，自动使用最近一次 search_jobs 的缓存结果。"
                    ),
                },
            },
            "required": [],
        },
    ),
    Tool(
        name="compare_salaries",
        description=(
            "对比两组岗位数据的薪资差异。典型场景："
            "1) 同一岗位在不同城市的薪资对比（如'Java开发 北京 vs 成都'）；"
            "2) 不同岗位在同一城市的薪资对比（如'前端 vs 后端'）；"
            "3) 同一岗位不同经验等级的薪资对比。"
            "返回两组数据的统计值及差异解读。"
        ),
        input_schema={
            "type": "object",
            "properties": {
                "jobs_a_json": {
                    "type": "string",
                    "description": "第一组岗位数据JSON（search_jobs 返回的 jobs 数组）",
                },
                "jobs_b_json": {
                    "type": "string",
                    "description": "第二组岗位数据JSON",
                },
                "label_a": {
                    "type": "string",
                    "description": "第一组标签，如'北京'、'Java开发'、'3-5年'",
                },
                "label_b": {
                    "type": "string",
                    "description": "第二组标签",
                },
            },
            "required": ["jobs_a_json", "jobs_b_json"],
        },
    ),
]


async def handle_analysis_call(name: str, arguments: dict) -> list[TextContent]:
    if name == "analyze_salary_data":
        return await _analyze(arguments)
    elif name == "compare_salaries":
        return await _compare(arguments)
    else:
        raise ValueError(f"analysis_tools: unknown tool '{name}'")


# ── 实现 ──

def _parse_jobs(jobs_raw) -> list:
    """将 JSON 数组解析为 JobListing 列表"""
    from models import JobListing

    try:
        items = json.loads(jobs_raw) if isinstance(jobs_raw, str) else jobs_raw
    except Exception:
        return []
    jobs = []
    for item in items:
        try:
            jobs.append(JobListing(
                title=item.get("title", ""),
                company=item.get("company", ""),
                location=item.get("location", ""),
                salary_min=float(item.get("salary_min", 0)),
                salary_max=float(item.get("salary_max", 0)),
                experience=item.get("experience", ""),
                education=item.get("education", ""),
                company_scale=item.get("company_scale", ""),
                industry=item.get("industry", ""),
                source=item.get("source", ""),
                job_type=item.get("job_type", ""),
                salary_avg=float(item.get("salary_avg", 0)),
            ))
        except Exception:
            continue
    return jobs


def _stats_to_dict(stats) -> dict:
    """SalaryStats → dict"""
    return {
        "dimension": stats.dimension,
        "dimension_value": stats.dimension_value,
        "count": stats.count,
        "mean": stats.mean,
        "median": stats.median,
        "p25": stats.p25,
        "p75": stats.p75,
        "p90": stats.p90,
        "min": stats.min_val,
        "max": stats.max_val,
    }


async def _analyze(args: dict) -> list[TextContent]:
    """多维度薪资分析"""
    from analyzer import (
        jobs_to_dataframe,
        clean_salary_data,
        compute_stats,
        analyze_by_dimension,
    )

    # jobs 数据来源：优先显式传入的 jobs_json，其次复用 search_jobs 缓存
    jobs_raw = args.get("jobs_json") or ""
    jobs = _parse_jobs(jobs_raw) if jobs_raw else []
    if not jobs:
        from .search_tools import get_last_search_result
        last = get_last_search_result()
        if last and last.get("jobs"):
            jobs = _parse_jobs(last["jobs"])
            if jobs:
                logger.info("[analyze] 复用缓存搜索结果: total=%d", last.get("total"))

    if not jobs:
        return [TextContent(
            type="text",
            text=json.dumps({"error": "输入数据为空，请先调用 search_jobs 获取数据"}, ensure_ascii=False),
        )]

    df = jobs_to_dataframe(jobs)
    clean_df = clean_salary_data(df, stratified=True)
    outlier_count = len(df) - len(clean_df)

    overall = compute_stats(clean_df["salary_avg"].values, "", "全部数据")

    result = {
        "sample_info": {
            "total_raw": len(df),
            "total_cleaned": len(clean_df),
            "outliers_removed": outlier_count,
        },
        "overall": _stats_to_dict(overall),
        "by_experience": [_stats_to_dict(s) for s in analyze_by_dimension(clean_df, "experience")],
        "by_education": [_stats_to_dict(s) for s in analyze_by_dimension(clean_df, "education")],
        "by_company_scale": [_stats_to_dict(s) for s in analyze_by_dimension(clean_df, "company_scale")],
        "by_city": [_stats_to_dict(s) for s in analyze_by_dimension(clean_df, "location")],
    }

    logger.info(
        "[analyze] n=%d→%d mean=%.1fK median=%.1fK",
        len(df), len(clean_df), overall.mean, overall.median,
    )

    _STATE["last_analysis_result"] = result

    return [TextContent(
        type="text",
        text=json.dumps(result, ensure_ascii=False, indent=2),
    )]


async def _compare(args: dict) -> list[TextContent]:
    """对比两组薪资数据"""
    from analyzer import jobs_to_dataframe, clean_salary_data, compute_stats

    jobs_a = _parse_jobs(args["jobs_a_json"])
    jobs_b = _parse_jobs(args["jobs_b_json"])
    label_a = args.get("label_a", "数据集A")
    label_b = args.get("label_b", "数据集B")

    df_a = clean_salary_data(jobs_to_dataframe(jobs_a))
    df_b = clean_salary_data(jobs_to_dataframe(jobs_b))

    stats_a = compute_stats(df_a["salary_avg"].values, dim_value=label_a)
    stats_b = compute_stats(df_b["salary_avg"].values, dim_value=label_b)

    diff_pct = (stats_b.median - stats_a.median) / max(stats_a.median, 1) * 100

    result = {
        label_a: _stats_to_dict(stats_a),
        label_b: _stats_to_dict(stats_b),
        "differences": {
            "mean_diff_k": round(stats_b.mean - stats_a.mean, 1),
            "median_diff_k": round(stats_b.median - stats_a.median, 1),
            "median_diff_pct": f"{diff_pct:+.0f}%",
            "p75_diff_k": round(stats_b.p75 - stats_a.p75, 1),
            "sample_a": stats_a.count,
            "sample_b": stats_b.count,
        },
        "verdict": (
            f"{label_a} 中位数 {stats_a.median}K, "
            f"{label_b} 中位数 {stats_b.median}K。"
            f"{label_b} 比 {label_a} {'高' if diff_pct > 0 else '低'} {abs(diff_pct):.0f}%。"
        ),
    }

    logger.info("[compare] %s(n=%d) vs %s(n=%d)", label_a, stats_a.count, label_b, stats_b.count)
    return [TextContent(
        type="text",
        text=json.dumps(result, ensure_ascii=False, indent=2),
    )]
