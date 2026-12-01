# 行业薪酬洞察 AI 智能体 — 项目文档

## 目录

1. [项目概述](#1-项目概述)
2. [系统架构](#2-系统架构)
3. [py 文件总览（按领域分层）](#3-py-文件总览按领域分层)
4. [各文件详解](#4-各文件详解)
5. [数据流](#5-数据流)
6. [核心设计决策](#6-核心设计决策)
7. [部署与运行](#7-部署与运行)

---

## 1. 项目概述

**行业薪酬洞察 AI 智能体**是一个 Windows 桌面应用程序，面向 HR 和求职者，从 BOSS直聘、智联招聘实时抓取薪资数据，进行多维度统计分析，并通过 DeepSeek AI 生成市场洞察。

### 核心功能

| 功能 | 说明 |
|------|------|
| **多源数据抓取** | BOSS直聘（raw socket API）+ 智联招聘（Selenium），支持城市/经验/学历筛选 |
| **智能降级** | 平台反爬或抓取失败时，自动切换为基于行业薪资报告的校准模拟数据 |
| **多维度分析** | 按经验、学历、岗位等维度进行薪资统计（均值 / 中位数 / P25 / P75 / P90） |
| **AI 洞察** | 集成 DeepSeek Chat API，自动生成薪资水平评估、供需分析和招聘建议 |
| **AI 聊天** | 支持多轮工具调用，AI 可自主调用 search_jobs 工具实时搜索后回答 |
| **可视化图表** | 自动生成柱状图、箱线图、薪资分布直方图 |
| **报告导出** | 一键导出 CSV / Word / PDF 格式的专业报告 |
| **搜索历史** | SQLite 持久化搜索记录，支持历史回溯和结果对比 |

### 技术栈

| 层级 | 技术 |
|------|------|
| 语言 | Python 3.10+ |
| GUI | tkinter (ttk + 自定义组件) |
| 数据抓取 | DrissionPage + requests + raw socket + BeautifulSoup4 |
| 数据解析 | BeautifulSoup4 + lxml + JSON |
| 数据分析 | Pandas + NumPy |
| 图表生成 | Matplotlib（Agg 后端，无头兼容） |
| 报告导出 | python-docx (Word) + reportlab (PDF) |
| AI 集成 | OpenAI SDK → DeepSeek Chat API |
| 持久化 | SQLite + JSON + pickle |

---

## 2. 系统架构

```
                        main.py（入口，~15行）
                            │
                            ▼
                        gui.py（GUI 主控，~3400行）
                       /   │    │    │    \
                      /    │    │    │     \
                     ▼     ▼    ▼    ▼      ▼
              models.py  │    │    │   reporter.py
              (数据模型)  │    │    │   (图表+报告导出)
                          │    │    │
               config.py ◄┘    │    └──▶ analyzer.py
           (配置/薪资基准)      │         (数据清洗+统计)
                                │
                       ┌───────┴────────┐
                       ▼                ▼
                 boss_scraper.py    scraper.py
                 (BOSS raw API)     (智联 Selenium
                  + DrissionPage     + 模拟降级
                  + Cookie 保活)     + 统一抓取入口)
                       │                │
                       └─────┬──────────┘
                             │
                    ┌────────┴────────┐
                    ▼                 ▼
               cookies.py        history.py
               (Cookie 持久化)    (搜索历史 SQLite)
                    │                 │
                    └────┬────────────┘
                         ▼
                    ai_analyzer.py
                    (DeepSeek AI 分析
                     + 参数归一化
                     + 消息校验)
```

---

## 3. py 文件总览（按领域分层）

### 分层一览

```
┌─────────────────────────────────────────────────────────────┐
│  领域              │  文件                  │  行数  │ 核心职责  │
├─────────────────────────────────────────────────────────────┤
│                    │  main.py               │   29   │ 程序入口  │
│  入口与 GUI 层     │  gui.py                │ ~3400  │ 完整界面  │
│                    │                         │        │ 交互+主控  │
├─────────────────────────────────────────────────────────────┤
│                    │  models.py             │   55   │ 3个dataclass│
│  数据模型与配置层   │  config.py             │ ~240   │ 薪资基准DB │
│                    │                         │        │ +常量定义  │
├─────────────────────────────────────────────────────────────┤
│                    │  boss_scraper.py       │ ~930   │ BOSS直聘   │
│  数据抓取层         │                         │        │ DrissionPage│
│                    │  scraper.py            │ ~943   │ 智联招聘   │
│                    │                         │        │ +模拟降级  │
│                    │                         │        │ +统一入口  │
├─────────────────────────────────────────────────────────────┤
│                    │  analyzer.py           │ ~120   │ 数据清洗   │
│  数据分析层         │                         │        │ +统计分组  │
│                    │  ai_analyzer.py        │ ~600   │ DeepSeek AI│
│                    │                         │        │ 分析+聊天  │
├─────────────────────────────────────────────────────────────┤
│  报告导出层         │  reporter.py           │ ~370   │ 图表+Word  │
│                    │                         │        │ +PDF导出   │
├─────────────────────────────────────────────────────────────┤
│                    │  cookies.py            │   83   │ Cookie     │
│  持久化层           │                         │        │ pickle存储 │
│                    │  history.py            │ ~250   │ 搜索历史   │
│                    │                         │        │ SQLite存储 │
├─────────────────────────────────────────────────────────────┤
│                    │  test_ai_bad_cases.py  │ ~650   │ AI Bad Case│
│                    │                         │        │ 系统性评测  │
│                    │  test_ai_enhancement.py│ ~300   │ Few-shot   │
│  测试与评测层       │                         │        │ A/B评测    │
│                    │  week4_system_test.py  │ ~200   │ 系统回归   │
│                    │                         │        │ 测试       │
│                    │  build_week4_benchmark  │ ~400   │ 评测集     │
│                    │  _set.py               │        │ 构建脚本   │
├─────────────────────────────────────────────────────────────┤
│  文档生成工具       │  generate_training_    │ ~1200  │ 实训报告   │
│                    │  reports.py            │        │ 批量生成   │
│                    │  generate_optimization_ │ ~800   │ 优化报告   │
│                    │  report.py             │        │ 导出docx   │
└─────────────────────────────────────────────────────────────┘
```

---

## 4. 各文件详解

### 4.1 入口与 GUI 层

#### `main.py` — 程序入口

极简入口，创建 Tk 根窗口，实例化 `SalaryInsightApp`，进入事件循环。所有业务逻辑从 `gui.py` 开始。

#### `gui.py` — GUI 主控界面 ⭐ 最大文件

**所属领域**：用户界面 + 应用主控

**核心类**：`SalaryInsightApp`

负责：
- 完整 GUI 布局（侧边栏搜索配置 + 右侧多 Tab 结果展示）
- 搜索参数配置（行业下拉、城市选择、关键字、经验/学历 ChipGroup 多选、页数、AI开关）
- 登录管理（BOSS 和智联的登录弹窗、Cookie 状态检测、自动登录检测）
- 数据抓取调度（后台线程调用 `scrape_jobs`，进度回调更新 UI）
- 结果展示（TreeView 表格、分页、排序、薪资高亮、图表查看器、AI 分析文本）
- 报告导出触发（CSV / Word / PDF）
- **AI 聊天面板**：多轮对话、Markdown 渲染、工具调用可视化、历史对话管理
- 搜索历史弹窗（从 SQLite 加载、回填搜索参数、对比分析）
- 状态栏、平台选择器、浏览器反检测提示

**设计要点**：
- 芯片组件 (`ChipGroup`) 替代默认复选框，选中态蓝底白字
- 扁平化按钮 (`_mk_btn`)：`tk.Label` 模拟 hover 效果
- 侧边栏可滚动 Canvas 容纳配置项
- Notebook Tab 顺序：数据详情 → 图表分析 → AI 洞察 → 帮助

---

### 4.2 数据模型与配置层

#### `models.py` — 共享数据模型

**所属领域**：数据定义（被所有模块引用）

三个 `@dataclass`，贯穿整个项目：

| 类 | 用途 | 关键字段 |
|----|------|---------|
| `JobListing` | 单条岗位数据 | title, company, location, salary_min/max/avg, experience, education, source |
| `SalaryStats` | 统计结果 | count, mean, median, p25/p75/p90, dimension, dimension_value |
| `SearchConfig` | 搜索参数 | keywords, industry, region, experience_levels, education_levels, max_pages, platforms, salary_min/max, job_type |

`salary_avg` 在 `__post_init__` 自动计算，`source` 标注数据来源（boss_zhipin / zhaopin / calibrated）。

#### `config.py` — 配置常量与薪资基准数据库

**所属领域**：业务配置（搜索条件、薪资基准）

包含：

**分类常量**
- `INDUSTRIES`：14 个行业（互联网/IT、金融、房地产...）
- `REGIONS`：45+ 城市
- `EXPERIENCE_LEVELS` / `EDUCATION_LEVELS`：筛选选项列表

**薪资系数矩阵**（以北京=1.00 为基准）
- `CITY_SALARY_MULTIPLIER`：城市薪资系数（上海 0.98、广州 0.88...）
- `EXPERIENCE_MULTIPLIER`：经验系数（应届生 0.50 → 10年以上 1.90）
- `EDUCATION_MULTIPLIER`：学历系数（大专 0.82 → 博士 1.65）
- `COMPANY_TIERS`：企业规模系数（头部 1.25 → 小型 0.85）

**`JOB_SALARY_BASE`** — 行业薪资基准数据库
```python
# { 行业: { 岗位: (P25月薪K, P50月薪K, P75月薪K) } }
JOB_SALARY_BASE = {
    "互联网/IT": {
        "Java开发工程师": (14, 20, 28),
        "算法工程师": (25, 35, 50),
        # ... 约 150 个岗位
    },
    # ... 14 个行业
}
```
两个用途：真实抓取失败时生成模拟数据；用户未输入关键词时自动选取岗位名。

---

### 4.3 数据抓取层

#### `boss_scraper.py` — BOSS直聘抓取器

**所属领域**：数据抓取（BOSS直聘平台）

**核心类**：`BossSpider`

**技术方案**：DrissionPage 管理浏览器登录态 + raw socket 构造 HTTP 请求调 API

**认证流程**：
1. `ensure_login()` → 优先加载本地 `cookies_boss.json`，API 验证有效性
2. Cookie 过期 → DrissionPage 打开浏览器，用户手动登录
3. `_sync_cookies()` → 从浏览器同步 Cookie 到内存 + JSON 持久化
4. `start_heartbeat()` → 后台线程每 15s 滚动+点击岗位，保持 Cookie 活跃

**API 调用** — `_api_call(query, city, page, ...)`：
直接 `socket + SSL` 构造原始 HTTP POST 请求到 `/wapi/zpgeek/search/joblist.json`，绕过 `requests` 库的编码限制，解决特殊字符（C++、C#）的搜索问题。

**验证策略**（Cookie 校验的容错设计）：
| 返回 | 处理 |
|------|------|
| `code=0` | ✅ 有效 |
| `code=1` | ❌ 确认过期，删除文件 |
| 网络错误 | ⚠️ 保留文件，乐观假设有效 |
| `code=37` | 🔐 弹人机验证窗口 |
| `code=3` 或其他 | ⚠️ 保留文件（可能是限流，非auth错误） |

**模块级函数**（供 GUI 调用）：
- `boss_login()` / `boss_finish_login()` / `boss_cancel_login()` — 登录流程生命周期
- `boss_has_cookies()` / `boss_verify_cookies()` — Cookie 状态查询
- `get_city_code()` — 城市名 → BOSS 城市编码

#### `scraper.py` — 智联招聘抓取 + 统一入口

**所属领域**：数据抓取（智联招聘平台 + 模拟数据降级 + 多平台调度）

**核心类**：
- `SeleniumZhaopinScraper` — Edge Selenium WebDriver 抓取智联
- `MockDataGenerator` — 基于 `config.py` 基准数据生成校准模拟数据

**模块级函数**：
- `scrape_jobs(config)` — **统一抓取入口**，依次尝试 BOSS → 智联 → 模拟数据
- `get_available_platforms(city, desired)` — 根据城市自动适配可用平台（智联仅38城）
- `start_login()` / `finish_login()` / `cancel_login()` — 智联登录流程
- `zhaopin_has_cookies()` / `zhaopin_verify_cookies()` — Cookie 状态查询

**智联搜索流程**（`SeleniumZhaopinScraper.search`）：
1. `load_cookies()` — 优先 JSON 格式，兼容旧的 pickle 格式自动迁移
2. `_ensure_browser(headless=True)` — 启动 Edge，持久化 profile 继承 security clearance
3. 注��� Cookie → 按页遍历搜索结果 → 等待首屏渲染（8s超时+500ms轮询）
4. 优先解析 `__INITIAL_STATE__` JSON，降级为 BeautifulSoup DOM 解析
5. 检测反爬/登录过期 → 弹窗让用户人工验证 → 继续抓取
6. 空结果重试机制（最多2次，间隔5秒）+ 首页 HTML 调试保存

**模拟数据降级公式**：
```
中心 = P50 × 城市系数 × 经验系数 × 学历系数 × 企业规模系数
波动 = (P75 - P25) / 2 × 城市系数
薪资 = random.gauss(中心, 波动)   # 高斯扰动
上限 = 薪资 × random(1.12, 1.25)
下限 = 上限 × random(0.78, 0.88)
结果截断在 [3K, 120K]
```

---

### 4.4 数据分析层

#### `analyzer.py` — 数据清洗与统计

**所属领域**：数据分析

**核心函数**：
- `jobs_to_dataframe(jobs)` → 将 `list[JobListing]` 转为 DataFrame，剔除 `salary_avg < 2K` 或 `> 150K` 的异常值
- `clean_salary_data(df)` → 3-sigma 法则去离群值：`abs(x - mean) <= 3 × std`
- `compute_stats(values)` → 计算 count / mean / median / p25 / p75 / p90 / min / max
- `analyze_by_dimension(df, column)` → 按维度分组统计，均值降序
- `trend_comparison(df, config)` → 多维度综合分析入口，返回整体+分组+供需分析

#### `ai_analyzer.py` — DeepSeek AI 集成

**所属领域**：AI 分析 + 工具调用

**核心职责**：

1. **API 配置管理**：API Key 存储在 `data/deepseek_config.txt`，`save_api_key()` / `load_config()` / `has_api_key()`

2. **城市编码体系**（`_build_valid_cities()`）：
   - 从 BOSS 文件 + 智联硬编码中提取 374 个城市名的并集
   - 动态生成 "X市"→"X" 别名映射

3. **SEARCH_TOOL 定义**（Function Calling）：
   - `region` 参数使用 374 个城市的 `enum` 约束，阻止 AI 编造城市
   - `experience` / `education` 同样使用 `enum` 约束
   - `additionalProperties: False` 防止 AI 传入未定义参数

4. **参数归一化**（`_normalize_search_args()`）：
   - 369+ 条别名映射（"北京市"→"北京"、"魔都"→"上海"、"3年以上"→"3-5年"、"本科及以上"→"本科"）
   - 缺失字段自动填充默认值（防参数污染）
   - 非法值回退到安全默认值 + 日志记录
   - 处理用户口语化输入——即使 AI 不遵守 enum 约束也能兜底

5. **Prompt 构建**（`build_prompt()` / `build_prompt_v2()` / `build_chat_context()`）：
   - 统计模式：结构化 prompt，要求 AI 从整体评估、关键发现、供需热点、招聘建议四个角度分析
   - 聊天模式：引导 AI 主动调用 search_jobs 工具，基于实时数据回答
   - Few-shot 增强版（v2）：内置示例引导 AI 输出格式

6. **AI 分析**（`analyze()` / `ai_chat()`）：
   - 模型：`deepseek-chat`，temperature=0.7
   - 支持多轮工具调用（最多3轮），AI 搜索→获取结果→再分析→回答
   - 消息校验（`_validate_chat_messages()`）：确保 DeepSeek API 要求的 tool_calls 都有对应 tool 响应，截断不完整回合，防止 API 400 错误

**三道防线总结**：

| 防线 | 位置 | 作用 |
|------|------|------|
| `enum` 约束 | SEARCH_TOOL 定义 | 在 prompt 层面告诉 AI "只能选这些" |
| `_normalize_search_args` | 工具执行入口 | AI 不听话时强制清洗参数 |
| `_validate_chat_messages` | API 调用前 | 确保消息格式合法，防止 400 |

---

### 4.5 报告导出层

#### `reporter.py` — 图表与报告生成

**所属领域**：报告导出

**图表生成**（Matplotlib Agg 后端，无头兼容）：
- `generate_bar_chart(df, dimension)` — 分组柱状图（均值+中位数并排）
- `generate_boxplot_chart(df, dimension)` — 箱线图
- `generate_distribution_chart(df)` — 薪资分布直方图（含均值/中位数线）
- `generate_all_charts(df)` — 批量生成 6-8 张图表，返回 `{名称: PNG路径}`

**中文字体回退链**：SimHei → Microsoft YaHei → WenQuanYi → Noto Sans CJK → DejaVu Sans

**Word 导出**（python-docx）：
- 标题页 → 数据摘要 → AI 洞察章节 → 多维统计表格 → 图表嵌入
- 表格含样式，图表以图片形式嵌入

**PDF 导出**（reportlab）：
- Canvas 绘制标题、段落、表格、图片
- 自动注册中文字体，兼容 Windows / macOS / Linux

---

### 4.6 持久化层

#### `cookies.py` — Cookie 持久化（通用模块）

**所属领域**：认证持久化

提供与浏览器无关的 Cookie 存取：

| 函数 | 作用 |
|------|------|
| `save(driver, site)` | 从 Selenium WebDriver 保存 Cookie（pickle） |
| `save_dict(list, site)` | 从 dict 列表保存（兼容 browser-cookie3） |
| `load_dict(site)` | 加载 Cookie，超过24小时标记过期 |
| `inject(driver, site)` | 注入到 Selenium（自动清理 httpOnly/expiry/sameSite） |
| `exists(site)` / `delete(site)` | 检查 / 删除 |

存储位置：`data/cookies_{site}.pkl`

> **注意**：BOSS 和智联的实际业务代码已使用各��的 JSON 格式（`cookies_boss.json` / `cookies_zhaopin.json`），`cookies.py` 主要用于旧数据兼容和通用场景。

#### `history.py` — 搜索历史持久化

**所属领域**：数据持久化

SQLite 数据库（`data/search_history.db`），记录每次搜索的：
- 搜索参数（行业、城市、关键词、经验/学历选择、页数、平台）
- 搜索结果摘要（数据量、均薪、中位数）
- 时间戳

支持历史回溯：用户可从历史记录中恢复搜索参数，或对比不同时期的搜索结果。

---

### 4.7 测试与评测层

#### `test_ai_bad_cases.py` — AI Bad Case 系统性评测

**所属领域**：质量保障

不执行真实搜索，使用 Mock 数据测试 AI 分析质量。覆盖 12 个 Bad Case 维度（如数值幻觉、格式偏差、建议空洞等），自动评分并生成 `data/ai_bad_case_report.json`。

#### `test_ai_enhancement.py` — Few-shot A/B 评测

**所属领域**：质量保障

对比 `build_prompt`（基线）vs `build_prompt_v2`（Few-shot 增强）的 AI 分析质量。构造多个测试场景，按维度打分，输出对比报告。

#### `week4_system_test.py` — 系统回归测试

**所属领域**：质量保障

覆盖：历史搜索库统计、参数归一化容错、薪资统计边界、图表与 Word/PDF 导出链路、AI 评测结果汇总。

#### `build_week4_benchmark_set.py` — 评测集构建

**所属领域**：测试数据准备

从 SQLite 历史记录 + 手工补充构建系统性评测集（正常输入30组 + 边界20组 + 异常20组 + AI对话20组 + 登录/风控10组 + 导出10组），输出 JSON + CSV。

---

### 4.8 文档生成工具

#### `generate_training_reports.py` — 实训报告批量生成

**所属领域**：文档生成

按五层分工架构（数据层 / 抓取层 / 分析层 / 表现层 / 测试层），为五人团队各生成一份实训报告 docx，包含职责概述、工作成果、技术难点、总结收获。

#### `generate_optimization_report.py` — 优化报告生成

**所属领域**：文档生成

生成第5周优化报告 docx，包含优化项描述、前后对比、收益分析。

---

## 5. 数据流

```
用户输入（GUI）
    │
    ▼
SearchConfig（models.py）
    │
    ▼
scrape_jobs()（scraper.py 统一入口）
    │
    ├──▶ BossSpider.search()              → [JobListing...]  source="boss_zhipin"
    ├──▶ SeleniumZhaopinScraper.search()  → [JobListing...]  source="zhaopin"
    └──▶ MockDataGenerator.generate()     → [JobListing...]  source="calibrated"
    │
    ▼
list[JobListing]（200+条）
    │
    ▼
analyzer.jobs_to_dataframe()    → pd.DataFrame
analyzer.clean_salary_data()    → pd.DataFrame（去离群值）
analyzer.trend_comparison()     → dict（统计摘要）
    │
    ├──▶ reporter.generate_all_charts()   → {名称: PNG路径}
    ├──▶ ai_analyzer.analyze()            → str（AI 洞察文本）
    └──▶ reporter.export_to_docx/pdf()    → .docx / .pdf 文件
    │
    ▼
history.py → SQLite（搜索历史持久化）
```

---

## 6. 核心设计决策

### 6.1 为什么用 raw socket 调 BOSS API？

Python 的 `requests` 和 `http.client` 对某些中文字符编码存在兼容问题。直接用 `socket + SSL` 构造原始 HTTP 请求可以完全控制编码、绕过自动编码行为，确保特殊字符（C++、C#）正常搜索。

### 6.2 Cookie 验证的容错哲学

区分"确认过期"和"可能是网络问题"：
- 只有 API 明确返回 `code=1`（未登录）才删除 Cookie 文件
- 网络错误、限流(`code=3`)、环境异常(`code=37`)都保留文件，乐观假设有效
- 防止因临时网络抖动误删有效 Cookie，避免不必要的重复登录

### 6.3 多级降级策略

```
BOSS raw API 抓取（最优先，最快，数据最准确）
    ↓ 失败或数据不足
智联 Selenium 抓取（备选，较慢，需浏览器）
    ↓ 仍然失败
校准模拟数据（兜底，基于 config.py 薪资报告 + 统计公式）
```

三者的 `source` 字段明确标注，用户可在数据详情中看到每条数据的来源。

### 6.4 平台自动适配

智联仅支持 38 个城市，BOSS 支持约 400 个城市。`get_available_platforms()` 根据用户选择的城市自动判断哪些平台可用——如果城市不在智联编码表中，自动排除智联，只用 BOSS。

### 6.5 AI 参数的三道防线

1. **enum 约束**（tool definition）→ 在 prompt 层面阻止 AI 编造城市
2. **别名映射**（`_normalize_search_args`）→ AI 不听话时强制清洗口语化输入
3. **消息校验**（`_validate_chat_messages`）→ 确保 tool_calls 消息完整性，防止 API 400

### 6.6 平台筛选 vs 客户端筛选

筛选完全依赖平台 API 参数，不做事后客户端过滤。原因：平台 API 已按参数筛选过，二次过滤会误杀模糊匹配的合理结果。

### 6.7 3-sigma 数据清洗

`abs(x - mean) <= 3 × std` — 有效去除极端异常值（如标注为 1K 或 500K 的错误数据），同时保留合理范围内的高薪岗位。

---

## 7. 部署与运行

### 环境要求

- Windows 10/11
- Python 3.10+
- Microsoft Edge 浏览器
- Edge WebDriver（`msedgedriver.exe`，放项目根目录 — 仅智联 Selenium 需要）

### 安装

```bash
cd E:\project
pip install -r requirements.txt
```

### 运行

```bash
python main.py
```

### 目录结构

```
E:\project\
├── main.py                          # 程序入口
├── gui.py                           # GUI 主控界面
├── models.py                        # 数据模型（3个dataclass）
├── config.py                        # 配置常量 + 薪资基准数据库
├── boss_scraper.py                  # BOSS直聘抓取（DrissionPage + raw API）
├── scraper.py                       # 智联抓取 + 模拟降级 + 统一入口
├── analyzer.py                      # 数据清洗与统计分析
├── ai_analyzer.py                   # DeepSeek AI 分析 + 聊天
├── reporter.py                      # 图表生成 + Word/PDF 导出
├── cookies.py                       # Cookie 持久化（通用pickle模块）
├── history.py                       # 搜索历史（SQLite）
├── test_ai_bad_cases.py             # AI Bad Case 评测
├── test_ai_enhancement.py           # Few-shot A/B 评测
├── week4_system_test.py             # 系统回归测试
├── build_week4_benchmark_set.py     # 评测集构建脚本
├── generate_training_reports.py     # 实训报告批量生成
├── generate_optimization_report.py  # 优化报告生成
├── msedgedriver.exe                 # Edge WebDriver
├── requirements.txt                 # Python 依赖
├── PROJECT.md                       # 本文档
└── data/                            # 运行时数据目录
    ├── cookies_boss.json            # BOSS Cookie
    ├── cookies_zhaopin.json         # 智联 Cookie
    ├── search_history.db            # 搜索历史 SQLite
    ├── deepseek_config.txt          # AI API Key
    ├── edge_profile/                # Edge 持久化用户目录（智联Selenium）
    ├── boss_edge_profile/           # Edge 持久化用户目录（BOSS DrissionPage）
    ├── *.png                        # 生成的图表
    └── *.docx / *.pdf               # 导出的报告
```

### 首次使用

1. 运行 `python main.py`
2. 点击「登录 BOSS」→ 浏览器中完成手机号+验证码登录 → 回到程序确认
3. 点击「登录 智联」→ 同上
4. 选择行业、城市，输入关键词
5. 点击「开始抓取与分析」
6. 在右侧 Tab 查看结果
7. 可选：配置 DeepSeek API Key → 启用 AI 分析 / AI 聊天

---

*文档最后更新: 2026-07-02*
