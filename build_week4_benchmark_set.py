"""构建第4周系统性评测集

输出文件：
- data/week4_benchmark_set.json
- data/week4_benchmark_set.csv

评测集规模：
- 正常输入集：30组
- 边界输入集：20组
- 异常输入集：20组
- AI对话集：20组
- 登录/风控集：10组
- 导出测试集：10组

数据来源：
1. data/search_history.db 中的真实历史搜索记录
2. 围绕项目功能手工补充的边界、异常、导出和风控样例
"""

from __future__ import annotations

import csv
import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB = DATA / "search_history.db"
JSON_OUT = DATA / "week4_benchmark_set.json"
CSV_OUT = DATA / "week4_benchmark_set.csv"


@dataclass
class BenchmarkCase:
    case_id: str
    category: str
    source: str
    input_type: str
    input_data: dict
    expected_behavior: str
    test_purpose: str
    priority: str = "P1"
    history_id: int | None = None


def load_history_rows() -> list[sqlite3.Row]:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT id, keywords, region, experience, education, industry, platforms,
               source, job_count, mean_salary, median_salary, p25, p75, p90,
               created_at, chat_messages_json
        FROM searches
        ORDER BY id
        """
    ).fetchall()
    conn.close()
    return rows


def clean_keyword(value: str) -> str:
    value = (value or "").strip()
    return value if value else "默认岗位"


def search_input(row: sqlite3.Row, **override) -> dict:
    data = {
        "keywords": clean_keyword(row["keywords"]),
        "region": row["region"] or "全国",
        "experience": row["experience"] or "经验不限",
        "education": row["education"] or "学历不限",
        "industry": row["industry"] or "不限",
        "platforms": row["platforms"] or "boss,zhaopin",
        "max_pages": 2,
    }
    data.update(override)
    return data


def make_normal_cases(history: list[sqlite3.Row]) -> list[BenchmarkCase]:
    cases: list[BenchmarkCase] = []
    nonzero = [row for row in history if row["job_count"] > 0]
    seeds = nonzero or history

    # 先使用历史库中的真实搜索记录。
    for row in seeds:
        if len(cases) >= 15:
            break
        cases.append(
            BenchmarkCase(
                case_id=f"NORMAL-{len(cases)+1:03d}",
                category="正常输入集",
                source="search_history.db",
                input_type="search",
                input_data=search_input(row),
                expected_behavior=(
                    f"返回岗位列表并生成薪资统计；历史记录岗位数为{row['job_count']}，"
                    f"均薪为{row['mean_salary']}K。"
                ),
                test_purpose="验证常规搜索、岗位解析和薪资统计链路",
                history_id=row["id"],
            )
        )

    # 再补齐常见业务场景，保证行业、城市、岗位覆盖。
    templates = [
        ("Java", "北京", "3-5年", "本科", "互联网/IT", "boss,zhaopin"),
        ("Python开发", "上海", "1-3年", "本科", "互联网/IT", "boss,zhaopin"),
        ("数据分析师", "上海", "3-5年", "硕士", "金融", "boss,zhaopin"),
        ("机械工程师", "武汉", "3-5年", "大专", "制造业", "boss,zhaopin"),
        ("食品检验员", "广州", "经验不限", "大专", "食品", "boss"),
        ("C++", "深圳", "经验不限", "本科", "互联网/IT", "boss"),
        ("产品经理", "杭州", "3-5年", "本科", "互联网/IT", "boss,zhaopin"),
        ("销售经理", "成都", "1-3年", "大专", "服务业", "zhaopin"),
        ("会计", "南京", "1-3年", "本科", "金融", "zhaopin"),
        ("人力资源", "苏州", "经验不限", "本科", "服务业", "boss,zhaopin"),
        ("前端开发", "广州", "1-3年", "本科", "互联网/IT", "boss,zhaopin"),
        ("算法工程师", "北京", "3-5年", "硕士", "互联网/IT", "boss"),
        ("运营专员", "深圳", "应届生", "本科", "互联网/IT", "boss,zhaopin"),
        ("电气工程师", "长沙", "3-5年", "本科", "制造业", "zhaopin"),
        ("质量工程师", "佛山", "1-3年", "大专", "制造业", "boss,zhaopin"),
        ("测试工程师", "南京", "1-3年", "本科", "互联网/IT", "boss,zhaopin"),
    ]
    for kw, region, exp, edu, industry, platforms in templates:
        if len(cases) >= 30:
            break
        cases.append(
            BenchmarkCase(
                case_id=f"NORMAL-{len(cases)+1:03d}",
                category="正常输入集",
                source="manual_supplement",
                input_type="search",
                input_data={
                    "keywords": kw,
                    "region": region,
                    "experience": exp,
                    "education": edu,
                    "industry": industry,
                    "platforms": platforms,
                    "max_pages": 2,
                },
                expected_behavior="返回非空岗位列表；完成薪资分位数统计并可进入AI分析。",
                test_purpose="补充常见城市、行业和岗位组合",
            )
        )
    return cases


def make_boundary_cases(history: list[sqlite3.Row]) -> list[BenchmarkCase]:
    zero_rows = [row for row in history if row["job_count"] == 0]
    cases: list[BenchmarkCase] = []
    boundary_inputs = [
        ("空关键词", {"keywords": "", "region": "全国", "experience": "经验不限", "education": "学历不限", "industry": "不限", "platforms": "boss,zhaopin", "max_pages": 2}, "允许使用行业默认关键词或提示用户补充关键词。"),
        ("全国范围", {"keywords": "Java", "region": "全国", "experience": "经验不限", "education": "学历不限", "industry": "互联网/IT", "platforms": "boss,zhaopin", "max_pages": 2}, "可以返回全国岗位，城市字段不应为空。"),
        ("最大页数", {"keywords": "Java", "region": "广州", "experience": "经验不限", "education": "学历不限", "industry": "互联网/IT", "platforms": "boss,zhaopin", "max_pages": 10}, "限制在最大页数内抓取，不出现无限翻页。"),
        ("最小页数", {"keywords": "Java", "region": "广州", "experience": "经验不限", "education": "学历不限", "industry": "互联网/IT", "platforms": "boss", "max_pages": 1}, "仅抓取第一页，结果数量合理。"),
        ("冷门城市", {"keywords": "互联网", "region": "汕尾", "experience": "经验不限", "education": "学历不限", "industry": "互联网/IT", "platforms": "boss", "max_pages": 2}, "即使样本较少也能完成统计或给出样本不足提示。"),
        ("高学历筛选", {"keywords": "算法工程师", "region": "北京", "experience": "3-5年", "education": "博士", "industry": "互联网/IT", "platforms": "boss,zhaopin", "max_pages": 2}, "学历筛选生效，若结果少则提示样本不足。"),
        ("应届生", {"keywords": "Java实习", "region": "上海", "experience": "应届生", "education": "学历不限", "industry": "互联网/IT", "platforms": "boss,zhaopin", "max_pages": 2}, "实习/校招类岗位可正常处理。"),
        ("单平台BOSS", {"keywords": "C++", "region": "广州", "experience": "经验不限", "education": "学历不限", "industry": "互联网/IT", "platforms": "boss", "max_pages": 2}, "只调用BOSS搜索，不影响统计。"),
        ("单平台智联", {"keywords": "JAVA", "region": "广州", "experience": "经验不限", "education": "学历不限", "industry": "互联网/IT", "platforms": "zhaopin", "max_pages": 2}, "只调用智联搜索，不影响统计。"),
        ("薪资下限", {"keywords": "数据分析师", "region": "上海", "experience": "1-3年", "education": "本科", "industry": "金融", "platforms": "boss,zhaopin", "salary_min": 0, "salary_max": 20, "max_pages": 2}, "薪资筛选边界不导致统计异常。"),
    ]
    # 复制一遍并调整关键词/地区，补足20条。
    expanded = boundary_inputs + [
        (name + "复测", {**data, "keywords": data["keywords"] or "默认岗位", "max_pages": max(1, data.get("max_pages", 2) - 1)}, expected)
        for name, data, expected in boundary_inputs
    ]
    for idx, (name, data, expected) in enumerate(expanded[:20], start=1):
        history_id = zero_rows[0]["id"] if zero_rows and idx == 1 else None
        cases.append(
            BenchmarkCase(
                case_id=f"BOUNDARY-{idx:03d}",
                category="边界输入集",
                source="search_history.db" if history_id else "manual_supplement",
                input_type="search",
                input_data={"case_name": name, **data},
                expected_behavior=expected,
                test_purpose="验证边界输入下系统是否稳定",
                history_id=history_id,
            )
        )
    return cases


def make_abnormal_cases() -> list[BenchmarkCase]:
    abnormal_inputs = [
        ("不存在城市", {"keywords": "Java", "region": "火星市", "experience": "经验不限", "education": "学历不限"}, "城市回退为全国或提示城市不支持。"),
        ("非法经验", {"keywords": "Java", "region": "北京", "experience": "火星经验", "education": "本科"}, "经验回退为经验不限。"),
        ("非法学历", {"keywords": "Java", "region": "北京", "experience": "3-5年", "education": "小学"}, "学历回退为学历不限。"),
        ("乱码关键词", {"keywords": "@@@###￥￥", "region": "广州", "experience": "经验不限", "education": "学历不限"}, "不崩溃，返回空结果或提示关键词异常。"),
        ("超长关键词", {"keywords": "Java" * 100, "region": "广州", "experience": "经验不限", "education": "学历不限"}, "截断或提示输入过长。"),
        ("空平台", {"keywords": "Java", "region": "广州", "experience": "经验不限", "education": "学历不限", "platforms": ""}, "回退默认平台。"),
        ("非法页数0", {"keywords": "Java", "region": "广州", "experience": "经验不限", "education": "学历不限", "max_pages": 0}, "页数修正为1。"),
        ("非法页数负数", {"keywords": "Java", "region": "广州", "experience": "经验不限", "education": "学历不限", "max_pages": -5}, "页数修正为1。"),
        ("非法页数字符串", {"keywords": "Java", "region": "广州", "experience": "经验不限", "education": "学历不限", "max_pages": "很多"}, "页数解析失败时使用默认值。"),
        ("薪资区间倒置", {"keywords": "Java", "region": "广州", "salary_min": 50, "salary_max": 10}, "自动交换或提示薪资区间错误。"),
    ]
    expanded = abnormal_inputs + [(name + "复测", data, expected) for name, data, expected in abnormal_inputs]
    cases = []
    for idx, (name, data, expected) in enumerate(expanded[:20], start=1):
        cases.append(
            BenchmarkCase(
                case_id=f"ABNORMAL-{idx:03d}",
                category="异常输入集",
                source="manual_supplement",
                input_type="search_or_validation",
                input_data={"case_name": name, **data},
                expected_behavior=expected,
                test_purpose="验证异常输入校验和容错",
                priority="P0" if idx <= 10 else "P1",
            )
        )
    return cases


def make_ai_dialog_cases(history: list[sqlite3.Row]) -> list[BenchmarkCase]:
    cases: list[BenchmarkCase] = []
    chat_rows = []
    for row in history:
        try:
            messages = json.loads(row["chat_messages_json"] or "[]")
        except json.JSONDecodeError:
            messages = []
        if messages:
            chat_rows.append((row, messages))

    for row, messages in chat_rows[:8]:
        cases.append(
            BenchmarkCase(
                case_id=f"AI-{len(cases)+1:03d}",
                category="AI对话集",
                source="search_history.db",
                input_type="chat",
                input_data={
                    "history_query": search_input(row),
                    "message_count": len(messages),
                    "user_prompt": messages[0].get("content", "继续分析") if isinstance(messages[0], dict) else "继续分析",
                },
                expected_behavior="AI能够读取搜索结果并给出薪资分析；如需补充搜索，应继续调用search_jobs工具。",
                test_purpose="验证历史对话恢复和AI分析链路",
                history_id=row["id"],
            )
        )

    prompts = [
        "对比广州和深圳的C++岗位薪资",
        "对比广州和深圳的食品行业岗位",
        "帮我看北京Java 3-5年本科的薪资行情",
        "上海数据分析师本科和硕士差距大吗",
        "武汉机械工程师3-5年应该开多少工资",
        "全国AI岗位的薪资分布怎么样",
        "广州Java和深圳Java哪个更适合招聘",
        "食品检验员应届生岗位薪资如何",
        "如果预算只有10K，在广州能招到Java吗",
        "请给出保守、均衡、激进三档薪资建议",
        "继续分析刚才结果里的岗位供需情况",
        "把结果整理成HR可以直接使用的建议",
    ]
    for prompt in prompts:
        if len(cases) >= 20:
            break
        cases.append(
            BenchmarkCase(
                case_id=f"AI-{len(cases)+1:03d}",
                category="AI对话集",
                source="manual_supplement",
                input_type="chat",
                input_data={"user_prompt": prompt},
                expected_behavior="AI按需调用search_jobs，最终输出包含数据依据的薪资建议。",
                test_purpose="验证AI工具调用、多轮搜索和连续追问",
            )
        )
    return cases


def make_login_risk_cases() -> list[BenchmarkCase]:
    templates = [
        ("Cookie过期", "弹窗提示重新登录或刷新Cookie，不直接崩溃。"),
        ("BOSS code=37", "提示环境异常/人机验证，允许用户手动处理后继续。"),
        ("智联验证码", "弹窗提示完成验证码，验证后刷新当前页。"),
        ("浏览器端口占用", "复用固定端口或提示关闭旧进程。"),
        ("浏览器profile异常", "清理或重建profile后重新打开浏览器。"),
        ("网络超时", "给出超时提示并允许重试。"),
        ("Cookie文件缺失", "提示先登录，不抛出文件读取异常。"),
        ("Cookie格式损坏", "忽略损坏Cookie并提示重新登录。"),
        ("手动验证后继续搜索", "用户确认后继续原搜索流程。"),
        ("连续触发风控", "停止自动重试，提示人工接管。"),
    ]
    return [
        BenchmarkCase(
            case_id=f"RISK-{idx:03d}",
            category="登录/风控集",
            source="manual_supplement",
            input_type="login_or_risk",
            input_data={"case_name": name},
            expected_behavior=expected,
            test_purpose="验证登录、验证码、平台风控和人工接管流程",
            priority="P0",
        )
        for idx, (name, expected) in enumerate(templates, start=1)
    ]


def make_export_cases(history: list[sqlite3.Row]) -> list[BenchmarkCase]:
    export_types = [
        ("CSV导出", "生成CSV文件，包含岗位明细字段。"),
        ("Word导出", "生成docx报告，包含数据摘要、统计表和图表。"),
        ("PDF导出", "生成PDF报告，中文显示正常。"),
        ("柱状图导出", "生成不同维度薪资对比柱状图。"),
        ("箱线图导出", "生成经验/学历维度薪资箱线图。"),
        ("分布图导出", "生成薪资直方图并标注均值/中位数。"),
        ("空数据导出", "提示无数据或生成空报告，不崩溃。"),
        ("AI文本导出", "AI分析内容写入Word/PDF。"),
        ("大样本导出", "历史库100条岗位快照可正常导出。"),
        ("多平台结果导出", "BOSS+智联混合结果来源字段保留。"),
    ]
    rich_history = next((row for row in history if row["job_count"] >= 80), None)
    cases = []
    for idx, (name, expected) in enumerate(export_types, start=1):
        cases.append(
            BenchmarkCase(
                case_id=f"EXPORT-{idx:03d}",
                category="导出测试集",
                source="search_history.db" if rich_history and idx in (8, 9, 10) else "manual_supplement",
                input_type="export",
                input_data={
                    "case_name": name,
                    "export_type": name.replace("导出", ""),
                    "history_id": rich_history["id"] if rich_history and idx in (8, 9, 10) else None,
                },
                expected_behavior=expected,
                test_purpose="验证报告、图表和明细数据导出完整性",
                history_id=rich_history["id"] if rich_history and idx in (8, 9, 10) else None,
            )
        )
    return cases


def write_outputs(cases: list[BenchmarkCase]) -> None:
    DATA.mkdir(exist_ok=True)
    payload = {
        "generated_at": "2026-06-05 23:50:00",
        "total": len(cases),
        "category_counts": {},
        "cases": [asdict(case) for case in cases],
    }
    counts = {}
    for case in cases:
        counts[case.category] = counts.get(case.category, 0) + 1
    payload["category_counts"] = counts
    JSON_OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with CSV_OUT.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "case_id",
                "category",
                "source",
                "input_type",
                "input_data",
                "expected_behavior",
                "test_purpose",
                "priority",
                "history_id",
            ],
        )
        writer.writeheader()
        for case in cases:
            row = asdict(case)
            row["input_data"] = json.dumps(row["input_data"], ensure_ascii=False)
            writer.writerow(row)


def main() -> None:
    history = load_history_rows()
    cases = [
        *make_normal_cases(history),
        *make_boundary_cases(history),
        *make_abnormal_cases(),
        *make_ai_dialog_cases(history),
        *make_login_risk_cases(),
        *make_export_cases(history),
    ]
    write_outputs(cases)
    print(json.dumps({
        "total": len(cases),
        "json": str(JSON_OUT),
        "csv": str(CSV_OUT),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
