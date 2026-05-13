"""报告生成模块 — 图表 + DOCX + PDF"""
import os
import tempfile
from datetime import datetime
from typing import Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
import pandas as pd

from models import SalaryStats
from analyzer import analyze_by_dimension, percentile_analysis, supply_demand_analysis

# 尝试设置中文字体
_FONT_NAMES = ["SimHei", "Microsoft YaHei", "WenQuanYi Micro Hei", "Noto Sans CJK SC", "DejaVu Sans"]
_CN_FONT = None
for _f in _FONT_NAMES:
    try:
        fm.findfont(_f, fallback_to_default=False)
        _CN_FONT = _f
        break
    except Exception:
        continue

if _CN_FONT:
    plt.rcParams["font.sans-serif"] = [_CN_FONT, "DejaVu Sans"]
else:
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def _get_output_dir() -> str:
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    os.makedirs(d, exist_ok=True)
    return d


def generate_boxplot_chart(df: pd.DataFrame, dimension: str = "experience") -> str:
    """生成薪资箱线图，返回图片路径"""
    if df.empty or dimension not in df.columns:
        return ""

    groups = df.groupby(dimension)
    data = [g["salary_avg"].values for _, g in groups]
    labels = [str(n) for n, _ in groups]

    fig, ax = plt.subplots(figsize=(10, 5))
    bp = ax.boxplot(data, patch_artist=True, labels=labels)
    colors = plt.cm.Blues(np.linspace(0.4, 0.9, len(data)))
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)

    ax.set_title(f"不同{dimension}薪资分布箱线图", fontsize=14)
    ax.set_xlabel(dimension, fontsize=12)
    ax.set_ylabel("月薪 (K)", fontsize=12)
    ax.grid(axis="y", alpha=0.3)

    path = os.path.join(_get_output_dir(), f"boxplot_{dimension}.png")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def generate_bar_chart(df: pd.DataFrame, dimension: str = "experience") -> str:
    """生成薪资柱状对比图，返回图片路径"""
    stats_list = analyze_by_dimension(df, dimension)
    if not stats_list:
        return ""

    labels = [s.dimension_value for s in stats_list]
    means = [s.mean for s in stats_list]
    medians = [s.median for s in stats_list]

    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(labels))
    w = 0.35
    bars1 = ax.bar(x - w/2, means, w, label="均值", color="#4A90D9")
    bars2 = ax.bar(x + w/2, medians, w, label="中位数", color="#F5A623")

    # 在柱上标注数值
    for bar in bars1:
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
                f"{bar.get_height():.1f}", ha="center", va="bottom", fontsize=8)
    for bar in bars2:
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
                f"{bar.get_height():.1f}", ha="center", va="bottom", fontsize=8)

    ax.set_title(f"不同{dimension}薪资对比", fontsize=14)
    ax.set_xlabel(dimension, fontsize=12)
    ax.set_ylabel("月薪 (K)", fontsize=12)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)

    path = os.path.join(_get_output_dir(), f"bar_{dimension}.png")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def generate_distribution_chart(df: pd.DataFrame) -> str:
    """生成薪资分布直方图"""
    if df.empty:
        return ""

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.hist(df["salary_avg"], bins=30, color="#4A90D9", edgecolor="white", alpha=0.8)
    ax.axvline(df["salary_avg"].mean(), color="#F5A623", linestyle="--", linewidth=2,
               label=f'均值: {df["salary_avg"].mean():.1f}K')
    ax.axvline(df["salary_avg"].median(), color="#E74C3C", linestyle="--", linewidth=2,
               label=f'中位数: {df["salary_avg"].median():.1f}K')
    ax.set_title("薪资分布直方图", fontsize=14)
    ax.set_xlabel("月薪 (K)", fontsize=12)
    ax.set_ylabel("岗位数量", fontsize=12)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)

    path = os.path.join(_get_output_dir(), "distribution.png")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def generate_all_charts(df: pd.DataFrame) -> dict:
    """生成全部图表，返回 {名称: 路径}"""
    charts = {}
    if df.empty:
        return charts

    for dim in ["experience", "education", "company_scale", "location"]:
        if dim in df.columns and df[dim].nunique() > 1:
            p = generate_bar_chart(df, dim)
            if p:
                charts[f"bar_{dim}"] = p

    charts["boxplot_exp"] = generate_boxplot_chart(df, "experience")
    charts["boxplot_edu"] = generate_boxplot_chart(df, "education")
    if "company_scale" in df.columns and df["company_scale"].nunique() > 1:
        charts["boxplot_scale"] = generate_boxplot_chart(df, "company_scale")
    charts["distribution"] = generate_distribution_chart(df)
    return charts


def export_to_docx(df: pd.DataFrame, summary: dict, charts: dict, output_path: Optional[str] = None, ai_text: str = "") -> str:
    """导出Word报告"""
    try:
        from docx import Document
        from docx.shared import Inches, Pt, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT
    except ImportError:
        raise ImportError("请安装 python-docx: pip install python-docx")

    if output_path is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(_get_output_dir(), f"薪资分析报告_{ts}.docx")

    doc = Document()
    style = doc.styles["Normal"]
    style.font.size = Pt(11)

    # 标题
    title = doc.add_heading("行业薪酬洞察分析报告", 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}").alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph()

    # 摘要
    doc.add_heading("一、数据摘要", 1)
    overall = summary.get("overall")
    if overall:
        doc.add_paragraph(f"分析数据量：{overall.count} 条岗位信息")
        doc.add_paragraph(f"平均月薪：{overall.mean}K | 中位数：{overall.median}K | "
                         f"P25: {overall.p25}K | P75: {overall.p75}K | P90: {overall.p90}K")
        doc.add_paragraph(f"薪资范围：{overall.min_val}K - {overall.max_val}K")

    if summary.get("summary_text"):
        doc.add_paragraph(summary["summary_text"])

    # AI分析章节
    if ai_text and not ai_text.startswith("错误"):
        doc.add_heading("二、AI 薪酬洞察", 1)
        for line in ai_text.split("\n"):
            line = line.strip()
            if line:
                doc.add_paragraph(line)
        doc.add_paragraph()

    # 分维度分析
    doc.add_heading("三、多维度薪资分析", 1)

    for dim_key, dim_label in [("by_experience", "按经验水平"), ("by_education", "按学历"),
                                ("by_scale", "按公司规模"), ("by_title", "按岗位"),
                                ("supply_demand", "供需分析")]:
        if dim_key == "supply_demand":
            doc.add_heading(f"2.{['一','二','三','四'][['by_experience','by_education','by_title','supply_demand'].index(dim_key)]} {dim_label}", 2)
            sd = summary.get(dim_key, [])
            if sd:
                table = doc.add_table(rows=1, cols=3, style="Light Grid Accent 1")
                table.alignment = WD_TABLE_ALIGNMENT.CENTER
                hdr = table.rows[0].cells
                hdr[0].text = "岗位"; hdr[1].text = "招聘数量"; hdr[2].text = "平均薪资(K)"
                for item in sd[:10]:
                    row = table.add_row().cells
                    row[0].text = str(item["title"])
                    row[1].text = str(item["count"])
                    row[2].text = str(item["avg_salary"])
                doc.add_paragraph()
        else:
            doc.add_heading(f"2.{['一','二','三','四'][['by_experience','by_education','by_title','supply_demand'].index(dim_key)]} {dim_label}", 2)
            stats_list = summary.get(dim_key, [])
            if stats_list:
                table = doc.add_table(rows=1, cols=8, style="Light Grid Accent 1")
                table.alignment = WD_TABLE_ALIGNMENT.CENTER
                hdr = table.rows[0].cells
                for i, h in enumerate(["维度", "数量", "均值", "中位数", "P25", "P75", "P90", "范围"]):
                    hdr[i].text = h
                for s in stats_list:
                    row = table.add_row().cells
                    row[0].text = str(s.dimension_value)
                    row[1].text = str(s.count)
                    row[2].text = str(s.mean)
                    row[3].text = str(s.median)
                    row[4].text = str(s.p25)
                    row[5].text = str(s.p75)
                    row[6].text = str(s.p90)
                    row[7].text = f"{s.min_val}-{s.max_val}"
                doc.add_paragraph()

    # 图表
    doc.add_heading("四、可视化图表", 1)
    for name, path in charts.items():
        if os.path.exists(path):
            doc.add_heading(name, 2)
            doc.add_picture(path, width=Inches(5.5))
            doc.add_paragraph()

    doc.save(output_path)
    return output_path


def export_to_pdf(df: pd.DataFrame, summary: dict, charts: dict, output_path: Optional[str] = None, ai_text: str = "") -> str:
    """导出PDF报告"""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm, mm
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                         Table, TableStyle, Image, PageBreak)
        from reportlab.lib import colors
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ImportError:
        raise ImportError("请安装 reportlab: pip install reportlab")

    if output_path is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(_get_output_dir(), f"薪资分析报告_{ts}.pdf")

    # 尝试注册中文字体
    cn_font_family = "Helvetica"
    cn_font_paths = [
        ("C:/Windows/Fonts/simhei.ttf", "SimHei"),
        ("C:/Windows/Fonts/msyh.ttc", "MicrosoftYaHei"),
        ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", "WenQuanYi"),
    ]
    for fp, fn in cn_font_paths:
        if os.path.exists(fp):
            try:
                pdfmetrics.registerFont(TTFont(fn, fp))
                cn_font_family = fn
                break
            except Exception:
                continue

    styles = getSampleStyleSheet()
    cn_style = ParagraphStyle(
        "CN", parent=styles["Normal"], fontName=cn_font_family,
        fontSize=11, leading=18,
    )
    cn_title = ParagraphStyle(
        "CNTitle", parent=styles["Title"], fontName=cn_font_family,
        fontSize=20, leading=30, alignment=TA_CENTER,
    )
    cn_heading = ParagraphStyle(
        "CNHeading", parent=styles["Heading1"], fontName=cn_font_family,
        fontSize=15, leading=22, spaceAfter=6,
    )

    doc = SimpleDocTemplate(output_path, pagesize=A4, topMargin=2*cm, bottomMargin=2*cm)
    story = []

    story.append(Paragraph("行业薪酬洞察分析报告", cn_title))
    story.append(Spacer(1, 6*mm))
    story.append(Paragraph(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", cn_style))
    story.append(Spacer(1, 12*mm))

    # 摘要
    story.append(Paragraph("一、数据摘要", cn_heading))
    overall = summary.get("overall")
    if overall:
        story.append(Paragraph(
            f"分析数据量：{overall.count} 条 | 平均月薪：{overall.mean}K | 中位数：{overall.median}K", cn_style))
        story.append(Paragraph(
            f"P25: {overall.p25}K | P75: {overall.p75}K | P90: {overall.p90}K | "
            f"范围: {overall.min_val}K - {overall.max_val}K", cn_style))
        story.append(Spacer(1, 6*mm))

    if summary.get("summary_text"):
        story.append(Paragraph(summary["summary_text"], cn_style))
        story.append(Spacer(1, 6*mm))

    # AI分析
    if ai_text and not ai_text.startswith("错误"):
        story.append(Paragraph("二、AI 薪酬洞察", cn_heading))
        for line in ai_text.split("\n"):
            line = line.strip()
            if line:
                story.append(Paragraph(line, cn_style))
        story.append(Spacer(1, 6*mm))

    # 图表
    story.append(Paragraph("三、可视化图表", cn_heading))
    for name, path in charts.items():
        if os.path.exists(path):
            try:
                img = Image(path, width=15*cm, height=7.5*cm)
                story.append(img)
                story.append(Spacer(1, 4*mm))
            except Exception:
                pass

    story.append(PageBreak())

    # 数据表
    story.append(Paragraph("四、分维度统计", cn_heading))
    for dim_key, dim_label in [("by_experience", "按经验"), ("by_education", "按学历"),
                                ("by_scale", "按公司规模"), ("by_title", "按岗位(TOP10)")]:
        stats_list = summary.get(dim_key, [])
        if not stats_list:
            continue
        story.append(Paragraph(dim_label, cn_style))
        table_data = [["维度", "数量", "均值", "中位数", "P25", "P75"]]
        for s in stats_list[:10]:
            table_data.append([
                s.dimension_value, str(s.count), str(s.mean),
                str(s.median), str(s.p25), str(s.p75),
            ])
        tbl = Table(table_data, colWidths=[4*cm, 2*cm, 2*cm, 2*cm, 2*cm, 2*cm])
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.29, 0.56, 0.85)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, -1), cn_font_family),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.93, 0.95, 0.98)]),
        ]))
        story.append(tbl)
        story.append(Spacer(1, 6*mm))

    doc.build(story)
    return output_path
