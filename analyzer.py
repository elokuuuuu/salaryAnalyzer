"""薪资数据分析模块"""
import numpy as np
import pandas as pd
from collections import defaultdict

from models import JobListing, SalaryStats, SearchConfig
from config import EXPERIENCE_LEVELS, EDUCATION_LEVELS


def _normalize_job_type(val) -> str:
    """求职类型映射：0=全职, 4=实习, 5=校招, 6=兼职"""
    jt_map = {0: "全职", 4: "实习", 5: "校招", 6: "兼职",
              "0": "全职", "4": "实习", "5": "校招", "6": "兼职",
              "全职": "全职", "实习": "实习", "校招": "校招", "兼职": "兼职",
              "不限": "", "": ""}
    return jt_map.get(val, str(val) if val else "")


def jobs_to_dataframe(jobs: list[JobListing]) -> pd.DataFrame:
    """将JobListing列表转为pandas DataFrame"""
    records = [{
        "title": j.title, "company": j.company, "location": j.location,
        "salary_min": j.salary_min, "salary_max": j.salary_max,
        "salary_avg": j.salary_avg, "experience": j.experience,
        "education": j.education, "company_scale": j.company_scale,
        "industry": j.industry, "source": j.source,
        "job_type": _normalize_job_type(j.job_type),
    } for j in jobs]
    df = pd.DataFrame(records)
    if df.empty:
        # 确保空DataFrame也有完整的列结构，防止后续代码KeyError
        cols = ["title", "company", "location", "salary_min", "salary_max",
                "salary_avg", "experience", "education", "company_scale",
                "industry", "source", "job_type"]
        return pd.DataFrame(columns=cols)
    # 过滤明显异常值：均薪 < 2k 或 > 150k/月
    df = df[(df["salary_avg"] >= 2) & (df["salary_avg"] <= 150)]
    return df


def clean_salary_data(df: pd.DataFrame, stratified: bool = True) -> pd.DataFrame:
    """清洗薪资数据。stratified=True时按经验×学历分组清洗，避免高端岗位误判（P3改进）。

    组内使用2.5-sigma + 2.0×IQR双方法交叉验证：
    两种方法都判定为异常的才剔除，减少误判。
    每组样本>=5才做清洗，小组直接保留。
    """
    if df.empty:
        return df

    if not stratified or 'experience' not in df.columns or 'education' not in df.columns:
        # 回退为全局3-sigma
        mean = df["salary_avg"].mean()
        std = df["salary_avg"].std()
        if std > 0:
            df = df[(df["salary_avg"] >= mean - 3 * std) & (df["salary_avg"] <= mean + 3 * std)]
        return df

    # ── 分组清洗 ──
    groups = df.groupby(["experience", "education"], dropna=False)
    cleaned_parts = []
    removed_parts = []

    for (exp, edu), group in groups:
        if len(group) < 5:
            cleaned_parts.append(group)
            continue

        mean = group["salary_avg"].mean()
        std = group["salary_avg"].std()
        if std <= 0:
            cleaned_parts.append(group)
            continue

        # 2.5-sigma 边界（组内更敏感，因为已按经验×学历分层）
        sigma_lower = mean - 2.5 * std
        sigma_upper = mean + 2.5 * std

        # 2.0×IQR 边界
        q1 = group["salary_avg"].quantile(0.25)
        q3 = group["salary_avg"].quantile(0.75)
        iqr = q3 - q1
        iqr_lower = q1 - 2.0 * iqr
        iqr_upper = q3 + 2.0 * iqr

        # 双方法交叉验证：两种方法都判定异常才剔除
        is_sigma_outlier = (group["salary_avg"] < sigma_lower) | (group["salary_avg"] > sigma_upper)
        is_iqr_outlier = (group["salary_avg"] < iqr_lower) | (group["salary_avg"] > iqr_upper)
        is_outlier = is_sigma_outlier & is_iqr_outlier

        cleaned_parts.append(group[~is_outlier])
        removed = group[is_outlier]
        if len(removed) > 0:
            removed_parts.append(removed)

    result = pd.concat(cleaned_parts, ignore_index=True) if cleaned_parts else df

    if removed_parts:
        removed_df = pd.concat(removed_parts, ignore_index=True)
        result.attrs["removed_outliers"] = removed_df

    return result


def compute_stats(values, dimension: str = "", dim_value: str = "") -> SalaryStats:
    """对一组薪资值计算统计指标"""
    # pd.to_numeric 容错性强：处理 None、字符串、混合类型
    arr = pd.to_numeric(pd.Series(values), errors='coerce').dropna().values
    if len(arr) == 0:
        return SalaryStats(0, 0, 0, 0, 0, 0, 0, 0, dimension, dim_value)
    return SalaryStats(
        count=len(arr),
        mean=round(float(np.mean(arr)), 1),
        median=round(float(np.median(arr)), 1),
        p25=round(float(np.percentile(arr, 25)), 1),
        p75=round(float(np.percentile(arr, 75)), 1),
        p90=round(float(np.percentile(arr, 90)), 1),
        min_val=round(float(np.min(arr)), 1),
        max_val=round(float(np.max(arr)), 1),
        dimension=dimension,
        dimension_value=dim_value,
    )


def analyze_by_dimension(df: pd.DataFrame, dimension: str) -> list[SalaryStats]:
    """按指定维度分组统计分析"""
    if df.empty or dimension not in df.columns:
        return []
    results = []
    groups = df.groupby(dimension)
    for name, group in groups:
        stats = compute_stats(group["salary_avg"].values, dimension, str(name))
        results.append(stats)
    # 按均值降序
    results.sort(key=lambda x: x.mean, reverse=True)
    return results


def percentile_analysis(df: pd.DataFrame) -> SalaryStats:
    """整体分位值分析"""
    return compute_stats(df["salary_avg"].values, "整体", "全部数据")


def supply_demand_analysis(df: pd.DataFrame) -> list[dict]:
    """供需分析：按岗位统计招聘数量（作为需求代理）"""
    if df.empty:
        return []
    title_counts = df["title"].value_counts().head(20)
    results = []
    for title, count in title_counts.items():
        avg_salary = df[df["title"] == title]["salary_avg"].mean()
        results.append({
            "title": title, "count": count,
            "avg_salary": round(float(avg_salary), 1),
        })
    return results


def trend_comparison(df: pd.DataFrame, config: SearchConfig) -> dict:
    """生成多维度对比摘要"""
    result = {
        "overall": percentile_analysis(df),
        "by_experience": analyze_by_dimension(df, "experience"),
        "by_education": analyze_by_dimension(df, "education"),
        "by_scale": analyze_by_dimension(df, "company_scale"),
        "by_title": analyze_by_dimension(df, "title")[:15],
        "by_industry": analyze_by_dimension(df, "industry"),
        "supply_demand": supply_demand_analysis(df),
        "summary_text": "",
        "config": config,
    }

    # 生成文字摘要
    overall = result["overall"]
    lines = []
    lines.append(f"共分析 {overall.count} 个岗位数据")
    lines.append(f"平均月薪 {overall.mean}K，中位数 {overall.median}K")
    lines.append(f"P25-P75 区间: {overall.p25}K - {overall.p75}K")

    if result["by_experience"]:
        top_exp = result["by_experience"][0]
        bot_exp = result["by_experience"][-1]
        lines.append(f"经验维度：{top_exp.dimension_value}最高({top_exp.mean}K)，{bot_exp.dimension_value}最低({bot_exp.mean}K)")

    if result["by_title"]:
        top_title = result["by_title"][0]
        lines.append(f"岗位维度：{top_title.dimension_value}薪资最高({top_title.mean}K)")

    result["summary_text"] = "；".join(lines)

    # ── 样本量信度分级（P4改进）──
    def _sample_confidence(count: int) -> dict:
        if count >= 50:
            return {"level": "高", "message": "样本充足，统计结论可信度较高。"}
        elif count >= 20:
            return {"level": "中", "message": "样本量适中，统计趋势可参考但分位数值存在偏差可能。"}
        elif count >= 10:
            return {"level": "低", "message": "样本量偏少(<20)，建议扩大搜索范围(放宽经验/学历限制或增加页数)以获得更可靠的结论。"}
        else:
            return {"level": "极低", "message": "样本量严重不足(<10)，当前统计结果仅能作为初步参考，强烈建议调整搜索条件、切换数据源或补充手工数据。"}

    result["confidence"] = _sample_confidence(overall.count)

    return result
