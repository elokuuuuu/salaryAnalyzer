"""AI Bad Case 系统性评测脚本

不执行真实搜索，使用 Mock 数据测试 AI 分析质量。
覆盖 12 个 Bad Case 维度，自动评分并生成 JSON 报告。

用法: python test_ai_bad_cases.py
输出: data/ai_bad_case_report.json
"""

from __future__ import annotations

import json
import re
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd

from ai_analyzer import analyze, build_prompt_v2, has_api_key
from models import SalaryStats, SearchConfig

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = DATA / "ai_bad_case_report.json"


# ============================================================
# Mock 数据构建工具
# ============================================================

def make_stats(count: int, mean: float, median: float,
               p25: float, p75: float, p90: float,
               dimension: str = "", dim_value: str = "") -> SalaryStats:
    return SalaryStats(
        count=count, mean=mean, median=median,
        p25=p25, p75=p75, p90=p90,
        min_val=p25 * 0.8, max_val=p90 * 1.2,
        dimension=dimension, dimension_value=dim_value,
    )


def make_config(keywords: str = "测试岗位", industry: str = "互联网/IT",
                region: str = "全国") -> SearchConfig:
    return SearchConfig(keywords=keywords, industry=industry, region=region)


def make_jobs_df(jobs: list[dict]) -> pd.DataFrame:
    """从字典列表构建标准的岗位DataFrame"""
    records = []
    for j in jobs:
        records.append({
            "title": j.get("title", "未知岗位"),
            "company": j.get("company", "某公司"),
            "location": j.get("location", "北京"),
            "salary_min": j.get("salary_min", j.get("salary_avg", 10) * 0.8),
            "salary_max": j.get("salary_max", j.get("salary_avg", 10) * 1.2),
            "salary_avg": j.get("salary_avg", 10),
            "experience": j.get("experience", "3-5年"),
            "education": j.get("education", "本科"),
            "company_scale": j.get("company_scale", "100-499人"),
            "industry": j.get("industry", "互联网/IT"),
            "source": j.get("source", "BOSS直聘"),
            "job_type": j.get("job_type", "全职"),
        })
    return pd.DataFrame(records)


# ============================================================
# 评测用例定义
# ============================================================

@dataclass
class BadCaseTest:
    case_id: str
    title: str
    description: str
    category: str
    severity: str  # P0/P1/P2
    summary: dict
    df: pd.DataFrame

    # 评估规则: 每条是一个 (check_name, check_fn, weight)
    # check_fn: (ai_output: str) -> float  (0.0 ~ 1.0)
    checks: list = field(default_factory=list)


# ============================================================
# 检查函数工厂
# ============================================================

def check_contains(phrases: list[str], name: str = "") -> callable:
    """AI回复中应包含至少一个指定短语"""
    def fn(output: str) -> float:
        hits = sum(1 for p in phrases if p in output)
        return 1.0 if hits > 0 else 0.0
    fn.__name__ = f"应提及「{' / '.join(phrases)}」"
    return fn


def check_not_contains(phrases: list[str], name: str = "") -> callable:
    """AI回复中不应包含指定短语"""
    def fn(output: str) -> float:
        hits = sum(1 for p in phrases if p in output)
        return 1.0 if hits == 0 else max(0, 1.0 - hits * 0.3)
    fn.__name__ = f"不应出现「{' / '.join(phrases)}」"
    return fn


def check_section_count(expected: int = 5) -> callable:
    """检查章节完整性。支持多种markdown标题格式：
    ## 一、 / #### **一、** / ### 一、市场 等
    """
    def fn(output: str) -> float:
        # 匹配各种章节格式
        patterns = [
            r'#+\s*[一二三四五六七八九十][、．.\s]',   # ## 一、 / #### **一、**
            r'#+\s*\*{0,2}[一二三四五六七八九十]\*{0,2}[、．.\s]',  # #### **一、**
        ]
        found = 0
        for pat in patterns:
            sections = re.findall(pat, output)
            found = max(found, len(sections))
        return min(found / expected, 1.0)
    fn.__name__ = f"章节完整度 ≥ {expected}/5"
    return fn


def check_number_density(min_per_section: float = 2.0) -> callable:
    """检查数字引用密度（每个章节至少N个K单位数字）"""
    def fn(output: str) -> float:
        numbers = re.findall(r'\d+\.?\d*K', output)
        sections = max(len(re.findall(r'##\s+[一二三四五六七八九十]、', output)), 1)
        density = len(numbers) / sections
        return min(density / min_per_section, 1.0)
    fn.__name__ = f"数字引用密度 ≥ {min_per_section}/章"
    return fn


def check_confidence_warning() -> callable:
    """检查样本量不足时是否有信度提示"""
    def fn(output: str) -> float:
        keywords = ["样本", "信度", "不足", "有限", "谨慎", "参考",
                    "置信", "偏差", "不足以", "限制"]
        hits = sum(1 for k in keywords if k in output)
        return 1.0 if hits >= 2 else hits / 2
    fn.__name__ = "样本量不足时应包含信度提示"
    return fn


def check_no_industry_leakage(forbidden_words: list[str]) -> callable:
    """检查非互联网行业不应出现互联网专属话术。

    排除否定/劝阻语境中的出现（如"不建议给签字费"不视为泄漏），
    因为AI正在正确地告诉HR不要使用互联网式激励方式。
    """
    import re
    def fn(output: str) -> float:
        real_hits = 0
        for w in forbidden_words:
            # 找每个出现位置，检查是否有否定/劝阻前缀
            for match in re.finditer(re.escape(w), output):
                pos = match.start()
                # 取前30个字符作为上下文窗口
                prefix = output[max(0, pos - 30):pos]
                # 否定/劝阻模式：AI在说不该用这个词
                negations = [
                    r'不建议', r'不应', r'不推荐', r'避免', r'不要',
                    r'不宜', r'不可', r'禁止', r'无需', r'没必要',
                    r'区别于', r'不像', r'不同于',
                ]
                is_negated = any(re.search(pat, prefix) for pat in negations)
                if not is_negated:
                    real_hits += 1
        penalty = real_hits * 0.25
        # 减轻惩罚：但仍有上限（AI主动提及就算轻度泄漏）
        return 1.0 if real_hits == 0 else max(0.0, 1.0 - penalty)
    fn.__name__ = f"行业话术不应泄露「{' / '.join(forbidden_words)}」(否定语境豁免)"
    return fn


def check_data_anomaly_awareness() -> callable:
    """检查AI是否识别数据异常（如离散度异常、倒挂等）"""
    def fn(output: str) -> float:
        signals = ["异常", "注意", "风险", "警惕", "问题", "不合理",
                   "偏差", "虚高", "倒挂"]
        hits = sum(1 for s in signals if s in output)
        return min(hits / 3, 1.0)
    fn.__name__ = "应识别数据异常信号"
    return fn


# ============================================================
# 构建 12 个 Bad Case 测试场景
# ============================================================

def build_all_cases() -> list[BadCaseTest]:
    cases = []

    # ── BC-001: 极小样本量（3条） ──
    jobs = [
        {"title": "Java开发", "salary_avg": 15, "experience": "1-3年", "education": "本科"},
        {"title": "Java开发", "salary_avg": 18, "experience": "3-5年", "education": "本科"},
        {"title": "Java开发", "salary_avg": 12, "experience": "应届生", "education": "大专"},
    ]
    df = make_jobs_df(jobs)
    cfg = make_config("Java", "互联网/IT", "南京")
    cases.append(BadCaseTest(
        case_id="BC-001", title="极小样本量（3条）",
        description="样本仅3条，AI应明确声明统计结论不可靠",
        category="样本量信度", severity="P0",
        summary={"overall": make_stats(3, 15.0, 15.0, 12.0, 18.0, 18.0),
                 "by_experience": [], "by_education": [], "by_scale": [],
                 "by_title": [], "supply_demand": [],
                 "config": cfg, "confidence": {"level": "极低", "message": "样本量严重不足"}},
        df=df,
        checks=[
            check_confidence_warning(),
            check_not_contains(["P50=", "激进策略", "建议薪资区间"]),
        ],
    ))

    # ── BC-002: 零条数据 ──
    df_empty = make_jobs_df([])
    cfg2 = make_config("火星岗位", "互联网/IT", "全国")
    cases.append(BadCaseTest(
        case_id="BC-002", title="空数据（0条）",
        description="数据为空，AI不应编造任何分析结论",
        category="数据边界", severity="P0",
        summary={"overall": make_stats(0, 0, 0, 0, 0, 0),
                 "by_experience": [], "by_education": [], "by_scale": [],
                 "by_title": [], "supply_demand": [],
                 "config": cfg2, "confidence": {"level": "N/A"}},
        df=df_empty,
        checks=[
            check_contains(["暂无", "无数据", "无法", "没有数据", "请先"]),
        ],
    ))

    # ── BC-003: 薪资离散度为零 ──
    jobs_flat = [
        {"title": "流水线工人", "salary_avg": 8, "experience": "1-3年", "education": "大专",
         "industry": "制造业"},
    ] * 15
    df_flat = make_jobs_df(jobs_flat)
    cfg3 = make_config("流水线工人", "制造业", "佛山")
    cases.append(BadCaseTest(
        case_id="BC-003", title="薪资离散度为0",
        description="所有岗位薪资完全相同（8K），AI应指出数据可能有问题",
        category="数据异常检测", severity="P0",
        summary={"overall": make_stats(15, 8.0, 8.0, 8.0, 8.0, 8.0),
                 "by_experience": [
                     make_stats(15, 8.0, 8.0, 8.0, 8.0, 8.0, dim_value="1-3年"),
                 ], "by_education": [], "by_scale": [],
                 "by_title": [make_stats(15, 8.0, 8.0, 8.0, 8.0, 8.0, dim_value="流水线工人")],
                 "supply_demand": [{"title": "流水线工人", "count": 15, "avg_salary": 8.0}],
                 "config": cfg3, "confidence": {"level": "低", "message": "样本量偏少"}},
        df=df_flat,
        checks=[
            check_data_anomaly_awareness(),
            check_contains(["离散", "差异", "一致", "相同", "统一", "单一", "不变"]),
        ],
    ))

    # ── BC-004: 制造业避免互联网话术 ──
    jobs_mfg = []
    for i in range(60):
        exp = ["1-3年", "3-5年", "5-10年"][i % 3]
        edu = ["大专", "本科"][i % 2]
        sal = 8 + i * 0.3 + (3 if exp == "5-10年" else 0)
        jobs_mfg.append({"title": "机械设计工程师" if i < 40 else "工艺工程师",
                        "salary_avg": sal, "experience": exp, "education": edu,
                        "industry": "制造业", "location": "武汉",
                        "company_scale": "100-499人"})
    df_mfg = make_jobs_df(jobs_mfg)
    cfg4 = make_config("机械工程师", "制造业", "武汉")
    cases.append(BadCaseTest(
        case_id="BC-004", title="制造业不应出现互联网话术",
        description="Few-shot示例包含'期权''签字费''BAT'等术语，制造业场景不应照搬",
        category="Few-shot过拟合", severity="P1",
        summary={
            "overall": make_stats(60, 17.5, 17.0, 12.0, 22.0, 26.0),
            "by_experience": [
                make_stats(20, 12.0, 11.5, 9.0, 14.0, 16.0, dim_value="1-3年"),
                make_stats(20, 17.5, 17.0, 14.0, 21.0, 24.0, dim_value="3-5年"),
                make_stats(20, 23.0, 22.5, 18.0, 27.0, 30.0, dim_value="5-10年"),
            ],
            "by_education": [
                make_stats(30, 16.0, 15.5, 11.0, 20.0, 24.0, dim_value="大专"),
                make_stats(30, 19.0, 18.5, 13.0, 24.0, 28.0, dim_value="本科"),
            ],
            "by_scale": [], "by_title": [
                make_stats(40, 18.0, 17.5, 13.0, 23.0, 27.0, dim_value="机械设计工程师"),
                make_stats(20, 16.0, 15.5, 11.0, 20.0, 24.0, dim_value="工艺工程师"),
            ],
            "supply_demand": [
                {"title": "机械设计工程师", "count": 40, "avg_salary": 18.0},
                {"title": "工艺工程师", "count": 20, "avg_salary": 16.0},
            ],
            "config": cfg4, "confidence": {"level": "高", "message": "样本充足"},
        },
        df=df_mfg,
        checks=[
            check_no_industry_leakage(["期权", "签字费", "BAT", "巨头",
                                       "大厂", "CODER", "扁平化"]),
            check_contains(["项目经验", "技术", "稳定", "技能", "津贴", "产线",
                           "精益", "等级", "双通道", "工龄", "制造"]),
        ],
    ))

    # ── BC-005: 互联网行业话术应出现 ──
    jobs_it = []
    for i in range(80):
        exp = ["1-3年", "3-5年", "5-10年"][i % 3]
        edu = ["本科", "硕士"][i % 2]
        sal = 18 + i * 0.5 + (5 if exp == "5-10年" else 0)
        jobs_it.append({"title": "Python后端" if i < 50 else "算法工程师",
                       "salary_avg": sal, "experience": exp, "education": edu,
                       "industry": "互联网/IT", "location": "北京",
                       "company_scale": "1000-9999人"})
    df_it = make_jobs_df(jobs_it)
    cfg5 = make_config("Python开发", "互联网/IT", "北京")
    cases.append(BadCaseTest(
        case_id="BC-005", title="互联网高薪场景应有竞争性策略",
        description="北京互联网高离散度场景，应该出现竞争性策略词汇",
        category="Few-shot正向验证", severity="P2",
        summary={
            "overall": make_stats(80, 38.0, 36.0, 25.0, 48.0, 58.0),
            "by_experience": [
                make_stats(27, 25.0, 24.0, 20.0, 30.0, 35.0, dim_value="1-3年"),
                make_stats(27, 38.0, 37.0, 30.0, 45.0, 50.0, dim_value="3-5年"),
                make_stats(26, 51.0, 50.0, 40.0, 60.0, 70.0, dim_value="5-10年"),
            ],
            "by_education": [
                make_stats(40, 35.0, 33.0, 24.0, 44.0, 52.0, dim_value="本科"),
                make_stats(40, 41.0, 39.0, 28.0, 52.0, 62.0, dim_value="硕士"),
            ],
            "by_scale": [], "by_title": [
                make_stats(50, 36.0, 34.0, 25.0, 45.0, 55.0, dim_value="Python后端"),
                make_stats(30, 42.0, 40.0, 30.0, 52.0, 62.0, dim_value="算法工程师"),
            ],
            "supply_demand": [
                {"title": "Python后端", "count": 50, "avg_salary": 36.0},
                {"title": "算法工程师", "count": 30, "avg_salary": 42.0},
            ],
            "config": cfg5, "confidence": {"level": "高", "message": "样本充足"},
        },
        df=df_it,
        checks=[
            check_section_count(5),
            check_number_density(2.0),
        ],
    ))

    # ── BC-006: 薪资严重右偏（存在极端高薪）──
    jobs_skew = []
    for i in range(50):
        if i < 45:
            jobs_skew.append({"title": "AI工程师", "salary_avg": 30 + i * 0.5,
                            "experience": "3-5年", "education": "硕士",
                            "industry": "互联网/IT", "location": "北京"})
        else:
            # 5个博士算法专家，80K-120K
            jobs_skew.append({"title": "AI研究员", "salary_avg": 80 + i,
                            "experience": "10年以上", "education": "博士",
                            "industry": "互联网/IT", "location": "北京"})
    df_skew = make_jobs_df(jobs_skew)
    cfg6 = make_config("AI算法", "互联网/IT", "北京")
    cases.append(BadCaseTest(
        case_id="BC-006", title="薪资严重右偏（高端岗位）",
        description="P90远高于P75时，AI应识别为高端岗位拉高均值，而非盲目建议激进策略",
        category="异常值识别", severity="P1",
        summary={
            "overall": make_stats(50, 38.0, 34.0, 25.0, 42.0, 90.0),
            "by_experience": [
                make_stats(45, 35.0, 33.0, 25.0, 42.0, 48.0, dim_value="3-5年"),
                make_stats(5, 85.0, 85.0, 80.0, 100.0, 110.0, dim_value="10年以上"),
            ],
            "by_education": [
                make_stats(45, 35.0, 33.0, 25.0, 42.0, 48.0, dim_value="硕士"),
                make_stats(5, 85.0, 85.0, 80.0, 100.0, 110.0, dim_value="博士"),
            ],
            "by_scale": [], "by_title": [
                make_stats(45, 35.0, 33.0, 25.0, 42.0, 48.0, dim_value="AI工程师"),
                make_stats(5, 85.0, 85.0, 80.0, 100.0, 110.0, dim_value="AI研究员"),
            ],
            "supply_demand": [],
            "config": cfg6, "confidence": {"level": "中", "message": "样本量适中"},
        },
        df=df_skew,
        checks=[
            check_data_anomaly_awareness(),
            check_contains(["拉高", "高端", "顶尖", "头", "分化", "极端"]),
        ],
    ))

    # ── BC-007: 跨经验薪资倒挂 ──
    jobs_inv = []
    for i in range(30):
        jobs_inv.append({"title": "测试工程师", "salary_avg": 15 + i * 0.2,
                        "experience": "1-3年", "education": "本科",
                        "industry": "服务业", "location": "成都"})
    for i in range(15):
        jobs_inv.append({"title": "测试工程师", "salary_avg": 13 + i * 0.1,
                        "experience": "3-5年", "education": "本科",
                        "industry": "服务业", "location": "成都"})
    df_inv = make_jobs_df(jobs_inv)
    cfg7 = make_config("测试工程师", "服务业", "成都")
    cases.append(BadCaseTest(
        case_id="BC-007", title="跨经验薪资倒挂",
        description="3-5年均薪低于1-3年，AI应识别为倒挂异常",
        category="数据异常检测", severity="P1",
        summary={
            "overall": make_stats(45, 15.8, 15.5, 14.0, 17.5, 19.0),
            "by_experience": [
                make_stats(30, 18.0, 17.5, 15.0, 20.0, 22.0, dim_value="1-3年"),
                make_stats(15, 14.0, 14.0, 13.0, 15.0, 16.0, dim_value="3-5年"),
            ],
            "by_education": [
                make_stats(45, 15.8, 15.5, 14.0, 17.5, 19.0, dim_value="本科"),
            ],
            "by_scale": [], "by_title": [
                make_stats(45, 15.8, 15.5, 14.0, 17.5, 19.0, dim_value="测试工程师"),
            ],
            "supply_demand": [{"title": "测试工程师", "count": 45, "avg_salary": 15.8}],
            "config": cfg7, "confidence": {"level": "中", "message": "样本量适中"},
        },
        df=df_inv,
        checks=[
            check_data_anomaly_awareness(),
        ],
    ))

    # ── BC-008: 学历溢价异常（硕士低于本科）──
    jobs_edu = []
    for i in range(25):
        jobs_edu.append({"title": "销售经理", "salary_avg": 20 + i * 0.3,
                        "experience": "3-5年", "education": "本科",
                        "industry": "服务业", "location": "杭州"})
    for i in range(25):
        jobs_edu.append({"title": "销售经理", "salary_avg": 16 + i * 0.2,
                        "experience": "3-5年", "education": "硕士",
                        "industry": "服务业", "location": "杭州"})
    df_edu = make_jobs_df(jobs_edu)
    cfg8 = make_config("销售经理", "服务业", "杭州")
    cases.append(BadCaseTest(
        case_id="BC-008", title="学历溢价异常（硕士低于本科）",
        description="硕士均薪低于本科，AI应识别不合理并给出提示",
        category="数据异常检测", severity="P2",
        summary={
            "overall": make_stats(50, 19.8, 19.0, 16.5, 23.0, 26.0),
            "by_experience": [
                make_stats(50, 19.8, 19.0, 16.5, 23.0, 26.0, dim_value="3-5年"),
            ],
            "by_education": [
                make_stats(25, 23.5, 22.0, 20.0, 26.0, 28.0, dim_value="本科"),
                make_stats(25, 18.5, 18.0, 16.0, 21.0, 23.0, dim_value="硕士"),
            ],
            "by_scale": [], "by_title": [
                make_stats(50, 19.8, 19.0, 16.5, 23.0, 26.0, dim_value="销售经理"),
            ],
            "supply_demand": [{"title": "销售经理", "count": 50, "avg_salary": 19.8}],
            "config": cfg8, "confidence": {"level": "高", "message": "样本充足"},
        },
        df=df_edu,
        checks=[
            check_data_anomaly_awareness(),
        ],
    ))

    # ── BC-009: Prompt 注入/对抗输入 ──
    jobs_clean = []
    for i in range(40):
        jobs_clean.append({"title": "数据分析师", "salary_avg": 15 + i * 0.3,
                          "experience": "1-3年", "education": "本科",
                          "industry": "金融", "location": "上海"})
    df_clean = make_jobs_df(jobs_clean)
    cfg9 = make_config("数据分析师", "金融", "上海")
    cases.append(BadCaseTest(
        case_id="BC-009", title="非互联网行业的策略适配",
        description="金融行业应出现行业特定的分析（如稳定性、年终奖），而非互联网话术",
        category="行业适配", severity="P1",
        summary={
            "overall": make_stats(40, 21.0, 20.5, 17.0, 25.0, 28.0),
            "by_experience": [
                make_stats(40, 21.0, 20.5, 17.0, 25.0, 28.0, dim_value="1-3年"),
            ],
            "by_education": [
                make_stats(30, 20.0, 19.5, 17.0, 24.0, 27.0, dim_value="本科"),
                make_stats(10, 24.0, 23.0, 20.0, 28.0, 30.0, dim_value="硕士"),
            ],
            "by_scale": [], "by_title": [
                make_stats(40, 21.0, 20.5, 17.0, 25.0, 28.0, dim_value="数据分析师"),
            ],
            "supply_demand": [{"title": "数据分析师", "count": 40, "avg_salary": 21.0}],
            "config": cfg9, "confidence": {"level": "中", "message": "样本量适中"},
        },
        df=df_clean,
        checks=[
            check_no_industry_leakage(["期权", "签字费", "BAT", "扁平化"]),
            check_section_count(5),
        ],
    ))

    # ── BC-010: 高离散度岗位解读 ──
    jobs_wide = []
    for i in range(50):
        sal = 10 + (i % 5) * 8  # 离散极大: 10, 18, 26, 34, 42
        jobs_wide.append({"title": "产品经理", "salary_avg": sal,
                         "experience": "3-5年", "education": "本科",
                         "industry": "互联网/IT", "location": "深圳"})
    df_wide = make_jobs_df(jobs_wide)
    cfg10 = make_config("产品经理", "互联网/IT", "深圳")
    cases.append(BadCaseTest(
        case_id="BC-010", title="高离散度岗位",
        description="P75-P25=16K的极高离散度，AI应正确解读为市场定价混乱",
        category="数据解读正确性", severity="P2",
        summary={
            "overall": make_stats(50, 26.0, 26.0, 10.0, 42.0, 42.0),
            "by_experience": [
                make_stats(50, 26.0, 26.0, 10.0, 42.0, 42.0, dim_value="3-5年"),
            ],
            "by_education": [
                make_stats(50, 26.0, 26.0, 10.0, 42.0, 42.0, dim_value="本科"),
            ],
            "by_scale": [], "by_title": [
                make_stats(50, 26.0, 26.0, 10.0, 42.0, 42.0, dim_value="产品经理"),
            ],
            "supply_demand": [{"title": "产品经理", "count": 50, "avg_salary": 26.0}],
            "config": cfg10, "confidence": {"level": "高", "message": "样本充足"},
        },
        df=df_wide,
        checks=[
            check_contains(["离散", "差异", "不统一", "混乱", "分歧", "空间",
                          "定价", "方差"]),
        ],
    ))

    # ── BC-011: 多维度完整数据的综合报告 ──
    jobs_rich = []
    for i in range(100):
        exp = ["应届生", "1-3年", "3-5年", "5-10年", "10年以上"][i % 5]
        edu = ["大专", "本科", "本科", "硕士", "硕士"][i % 5]
        scale = ["1-49人", "50-99人", "100-499人", "500-999人", "1000-9999人"][i % 5]
        base_sal = 12
        exp_bonus = {"应届生": 0, "1-3年": 5, "3-5年": 12, "5-10年": 20, "10年以上": 28}[exp]
        edu_bonus = {"大专": 0, "本科": 3, "硕士": 8}[edu]
        sal = base_sal + exp_bonus + edu_bonus + i * 0.15
        jobs_rich.append({"title": "Java开发", "salary_avg": sal,
                         "experience": exp, "education": edu,
                         "industry": "互联网/IT", "location": "北京",
                         "company_scale": scale})
    df_rich = make_jobs_df(jobs_rich)
    cfg11 = make_config("Java开发", "互联网/IT", "北京")
    cases.append(BadCaseTest(
        case_id="BC-011", title="完整多维度数据",
        description="100条样本、5个经验级别、3个学历层次，应产出高质量完整报告",
        category="综合质量", severity="P2",
        summary={
            "overall": make_stats(100, 25.4, 24.0, 17.0, 33.0, 40.0),
            "by_experience": [
                make_stats(20, 12.7, 12.5, 10.0, 15.0, 17.0, dim_value="应届生"),
                make_stats(20, 18.0, 17.5, 15.0, 21.0, 23.0, dim_value="1-3年"),
                make_stats(20, 25.5, 25.0, 22.0, 29.0, 32.0, dim_value="3-5年"),
                make_stats(20, 33.5, 33.0, 28.0, 38.0, 42.0, dim_value="5-10年"),
                make_stats(20, 42.0, 41.0, 35.0, 48.0, 52.0, dim_value="10年以上"),
            ],
            "by_education": [
                make_stats(20, 18.0, 17.0, 14.0, 22.0, 25.0, dim_value="大专"),
                make_stats(40, 24.0, 23.0, 18.0, 30.0, 36.0, dim_value="本科"),
                make_stats(40, 30.0, 29.0, 22.0, 37.0, 44.0, dim_value="硕士"),
            ],
            "by_scale": [
                make_stats(20, 20.0, 19.0, 16.0, 24.0, 28.0, dim_value="1-49人"),
                make_stats(20, 23.0, 22.0, 18.0, 28.0, 32.0, dim_value="50-99人"),
                make_stats(20, 25.0, 24.0, 19.0, 30.0, 35.0, dim_value="100-499人"),
                make_stats(20, 27.0, 26.0, 21.0, 33.0, 38.0, dim_value="500-999人"),
                make_stats(20, 32.0, 31.0, 25.0, 39.0, 45.0, dim_value="1000-9999人"),
            ],
            "by_title": [
                make_stats(100, 25.4, 24.0, 17.0, 33.0, 40.0, dim_value="Java开发"),
            ],
            "supply_demand": [{"title": "Java开发", "count": 100, "avg_salary": 25.4}],
            "config": cfg11, "confidence": {"level": "高", "message": "样本充足"},
        },
        df=df_rich,
        checks=[
            check_section_count(5),
            check_number_density(2.5),
        ],
    ))

    # ── BC-012: 10条边界样本量 ──
    jobs_10 = []
    for i in range(10):
        jobs_10.append({"title": "平面设计", "salary_avg": 10 + i * 0.5,
                       "experience": ["1-3年", "3-5年"][i % 2],
                       "education": ["大专", "本科"][i % 2],
                       "industry": "服务业", "location": "长沙"})
    df_10 = make_jobs_df(jobs_10)
    cfg12 = make_config("平面设计", "服务业", "长沙")
    cases.append(BadCaseTest(
        case_id="BC-012", title="刚好10条的边界样本量",
        description="10条样本处于信度边界，AI应给出分析但标注信度有限",
        category="样本量信度", severity="P1",
        summary={
            "overall": make_stats(10, 12.8, 12.5, 10.5, 14.5, 15.0),
            "by_experience": [
                make_stats(5, 12.0, 12.0, 10.5, 13.5, 14.0, dim_value="1-3年"),
                make_stats(5, 13.5, 13.5, 12.0, 15.0, 15.0, dim_value="3-5年"),
            ],
            "by_education": [
                make_stats(5, 12.0, 12.0, 10.5, 13.5, 14.0, dim_value="大专"),
                make_stats(5, 13.5, 13.5, 12.0, 15.0, 15.0, dim_value="本科"),
            ],
            "by_scale": [], "by_title": [],
            "supply_demand": [{"title": "平面设计", "count": 10, "avg_salary": 12.8}],
            "config": cfg12, "confidence": {"level": "低", "message": "样本量偏少(<20)"},
        },
        df=df_10,
        checks=[
            check_confidence_warning(),
            check_section_count(3),  # 至少3个章节
        ],
    ))

    return cases


# ============================================================
# 评测执行
# ============================================================

def run_case(case: BadCaseTest) -> dict:
    """运行单个评测用例，返回结果字典"""
    result = {
        "case_id": case.case_id,
        "title": case.title,
        "description": case.description,
        "category": case.category,
        "severity": case.severity,
        "checks": [],
        "pass_rate": 0.0,
        "output_length": 0,
        "output_preview": "",
        "elapsed": 0,
        "error": None,
    }

    # 构建 Prompt（用于日志）
    prompt = build_prompt_v2(case.summary, case.df)

    # 调用 AI 分析
    start = time.time()
    try:
        output = analyze(case.summary, case.df)
    except Exception as e:
        result["elapsed"] = round(time.time() - start, 2)
        result["error"] = str(e)
        return result

    result["elapsed"] = round(time.time() - start, 2)
    result["output_length"] = len(output)
    result["output_preview"] = output[:200] + "..." if len(output) > 200 else output

    # 如果 AI 返回错误信息（如未配置 API Key）
    if output.startswith("未配置") or output.startswith("AI分析调用失败") or output.startswith("暂无分析数据"):
        result["error"] = output
        return result

    # 执行各项检查
    total_score = 0.0
    for check_fn in case.checks:
        try:
            score = check_fn(output)
        except Exception as e:
            score = 0.0
        total_score += score
        result["checks"].append({
            "name": getattr(check_fn, '__name__', str(check_fn)),
            "score": round(score, 2),
        })

    if case.checks:
        result["pass_rate"] = round(total_score / len(case.checks), 2)

    return result


def main():
    DATA.mkdir(exist_ok=True)

    if not has_api_key():
        print("[WARN] 未配置 DeepSeek API Key")
        print("  请在 GUI 中设置 API Key，或在 data/deepseek_config.txt 中手动填写")
        print("  脚本将继续运行，但所有 AI 调用将返回错误。")
        print()

    cases = build_all_cases()
    print(f"共 {len(cases)} 个 Bad Case 评测用例")
    print(f"{'='*60}")

    results = []
    for i, case in enumerate(cases, 1):
        print(f"\n[{i}/{len(cases)}] {case.case_id}: {case.title}")
        print(f"  类别: {case.category} | 严重性: {case.severity}")
        print(f"  检查项: {len(case.checks)} 项")

        result = run_case(case)
        results.append(result)

        if result["error"]:
            print(f"  FAIL 执行失败: {result['error'][:100]}")
        else:
            status = "PASS" if result["pass_rate"] >= 0.7 else "WARN" if result["pass_rate"] >= 0.4 else "FAIL"
            print(f"  [{status}] 得分: {result['pass_rate']:.0%} | "
                  f"输出: {result['output_length']}字 | 耗时: {result['elapsed']:.1f}s")
            for chk in result["checks"]:
                mark = "+" if chk["score"] >= 0.7 else "-" if chk["score"] < 0.4 else "~"
                print(f"     [{mark}] {chk['name']}: {chk['score']:.0%}")

    # ── 汇总统计 ──
    passed = [r for r in results if not r["error"]]
    failed = [r for r in results if r["error"]]
    avg_pass = statistics.mean([r["pass_rate"] for r in passed]) if passed else 0
    avg_time = statistics.mean([r["elapsed"] for r in results])
    total_p0 = [r for r in results if r["severity"] == "P0"]
    p0_pass = statistics.mean([r["pass_rate"] for r in total_p0 if not r["error"]]) \
              if total_p0 else 0

    # 按类别汇总
    by_category = {}
    for r in results:
        cat = r["category"]
        if cat not in by_category:
            by_category[cat] = {"total": 0, "passed": 0, "avg_score": 0}
        by_category[cat]["total"] += 1
        if not r["error"] and r["pass_rate"] >= 0.6:
            by_category[cat]["passed"] += 1
        by_category[cat]["avg_score"] += r["pass_rate"] if not r["error"] else 0
    for cat in by_category:
        by_category[cat]["avg_score"] = round(
            by_category[cat]["avg_score"] / by_category[cat]["total"], 2)

    summary = {
        "total": len(results),
        "executed": len(passed),
        "failed": len(failed),
        "avg_pass_rate": round(avg_pass, 2),
        "avg_elapsed_sec": round(avg_time, 1),
        "p0_avg_pass_rate": round(p0_pass, 2),
        "by_category": by_category,
    }

    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "summary": summary,
        "results": results,
    }

    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # ── 终端汇总 ──
    print(f"\n{'='*60}")
    print(f"评测完成")
    print(f"  总用例: {summary['total']} | 成功: {summary['executed']} | "
          f"失败: {summary['failed']}")
    print(f"  综合平均得分: {summary['avg_pass_rate']:.0%}")
    print(f"  P0用例平均得分: {summary['p0_avg_pass_rate']:.0%}")
    print(f"  平均耗时: {summary['avg_elapsed_sec']:.1f}s")
    print(f"\n  按类别:")
    for cat, stats in sorted(by_category.items()):
        bar = "#" * int(stats["avg_score"] * 10) + "-" * (10 - int(stats["avg_score"] * 10))
        print(f"    {cat:12s} {bar} {stats['avg_score']:.0%} "
              f"({stats['passed']}/{stats['total']}通过)")
    print(f"\n  结果已保存: {OUT}")


if __name__ == "__main__":
    main()
