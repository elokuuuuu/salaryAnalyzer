"""DeepSeek AI分析模块"""
import logging
import os
from openai import OpenAI

logger = logging.getLogger(__name__)

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "data", "deepseek_config.txt")

DEFAULT_BASE_URL = "https://api.deepseek.com"


def save_api_key(api_key: str, base_url: str = DEFAULT_BASE_URL):
    os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        f.write(f"{api_key}\n{base_url}")


def load_config() -> tuple:
    if not os.path.exists(CONFIG_FILE):
        return "", DEFAULT_BASE_URL
    try:
        with open(CONFIG_FILE, "r") as f:
            lines = [l.strip() for l in f.readlines() if l.strip()]
        api_key = lines[0] if len(lines) > 0 else ""
        base_url = lines[1] if len(lines) > 1 else DEFAULT_BASE_URL
        return api_key, base_url
    except Exception:
        return "", DEFAULT_BASE_URL


def has_api_key() -> bool:
    key, _ = load_config()
    return bool(key)


def build_prompt(summary: dict, df) -> str:
    overall = summary.get("overall")
    if overall is None or overall.count == 0:
        return ""

    lines = ["你是一位资深薪酬分析顾问。以下是基于招聘数据的行业薪资分析，请给出专业洞察和建议。"]

    lines.append(f"\n## 整体数据")
    lines.append(f"- 样本量: {overall.count} 条")
    lines.append(f"- 平均月薪: {overall.mean}K, 中位数: {overall.median}K")
    lines.append(f"- P25: {overall.p25}K, P75: {overall.p75}K, P90: {overall.p90}K")

    by_exp = summary.get("by_experience", [])
    if by_exp:
        lines.append("\n## 按经验水平")
        for s in by_exp:
            lines.append(f"- {s.dimension_value}: 均{s.mean}K / 中{s.median}K / 样本{s.count}")

    by_edu = summary.get("by_education", [])
    if by_edu:
        lines.append("\n## 按学历")
        for s in by_edu:
            lines.append(f"- {s.dimension_value}: 均{s.mean}K / 中{s.median}K / 样本{s.count}")

    by_title = summary.get("by_title", [])[:10]
    if by_title:
        lines.append("\n## 热门岗位薪资(TOP10)")
        for s in by_title:
            lines.append(f"- {s.dimension_value}: 均{s.mean}K / 中{s.median}K / 样本{s.count}")

    sd = summary.get("supply_demand", [])[:10]
    if sd:
        lines.append("\n## 岗位供需(招聘数量)")
        for item in sd:
            lines.append(f"- {item['title']}: 招聘{item['count']}个, 均薪{item['avg_salary']}K")

    lines.append("""
请从以下角度给出简洁专业的分析（控制在500字以内）：

1. **整体薪资水平评估**：该行业/地区薪资处于什么水平？与市场基准对比如何？
2. **关键发现**：经验、学历、岗位之间薪资差异的核心洞察（2-3条）
3. **供需热点**：哪些岗位需求旺盛？薪资竞争力如何？
4. **招聘建议**：对企业的薪酬策略给出1-2条实用建议

请用中文输出，语言简洁直接，避免套话。""")

    return "\n".join(lines)


def analyze(summary: dict, df) -> str:
    api_key, base_url = load_config()
    if not api_key:
        return "未配置DeepSeek API Key,请在GUI点击「设置API Key」输入Key"

    prompt = build_prompt(summary, df)
    if not prompt:
        return "暂无分析数据, 请先执行抓取与分析"

    try:
        client = OpenAI(api_key=api_key, base_url=base_url)
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "你是一位专业的薪酬分析顾问，基于数据给出简洁、有洞见的分析。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
            max_tokens=800,
        )
        result = response.choices[0].message.content
        logger.info("AI分析完成(%d chars)", len(result))
        return result
    except Exception as e:
        logger.error("AI分析失败: %s", e)
        return f"AI分析调用失败: {str(e)}"
