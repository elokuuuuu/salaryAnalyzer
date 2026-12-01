"""DeepSeek AI分析模块"""
import logging
import os
from openai import OpenAI

import paths

logger = logging.getLogger(__name__)

CONFIG_FILE = paths.data_path("deepseek_config.txt")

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


# ── 行业知识缓存（避免重复API调用）──
_INDUSTRY_CONTEXT_CACHE: dict[str, str] = {}


def _generate_industry_context(industry: str) -> str:
    """调用AI生成行业特定的薪酬分析上下文（带缓存）

    用于在分析前让AI建立行业认知，替代静态Few-shot示例中的互联网术语。
    对非互联网行业，生成专属的激励方式、术语和关注点。
    """
    if not industry or industry in ("不限", "互联网/IT", "电子商务",
                                     "计算机软件", "计算机硬件", "网络游戏"):
        return ""  # 互联网行业不需要额外上下文

    # 命中缓存
    if industry in _INDUSTRY_CONTEXT_CACHE:
        logger.info("行业上下文命中缓存: %s", industry)
        return _INDUSTRY_CONTEXT_CACHE[industry]

    api_key, base_url = load_config()
    if not api_key:
        return ""

    prompt = (
        f'你是{industry}行业的资深HRBP。请用150字以内简要介绍该行业的薪酬与招聘特点：\n'
        f'1. 常用激励方式（注意：不用互联网的期权/签字费/RSU）\n'
        f'2. 招聘术语（3-5个该行业HR常用关键词，用顿号分隔）\n'
        f'3. 薪资谈判核心关注点\n'
        f'直接输出，不用标题。'
    )

    try:
        client = OpenAI(api_key=api_key, base_url=base_url)
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=250,
        )
        context = response.choices[0].message.content.strip()
        _INDUSTRY_CONTEXT_CACHE[industry] = context
        logger.info("行业上下文已生成: %s (%d chars)", industry, len(context))
        return context
    except Exception as e:
        logger.warning("行业上下文生成失败(%s): %s", industry, e)
        return ""


def build_prompt(summary: dict, df) -> str:
    overall = summary.get("overall")
    if overall is None or overall.count == 0:
        return ""

    lines = [
        "你是一位资深薪酬顾问，正在为一家企业的HR团队提供招聘薪酬决策支持。",
        "请基于下面的真实招聘数据，给出具体、可量化、可直接用于offer决策的分析建议。",
        "避免泛泛而谈，每个结论都要带具体数字。",
    ]

    # ── 整体数据 ──
    lines.append(f"\n## 整体数据")
    lines.append(f"- 样本量: {overall.count} 条 | 均薪: {overall.mean}K | 中位数: {overall.median}K")
    if overall.count >= 10:
        lines.append(f"- 分位: P25={overall.p25}K | P50={overall.median}K | P75={overall.p75}K | P90={overall.p90}K")
        dispersion = round(overall.p75 - overall.p25, 1)
        lines.append(f"- 薪资离散度(P75-P25): {dispersion}K（值越大说明市场定价越不统一）")
    else:
        # 样本<10时不提供分位值，从源头防止AI引用无统计意义的分位数
        lines.append("- 分位值和离散度因样本量不足，不予提供。请勿在报告中引用P25/P50/P75/P90。")

    # ── 行业对标（从config取基准数据） ──
    try:
        from config import JOB_SALARY_BASE, CITY_SALARY_MULTIPLIER
        industry = getattr(summary.get("config", None), "industry", "")
        region = getattr(summary.get("config", None), "region", "全国")
        city_mult = CITY_SALARY_MULTIPLIER.get(region, 0.88)
        lines.append(f"\n## 市场基准参考")
        lines.append(f"- 目标城市: {region}（薪资系数: {city_mult}，1.0=北京基准）")
        if industry and industry in JOB_SALARY_BASE:
            lines.append(f"- {industry}行业基准岗位数: {len(JOB_SALARY_BASE[industry])}个")
    except Exception:
        pass

    # ── 经验维度 + 成长性 ──
    by_exp = summary.get("by_experience", [])
    if by_exp:
        lines.append("\n## 按经验水平（含薪资成长性）")
        for s in by_exp:
            lines.append(f"- {s.dimension_value}: 均{s.mean}K / 中{s.median}K / P75={s.p75}K / 样本{s.count}")
        # 计算相邻级别涨幅
        if len(by_exp) >= 2:
            growth_lines = []
            for i in range(len(by_exp) - 1):
                curr, next_ = by_exp[i], by_exp[i + 1]
                if curr.mean > 0:
                    growth = round((next_.mean - curr.mean) / curr.mean * 100, 1)
                    growth_lines.append(f"{curr.dimension_value}→{next_.dimension_value}: {growth}%")
            if growth_lines:
                lines.append(f"跨级涨幅: " + " | ".join(growth_lines))

    # ── 学历维度 + 溢价 ──
    by_edu = summary.get("by_education", [])
    if by_edu:
        lines.append("\n## 按学历（含学历溢价）")
        for s in by_edu:
            lines.append(f"- {s.dimension_value}: 均{s.mean}K / 中{s.median}K / 样本{s.count}")
        # 本科为基准计算溢价
        ug_mean = next((s.mean for s in by_edu if s.dimension_value == "本科"), 0)
        if ug_mean > 0:
            premiums = []
            for s in by_edu:
                premium = round((s.mean - ug_mean) / ug_mean * 100, 1)
                premiums.append(f"{s.dimension_value}: {premium}%")
            lines.append(f"学历溢价(vs本科): " + " | ".join(premiums))

    # ── 公司规模维度 ──
    by_scale = summary.get("by_scale", [])
    if by_scale:
        lines.append("\n## 按公司规模")
        for s in by_scale:
            lines.append(f"- {s.dimension_value}: 均{s.mean}K / 中{s.median}K / 样本{s.count}")

    # ── 热门岗位详情 ──
    by_title = summary.get("by_title", [])[:10]
    if by_title:
        lines.append("\n## 热门岗位薪资明细(TOP10)")
        for s in by_title:
            spread = round(s.p75 - s.p25, 1)
            lines.append(f"- {s.dimension_value}: 均{s.mean}K / 中{s.median}K / P25={s.p25}K / P75={s.p75}K / 离散度{spread}K / 样本{s.count}")

    # ── 供需数据 ──
    sd = summary.get("supply_demand", [])[:10]
    if sd:
        lines.append("\n## 岗位供需(按招聘数量排名)")
        for item in sd:
            lines.append(f"- {item['title']}: 招聘量{item['count']}个, 均薪{item['avg_salary']}K")

    # ── 按行业分类的岗位数据（如果有） ──
    by_industry = summary.get("by_industry", [])
    if by_industry:
        lines.append("\n## 按行业")
        for s in by_industry[:8]:
            lines.append(f"- {s.dimension_value}: 均{s.mean}K / 中{s.median}K / 样本{s.count}")

    # ── 输出要求（HR决策导向，样本量分级）──
    if overall.count < 10:
        # 极小样本：不用任何五章节模板，AI不会看到"P25/P50/P75/激进策略"等字眼
        lines.append(f"""

⚠️ 样本量严重不足（仅{overall.count}条）。你必须按以下结构输出「数据快照」：

## 一、市场概况（仅供参考）
- 用自然语言描述当前的岗位和城市特征
- 可以引用均薪和中位数，但每个数字后标注「（仅供参考，样本仅{overall.count}条）」

## 二、数据限制说明
- 明确告知HR：所有统计量仅代表这{overall.count}条搜索结果的快照，不代表市场
- 强调不可用于offer薪资决策

## （可选）三、扩大搜索建议
- 具体建议如何调整搜索条件以获取更多数据

总字数控制在300-400字。直接输出，不要复述数据表格。""")
    else:
        # 正常/小样本：五章节报告模板
        lines.append("""
请以「薪酬顾问报告」格式输出，每部分必须包含具体数字，不要空洞的建议：

## 一、市场薪酬定位
- 该行业/地区整体薪资处于什么水平？（用P25/P50/P75描述）
- 如果你的预算在P25/P50/P75，分别代表什么竞争力？（保守/跟随/激进）

## 二、关键岗位薪资建议（最重要）
按岗位逐个给出：
- **建议薪资区间**：保守策略(能招到人)、均衡策略(有竞争力)、激进策略(抢人) 分别多少钱
- **薪资弹性**：该岗位P75-P25差值大不大？大的话说明什么？
- **谈判策略**：这个岗位候选人多不多？薪资空间大不大？适合什么样的激励方式？

## 三、薪资成长性与人才梯队
- 哪些经验/学历跃迁带来的薪资涨幅最大？
- 哪个阶段是薪资天花板？（涨幅开始放缓的节点）
- 内部晋升和外部跳槽的薪资差异预判

## 四、招聘难度与预算分配
- 哪个岗位招聘量大但薪资离散度高？可能意味着什么？
- 如果预算有限，优先保哪个岗位、哪个可以放宽？
- 是否存在"高薪低配"或"低薪高配"的异常岗位？

## 五、决策建议
- 给HR的薪酬策略一句话总结
- 预算分配优先级排序
- 需要重点关注的风险点（薪资倒挂、市场过热等）

请直接输出，不用复述数据表格。每个结论都要带数字依据。总字数600-800字。""")

    # ── 小样本信度约束（10 ≤ count < 20：每章末尾强制附加信度声明）──
    if 10 <= overall.count < 20:
        # 小样本：每章末尾强制附加信度声明
        conf_msg = (
            f"[信度约束 — 样本量仅{overall.count}条] "
            "你可以在报告中引用分位值，但必须在每个章节末尾（一至五每个章节）附上信度声明，"
            "格式为：「[信度说明] 以上结论基于{overall.count}条样本，统计趋势可参考但分位数值存在偏差可能，"
            "建议扩大搜索范围后重新验证。」"
            "同时，在三档策略建议章节（第二章）中提醒HR：当前样本量不足以精确锚定薪资档位，"
            "建议在实际出价前补充更大范围的搜索。"
        )
        lines.append("\n" + conf_msg)

    # ── 高端岗位参考（P3改进：展示被剔除的高端值）──
    if hasattr(df, 'attrs') and 'removed_outliers' in df.attrs:
        removed = df.attrs['removed_outliers']
        if not removed.empty:
            lines.append("\n## 高端岗位参考（被分组清洗排除，可能代表市场顶尖水平）")
            for _, row in removed.iterrows():
                lines.append(
                    f"- {row['title']} @ {row['company']}: "
                    f"{row['salary_avg']}K | {row['experience']} | {row['education']} | {row['company_scale']}"
                )
            lines.append(
                "以上岗位因薪资远超同级水平被单独列出，不属于常规统计范围。"
                "如招聘目标包含此类高端人才，请以这些数据为参考单独定价。"
            )

    return "\n".join(lines)


def build_prompt_v2(summary: dict, df) -> str:
    """Few-shot增强版Prompt — 加入2个高质量示例，引导模型输出。

    P1改进：行业边界声明 + 动态示例适配。
    根据搜索配置的行业字段，在示例前注入行业适用边界声明，
    防止互联网专属话术（期权/签字费）泄漏到传统行业。
    """
    base = build_prompt(summary, df)
    if not base:
        return ""

    # ── 行业感知（P1改进：动态行业上下文 + Few-shot语义隔离）──
    try:
        config = summary.get("config")
        industry = getattr(config, "industry", "") if config else ""
    except Exception:
        industry = ""

    # 判断是否为互联网/IT行业
    is_internet = industry in ("互联网/IT", "电子商务", "计算机软件",
                                "计算机硬件", "网络游戏")

    # ── 非互联网行业：AI实时生成行业定制知识（替代静态边界声明）──
    dynamic_context = ""
    if not is_internet and industry and industry != "不限":
        dynamic_context = _generate_industry_context(industry)
        if dynamic_context:
            dynamic_context = f"""
---

## 行业定制知识（AI实时生成 — {industry}行业）

以下是针对{industry}行业的薪酬与招聘特点，请以此作为分析的主要参考：

{dynamic_context}

**重要：上述{industry}行业知识优先于下方的静态示例。报告中的激励方式、术语和策略必须以{industry}行业特点为准。**"""
            logger.info("动态行业上下文已注入: %s (%d chars)", industry, len(dynamic_context))

    # ── 静态边界声明（作为兜底，当动态上下文不可用时）──
    if dynamic_context:
        # 有动态上下文时，简化静态声明，仅作结构参考说明
        industry_boundary = """
---

## 参考示例（学习报告结构，行业策略以上方「行业定制知识」为准）

以下两个示例仅用于学习报告的**结构和数据引用方式**，行业特定的策略和术语请以上方的「行业定制知识」为准。"""
    else:
        # 无动态上下文时，使用完整静态声明
        industry_boundary = """
---

## 参考示例（学习以下报告的质量标准）

**⚠️ 行业适用边界声明：**
- 示例1（互联网/IT·深圳）的策略——股权激励等——**仅适用于互联网/IT/科技行业**。
  传统行业（制造业、金融、教育、物流、建筑等）应使用项目奖金、绩效分红、技术津贴等方式替代。
- 示例2（制造业·武汉）的策略——项目成长性、技术管理双通道——适用于制造、建筑、物流等传统实体行业。"""

        if is_internet:
            industry_boundary += """
- 当前搜索行业为互联网/IT，请重点参考示例1的薪资策略和激励方式。"""
        elif industry and industry != "不限":
            industry_boundary += f"""
- 当前搜索行业为「{industry}」，请参考示例2的传统行业分析方式，避免套用示例1的互联网策略。"""

    # 组合：动态上下文 + 静态声明（动态在前，作为正向引导）
    header = dynamic_context + industry_boundary if dynamic_context else industry_boundary

    # ── 示例1：互联网/IT · 深圳 · Python开发 ──
    example_internet = """
### 示例1：互联网/IT · 深圳 · Python开发

## 一、市场薪酬定位
深圳Python开发岗位整体薪资处于全国第一梯队。P25=18.2K说明即使保守招聘，也需要18K以上预算才能覆盖75%的市场候选人。P50=25.5K是市场跟随线，低于此将丧失对中等资历候选人的吸引力。P75=35.0K意味着激进策略需要准备35K+，才能争夺前25%的优质人才。离散度16.8K偏高，反映市场对此岗位的定价尚未统一。

## 二、关键岗位薪资建议
**Python后端（123条）**：保守23K/均衡30K/激进38K。P75-P25=17K，弹性大，说明不同公司对同一岗位的薪资锚定差异显著。候选人供给充足（123条），但高离散度意味着单纯加钱不一定有效——需要配合明确的技术栈方向吸引对口人才。
**数据分析师（68条）**：保守15K/均衡19K/激进25K。P75-P25=10K，弹性适中。招聘量不大但均薪偏低，提示该岗位在样本中偏向初级。可考虑用此岗位作为校招入口，降低团队整体成本。

## 三、薪资成长性
3-5年→5-10年涨幅达42.3%，是成长最快的阶段，建议在此阶段加大激励锁定核心人才。5-10年→10年以上涨幅仅8%，出现明显天花板，高阶人才需要晋升通道而非涨薪来激励。本科→硕士溢价18.5%，硕士招聘ROI较高，适合关键技术岗位。

## 四、招聘难度与预算分配
优先级排序：①Python后端（招聘量大、离散度高、是核心岗位，预算必须保）→ ②数据分析师（ROI高、预算可适当放宽）→ ③产品经理（招聘量小且均薪已偏高，可观望）。注意Python后端存在"高薪低配"现象：部分公司开出30K+但只要求1-3年经验，可能是急招信号，需警惕离职率高。

## 五、决策建议
一句话：深圳Python开发市场是典型的"高薪争夺战"，建议以P50=25.5K为基准线，核心岗位加码到P75=35K，用股权激励而非纯现金与头部企业抢人。风险点：离散度16.8K意味着部分候选人的期望薪资可能远超市场均值，面试前务必确认期望区间。"""

    # ── 示例2：制造业 · 武汉 · 机械工程师 ──
    example_manufacturing = """
### 示例2：制造业 · 武汉 · 机械工程师

## 一、市场薪酬定位
武汉机械工程师薪资处于全国中游水平。P25=8.5K意味着保守策略下只要8.5K就能招到人（市场25%的人在8.5K以下）。P50=12.3K是大多数企业采用的均衡线。P75=16.8K代表激进出价。离散度8.3K适中，说明市场对机械工程师的定价相对统一——这是成熟行业的典型特征，谈判空间有限。

## 二、关键岗位薪资建议
**机械设计工程师（89条）**：保守10K/均衡13K/激进18K。P75-P25=8K，弹性适中。招聘量89条是最大岗位，竞争激烈但薪资锚定清晰。谈判时强调项目技术含量和发展空间比加钱更有吸引力。
**工艺工程师（42条）**：保守9K/均衡11.5K/激进15K。岗位相对稀缺（42条），可适度加价抢人。

## 三、薪资成长性
1-3年→3-5年涨幅28.6%是最大跃迁——这是从"会用工具"到"能独立负责"的阶段，薪资翻了近1/3。但5-10年→10年以上涨幅仅12.1%，意味着单靠经验堆叠回报递减。建议在此节点设计技术管理双通道。大专→本科溢价仅8.2%，制造业学历溢价低于互联网，更看重项目经验而非学历。

## 四、招聘难度与预算分配
优先级排序：①机械设计工程师（最大需求，保量）→ ②工艺工程师（稀缺且关键，适度加价）→ ③质检工程师（需求小、均薪低、可外包）。注意有5家公司开出6K+招3-5年经验——武汉市场存在"劣币驱逐良币"的价格竞争，建议不要参与低价竞争，用13K+拉高候选人门槛。

## 五、决策建议
一句话：武汉机械市场是"薄利市场"而非"高利润战场"，核心策略是P50=12.3K跟住大厂，用项目成长性而非纯薪资留住3-5年经验的中坚力量。风险点：大专学历候选人占比超过60%，如果他们通过跳槽实现薪资翻倍可能触发团队内部薪资倒挂，建议定期做内部薪资审计。"""

    # ── 根据行业动态排示例顺序 ──
    tail = """

---

请参照上面两个示例的质量标准来撰写当前数据的分析报告。
要求不变：每个结论带数字依据，直接输出，总字数600-800字。"""

    if is_internet:
        # 互联网行业：示例1优先
        ordered_examples = header + example_internet + "\n---" + example_manufacturing + tail
    else:
        # 非互联网行业：示例2（制造业）优先，动态上下文优先
        extra_note = ""
        if not dynamic_context:
            extra_note = (
                "\n**⚠️ 当前搜索行业非互联网，请以下方示例2（制造业）为主要参考模板。"
                "示例1仅作为报告结构参考，其行业特定策略不应照搬。**\n"
            )
        ordered_examples = (
            header + extra_note +
            example_manufacturing + "\n---" + example_internet + tail
        )

    return base + ordered_examples


# ============ 工具定义（AI可调用搜索） ============

def _load_boss_city_names() -> set:
    """从BOSS直聘城市数据文件加载完整城市名列表"""
    import json as _json
    names = set()
    site_path = paths.asset("api", "site.json.txt")
    try:
        with open(site_path, "r", encoding="utf-8") as f:
            data = _json.load(f)
        for province in data.get("zpData", {}).get("siteList", []):
            for city in province.get("subLevelModelList", []):
                name = city.get("name", "")
                if name:
                    names.add(name)
        for city in data.get("zpData", {}).get("hotCitySites", []):
            name = city.get("name", "")
            if name:
                names.add(name)
        for city in data.get("zpData", {}).get("otherCitySites", []):
            name = city.get("name", "")
            if name:
                names.add(name)
    except Exception:
        pass
    return names


def _build_valid_cities() -> list:
    """构建有效城市列表：BOSS文件城市 ∪ 智联硬编码城市"""
    from scraper import SeleniumZhaopinScraper
    cities = set(_load_boss_city_names())
    cities.update(SeleniumZhaopinScraper.CITY_CODES.keys())
    cities.discard("")
    # 确保"全国"在第一位
    result = ["全国"] + sorted(c for c in cities if c != "全国")
    return result


def _build_city_alias_map() -> dict:
    """动态生成城市别名映射：'X市'→'X', '不限'→'全国' 等"""
    aliases = {
        "不限": "全国", "全国范围": "全国", "全部": "全国",
    }
    # 对每个以"市"结尾的城市名，生成 "X市" → "X" 的映射
    valid = _build_valid_cities()
    for city in valid:
        if city != "全国" and not city.endswith("市"):
            aliases[f"{city}市"] = city
    return aliases


# 有效城市列表（BOSS文件 + 智联硬编码 的并集，300+城市）
_VALID_CITIES = _build_valid_cities()

# 城市别名映射（动态生成 "X市"→"X"）
_CITY_ALIAS_MAP = _build_city_alias_map()

# 有效经验值
_VALID_EXPERIENCE = [
    "经验不限", "应届生", "1年以内", "1-3年", "3-5年", "5-10年", "10年以上",
]

# 经验别名映射
_EXP_ALIAS_MAP = {
    "不限": "经验不限", "无经验": "应届生", "无": "经验不限",
    "1年": "1年以内", "3年": "3-5年", "5年": "5-10年",
    "3年以上": "3-5年", "5年以上": "5-10年", "1年以上": "1-3年",
    "三年": "3-5年", "五年": "5-10年", "十年": "10年以上",
}

# 有效学历值
_VALID_EDUCATION = [
    "学历不限", "大专", "本科", "硕士", "博士",
]

# 学历别名映射
_EDU_ALIAS_MAP = {
    "不限": "学历不限", "本科及以上": "本科", "本科以上": "本科",
    "大专及以上": "大专", "大专以上": "大专", "硕士及以上": "硕士",
    "硕士以上": "硕士", "研究生": "硕士", "博士及以上": "博士",
    "统招本科": "本科", "全日制本科": "本科",
}


def _normalize_search_args(args: dict) -> dict:
    """校验并归一化 AI 传入的搜索参数，返回修正后的 args + 日志信息"""
    import copy

    # ── 填充所有缺失字段的默认值（防止参数污染，P0改进）──
    _ARG_DEFAULTS = {
        "keywords": "Python开发",
        "region": "全国",
        "experience": "经验不限",
        "education": "学历不限",
    }
    for key, default_val in _ARG_DEFAULTS.items():
        if key not in args or not args[key] or not str(args[key]).strip():
            args[key] = default_val

    normalized = copy.deepcopy(args)
    warnings = []

    # ── keywords 校验 ──
    kw = normalized.get("keywords", "")
    if not kw or not kw.strip():
        normalized["keywords"] = "Python开发"  # 兜底默认值
        warnings.append("keywords为空，已使用默认值'Python开发'")
    else:
        # 去掉AI可能混入的引号、多余空格、分隔符前缀
        kw = kw.strip().strip("'\"")
        normalized["keywords"] = kw

    # ── region 归一化 ──
    raw_region = normalized.get("region", "全国")
    region = _CITY_ALIAS_MAP.get(raw_region, raw_region)
    if region not in _VALID_CITIES:
        warnings.append(f"城市'{raw_region}'不在支持列表中，已回退为'全国'")
        region = "全国"
    elif region != raw_region:
        warnings.append(f"城市'{raw_region}'→'{region}'（自动修正）")
    normalized["region"] = region

    # ── experience 归一化 ──
    raw_exp = normalized.get("experience", "经验不限")
    exp = _EXP_ALIAS_MAP.get(raw_exp, raw_exp)
    if exp not in _VALID_EXPERIENCE:
        warnings.append(f"经验'{raw_exp}'不在支持列表中，已回退为'经验不限'")
        exp = "经验不限"
    elif exp != raw_exp:
        warnings.append(f"经验'{raw_exp}'→'{exp}'（自动修正）")
    normalized["experience"] = exp

    # ── education 归一化 ──
    raw_edu = normalized.get("education", "学历不限")
    edu = _EDU_ALIAS_MAP.get(raw_edu, raw_edu)
    if edu not in _VALID_EDUCATION:
        warnings.append(f"学历'{raw_edu}'不在支持列表中，已回退为'学历不限'")
        edu = "学历不限"
    elif edu != raw_edu:
        warnings.append(f"学历'{raw_edu}'→'{edu}'（自动修正）")
    normalized["education"] = edu

    if warnings:
        logger.info("搜索参数归一化: %s", " | ".join(warnings))

    return normalized


SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search_jobs",
        "description": (
            "从BOSS直聘和智联招聘实时抓取岗位薪资数据。"
            "当用户想了解某个岗位的薪资情况、市场行情，或要求搜索/抓取/查看招聘数据时调用此工具。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "keywords": {
                    "type": "string",
                    "description": "岗位关键词，越具体越好。例：'Python开发'、'Java后端'、'产品经理'、'数据分析师'",
                    "minLength": 1,
                },
                "region": {
                    "type": "string",
                    "description": "城市名。必须从enum列表中选一个，用原名不要加'市'后缀。默认'全国'",
                    "enum": _VALID_CITIES,
                },
                "experience": {
                    "type": "string",
                    "description": "经验要求。必须从enum列表中选一个。默认'经验不限'",
                    "enum": _VALID_EXPERIENCE,
                },
                "education": {
                    "type": "string",
                    "description": "学历要求。必须从enum列表中选一个。默认'学历不限'",
                    "enum": _VALID_EDUCATION,
                },
            },
            "required": ["keywords"],
            "additionalProperties": False,
        }
    }
}


def build_chat_context(summary: dict, df) -> str:
    """构建聊天模式的系统上下文，包含数据摘要"""
    overall = summary.get("overall")
    lines = [
        "你是一位资深薪酬顾问，正在与一位企业HR讨论招聘薪资问题。",
        "你可以调用 search_jobs 工具从BOSS直聘和智联招聘实时抓取薪资数据。",
        "重要规则：",
        "- 只要用户表达了'想了解/查看/搜索某个岗位薪资'的意图，立即调用 search_jobs，不要只给建议。",
        "- 用户说「帮我搜...」「查一下...」「看看...薪资」都要触发搜索。",
        "- 参数必须从工具的enum列表中精确选择，不要自由发挥、不要添加后缀。",
        "- 例如：城市用'北京'而非'北京市'，经验用'1-3年'而非'1到3年'。",
        "- 搜索完成后，基于真实数据给出具体分析。",
    ]

    if overall is None or overall.count == 0:
        lines.append("\n当前暂无分析数据。请主动引导用户说出想搜索的岗位和城市，然后立即调用 search_jobs。")
        return "\n".join(lines)

    lines.append("\n当前数据背景：")
    lines.append(f"数据样本: {overall.count}条 | 均薪: {overall.mean}K | 中位数: {overall.median}K")
    lines.append(f"分位: P25={overall.p25}K | P50={overall.median}K | P75={overall.p75}K | P90={overall.p90}K")

    try:
        config = summary.get("config")
        if config:
            region = getattr(config, "region", "全国")
            industry = getattr(config, "industry", "")
            lines.append(f"搜索范围: {industry} / {region}")
    except Exception:
        pass

    by_exp = summary.get("by_experience", [])
    if by_exp:
        lines.append(f"按经验: " + " | ".join(
            f"{s.dimension_value}均{s.mean}K" for s in by_exp))

    by_edu = summary.get("by_education", [])
    if by_edu:
        lines.append(f"按学历: " + " | ".join(
            f"{s.dimension_value}均{s.mean}K" for s in by_edu))

    by_title = summary.get("by_title", [])[:10]
    if by_title:
        lines.append(f"热门岗位TOP10: " + " | ".join(
            f"{s.dimension_value}均{s.mean}K" for s in by_title))

    sd = summary.get("supply_demand", [])[:10]
    if sd:
        lines.append(f"招聘量TOP10: " + " | ".join(
            f"{i['title']}({i['count']})" for i in sd))

    lines.append("")
    lines.append("参数隔离规则（极其重要，违反将导致数据错误）：")
    lines.append("- 每次调用 search_jobs 时，参数必须完全基于用户本轮输入生成。")
    lines.append("- 用户说「换到深圳」只改 region，keywords 必须保持和上一轮相同。")
    lines.append("- 用户说「对比广州和深圳的C++」需要两次search_jobs调用，除了region不同外其他参数完全一致。")
    lines.append("- industry/experience/education 如果用户本轮没明确提到，一律用默认值"
                 "（industry=不限、experience=经验不限、education=学历不限），禁止从上一轮继承任何值。")
    lines.append("- 每次调用前自检：这个参数值是我从用户本轮输入推断的，还是我记住了上一轮的值？如果是后者，丢弃并用默认值。")
    lines.append("")
    lines.append("要求：1.引用具体数字 2.给出可操作建议 3.回复控制在200字以内")

    return "\n".join(lines)


def chat(summary: dict, df, messages: list[dict], tools: list | None = None) -> dict:
    """多轮对话，返回 {'message': str, 'tool_calls': list | None}"""
    api_key, base_url = load_config()
    if not api_key:
        return {"message": "未配置DeepSeek API Key", "tool_calls": None}

    context = build_chat_context(summary, df)

    full_messages = [
        {"role": "system", "content": context},
    ]
    full_messages.extend(messages)

    try:
        client = OpenAI(api_key=api_key, base_url=base_url)
        kwargs = {
            "model": "deepseek-chat",
            "messages": full_messages,
            "temperature": 0.7,
            "max_tokens": 2000,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        response = client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        result = {
            "message": choice.message.content or "",
            "tool_calls": None,
        }

        if choice.message.tool_calls:
            result["tool_calls"] = [
                {
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                }
                for tc in choice.message.tool_calls
            ]

        logger.info("AI对话完成(%d chars, %d tool_calls)",
                     len(result["message"]),
                     len(result.get("tool_calls") or []))
        return result
    except Exception as e:
        logger.error("AI对话失败: %s", e)
        return {"message": f"对话异常: {str(e)}", "tool_calls": None}

    try:
        client = OpenAI(api_key=api_key, base_url=base_url)
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=full_messages,
            temperature=0.7,
            max_tokens=800,
        )
        result = response.choices[0].message.content
        logger.info("AI对话完成(%d chars)", len(result))
        return result
    except Exception as e:
        logger.error("AI对话失败: %s", e)
        return f"对话异常: {str(e)}"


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
                {"role": "system", "content": "你是一位资深薪酬顾问，服务企业HR团队。分析必须基于数据、给出具体数字和可执行建议，拒绝空洞套话。每条结论都引用数据中的具体数值作为依据。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
            max_tokens=2000,
        )
        result = response.choices[0].message.content
        logger.info("AI分析完成(%d chars)", len(result))
        return result
    except Exception as e:
        logger.error("AI分析失败: %s", e)
        return f"AI分析调用失败: {str(e)}"
