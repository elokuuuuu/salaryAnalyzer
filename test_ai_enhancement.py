"""Few-shot 增强 A/B 评测脚本
对比 build_prompt (基线) vs build_prompt_v2 (Few-shot增强) 的AI分析质量
"""
import json
import os
import sys
import time
from datetime import datetime

# 项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ai_analyzer import (
    build_prompt, build_prompt_v2, analyze as ai_analyze,
    save_api_key, load_config, has_api_key,
)
from models import SearchConfig, SalaryStats


# ============ 评测场景 ============

def make_test_scenario(name, industry, region, overall_stats,
                       exp_data, edu_data, title_data,
                       scale_data=None, sd_data=None,
                       industry_data=None):
    """构建测试场景"""
    config = SearchConfig(keywords=name, industry=industry, region=region)

    overall = SalaryStats(
        count=overall_stats["count"], mean=overall_stats["mean"],
        median=overall_stats["median"], p25=overall_stats["p25"],
        p75=overall_stats["p75"], p90=overall_stats["p90"],
        min_val=overall_stats.get("min", 0),
        max_val=overall_stats.get("max", 100),
        dimension="整体", dimension_value="全部数据",
    )

    by_exp = []
    for e in exp_data:
        by_exp.append(SalaryStats(
            count=e["count"], mean=e["mean"], median=e["median"],
            p25=e["p25"], p75=e["p75"], p90=e["p90"],
            min_val=0, max_val=100,
            dimension="experience", dimension_value=e["label"],
        ))

    by_edu = []
    for e in edu_data:
        by_edu.append(SalaryStats(
            count=e["count"], mean=e["mean"], median=e["median"],
            p25=e["p25"], p75=e["p75"], p90=e["p90"],
            min_val=0, max_val=100,
            dimension="education", dimension_value=e["label"],
        ))

    by_title = []
    for t in title_data:
        by_title.append(SalaryStats(
            count=t["count"], mean=t["mean"], median=t["median"],
            p25=t["p25"], p75=t["p75"], p90=t["p90"],
            min_val=0, max_val=100,
            dimension="title", dimension_value=t["label"],
        ))

    supply_demand = sd_data or []
    by_scale = []
    if scale_data:
        for s in scale_data:
            by_scale.append(SalaryStats(
                count=s["count"], mean=s["mean"], median=s["median"],
                p25=s["p25"], p75=s["p75"], p90=s["p90"],
                min_val=0, max_val=100,
                dimension="scale", dimension_value=s["label"],
            ))

    by_industry = []
    if industry_data:
        for s in industry_data:
            by_industry.append(SalaryStats(
                count=s["count"], mean=s["mean"], median=s["median"],
                p25=s["p25"], p75=s["p75"], p90=s["p90"],
                min_val=0, max_val=100,
                dimension="industry", dimension_value=s["label"],
            ))

    summary = {
        "overall": overall,
        "by_experience": by_exp,
        "by_education": by_edu,
        "by_title": by_title,
        "by_scale": by_scale,
        "by_industry": by_industry,
        "supply_demand": supply_demand,
        "summary_text": f"{overall.count}条, 均薪{overall.mean}K",
        "config": config,
    }

    return summary, None  # df is None (not used in build_prompt)


# ── 3个典型测试场景 ──

SCENARIOS = {
    "S1_互联网_北京_Java": make_test_scenario(
        "Java后端", "互联网/IT", "北京",
        {"count": 380, "mean": 30.5, "median": 28.0, "p25": 20.0, "p75": 38.0, "p90": 48.0},
        [
            {"label": "应届生", "count": 40, "mean": 15.0, "median": 14.0, "p25": 12.0, "p75": 18.0, "p90": 22.0},
            {"label": "1-3年", "count": 100, "mean": 22.0, "median": 21.0, "p25": 17.0, "p75": 27.0, "p90": 32.0},
            {"label": "3-5年", "count": 140, "mean": 32.0, "median": 30.0, "p25": 25.0, "p75": 38.0, "p90": 45.0},
            {"label": "5-10年", "count": 80, "mean": 42.0, "median": 40.0, "p25": 34.0, "p75": 50.0, "p90": 58.0},
            {"label": "10年以上", "count": 20, "mean": 52.0, "median": 50.0, "p25": 42.0, "p75": 62.0, "p90": 70.0},
        ],
        [
            {"label": "大专", "count": 80, "mean": 24.0, "median": 22.0, "p25": 18.0, "p75": 30.0, "p90": 36.0},
            {"label": "本科", "count": 220, "mean": 32.0, "median": 30.0, "p25": 24.0, "p75": 39.0, "p90": 48.0},
            {"label": "硕士", "count": 60, "mean": 38.0, "median": 36.0, "p25": 30.0, "p75": 45.0, "p90": 55.0},
        ],
        [
            {"label": "Java后端开发", "count": 150, "mean": 33.0, "median": 31.0, "p25": 24.0, "p75": 41.0, "p90": 50.0},
            {"label": "Java架构师", "count": 45, "mean": 48.0, "median": 46.0, "p25": 40.0, "p75": 55.0, "p90": 65.0},
            {"label": "Java全栈", "count": 35, "mean": 28.0, "median": 26.0, "p25": 20.0, "p75": 35.0, "p90": 42.0},
        ],
        sd_data=[
            {"title": "Java后端开发", "count": 150, "avg_salary": 33.0},
            {"title": "Java架构师", "count": 45, "avg_salary": 48.0},
            {"title": "Java全栈", "count": 35, "avg_salary": 28.0},
        ],
    ),

    "S2_金融_上海_数据分析": make_test_scenario(
        "数据分析师", "金融", "上海",
        {"count": 210, "mean": 24.8, "median": 23.0, "p25": 16.0, "p75": 32.0, "p90": 40.0},
        [
            {"label": "应届生", "count": 30, "mean": 12.0, "median": 11.0, "p25": 9.0, "p75": 14.0, "p90": 17.0},
            {"label": "1-3年", "count": 70, "mean": 18.0, "median": 17.0, "p25": 14.0, "p75": 22.0, "p90": 26.0},
            {"label": "3-5年", "count": 70, "mean": 26.0, "median": 25.0, "p25": 20.0, "p75": 32.0, "p90": 38.0},
            {"label": "5-10年", "count": 35, "mean": 36.0, "median": 35.0, "p25": 30.0, "p75": 42.0, "p90": 50.0},
        ],
        [
            {"label": "本科", "count": 130, "mean": 23.0, "median": 22.0, "p25": 16.0, "p75": 30.0, "p90": 38.0},
            {"label": "硕士", "count": 60, "mean": 30.0, "median": 28.0, "p25": 22.0, "p75": 37.0, "p90": 44.0},
        ],
        [
            {"label": "数据分析师", "count": 90, "mean": 24.0, "median": 22.0, "p25": 17.0, "p75": 30.0, "p90": 38.0},
            {"label": "BI工程师", "count": 40, "mean": 28.0, "median": 26.0, "p25": 20.0, "p75": 35.0, "p90": 42.0},
        ],
        sd_data=[
            {"title": "数据分析师", "count": 90, "avg_salary": 24.0},
            {"title": "BI工程师", "count": 40, "avg_salary": 28.0},
        ],
    ),

    "S3_制造业_武汉_机械工程师": make_test_scenario(
        "机械工程师", "制造业", "武汉",
        {"count": 150, "mean": 12.8, "median": 12.0, "p25": 9.0, "p75": 16.0, "p90": 20.0},
        [
            {"label": "1年以内", "count": 20, "mean": 7.0, "median": 6.5, "p25": 5.0, "p75": 8.5, "p90": 10.0},
            {"label": "1-3年", "count": 50, "mean": 10.0, "median": 9.5, "p25": 8.0, "p75": 12.0, "p90": 14.0},
            {"label": "3-5年", "count": 45, "mean": 14.0, "median": 13.5, "p25": 11.0, "p75": 17.0, "p90": 20.0},
            {"label": "5-10年", "count": 30, "mean": 18.0, "median": 17.0, "p25": 14.0, "p75": 22.0, "p90": 26.0},
        ],
        [
            {"label": "大专", "count": 90, "mean": 11.5, "median": 11.0, "p25": 8.0, "p75": 14.5, "p90": 18.0},
            {"label": "本科", "count": 50, "mean": 15.0, "median": 14.0, "p25": 11.0, "p75": 18.0, "p90": 22.0},
        ],
        [
            {"label": "机械设计工程师", "count": 60, "mean": 13.5, "median": 13.0, "p25": 10.0, "p75": 17.0, "p90": 21.0},
            {"label": "工艺工程师", "count": 30, "mean": 12.0, "median": 11.5, "p25": 9.0, "p75": 15.0, "p90": 18.0},
            {"label": "质检工程师", "count": 15, "mean": 9.5, "median": 9.0, "p25": 7.0, "p75": 12.0, "p90": 15.0},
        ],
        sd_data=[
            {"title": "机械设计工程师", "count": 60, "avg_salary": 13.5},
            {"title": "工艺工程师", "count": 30, "avg_salary": 12.0},
            {"title": "质检工程师", "count": 15, "avg_salary": 9.5},
        ],
    ),
}


# ============ 评测指标 ============

def compute_metrics(text: str) -> dict:
    """计算输出质量指标"""
    import re

    # 1. 数字引用密度：每100字中的数字个数
    chars = len(text.replace("\n", "").replace(" ", ""))
    numbers = re.findall(r'\d+\.?\d*K?%?', text)
    num_count = len([n for n in numbers if len(n) > 1])  # 过滤单数字
    number_density = round(num_count / max(chars / 100, 1), 1)

    # 2. 结构化程度：是否包含5个必需章节
    sections = ["市场薪酬定位", "关键岗位薪资建议", "薪资成长性",
                "招聘难度与预算分配", "决策建议"]
    section_count = sum(1 for s in sections if s in text)

    # 3. 策略建议完整性：是否提到保守/均衡/激进
    strategies = sum(1 for s in ["保守", "均衡", "激进"] if s in text)

    # 4. 百分比引用数
    pct_refs = len(re.findall(r'\d+\.?\d*%', text))

    # 5. 预估字数
    word_count = len(text)

    return {
        "number_density": number_density,
        "section_completeness": f"{section_count}/{len(sections)}",
        "strategy_levels": strategies,
        "pct_references": pct_refs,
        "word_count": word_count,
    }


# ============ 运行评测 ============

def run_eval(scenario_name: str, scenario_data: tuple, prompt_builder, prompt_label: str):
    """运行单个评测"""
    summary, df = scenario_data
    prompt = prompt_builder(summary, df)

    print(f"\n{'='*60}")
    print(f"[{prompt_label}] 场景: {scenario_name}")
    print(f"{'='*60}")
    print(f"Prompt长度: {len(prompt)} 字符")

    # 调用AI分析
    api_key, base_url = load_config()
    if not api_key:
        print("  [SKIP] 未配置API Key")
        return None

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key, base_url=base_url)

        system_prompt = "你是一位资深薪酬顾问，服务企业HR团队。分析必须基于数据、给出具体数字和可执行建议，拒绝空洞套话。每条结论都引用数据中的具体数值作为依据。"

        start = time.time()
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
            max_tokens=2000,
        )
        elapsed = time.time() - start
        result = response.choices[0].message.content

        metrics = compute_metrics(result)

        print(f"  耗时: {elapsed:.1f}s")
        print(f"  输出字数: {metrics['word_count']}")
        print(f"  数字密度: {metrics['number_density']}/100字")
        print(f"  章节完整度: {metrics['section_completeness']}")
        print(f"  策略层级: {metrics['strategy_levels']}/3")
        print(f"  百分比引用: {metrics['pct_references']}次")
        print(f"  输出预览:\n{result[:300]}...")

        return {
            "scenario": scenario_name,
            "prompt_label": prompt_label,
            "elapsed": elapsed,
            "output": result,
            "metrics": metrics,
        }
    except Exception as e:
        print(f"  [ERROR] {e}")
        return None


def main():
    print("=" * 60)
    print("Few-shot 增强 A/B 评测")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    if not has_api_key():
        print("\n请先配置DeepSeek API Key！")
        print("在GUI中点击「设置API Key」或直接编辑 data/deepseek_config.txt")
        return

    all_results = []

    # 对每个场景，先跑基线再跑增强
    for name, data in SCENARIOS.items():
        # 基线
        r1 = run_eval(name, data, build_prompt, "BASELINE(零样本)")
        if r1:
            all_results.append(r1)

        # 增强
        r2 = run_eval(name, data, build_prompt_v2, "ENHANCED(少样本)")
        if r2:
            all_results.append(r2)

    # ── 汇总报告 ──
    print("\n\n" + "=" * 60)
    print("A/B 对比汇总")
    print("=" * 60)

    for name in SCENARIOS:
        baseline = [r for r in all_results
                    if r["scenario"] == name and "BASELINE" in r["prompt_label"]]
        enhanced = [r for r in all_results
                    if r["scenario"] == name and "ENHANCED" in r["prompt_label"]]

        print(f"\n## {name}")
        if baseline and enhanced:
            b, e = baseline[0], enhanced[0]
            print(f"  {'指标':<20} {'基线':<15} {'增强':<15} {'变化'}")
            print(f"  {'-'*50}")
            for key in ["number_density", "section_completeness",
                        "strategy_levels", "pct_references", "word_count"]:
                bv = b["metrics"][key]
                ev = e["metrics"][key]
                if isinstance(bv, (int, float)):
                    delta = ev - bv
                    sign = "+" if delta > 0 else ""
                    print(f"  {key:<20} {str(bv):<15} {str(ev):<15} {sign}{delta}")
                else:
                    print(f"  {key:<20} {str(bv):<15} {str(ev):<15} —")
            print(f"  {'耗时':<20} {b['elapsed']:.1f}s{'':<10} {e['elapsed']:.1f}s")

    # ── 保存详细结果 ──
    output_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "data", "eval_results.json")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2, default=str)
    print(f"\n详细结果已保存: {output_path}")


if __name__ == "__main__":
    main()
