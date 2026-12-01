"""
报告工具 — 包装 reporter.py

MCP 工具: generate_salary_report
支持 Markdown(.md)、Word(.docx)、PDF(.pdf) 三种输出格式。
"""
import json
import logging
import os
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp.types import Tool, TextContent

logger = logging.getLogger(__name__)

REPORT_TOOLS = [
    Tool(
        name="generate_salary_report",
        description=(
            "生成薪资分析报告。包含统计概览、多维度分组分析和图表。"
            "支持 Markdown(.md)、Word(.docx)、PDF(.pdf) 三种格式。"
            "需要先调用 analyze_salary_data 得到分析结果。"
            "如果提供了原始 jobs 数据，会自动生成 Matplotlib 图表并嵌入报告。"
        ),
        input_schema={
            "type": "object",
            "properties": {
                "analysis_json": {
                    "type": "string",
                    "description": (
                        "analyze_salary_data 返回的完整分析结果 JSON。"
                        "可选：不传或传空时，自动使用最近一次 analyze_salary_data 的缓存结果。"
                    ),
                },
                "jobs_json": {
                    "type": "string",
                    "description": (
                        "search_jobs 返回的 jobs 数组 JSON（用于生成图表）。"
                        "可选：不传或传空时，自动使用最近一次 search_jobs 的缓存结果。"
                    ),
                },
                "search_keywords": {
                    "type": "string",
                    "description": "搜索关键词，用作报告标题。可选：不传时自动使用最近一次搜索的关键词",
                },
                "format": {
                    "type": "string",
                    "enum": ["md", "docx", "pdf", "all"],
                    "description": "报告输出格式，all=同时生成三种",
                    "default": "docx",
                },
                "output_dir": {
                    "type": "string",
                    "description": "输出目录绝对路径，不传则用系统临时目录",
                },
            },
            "required": [],
        },
    ),
]


async def handle_report_call(name: str, arguments: dict) -> list[TextContent]:
    if name == "generate_salary_report":
        return await _generate_report(arguments)
    else:
        raise ValueError(f"report_tools: unknown tool '{name}'")


async def _generate_report(args: dict) -> list[TextContent]:
    """生成薪资分析报告"""
    from analyzer import jobs_to_dataframe, clean_salary_data
    from models import JobListing
    from .search_tools import get_last_search_result
    from .analysis_tools import get_last_analysis_result

    search_cache = get_last_search_result()
    analysis_cache = get_last_analysis_result()

    # ── analysis_json：显式传入优先，否则复用缓存 ──
    analysis_raw = args.get("analysis_json") or analysis_cache
    analysis = analysis_raw if isinstance(analysis_raw, dict) else (json.loads(analysis_raw) if analysis_raw else {})

    # ── keywords：显式传入优先，否则复用最近一次搜索的关键词 ──
    keywords = args.get("search_keywords") or (search_cache or {}).get("keywords") or "薪资分析"

    fmt = args.get("format", "docx")

    output_dir = args.get("output_dir") or tempfile.mkdtemp(prefix="salary_report_")
    os.makedirs(output_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = keywords.replace("/", "_").replace(" ", "_").replace("\\", "_")
    files = []

    # ── 重建 DataFrame（用于图表生成）──
    df = None
    jobs_raw = args.get("jobs_json", "")
    if not jobs_raw and search_cache and search_cache.get("jobs"):
        jobs_raw = search_cache["jobs"]
    if jobs_raw:
        try:
            items = json.loads(jobs_raw) if isinstance(jobs_raw, str) else jobs_raw
            jobs = [JobListing(
                title=i.get("title", ""),
                company=i.get("company", ""),
                location=i.get("location", ""),
                salary_min=float(i.get("salary_min", 0)),
                salary_max=float(i.get("salary_max", 0)),
                experience=i.get("experience", ""),
                education=i.get("education", ""),
                company_scale=i.get("company_scale", ""),
                industry=i.get("industry", ""),
                source=i.get("source", ""),
                job_type=i.get("job_type", ""),
                salary_avg=float(i.get("salary_avg", 0)),
            ) for i in items]
            df = clean_salary_data(jobs_to_dataframe(jobs))
        except Exception as e:
            logger.warning("重建DataFrame失败，将跳过图表: %s", e)

    # ── Markdown ──
    if fmt in ("md", "all"):
        md_path = os.path.join(output_dir, f"{safe_name}_{timestamp}.md")
        md_content = _build_md(analysis, keywords, timestamp)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)
        files.append({"format": "md", "path": md_path})
        logger.info("Markdown 已生成: %s", md_path)

    # ── DOCX ──
    if fmt in ("docx", "all") and df is not None and not df.empty:
        try:
            from reporter import generate_all_charts, export_to_docx
            charts = generate_all_charts(df)
            summary = _build_summary_for_reporter(analysis)
            docx_path = export_to_docx(
                df, summary, charts,
                output_path=os.path.join(output_dir, f"{safe_name}_{timestamp}.docx"),
                ai_text="",
            )
            files.append({"format": "docx", "path": docx_path})
            logger.info("DOCX 已生成: %s", docx_path)
        except Exception as e:
            err = f"DOCX生成失败: {e}"
            logger.error(err)
            files.append({"format": "docx", "error": err})

    # ── PDF ──
    if fmt in ("pdf", "all") and df is not None and not df.empty:
        try:
            from reporter import generate_all_charts, export_to_pdf
            charts = generate_all_charts(df)
            summary = _build_summary_for_reporter(analysis)
            pdf_path = export_to_pdf(
                df, summary, charts,
                output_path=os.path.join(output_dir, f"{safe_name}_{timestamp}.pdf"),
                ai_text="",
            )
            files.append({"format": "pdf", "path": pdf_path})
            logger.info("PDF 已生成: %s", pdf_path)
        except Exception as e:
            err = f"PDF生成失败: {e}"
            logger.error(err)
            files.append({"format": "pdf", "error": err})

    result = {
        "report_title": keywords,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "output_directory": output_dir,
        "files": files,
    }

    return [TextContent(
        type="text",
        text=json.dumps(result, ensure_ascii=False, indent=2),
    )]


def _build_summary_for_reporter(analysis: dict) -> dict:
    """将 analysis JSON 转为 reporter.py 期望的 summary 结构"""
    def _make_stats(d: dict):
        return type("Stats", (), d)()

    by_exp = {}
    for s in analysis.get("by_experience", []):
        by_exp[s["dimension_value"]] = _make_stats(s)

    by_edu = {}
    for s in analysis.get("by_education", []):
        by_edu[s["dimension_value"]] = _make_stats(s)

    return {
        "overall": _make_stats(analysis.get("overall", {})),
        "by_experience": by_exp,
        "by_education": by_edu,
    }


def _build_md(analysis: dict, keywords: str, timestamp: str) -> str:
    """生成 Markdown 报告"""
    o = analysis.get("overall", {})
    sample = analysis.get("sample_info", {})

    lines = [
        f"# {keywords} — 薪资分析报告",
        "",
        f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"> 有效样本：{sample.get('total_cleaned', '?')} 条"
        f"（原始 {sample.get('total_raw', '?')} 条，"
        f"清洗掉 {sample.get('outliers_removed', '?')} 条异常值）",
        "",
        "---",
        "",
        "## 一、整体概况",
        "",
        "| 指标 | 数值 |",
        "|------|------|",
        f"| 样本量 | {o.get('count', 0)} |",
        f"| **均值** | **{o.get('mean', 0):.1f}K/月** |",
        f"| **中位数** | **{o.get('median', 0):.1f}K/月** |",
        f"| P25 | {o.get('p25', 0):.1f}K |",
        f"| P75 | {o.get('p75', 0):.1f}K |",
        f"| P90 | {o.get('p90', 0):.1f}K |",
        f"| 最低 | {o.get('min', 0):.1f}K |",
        f"| 最高 | {o.get('max', 0):.1f}K |",
        "",
        "> 中位数代表市场中间水平；P25-P75 区间覆盖了 50% 的岗位薪资。",
        "",
        "---",
        "",
        "## 二、经验维度",
        "",
        *_dim_table(analysis.get("by_experience", [])),
        "",
        "---",
        "",
        "## 三、学历维度",
        "",
        *_dim_table(analysis.get("by_education", [])),
        "",
        "---",
        "",
        "## 四、公司规模维度",
        "",
        *_dim_table(analysis.get("by_company_scale", [])),
        "",
        "---",
        "",
        "## 五、城市分布",
        "",
        *_dim_table(analysis.get("by_city", [])[:20]),  # 最多20个城市
        "",
        "---",
        "",
        "*报告由「薪资洞察 AI 智能体」自动生成*",
    ]
    return "\n".join(lines)


def _dim_table(data: list[dict]) -> list[str]:
    """维度数据 → Markdown 表格"""
    if not data:
        return ["_暂无数据_"]
    header = "| 分组 | 样本量 | 均值(K) | 中位数(K) | P25 | P75 | P90 |"
    sep = "|------|--------|---------|-----------|-----|-----|-----|"
    rows = [header, sep]
    for row in data:
        rows.append(
            f"| {row.get('dimension_value', '-')} "
            f"| {row.get('count', 0)} "
            f"| {row.get('mean', 0):.1f} "
            f"| {row.get('median', 0):.1f} "
            f"| {row.get('p25', 0):.1f} "
            f"| {row.get('p75', 0):.1f} "
            f"| {row.get('p90', 0):.1f} |"
        )
    return rows
