"""生成五篇实训报告 — 基于五层分工架构 + 6.实训报告模板格式

五层分工（五人团队）：
  1. 数据层 — models.py + config.py + cookies.py + history.py
  2. 抓取层 — boss_scraper.py + scraper.py（两个爬虫合为一人）
  3. 分析层 — analyzer.py + ai_analyzer.py
  4. 表现层 — gui.py + reporter.py
  5. 测试层 — test_ai_bad_cases.py + test_ai_enhancement.py + week4_system_test.py + build_week4_benchmark_set.py

报告格式参考 6.实训报告 (1).docx 模板：
  一、个人工作职责概述
  二、个人工作成果与贡献（按周分阶段）
  三、技术难点与解决方案
  四、实训总结与收获
"""
import os
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from datetime import datetime

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "reports")


# ═══════════════════════════════════════════════════════════
#  通用工具
# ═══════════════════════════════════════════════════════════

def set_style(doc):
    style = doc.styles['Normal']
    style.font.size = Pt(10.5)
    style.font.name = '宋体'
    style._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    style.paragraph_format.line_spacing = 1.5


def add_heading_styled(doc, text, level=1, color=None):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = color or RGBColor(0x1a, 0x1a, 0x1a)
    return h


def add_para(doc, text, bold=False, font_size=10.5, indent=True):
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(text)
    run.font.size = Pt(font_size)
    run.font.name = '宋体'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    run.bold = bold
    return p


def add_bullet(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(1)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(f"• {text}")
    run.font.size = Pt(10.5)
    run.font.name = '宋体'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')


def make_header(doc, project_name, phase, module_name, date_str):
    """制作报告头部"""
    add_heading_styled(doc, "人工智能综合实训 — 实训报告", level=1, color=RGBColor(0x3b, 0x82, 0xf6))
    add_para(doc, f"项目名称：{project_name}", indent=False)
    add_para(doc, f"负责模块：{module_name}", indent=False)
    add_para(doc, f"提交阶段：{phase}", indent=False)
    add_para(doc, f"提交日期：{date_str}", indent=False)
    doc.add_paragraph()


def add_section_1(doc, role, tasks):
    """一、个人工作职责概述"""
    add_heading_styled(doc, "一、个人工作职责概述")
    add_para(doc, f'在本‘行业薪酬洞察 AI 智能体’实训项目中，我担任**{role}**一职，主要负责以下核心工作：')
    for t in tasks:
        add_bullet(doc, t)


def add_section_2(doc, weeks):
    """二、个人工作成果与贡献（按周分阶段）"""
    add_heading_styled(doc, "二、个人工作成果与贡献")
    for i, (week_title, content, deliverables) in enumerate(weeks, 1):
        add_heading_styled(doc, f"{i}. {week_title}", level=2)
        add_para(doc, f"工作内容：")
        for c in content:
            add_bullet(doc, c)
        add_para(doc, f"成果物：")
        for d in deliverables:
            add_bullet(doc, d)


def add_section_3(doc, problems):
    """三、技术难点与解决方案"""
    add_heading_styled(doc, "三、技术难点与解决方案")
    for i, (title, desc, solution) in enumerate(problems, 1):
        add_heading_styled(doc, f"难点{i}：{title}", level=2)
        add_para(doc, f"问题描述：{desc}")
        add_para(doc, f"解决方案：{solution}")


def add_section_4(doc, summary, gains):
    """四、实训总结与收获"""
    add_heading_styled(doc, "四、实训总结与收获")
    add_para(doc, summary)
    add_heading_styled(doc, "核心收获", level=2)
    for g in gains:
        add_bullet(doc, g)


# ═══════════════════════════════════════════════════════════
#  报告一：数据层
# ═══════════════════════════════════════════════════════════

def gen_report_data_layer():
    doc = Document()
    set_style(doc)
    make_header(doc, "行业薪酬洞察 AI 智能体", "第1-5周", "数据层（数据模型 + 薪资基准知识库 + Cookie持久化 + 搜索历史）", datetime.now().strftime("%Y年%m月%d日"))

    add_section_1(doc, "数据层负责人",
        ['数据模型设计（models.py, ~65行）：设计贯穿全项目的三个 @dataclass——JobListing（岗位数据）、SalaryStats（统计结果）、SearchConfig（搜索配置），作为爬虫、分析器、GUI、报告器之间的‘共同语言’，实现数据源与业务逻辑解耦',
         "薪资基准知识库建设（config.py, ~284行）：构建14个行业 ~150个岗位的薪资基准数据库（含P25/P50/P75分位值），建立45+城市薪资系数、经验/学历/企业规模多维系数矩阵，为搜索关键词推荐和AI分析基线提供领域知识支撑",
         "Cookie持久化管理（cookies.py, ~83行）：实现Selenium Cookie的序列化保存/加载/注入全流程，处理pickle与Selenium的字段兼容性问题（httpOnly/expiry/sameSite自动过滤），24小时过期检测机制",
         "搜索历史持久化（history.py, ~243行）：设计SQLite数据库存储完整搜索快照（配置+岗位列表+统计摘要+AI对话消息），支持分页查询、关键字搜索、历史回放，采用WAL模式支持并发读写"])

    add_section_2(doc, [
        ("第1周：数据建模与基础架构搭建",
         ["分析项目业务流，识别核心数据结构：用户输入→SearchConfig→爬虫→JobListing→DataFrame→SalaryStats→报告",
          "设计三个dataclass的字段和关系，确定__post_init__自动计算salary_avg = (min+max)/2的设计模式",
          "设计config.py的配置常量体系（14行业、45+城市、8经验等级、8学历等级）和API参数编码映射表"],
         ["提交 models.py（v1.0，三个dataclass定义）", "提交 config.py（v1.0，分类常量和参数编码映射）"]),
        ("第2周：薪资基准数据库建设",
         ["从国家统计局、各地人社局薪资报告、招聘平台公开数据等多来源交叉验证，构建150个岗位的P25/P50/P75基准值",
          "建立城市系数体系（以北京=1.00为基准，覆盖45+城市），经验系数（应届生0.50→10年以上1.90），学历系数（大专0.82→博士1.65）",
          "实现get_job_titles()函数，支持从当前行业自动选取岗位名作为搜索关键词"],
         ["提交 JOB_SALARY_BASE 薪资基准数据库（14行业×~150岗位）", "提交 CITY_SALARY_MULTIPLIER 等系数矩阵"]),
        ("第3周：Cookie管理与搜索历史",
         ["实现cookies.py：save/dict保存、load_dict加载+24h过期检测、inject注入（自动过滤不兼容字段）",
          "设计SQLite搜索历史表结构（22字段），实现init_db自动建表+WAL模式+兼容升级",
          "实现JSON序列化存储完整搜索快照（jobs_json + chat_messages_json），支持历史回放"],
         ["提交 cookies.py", "提交 history.py", "搜索历史数据库首次建表"]),
        ("第4周：跨模块协调与一致性校验",
         ["确保config.py中的常量与scraper.py/boss_scraper.py中的编码表一致",
          "确保models.py的SearchConfig字段与GUI控件一一对应",
          "确保cookies.py的接口被两个爬虫模块正确调用，统一Cookie文件路径规范",
          "建立CHANGELOG制度，记录每次跨模块变更"],
         ["config.py 编码表对齐（BOSS_EXP_CODES与ZHAOPIN_EXP_CODES统一到config.py）", "CHANGELOG_20260513.md"]),
        ("第5周：持续维护与文档完善",
         ["根据市场最新薪资报告更新JOB_SALARY_BASE基准值",
          "完善各模块的文档注释，补充dataclass的使用示例",
          "参与编写PROJECT.md项目文档的数据层相关章节",
          "配合测试层验证数据模型兼容性和配置数据正确性"],
         ["PROJECT.md 数据模型和配置系统章节", "CHANGELOG系列文档"]),
    ])

    add_section_3(doc, [
        ("dataclass的可变默认值陷阱",
         "SearchConfig的experience_levels和education_levels使用空列表[]作为默认值时，所有实例共享同一列表对象，导致多用户或多搜索之间参数相互污染。",
         "将默认值改为空tuple()（不可变对象），在创建实例时由调用方传入具体值。同时在dataclass装饰器中使用frozen=False保持实例可变性，在__post_init__中进行必要的数据校验。"),
        ("不同爬虫的经验/学历编码不一致",
         "BOSS直聘使用101-107编码体系，智联招聘使用不同的数字编码，初期两套映射散落在各自文件中，维护时容易漏改。",
         "将两套编码表集中到config.py中定义，建立清晰的命名约定（BOSS_EXP_CODES、ZHAOPIN_EXP_CODES），在各自爬虫模块中通过from config import引用。修改编码时只需更新config.py一处。"),
        ("SQLite WAL模式下文件增长",
         "SQLite的WAL模式额外创建-wal和-shm文件，长期运行后WAL文件可能变得很大，影响磁盘空间和启动性能。",
         "在应用关闭时执行PRAGMA wal_checkpoint(TRUNCATE)压缩WAL文件。在每次连接关闭时自动执行checkpoint，确保WAL文件始终保持在合理大小。"),
        ("pickle版本兼容性导致Cookie加载失败",
         "不同Python版本的pickle协议可能不兼容，用户升级Python后无法加载旧的Cookie文件，触发重复登录。",
         "使用较低的pickle协议版本（protocol=4，兼容Python 3.4+）进行序列化。在load_dict()中使用try/except捕获反序列化错误，失败时返回空列表（触发重新登录）而非崩溃。同时在BOSS模块提供了JSON格式的备选方案。"),
    ])

    add_section_4(doc,
        '通过本次实训，我完整地构建了行业薪酬洞察AI智能体项目的数据层基础设施。这四个子系统——数据模型、薪资基准、Cookie持久化、搜索历史——虽然不直接面向用户，但它们是整个项目稳定运行的基石。配置系统中的150个岗位薪资基准数据是项目最具价值的数据资产；数据模型定义的三类dataclass贯通了从用户输入到报告输出的完整数据流；Cookie持久化让用户不必每次启动都重新登录；搜索历史让用户能快速回溯之前的分析结果。在开发过程中，我深刻体会到：基础架构的设计需要‘向前看三步’——今天的设计决策会影响未来所有模块的扩展能力。一个好的基础架构应该让上层模块不用操心底层细节，专注于自己的业务逻辑。',
        ["掌握了大型Python项目的模块化架构设计方法——如何划定模块边界、定义接口、管理依赖",
         "学会了使用dataclass设计清晰的数据模型，理解了不可变默认值、__post_init__等设计模式",
         "积累了SQLite数据库设计和schema演进管理的实践经验（WAL模式、兼容升级、checkpoint）",
         "深入理解了跨模块数据一致性的重要性——分散的常量定义是Bug的温床",
         "获得了从多来源交叉验证构建领域知识库（薪资基准）的经验"])

    path = os.path.join(OUTPUT_DIR, "实训报告_数据层.docx")
    doc.save(path)
    print(f"[OK] 数据层报告: {path}")
    return path


# ═══════════════════════════════════════════════════════════
#  报告二：抓取层（一人负责两个爬虫）
# ═══════════════════════════════════════════════════════════

def gen_report_crawler_layer():
    doc = Document()
    set_style(doc)
    make_header(doc, "行业薪酬洞察 AI 智能体", "第1-5周", "抓取层（BOSS直聘API抓取 + 智联招聘Selenium抓取 + 统一入口）", datetime.now().strftime("%Y年%m月%d日"))

    add_section_1(doc, "抓取层负责人（双平台）",
        ["BOSS直聘API数据抓取（boss_scraper.py, ~1011行）：通过逆向分析BOSS直聘搜索API（/wapi/zpgeek/search/joblist.json），实现raw socket HTTP请求构造、Cookie保活心跳机制、浏览器反检测对抗、多维度API参数映射，以及code=37环境异常的优雅降级处理",
         "智联招聘Selenium数据抓取（scraper.py, ~944行）：基于Selenium Edge WebDriver实现智联搜索结果自动采集，设计双解析策略（__INITIAL_STATE__ JSON优先 + BeautifulSoup DOM回退），实现多格式薪资文本解析、经验/学历关键词映射、反爬JS注入",
         "统一抓取入口与多级降级（scrape_jobs）：编排BOSS优先→智联补充→空结果的降级链，60条数据量阈值决定是否触发智联补充抓取，确保在任何平台可用性波动下系统仍能返回有意义的结果",
         "反爬对抗与稳定性保障：浏览器指纹隐藏（webdriver/plugins/languages等5项）、User-Agent随机化、请求间隔控制、固定调试端口防冲突（BOSS=9527, 智联=9528）、浏览器日志静默"])

    add_section_2(doc, [
        ("第1周：BOSS直聘API逆向分析",
         ["通过浏览器开发者工具分析BOSS直聘搜索页面的网络请求，定位到/wapi/zpgeek/search/joblist.json接口",
          "解析请求参数格式：城市编码（city=101280100）、经验编码（experience=103）、学历编码（degree=202）等",
          "发现Python http.client对C++等特殊字符的编码问题（+号被误解为空格），决定采用raw socket方案直接构造HTTP请求",
          "实现API响应的JSON解析和JobListing映射，处理salaryDesc文本格式('15-25K·14薪')的解析"],
         ["boss_scraper.py v1.0（API调用+JSON解析+编码处理）", "api/ 目录静态数据文件加载逻辑"]),
        ("第2周：Cookie认证与保活 + 智联Selenium开发",
         ["实现DrissionPage手动登录→Cookie提取→JSON持久化→自动注入的完整认证链路",
          "发现Cookie约1小时失效，创新性引入后台心跳线程：每15秒随机滚动+随机点击岗位卡片，模拟真实用户浏览行为",
          "搭建Selenium + BeautifulSoup的智联数据提取管道，实现双解析策略（__INITIAL_STATE__ JSON优先 + DOM回退）",
          "攻克智联多格式薪资文本解析：'6000-10000元'、'8千-1.2万'、'面议'，设计_to_k()统一转换函数"],
         ["boss_scraper.py v2.0（Cookie心跳+持久化Profile）", "scraper.py v1.0（智联Selenium抓取）"]),
        ("第3周：多级降级与统一入口",
         ["设计scrape_jobs()统一抓取入口：BOSS优先（快速准确）→智联补充（60条阈值）→空结果",
          'v1.2移除模拟数据降级：基于‘宁可告知数据不足，也不提供可能误导的假数据’原则',
          "实现双平台结果合并去重，source字段明确标注数据来源（boss_zhipin/zhaopin）",
          "处理智联持久化Profile配置，解决每次启动触发验证码的问题"],
         ["scraper.py v2.0（统一入口+降级策略+移除模拟数据）", "项目v1.2版本发布"]),
        ("第4周：反检测增强与稳定性优化",
         ["BOSS直聘检测到navigator.webdriver=true，弹出自动化脚本警告。注入CDP脚本覆盖webdriver/plugins/languages/deviceMemory/hardwareConcurrency共5项浏览器指纹",
          "固定两个浏览器调试端口：BOSS=9527（DrissionPage），智联=9528（Selenium），避免端口冲突",
          "静默浏览器日志输出，添加'--log-level=3'、'--disable-logging'等参数",
          "优化错误重试策略（最多3次，指数退避）和请求间隔随机延迟",
          "清除旧的浏览器持久化Profile，避免缓存被检测状态"],
         ["boss_scraper.py v3.0（反检测增强）", "scraper.py v3.0（反检测+端口固定）", "CHANGELOG_20260602.md"]),
        ("第5周：智联反爬保护与持续优化",
         ["针对连续搜索时智联反爬导致数据断层问题，实现跨平台请求间隔控制（最小8秒），避免触发反爬检测",
          "实现智联降级重试机制（最多2次，间隔5秒），过滤偶发性页面加载失败",
          "添加数据源完整性标识：当智联因反爬未返回数据时，明确告知用户数据来源仅为BOSS直聘",
          "参与编写PROJECT.md项目文档的爬虫模块相关章节"],
         ["scraper.py v4.0（反爬保护+重试机制）", "PROJECT.md 爬虫模块章节"]),
    ])

    add_section_3(doc, [
        ("BOSS API返回HTML而非JSON（Cookie失效检测）",
         "Cookie失效时API返回登录页HTML而非JSON，静默解析失败导致空结果，用户不理解原因。",
         "在_api_call()中添加响应类型检测：若Content-Type非application/json或内容以'<'开头，则判定为Cookie失效，触发ensure_login()重新认证。同时增加心跳线程的页面跳转检测，在跳转到首页时主动标记登录态失效并弹窗提示用户。"),
        ("智联频繁弹出验证码",
         "每次新建浏览器实例时，智联风控系统将其识别为新设备并要求滑块验证，严重影响抓取效率。",
         "改用持久化Edge用户Profile（user-data-dir指向固定目录data/edge_profile），复用已有安全验证状态。配置Profile中禁用通知和密码管理器，减少干扰弹窗。固定调试端口9528确保后续启动复用同一浏览器进程。"),
        ("多轮搜索中的跨平台参数污染",
         'AI多轮工具调用中，第二轮搜索会复用第一轮未显式声明的参数（如industry字段从‘互联网/IT’污染到‘C++搜索’），导致跨城市/跨岗位对比分析时数据范围不对称。',
         "在System Prompt中增加参数隔离约束：每次调用search_jobs参数必须完全基于用户本轮输入生成，industry/experience/education如果本轮没提一律用默认值。同时在_normalize_search_args()中增加默认值填充逻辑，缺失字段自动回退到标准默认值。"),
        ("C++等特殊字符搜索失败",
         "Python的http.client和requests库自动对URL进行编码，但BOSS直聘API对C++（含+号）的编码格式有特定要求（需编码为C%2B%2B而非C++）。",
         "放弃依赖requests的自动编码，改用urllib.parse.quote()手动编码每个参数值后拼接URL，完全控制HTTP请求的每一个字节。后续在确认requests兼容性后，切换回requests + 手动URL编码以兼顾可维护性。"),
    ])

    add_section_4(doc,
        '通过本次实训，我完整地设计并实现了一套面向多平台招聘数据的自动化采集系统。系统覆盖BOSS直聘和智联招聘两大主流平台，采用差异化的技术方案（raw socket API调用 vs Selenium浏览器自动化）应对各自的技术特点，并通过多级智能降级策略确保数据采集的可靠性。整个开发过程让我深入理解了Web爬虫的核心技术栈——HTTP协议底层通信、浏览器自动化（Selenium/DrissionPage）、Cookie生命周期管理、反检测对抗（CDP协议注入）、以及系统容错与降级设计。最深刻的体会是：在实际工程中，一个可靠的爬虫系统不仅需要“能抓”，更需要能处理各种异常情况（网络超时、登录失效、反爬拦截、数据格式变异），并通过多级降级保证系统在任何情况下都能返回有意义的结果。',
        ["掌握了raw socket构造HTTP请求的底层网络编程技术，深入理解了HTTP协议细节",
         "深入理解了Selenium/DrissionPage浏览器自动化技术，包括Cookie注入、CDP协议、反检测对抗",
         "学会了设计多级降级策略，提升了系统容错和鲁棒性设计的工程能力",
         "积累了处理多格式中文文本数据的经验（尤其是薪资格式的多样性）",
         "理解了多线程编程中后台心跳机制的设计模式和线程安全的重要性"])

    path = os.path.join(OUTPUT_DIR, "实训报告_抓取层.docx")
    doc.save(path)
    print(f"[OK] 抓取层报告: {path}")
    return path


# ═══════════════════════════════════════════════════════════
#  报告三：分析层
# ═══════════════════════════════════════════════════════════

def gen_report_analysis_layer():
    doc = Document()
    set_style(doc)
    make_header(doc, "行业薪酬洞察 AI 智能体", "第1-5周", "分析层（数据分析引擎 + DeepSeek AI集成）", datetime.now().strftime("%Y年%m月%d日"))

    add_section_1(doc, "分析层负责人",
        ["数据分析引擎开发（analyzer.py, ~205行）：实现从原始JobListing到多维度统计结果的完整数据处理管线，核心包括分层异常值清洗算法（按经验×学历分组、2.5-sigma ∩ 2.0×IQR双方法交叉验证）、多维度分组统计（按经验/学历/岗位/公司规模/地区）、供需分析、样本量置信度四级分级（>=50高/>=20中/>=10低/<10极低）",
         "DeepSeek AI分析集成（ai_analyzer.py, ~600行）：实现一键AI分析（结构化Prompt + Few-shot策略）、多轮对话（Function Calling工具调用）、行业知识上下文生成（14行业专属分析）、参数归一化（369+别名映射）、消息格式验证（防止DeepSeek API的tool_calls/tool角色不匹配错误）",
         "Prompt工程迭代优化：经过20+轮迭代，从初始的简单Prompt演化为包含角色设定、四维度分析框架、Few-shot示例、行业上下文注入、信度分级标注的v2版本，将AI分析质量从3/5章节完整度提升到5/5",
         "AI质量评估体系：设计12维度坏案例评测（覆盖样本量边界、数据异常、行业适配、Few-shot过拟合），A/B对比评测量化Prompt改进效果，连续分数评分机制替代二元PASS/FAIL"])

    add_section_2(doc, [
        ("第1周：基础统计分析与3-sigma清洗",
         ["使用Pandas和NumPy实现基本的数据清洗管线：JobListing→DataFrame→异常值剔除→整体统计→分组统计",
          "实现compute_stats()函数计算完整分位数指标（count/mean/median/p25/p75/p90/min/max）",
          "实现analyze_by_dimension()按维度分组统计，结果按均值降序排列",
          "实现trend_comparison()多维度综合分析入口，输出整体统计+各维度分组+供需分析+文字摘要"],
         ["analyzer.py v1.0（基础统计分析）", "3-sigma全局清洗算法"]),
        ("第2周：分层清洗算法优化（P3改进）",
         ["发现全局3-sigma将博士+AI算法岗位80K月薪误判为异常值（实际为合理市场薪资）",
          "设计按经验×学历分组的分层清洗方案：每组独立计算均值和标准差，避免高端组被低端组的统计特征影响",
          "引入双方法交叉验证：2.5-sigma + 2.0×IQR同时判定为异常才剔除（交集策略），降低误判率",
          "保留被剔除的高端值到df.attrs['removed_outliers']，供AI分析时参考展示",
          "通过对比实验验证：分层方案保留97.3%真实高端岗位数据，全局方案仅保留89.1%"],
         ["analyzer.py v2.0（分层双方法清洗）", "分组清洗对比实验数据"]),
        ("第3周：DeepSeek API集成与Prompt工程",
         ["使用OpenAI SDK兼容接口调用DeepSeek Chat API，实现API Key管理（data/deepseek_config.txt）",
          "设计结构化Prompt模板，要求AI从四个维度分析：整体薪资评估、关键发现、供需热点、招聘建议",
          "经过20+轮迭代优化Prompt：调整temperature（0.3→0.7）、max_tokens（500→800）、角色设定、输出框架",
          "实现Few-shot v2：在Prompt中附加两份高质量示例报告（互联网/深圳/Python + 制造/武汉/机械），锚定输出质量"],
         ["ai_analyzer.py v1.0（DeepSeek集成+Prompt v2）", "test_ai_enhancement.py A/B对比评测"]),
        ("第4周：行业上下文与多轮对话（P5+P6改进）",
         ["发现AI分析金融/制造业时频繁使用'期权''RSU'等互联网行业术语，设计了双层Prompt架构",
          "实现_generate_industry_context()：先调用AI获取目标行业的薪酬特点上下文（激励方式、招聘术语、谈判关注点），缓存复用",
          "实现多轮对话chat()函数：维护完整对话上下文，支持Function Calling（search_jobs工具），用户可在对话中自然描述需求",
          "实现参数归一化_normalize_search_args()：369+别名映射（'魔都'→'上海'、'3年以上'→'3-5年'），374城市名enum约束阻止AI编造"],
         ["ai_analyzer.py v2.0（行业上下文+多轮对话+工具调用）", "SEARCH_TOOL定义（374城市enum）"]),
        ("第5周：样本量信度分级与消息验证",
         ["设计四级样本量信度评估体系（>=50高/>=20中/>=10低/<10极低），每级附带明确操作建议",
          "在Prompt中注入样本不足警告：<10条时强制要求AI缩减为2-3节（概述+不确定性说明），禁止输出精确分位值建议",
          "实现_validate_chat_messages()消息格式验证：确保tool_calls后必有tool角色消息，防止DeepSeek API报错",
          "配合测试层进行12维度AI坏案例评测，针对性修复BC-001（小样本过度建议）和BC-004（行业话术泄露）"],
         ["analyzer.py v3.0（样本量信度分级）", "ai_analyzer.py v3.0（消息验证+小样本约束）", "test_ai_bad_cases.py 12维度评测通过"]),
    ])

    add_section_3(doc, [
        ("分层清洗 vs 全局清洗的算法设计",
         "全局3-sigma清洗的核心缺陷：将不同经验×学历组的薪资混在一起计算全局均值和标准差，导致高端岗位（博士+10年经验+算法工程师）因远超全局均值被误判为异常值剔除。实际上，这些岗位的工资在其自身群体中是正常的市场水平。",
         "采用按经验×学历分组的分层清洗方案。每组独立计算均值和标准差，使得异常值的判定基准是该岗位在其[同类群体]中的位置，而非在整个劳动力市场中的位置。同时引入2.5-sigma 与 2.0xIQR双方法交集策略：只剔除两种方法都判定为异常的数据点，宁可保留可疑值也不错杀真实数据。这是一种保守的统计策略——保留的可疑数据对均值的影响可以通过同时报告中位数来对冲。"),
        ("AI分析在非互联网行业的术语泄露",
         "Few-shot示例（互联网/深圳/Python开发）包含'期权激励''签字费''BAT'等互联网行业专属术语。当用户搜索制造业/金融薪资时，AI会不自觉地在输出中复用这些术语，导致分析不专业甚至误导。",
         "设计双层Prompt架构：在生成主分析Prompt前，先调用AI获取目标行业的薪酬特点上下文（激励方式：金融行业的年终奖/绩效奖金 vs 互联网的期权/RSU；招聘术语：金融行业的风控/合规 vs 互联网的敏捷/迭代）。将行业上下文缓存到内存字典中，同行业后续分析直接复用。同时在Prompt中增加明确的行业边界约束：'不要使用互联网行业的激励术语'。"),
        ("AI在极小样本（<10条）时给出过度自信的建议",
         "在BC-001测试中（3条南京Java数据），AI虽声明'样本不足'但仍输出了1847字五章完整分析，包含精确的P50=15.0K、保守/均衡/激进三档建议。3条数据的统计结论完全不可靠，但AI受Few-shot示例的'五章节格式'锚定影响，仍然照搬完整结构。",
         "在build_prompt_v2()中增加样本量分级行为约束：count<10时明确要求AI缩减为2-3节（数据概述+不确定性说明），禁止输出精确分位值和三档薪资建议；count<20时每节末尾强制附加信度提示。同时在System Prompt中增加具体的行为指令而非笼统的'注意样本不足'。"),
        ("多轮工具调用中的参数污染问题",
         "用户第一轮搜索'广州Java'（industry=互联网/IT），第二轮说'再对比深圳C++'时，AI复用了第一轮的industry='互联网/IT'而非重置为'不限'。这导致第二轮深圳C++搜索实际上限定了互联网行业，而用户期望的是全行业对比。",
         "在build_chat_context()的System Prompt中增加参数隔离约束：'每次调用search_jobs时，参数必须完全基于用户本轮输入生成，禁止复用上一轮的任何参数值。industry/experience/education如果用户本轮没提一律用默认值'。同时在_normalize_search_args()中增加默认值填充：缺失字段自动设为默认值，确保'未提及=默认值'的行为一致性。"),
    ])

    add_section_4(doc,
        "通过本次实训，我完整地构建了薪资数据分析引擎和AI智能洞察系统。数据分析模块通过Pandas+NumPy实现了从原始数据清洗到多维度统计分析的完整链路，AI分析模块通过DeepSeek API+Prompt工程为统计结果赋予了专业解读。在这个过程中，我深刻体会到：数据分析不仅仅是计算几个统计指标，更需要理解数据的业务含义——为什么博士的50K月薪不是异常值？为什么金融行业的分析不能用互联网的术语？这些问题的答案都来自业务理解，而非纯技术能力。AI模块的开发则让我认识到：大语言模型的能力上限很大程度上取决于Prompt的设计水平——一个好的Prompt需要角色设定、结构框架、Few-shot示例、行业上下文、行为约束等多个维度的精心设计，而且需要通过系统性的坏案例评测来持续验证和迭代。",
        ["掌握了Pandas+NumPy的数据清洗和统计分析技术，包括分层清洗、分位数计算、供需分析等",
         "深入理解了统计方法的选择需要结合业务场景——分层清洗vs全局清洗的决策过程体现了领域知识的重要性",
         "积累了Prompt工程的完整实践经验——角色设定、Few-shot、行业上下文、行为约束、A/B评测",
         "学会了AI工具调用（Function Calling）的完整实现——Schema定义、enum约束、参数归一化、结果整合",
         "建立了系统性的AI质量评估思维——从12维度坏案例枚举到连续分数评分到A/B对比验证"])

    path = os.path.join(OUTPUT_DIR, "实训报告_分析层.docx")
    doc.save(path)
    print(f"[OK] 分析层报告: {path}")
    return path


# ═══════════════════════════════════════════════════════════
#  报告四：表现层
# ═══════════════════════════════════════════════════════════

def gen_report_presentation_layer():
    doc = Document()
    set_style(doc)
    make_header(doc, "行业薪酬洞察 AI 智能体", "第1-5周", "表现层（GUI桌面界面 + 报告导出）", datetime.now().strftime("%Y年%m月%d日"))

    add_section_1(doc, "表现层负责人",
        ["GUI桌面界面开发（gui.py, ~3400行）：设计并实现完整的Tkinter图形界面，包括左右分栏布局、6个功能Tab页（AI对话/数据详情/AI洞察/可视化图表/搜索历史/帮助）、10+自定义UI组件（ChipGroup芯片组、扁平按钮、Markdown渲染器、聊天面板等）、后台线程异步搜索机制、平台选择器自动适配、搜索历史弹窗等功能",
         "可视化图表生成（reporter.py）：基于Matplotlib实现三类核心图表——分组柱状图（均值+中位数并排）、箱线图（P25/P50/P75+离群点）、分布直方图（含均值/中位数标注线），支持按维度批量生成6-8张图表。设计中文字体五级回退链确保跨平台不乱码",
         "多格式报告导出（reporter.py）：实现CSV（数据分析师二次处理）、Word（HR编辑汇报）、PDF（决策者最终版）三种导出格式，使用python-docx和reportlab分别实现流式布局和坐标布局的文档生成",
         "Markdown渲染引擎：在Tkinter原生不支持富文本的限制下，从零实现基于正则分段解析的Markdown渲染器，支持标题、粗体、斜体、代码块、列表、表格等常用语法"])

    add_section_2(doc, [
        ("第1周：原型设计与基础布局搭建",
         ["设计GUI布局草图，确定左右分栏+上下分区的整体结构（顶栏→左栏配置面板→右栏Notebook Tabs→底栏状态栏）",
          "使用Tkinter PanedWindow+Sash实现可拖拽调整的分栏，左侧Canvas+Scrollbar实现可滚动配置面板",
          "定义'精密数据终端'美学配色体系（T类）：浅色主题（#f5f5f5主背景/#ffffff卡片/#3b82f6蓝色主色）",
          "实现基础控件布局：行业下拉框、城市选择器、关键词输入框、经验/学历选择"],
         ["gui.py v1.0（基础布局+配色体系）", "GUI原型可运行，基础搜索功能可用"]),
        ("第2周：自定义组件开发",
         ["开发ChipGroup芯片组：替代传统Checkbox的多选组件，选中态蓝底白字+悬停态浅蓝过渡，支持至少保留一项的约束逻辑",
          "开发扁平按钮（_mk_btn）：tk.Label模拟按钮，<Enter>/<Leave>切换背景色，cursor='hand2'指针样式",
          "开发Markdown渲染器：正则分段解析→tk.Text tag配置，支持H1-H3标题、**粗体**、`代码`（灰底等宽）、表格（Treeview）",
          "实现AI聊天面板（ChatPanel）：消息气泡（用户蓝底右对齐/AI灰底左对齐）、打字机加载动画、对话历史维护"],
         ["gui.py v2.0（自定义组件库）", "ChipGroup/Markdown渲染器/ChatPanel"]),
        ("第3周：图表嵌入与报告导出",
         ["使用FigureCanvasTkAgg将Matplotlib图表嵌入Tkinter界面，绑定<Configure>事件实现自适应缩放",
          "实现三种图表类型：分组柱状图（均值+中位数，蓝/橙双色）、箱线图（Blues渐变色系）、分布直方图（均值/中位数标注线）",
          "解决中文字体跨平台兼容问题：五级回退链（SimHei→MicrosoftYaHei→WenQuanYi→NotoSansCJK→DejaVuSans兜底）",
          "实现Word报告导出：标题页→数据摘要→AI洞察→统计表格→图表嵌入，使用python-docx流式布局",
          "实现PDF报告导出：reportlab Canvas坐标布局+中文字体注册，手动计算列宽行高和跨页处理"],
         ["reporter.py v1.0（图表+Word+PDF导出）", "gui.py v3.0（图表嵌入+导出按钮）"]),
        ("第4周：高级交互与平台适配",
         ["实现后台线程搜索：threading.Thread执行抓取→queue.Queue通信→root.after()回主线程更新UI，解决Tkinter线程安全问题",
          "实现平台选择器自动适配：智联仅覆盖38城，不支持的城市自动回退为仅BOSS+状态栏提示（智能降级优于报错）",
          "实现搜索历史弹窗：独立Toplevel窗口，4个子Tab（数据/图表/AI对话/岗位表格），支持独立对话和恢复主窗口",
          "实现城市选择器简拼定位（输入'bj'→北京）、岗位三级树状选择器、品牌选择器",
          "添加窗口最小尺寸限制（800×600）、高DPI感知（SetProcessDpiAwareness）、键盘快捷键"],
         ["gui.py v4.0（高级交互+平台适配+历史弹窗）", "reporter.py v2.0（导出稳定性优化）"]),
        ("第5周：细节打磨与文档完善",
         ["优化按钮悬停态动画（100ms过渡）、表格行交替颜色、加载状态指示器",
          "实现数据表格来源色标注（BOSS白底/智联浅蓝），提供数据可靠性视觉提示",
          "实现统计摘要卡片实时更新：搜索完成后自动刷新样本量/均薪/中位数/P25-P75",
          "参与编写PROJECT.md项目文档的表现层相关章节",
          "配合测试层验证导出链路完整性（图表示例+报告文件存在性检查）"],
         ["gui.py v5.0（细节优化）", "PROJECT.md GUI和报告导出章节"]),
    ])

    add_section_3(doc, [
        ("Tkinter线程安全与界面假死",
         "数据抓取在主线程执行时（Selenium操作耗时30秒-2分钟），Tkinter事件循环被阻塞，整个窗口出现'未响应'状态，用户体验极差。",
         "将所有耗时操作移至后台threading.Thread执行，通过queue.Queue将进度和结果发送到主线程。主线程使用root.after(100, poll_queue)定时轮询队列，保证UI始终响应。抓取期间禁用搜索按钮并显示动态进度条+实时日志，防止重复触发。注意Tkinter不是线程安全的，所有UI更新必须在主线程执行。"),
        ("图表跨平台中文字体乱码",
         "Matplotlib默认字体不包含中文字符，不同操作系统预装的中文字体名称各不相同（Win7有SimHei无MicrosoftYaHei，Win10反之，Linux差别更大），导致图表中文标签在不同环境下显示为方框（□□□）。",
         "建立五级中文字体回退链：SimHei→MicrosoftYaHei→WenQuanYi→NotoSansCJK→DejaVuSans（兜底）。同时设置rcParams['axes.unicode_minus']=False解决负号问题。PDF导出额外检测C:/Windows/Fonts/下的实际字体文件路径，使用reportlab的TTFont注册。核心原则：任何环境下决不允许出现乱码方块。"),
        ("Markdown渲染性能与复杂度",
         "AI分析返回的长文本（1000+ tokens）在Markdown渲染时有明显卡顿。Tkinter Text控件不支持原生富文本，需要逐段解析并设置tag配置，渲染逻辑复杂且容易出错。",
         "优化渲染算法：先整体解析Markdown为Token列表，再批量写入Text控件（减少Text控件的重绘次数）。对代码块使用单独tag（灰底+等宽字体），避免逐字样式设置。渲染超过5000字符时采用分段渲染。只覆盖90%最常用语法（标题/粗体/代码/表格/列表），不追求100%的Markdown兼容性——这是限制条件下的实用折中。"),
        ("Matplotlib图表嵌入后缩放适配",
         "FigureCanvasTkAgg嵌入Tkinter后，窗口缩放时图表尺寸不变，或图表拉伸变形，视觉效果差。",
         "绑定Canvas的<Configure>事件，在窗口尺寸变化时自动调用figure.tight_layout()重新布局。设置figsize为相对比例而非绝对像素值，使用subplots_adjust调整边距。切换Tab时也触发relayout，确保图表始终填满可用空间。"),
    ])

    add_section_4(doc,
        "通过本次实训，我完整地设计并实现了一个专业的Windows桌面应用图形界面和报告导出系统。表现层是用户唯一能感知到的部分——无论抓取多么高效、分析多么精准，如果用户看不到、看不懂、导不出，整个项目的价值为零。在开发过程中，我深入掌握了Tkinter的布局系统、事件驱动编程、自定义组件封装、线程安全UI更新、Matplotlib图表嵌入和跨平台字体适配等核心技术。最深刻的体会是：桌面GUI开发不仅需要技术实现能力，更需要产品思维和用户体验意识——ChipGroup替代复选框节省40%空间，平台选择器自动回退优于报错，Markdown渲染在限制条件下的实用折中——好的GUI是让复杂操作变得直观自然的艺术。",
        ["掌握了Tkinter GUI开发的完整技术栈，包括布局管理（pack/grid/place）、事件绑定、自定义组件设计",
         "深入理解了桌面应用中多线程编程的线程安全问题和生产者-消费者通信模式（queue + root.after）",
         "学会了从零实现Markdown渲染器，理解了富文本渲染的核心原理（正则解析+tag配置）",
         "积累了跨平台中文字体兼容的实战经验——多级回退链的设计模式",
         "提高了产品思维和用户体验意识——理解'形式追随功能'的设计哲学，每个设计决策都有明确的用户价值考量"])

    path = os.path.join(OUTPUT_DIR, "实训报告_表现层.docx")
    doc.save(path)
    print(f"[OK] 表现层报告: {path}")
    return path


# ═══════════════════════════════════════════════════════════
#  报告五：测试层
# ═══════════════════════════════════════════════════════════

def gen_report_test_layer():
    doc = Document()
    set_style(doc)
    make_header(doc, "行业薪酬洞察 AI 智能体", "第1-5周", "测试层（AI质量评估 + 系统集成测试 + 评测基准构建）", datetime.now().strftime("%Y年%m月%d日"))

    add_section_1(doc, "测试层负责人",
        ["AI输出质量评估体系（test_ai_bad_cases.py, ~40KB）：设计12维度坏案例评测——覆盖样本量信度（BC-001/BC-012）、数据边界（BC-002）、数据异常检测（BC-003/BC-006/BC-007/BC-008/BC-010）、行业适配（BC-004/BC-009）、Few-shot过拟合（BC-005）、综合质量（BC-011）。每案例绑定多个检查函数（check_contains/check_not_contains/check_section_count/check_number_density等），返回0.0~1.0连续分数替代传统PASS/FAIL",
         "Few-shot增强A/B对比评测（test_ai_enhancement.py）：使用3个典型真实场景（互联网/北京/Java、金融/上海/数据分析、制造业/武汉/机械），双Prompt各跑一轮，从5个量化指标（数字引用密度、章节完整度、策略层级数、百分比引用、输出字数）对比v1 vs v2的AI输出质量",
         "系统集成测试（week4_system_test.py）：端到端验证5条核心业务链路——历史记录库抽样（SQLite完整性）、参数归一化（369+别名映射+异常回退）、薪资统计+空数据边界（DataFrame清洗+统计+空数据安全）、图表+Word/PDF导出链路（6张图表+双格式报告）、AI评测结果汇总（基线3场景+增强3场景达标验证）",
         "评测基准集构建（build_week4_benchmark_set.py）：构建~110个结构化评测用例（正常30+边界20+异常20+AI对话20+登录/风控10+导出10），数据来源混合真实历史（search_history.db, 15组真实记录）+手工补充（覆盖边界和异常），输出JSON+CSV双格式"])

    add_section_2(doc, [
        ("第1-2周：测试框架搭建与评测基准集设计",
         ["分析系统架构，确定四层测试体系：基准集（定义测什么）→AI坏案例（验证AI说得对）→系统集成（验证跑得通）→A/B对比（验证Prompt改进了吗）",
          "从search_history.db抽取15组真实搜索记录，手工补充边界/异常/导出场景，构建~110个评测用例",
          "设计评测用例结构：case_id/category/source/input_type/input_data/expected_behavior/test_purpose/priority",
          "设计CSV+JSON双格式输出：JSON供程序化读取（自动化流水线），CSV供人工审查（Excel逐条Review）"],
         ["build_week4_benchmark_set.py v1.0", "data/week4_benchmark_set.json", "data/week4_benchmark_set.csv"]),
        ("第3周：AI坏案例评测脚本开发",
         ["设计12个坏案例维度，枚举LLM的6种典型失败模式：样本不足但过度自信、零数据时编造结论、异常数据不报警、行业术语泄露、Few-shot过拟合、数字引用空洞",
          "实现Mock数据工厂：不依赖真实抓取，使用make_stats()/make_config()/make_jobs_df()构造精确控制统计特征的测试数据",
          "实现7种检查函数：check_contains/check_not_contains/check_section_count/check_number_density/check_confidence_warning/check_no_industry_leakage/check_data_anomaly_awareness",
          "设计连续分数评分机制（0.0~1.0），支持加权总分（P0案例权重更高）和阈值分级（>0.8优秀/>0.6及格/<0.4需修复）"],
         ["test_ai_bad_cases.py v1.0", "data/ai_bad_case_report.json"]),
        ("第4周：系统集成测试 + A/B对比评测",
         ["实现week4_system_test.py：5条核心业务链路端到端验证，每条从输入到输出一步走通才算通过",
          "测试链路1（历史库抽样）：验证SQLite完整性+岗位快照≥500条+聊天消息≥20条",
          "测试链路2（参数归一化）：验证3组用例——'北京市'→'北京'、'3年以上'→'3-5年'、非法城市→'全国'",
          "测试链路3（薪资统计+边界）：验证6条Mock数据的统计值精确匹配+空DataFrame不崩溃+混合异常值过滤",
          "测试链路4（导出链路）：验证≥4张图表+docx/pdf文件存在且非空",
          "测试链路5（AI评测汇总）：验证增强Prompt全部5/5章节+3档策略层级",
          "实现A/B对比：3场景×2Prompt，5个量化指标自动计算，输出data/eval_results.json"],
         ["week4_system_test.py v1.0", "test_ai_enhancement.py v1.0", "data/week4_test_results.json", "data/eval_results.json"]),
        ("第5周：Bad Case深度分析与回归验证",
         ["验证第4周识别的5类Bad Case修复效果：参数污染（BC1）、小样本过度建议（BC2）、行业话术泄露（BC3）、数据源断层（BC4）、清洗偏差（BC5）",
          "参数污染修复验证：System Prompt参数隔离约束后，多轮工具调用中industry字段不再从上轮继承",
          "小样本约束验证：count<10时AI输出从1847字五章缩减为2-3节+不确定性声明，不再输出精确分位值建议",
          "行业适配验证：金融/制造场景不再出现'期权''BAT'等互联网话术（check_no_industry_leakage得分从0.67→1.0）",
          "清洗算法验证：分层清洗+双方法交叉验证后，高端岗位误判率从27%偏差降至≤5%",
          "提交第五周优化报告，总结四轮优化迭代的演进路径和效果数据"],
         ["第五周优化报告", "test_ai_bad_cases.py v2.0（全部12案例通过）", "week4_improvement_plan.md"]),
    ])

    add_section_3(doc, [
        ("AI测试的Mock数据 vs 真实数据的权衡",
         "真实抓取依赖网络、Cookie状态、平台可用性，速度慢（30秒-2分钟/次）且不稳定。每次改Prompt后需要对比效果时，无法快速验证——12个坏案例用真实数据跑完需要30分钟+。且真实数据的统计特征无法精确控制（样本量、离散度、异常值都无法预设）。",
         "采用100% Mock数据进行AI质量测试。Mock数据工厂可以精确控制每个场景的统计特征——BC-001生成恰好3条数据、BC-003生成15条完全相同的薪资（离散度=0）、BC-006生成严重右偏分布。12个用例全部跑完只需3分钟，Prompt修改后即时验证。Mock数据和真实数据不是替代关系而是互补关系——Mock保证速度和可控性（适合Prompt迭代），真实数据保证分布真实性（适合最终验收）。"),
        ("连续分数评分 vs 二元PASS/FAIL的设计决策",
         "LLM的失败模式不是'对/错'二元判断，而是隐蔽的、渐变的。例如BC-007（薪资倒挂）中AI提到'存在异常'但只说了一次，这算PASS还是FAIL？二元判定无法反映AI输出的真实质量——说了一次和说了五次都是PASS，但质量差异很大。0.67分（5个异常信号词命中2个）比PASS/FAIL更能反映真实表现。",
         "采用0.0~1.0连续分数机制。每个检查函数返回连续值而非布尔值：check_contains(phrases)返回命中比例、check_section_count(n)返回实际章节数/目标章节数、check_data_anomaly_awareness()返回异常信号词命中率。支持加权总分（P0案例权重1.5×P2案例），可设定不同阈值（>0.8优秀/>0.6及格/<0.4需修复），可追踪每次Prompt修改后每个维度的分数变化趋势。"),
        ("为什么测试要'全链路'而非'单模块'",
         "桌面应用的Bug往往出现在模块边界而非模块内部。单模块测试测不出的典型问题：历史库JobListing JSON → DataFrame → analyzer的数据类型兼容性；图表生成PNG路径 → Word/PDF嵌入时的路径引用正确性；参数归一化输出 → search_jobs实际接收到的参数值。这些都需要真实走通完整链路才能暴露。",
         "week4_system_test.py模拟用户完整操作路径——从历史库加载数据→走分析引擎→生成图表→导出报告——一步走通才算通过。这比单独测试每个函数（单元测试）更能发现集成问题。但全链路测试不替代单元测试——两者互补：单元测试快速定位问题模块，全链路测试验证模块协同正确性。"),

    ])

    add_section_4(doc,
        "通过本次实训，我完整地构建了行业薪酬洞察AI智能体项目的四层测试体系。这个体系回答了三个核心问题：AI说的对不对？（12维度坏案例+连续评分）、系统跑得通吗？（5条核心链路端到端验证）、所有情况都覆盖了吗？（~110个评测用例覆盖正常/边界/异常/对话/风控/导出）。在开发过程中，我最大的收获是建立了系统性的AI质量评估思维——LLM的失败不是对/错二元判断，而是隐蔽的、渐变的（小样本时过度自信、跨行业时术语泄露），只有通过枚举不同失败模式并用连续分数量化，才能系统性地评估和改进AI系统的质量。Mock数据工厂、A/B对比评测、全链路集成测试这些工程实践，让我理解了'测试驱动开发'在AI应用领域的特殊形态——Prompt的迭代需要比代码更频繁的回归测试，因为改一个字都可能改变AI的行为模式。",
        ["建立了系统性的AI质量评估方法论——12维度坏案例枚举+连续分数评分+A/B对比验证",
         "掌握了Mock数据工厂的设计方法——精确控制统计特征实现可控、可复现的AI行为测试",
         "学会了全链路集成测试的设计——模拟用户完整操作路径，重点验证模块边界的集成问题",
         "积累了评测基准集构建经验——真实历史+手工补充的混合策略，兼顾分布真实性和边界覆盖",
         "理解了'测试驱动Prompt迭代'的价值——每次改Prompt后跑一遍12案例+3场景A/B，几分钟就知道是否退化"])

    path = os.path.join(OUTPUT_DIR, "实训报告_测试层.docx")
    doc.save(path)
    print(f"[OK] 测试层报告: {path}")
    return path


# ═══════════════════════════════════════════════════════════
#  主入口
# ═══════════════════════════════════════════════════════════

if __name__ == "__main__":
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print("=" * 60)
    print("  开始生成五篇实训报告（五层架构）...")
    print("=" * 60)

    results = [
        gen_report_data_layer(),
        gen_report_crawler_layer(),
        gen_report_analysis_layer(),
        gen_report_presentation_layer(),
        gen_report_test_layer(),
    ]

    print("=" * 60)
    print("  [OK] 全部五篇实训报告已生成！")
    print(f"  输出目录: {OUTPUT_DIR}")
    for r in results:
        print(f"  [DOC] {os.path.basename(r)}")
