# 行业薪酬洞察 AI 智能体 — 项目文档

## 目录

1. [项目概述](#1-项目概述)
2. [业务流程](#2-业务流程)
3. [系统架构](#3-系统架构)
4. [模块详解](#4-模块详解)
5. [数据流](#5-数据流)
6. [核心实现原理](#6-核心实现原理)
7. [部署与运行](#7-部署与运行)
8. [扩展指南](#8-扩展指南)

---

## 1. 项目概述

**行业薪酬洞察 AI 智能体**是一个 Windows 桌面应用程序，面向 HR 和求职者，提供招聘市场薪资数据的实时抓取、统计分析和报告导出能力。

### 核心功能

| 功能 | 说明 |
|------|------|
| **多源数据抓取** | 从 BOSS直聘 API、智联招聘网页 两个平台实时获取岗位数据 |
| **智能降级** | 平台反爬时自动切换为基于行业薪资报告的校准模拟数据 |
| **多维度分析** | 按经验、学历、岗位等维度进行薪资统计（均值/中位数/分位数） |
| **AI 洞察** | 集成 DeepSeek API，自动生成薪资水平评估、供需分析和招聘建议 |
| **可视化图表** | 自动生成柱状图、箱线图、分布直方图 |
| **报告导出** | 一键导出 CSV / Word / PDF 格式的专业报告 |

### 技术栈

| 层级 | 技术 |
|------|------|
| 语言 | Python 3.10+ |
| GUI | tkinter (ttk + 自定义组件) |
| 数据抓取 | Selenium (Edge WebDriver) + DrissionPage + raw socket HTTP |
| 数据解析 | BeautifulSoup4 + lxml |
| 数据分析 | Pandas + NumPy |
| 图表生成 | Matplotlib |
| 报告导出 | python-docx (Word) + reportlab (PDF) |
| AI 集成 | OpenAI SDK → DeepSeek Chat API |

---

## 2. 业务流程

```
用户配置搜索参数
      │
      ▼
┌─────────────────────────────────────┐
│  1. 选择行业、地区、关键词            │
│  2. 选择经验/学历要求（芯片多选）      │
│  3. 设置抓取页数                     │
│  4. (可选) 启用 DeepSeek AI 分析     │
│  5. 点击「开始抓取与分析」            │
└─────────────────────────────────────┘
      │
      ▼
┌─────────────────────────────────────┐
│  数据抓取阶段（后台线程）             │
│                                     │
│  BOSS直聘 API ──→ 成功？ ──→ 数据   │
│       ↓ 失败/数据不足                │
│  智联招聘 Selenium ──→ 成功？──→ 数据│
│       ↓ 失败/数据不足                │
│  校准模拟数据生成 ──→ 数据           │
└─────────────────────────────────────┘
      │
      ▼
┌─────────────────────────────────────┐
│  数据分析阶段                        │
│  1. DataFrame 转换 + 异常值清洗      │
│  2. 整体统计 (mean/median/P25/P75)  │
│  3. 按维度分组统计 (经验/学历/岗位)   │
│  4. 生成图表 PNG                    │
│  5. (可选) 调用 DeepSeek API 分析    │
└─────────────────────────────────────┘
      │
      ▼
┌─────────────────────────────────────┐
│  结果展示 + 导出                     │
│  Tab 1: 数据详情 (TreeView 表格)     │
│  Tab 2: 可视化图表                   │
│  Tab 3: AI 分析洞察                  │
│  导出: CSV / Word / PDF             │
└─────────────────────────────────────┘
```

### 登录流程

两个招聘平台都需要登录后才能获取完整数据：

1. 用户点击「登录 BOSS」或「登录 智联」
2. 程序通过 Selenium/DrissionPage 打开 Edge 浏览器窗口
3. 用户在浏览器中手动完成手机号+验证码登录
4. 用户回到桌面程序，点击「已完成登录，保存 Cookie」
5. Cookie 被保存到 `data/cookies_boss.json` 或 `data/cookies_zhaopin.pkl`
6. 后续抓取自动注入 Cookie，无需重复登录（有效期约 1-24 小时）

---

## 3. 系统架构

```
                           main.py (入口)
                               │
                               ▼
                           gui.py (GUI 主控)
                          /   │   │   │   \
                         /    │   │   │    \
                        ▼     ▼   ▼   ▼     ▼
                   models.py  │   │   │  reporter.py
                   (数据模型)  │   │   │  (报告导出)
                              │   │   │
                   config.py ◄┘   │   └──▶ analyzer.py
                   (配置/薪资基准)  │        (数据分析)
                                   │
                          ┌────────┴────────┐
                          ▼                  ▼
                    boss_scraper.py    scraper.py
                    (BOSS直聘 API)    (智联 Selenium
                                       + 模拟数据降级)
                          │                  │
                          └────┬─────────────┘
                               ▼
                          cookies.py
                        (Cookie 持久化)
                               │
                               ▼
                        ai_analyzer.py
                      (DeepSeek AI 分析)
```

### 模块职责一览

| 文件 | 职责 | 行数 |
|------|------|------|
| `main.py` | 程序入口，初始化 Tk 窗口 | ~15 |
| `gui.py` | 完整 GUI 界面（布局、样式、交互） | ~1200 |
| `models.py` | 共享数据模型（3 个 dataclass） | ~55 |
| `config.py` | 配置常量、薪资基准数据库 | ~240 |
| `scraper.py` | 智联招聘抓取 + 模拟数据降级 + 统一抓取入口 | ~500 |
| `boss_scraper.py` | BOSS直聘 raw socket API 抓取 + Cookie 保活 | ~450 |
| `analyzer.py` | Pandas 数据清洗与统计分析 | ~120 |
| `ai_analyzer.py` | DeepSeek Chat API 集成 | ~115 |
| `reporter.py` | Matplotlib 图表 + DOCX/PDF 报告导出 | ~370 |
| `cookies.py` | Selenium Cookie 持久化 | ~85 |
| `test_dp.py` | DrissionPage 原型测试（开发用） | ~100 |

---

## 4. 模块详解

### 4.1 `main.py` — 程序入口

```python
def main():
    root = tk.Tk()
    app = SalaryInsightApp(root)  # 初始化 GUI
    root.mainloop()               # 进入事件循环
```

极简设计，所有逻辑在 `gui.py` 的 `SalaryInsightApp` 类中。

### 4.2 `models.py` — 数据模型

三个 `@dataclass` 贯穿整个项目：

**`JobListing`** — 单条岗位数据
```python
@dataclass
class JobListing:
    title: str          # 岗位名称
    company: str        # 公司名称
    location: str       # 工作地点
    salary_min: float   # 最低月薪(K)
    salary_max: float   # 最高月薪(K)
    experience: str     # 经验要求
    education: str      # 学历要求
    industry: str       # 所属行业
    source: str         # 数据来源 (boss_zhipin/zhaopin/calibrated)
    crawl_time: str     # 抓取时间
    salary_avg: float   # 平均月薪(K) — __post_init__ 自动计算
```

**`SalaryStats`** — 统计结果
```python
@dataclass
class SalaryStats:
    count: int          # 样本量
    mean: float         # 均值
    median: float       # 中位数
    p25/p75/p90: float  # 分位数
    min_val/max_val: float
    dimension: str      # 统计维度名 (experience/education/location)
    dimension_value: str
    labels: list        # 图表标签
    values: list        # 图表数值
```

**`SearchConfig`** — 搜索配置（从 GUI 传入爬虫）
```python
@dataclass
class SearchConfig:
    keywords: str              # 搜索关键词
    industry: str              # 目标行业
    region: str                # 目标城市
    experience_levels: tuple   # 选中的经验等级
    education_levels: tuple    # 选中的学历等级
    max_pages: int             # 最大翻页数
```

### 4.3 `config.py` — 配置与薪资基准

这是项目的**数据核心**，包含：

**分类常量**
- `INDUSTRIES`: 14 个行业（互联网/IT、金融、房地产...）
- `REGIONS`: 45+ 个城市
- `EXPERIENCE_LEVELS`: `["经验不限", "应届生", "1-3年", "3-5年", "5-10年", "10年以上"]`
- `EDUCATION_LEVELS`: `["学历不限", "大专", "本科", "硕士", "博士"]`

**薪资系数** (以北京=1.00 为基准)
- `CITY_SALARY_MULTIPLIER`: 城市薪资系数（上海 0.98，广州 0.88，全国 0.88...）
- `EXPERIENCE_MULTIPLIER`: 经验系数（应届生 0.50 → 10年以上 1.90）
- `EDUCATION_MULTIPLIER`: 学历系数（大专 0.82 → 博士 1.65）
- `COMPANY_TIERS`: 企业规模系数（头部 1.25，大型 1.12，中型 1.00，小型 0.85）

**`JOB_SALARY_BASE`** — 行业薪资基准数据库
```python
# 格式: { 行业: { 岗位: (P25月薪K, P50月薪K, P75月薪K) } }
JOB_SALARY_BASE = {
    "互联网/IT": {
        "Java开发工程师": (14, 20, 28),
        "算法工程师": (25, 35, 50),
        # ... 约 150 个岗位
    },
    # ... 14 个行业
}
```

这些基准数据有两个核心用途：
1. **模拟数据生成**：真实抓取失败时，基于基准+系数生成逼真的模拟数据
2. **搜索关键词**：用户未输入关键词时，从当前行业自动选取岗位名作为搜索词

### 4.4 `scraper.py` — 智联抓取 + 降级 + 统一入口

**核心类/函数：**

**`SeleniumZhaopinScraper.search(config) → list[JobListing]`**
- 使用 Edge WebDriver (headless) 访问 `sou.zhaopin.com`
- 注入已保存的 Cookie 维持登录态
- 按页码遍历搜索结果页，BeautifulSoup 解析 DOM
- 提取：岗位名 (`.jobinfo__name`)、公司名 (`.companyinfo__name`)、薪资、经验、学历
- URL 参数含城市编码 (`jl`)、关键词 (`kw`)、经验 (`el`)、学历 (`xl`)

**`MockDataGenerator.generate(config, count=200) → list[JobListing]`**
- 基于 `JOB_SALARY_BASE` + 系数生成校准模拟数据
- 计算逻辑：`salary = P50 × 城市系数 × 经验系数 × 学历系数 × 企业规模系数 × 随机扰动`
- 扰动采用高斯分布：`random.gauss(center, spread)` 保证数据分布合理
- 截断范围：3K - 120K

**`scrape_jobs(config) → list[JobListing]`** — 统一抓取入口
```
1. 尝试 BOSS直聘 API → 获取数据
2. 如果数据 < 60 条 → 追加智联招聘抓取
3. 如果仍无数据 → 使用校准模拟数据
```

**`_parse_zhaopin_salary(text)`** — 智联薪资解析
- 支持格式：`"6000-10000元"` / `"8千-1.2万"` / `"面议"`
- `_to_k()` 辅助函数：`"1.2万" → 12.0K` / `"6000" → 6.0K`

**`_extract_zhaopin_exp/edu(text)`** — 经验/学历映射
- 关键词匹配：`"应届" → "应届生"` / `"1-3" → "1-3年"` / `"博士" → "博士"`
- `"经验不限"/"不限" → "经验不限"` / `"学历不限" → "学历不限"`

### 4.5 `boss_scraper.py` — BOSS直聘抓取

**核心类：`BossSpider`**

**认证流程**
1. `ensure_login()` — 优先加载本地 Cookie，失效则打开浏览器登录
2. `login()` — DrissionPage 打开 BOSS直聘搜索页，等待用户手动登录
3. `_sync_cookies()` — 从浏览器同步 Cookie 到内存 + JSON 文件持久化
4. `start_heartbeat()` — 后台线程每 15s 模拟滚轮+点击岗位，保持 Cookie 活跃

**API 抓取** — `_api_call(query, city, page, experience, degree)`
核心创新：**绕过 Python http.client 的编码限制**，直接用 `raw socket + SSL` 构造 HTTP POST 请求：

```
POST /wapi/zpgeek/search/joblist.json HTTP/1.1
Host: www.zhipin.com
Content-Type: application/x-www-form-urlencoded
Cookie: {已保存的Cookie}
...

body: page=1&pageSize=30&city=101280100&query=C%2B%2B&scene=1&experience=103
```

所有参数使用 `urllib.parse.quote()` 进行 URL 编码，解决特殊字符（如 C++）的搜索问题。

**平台 API 参数映射**

| 含义 | 配置值 | BOSS API 参数 |
|------|--------|--------------|
| 城市 | 广州 | `city=101280100` |
| 关键词 | C++ | `query=C%2B%2B` |
| 经验 | 1-3年 | `experience=103` |
| 学历 | 本科 | `degree=202` |

**经验/学历编码表：**

| 经验 | 编码 | 学历 | 编码 |
|------|------|------|------|
| 经验不限 | (不传) | 学历不限 | (不传) |
| 应届生 | 101 | 大专 | 201 |
| 1-3年 | 103 | 本科 | 202 |
| 3-5年 | 104 | 硕士 | 203 |
| 5-10年 | 105 | 博士 | 204 |
| 10年以上 | 106 | | |

### 4.6 `analyzer.py` — 数据分析

**核心函数：**

**`jobs_to_dataframe(jobs) → DataFrame`**
- 将 `list[JobListing]` 转为 Pandas DataFrame
- 自动剔除 `salary_avg < 2K` 或 `> 150K` 的明显异常值

**`clean_salary_data(df) → DataFrame`**
- 3-sigma 法则去离群值：剔除偏离均值超过 3 个标准差的数据点
- 确保后续统计不受极端值影响

**`compute_stats(values) → SalaryStats`**
- 计算 count / mean / median / p25 / p75 / p90 / min / max
- 基于 Numpy 百分位数函数

**`analyze_by_dimension(df, column) → list[SalaryStats]`**
- 按指定维度（经验/学历/岗位）分组
- 每组调用 `compute_stats`，结果按均值降序排列

**`trend_comparison(df, config) → dict`**
- 多维度综合分析入口，返回结构：
```python
{
    "overall": SalaryStats,        # 整体统计
    "by_experience": [SalaryStats], # 按经验分组
    "by_education": [SalaryStats],  # 按学历分组
    "by_title": [SalaryStats],      # 按岗位分组
    "supply_demand": [dict],        # 供需分析
}
```

### 4.7 `ai_analyzer.py` — DeepSeek AI 集成

**配置管理**
- API Key 和 Base URL 存储在 `data/deepseek_config.txt`
- `save_api_key()` / `load_config()` / `has_api_key()`

**Prompt 构建** — `build_prompt(summary, df)`
根据统计数据构建结构化 prompt，要求 DeepSeek 从四个角度分析：
1. **整体薪资评估**：市场定位、竞争力
2. **关键发现**：经验溢价、学历溢价、城市差异
3. **供需热点**：哪些岗位需求旺盛
4. **招聘建议**：基于数据的招聘策略

**API 调用**
- 模型：`deepseek-chat`
- Temperature：0.7（保持一定创造性）
- Max tokens：800
- 使用 OpenAI SDK 兼容接口调用

### 4.8 `reporter.py` — 报告生成

**图表生成** (Matplotlib, 后端 Agg 支持无头环境)
- `generate_bar_chart(df, dimension)` — 分组柱状图（均值+中位数并排）
- `generate_boxplot_chart(df, dimension)` — 箱线图
- `generate_distribution_chart(df)` — 薪资分布直方图（含均值/中位数标注线）
- `generate_all_charts(df)` — 批量生成 6-8 张图表，返回路径字典
- 中文字体回退链：SimHei → Microsoft YaHei → WenQuanYi → Noto Sans CJK → DejaVu Sans

**Word 导出** (`python-docx`)
- 标题页 → 数据摘要 → AI 洞察章节 → 多维统计表格 → 图表嵌入
- 表格使用中等深浅样式，图表以图片形式嵌入

**PDF 导出** (`reportlab`)
- Canvas 绘制标题、段落、表格、图片
- 自动尝试注册中文字体，兼容 Windows/macOS/Linux

### 4.9 `cookies.py` — Cookie 持久化

- `save(driver, site)` — 从 Selenium WebDriver 提取 Cookie，pickle 保存
- `load_dict(site)` — 加载 + 年龄检查（超 24 小时记录警告）
- `inject(driver, site)` — 注入 Cookie 到浏览器（自动清理 httpOnly/expiry/sameSite 字段）
- 存储位置：`data/cookies_{site}.pkl`

### 4.10 `gui.py` — 图形界面

**设计风格**：简约浅色主题（`#f5f5f5` 主背景 / `#ffffff` 卡片 / `#3b82f6` 蓝色主色）

**布局结构：**
```
┌─────────────────────────────────────────┐
│  ■ 行业薪酬洞察 AI TERMINAL          v2.0│ ← 顶栏
├────────────┬────────────────────────────┤
│  搜索配置   │  统计摘要                   │
│  [行业▾]   │  ▮ 共120条 | 均薪18.5K ...  │
│  [地区▾]   ├────────────────────────────┤
│  [关键词]  │  Tab: 数据详情|图表|AI|帮助  │
│  ■经验芯片  │  ┌──────────────────────┐  │
│  ■学历芯片  │  │ TreeView 表格        │  │
│  [页数]    │  │                      │  │
│  [AI开关]  │  └──────────────────────┘  │
│  [▶ 开始]  │                            │
│  登录状态   │                            │
├────────────┴────────────────────────────┤
│  ═══ SYS READY                TERMINAL │ ← 状态栏
└─────────────────────────────────────────┘
```

**组件设计要点：**
- 侧边栏使用可滚动 Canvas 容纳所有配置项
- 芯片组件 (`ChipGroup`) 替代默认复选框：选中态浅蓝底蓝字，未选态白底灰字
- 扁平化按钮 (`_mk_btn`)：`tk.Label` 模拟，<Enter>/<Leave> 切换悬停态
- Notebook Tab 顺序：数据详情 → 图表分析 → AI 洞察 → 帮助
- 导出工具栏 + AI 工具集成在卡片容器中

---

## 5. 数据流

### 完整数据生命周期

```
用户输入 (GUI)
    │
    ▼
SearchConfig (models.py)
    │
    ▼
scrape_jobs() (scraper.py)
    │
    ├──▶ BossSpider.search()        → [JobListing, ...]  source="boss_zhipin"
    ├──▶ SeleniumZhaopinScraper     → [JobListing, ...]  source="zhaopin"
    └──▶ MockDataGenerator.generate → [JobListing, ...]  source="calibrated"
    │
    ▼
list[JobListing] (200+ 条)
    │
    ▼
analyzer.jobs_to_dataframe()  →  pd.DataFrame
analyzer.clean_salary_data()  →  pd.DataFrame (去离群值)
analyzer.trend_comparison()   →  dict (统计摘要)
    │
    ├──▶ reporter.generate_all_charts()  →  {名称: PNG路径}
    │
    ├──▶ ai_analyzer.analyze()           →  str (AI 洞察文本)
    │
    └──▶ reporter.export_to_docx/pdf()   →  .docx / .pdf 文件
```

### 薪资模拟数据生成公式

当真实抓取失败时，MockDataGenerator 按以下公式生成数据：

```
基准 = JOB_SALARY_BASE[行业][岗位]        # (P25, P50, P75)
中心 = P50 × 城市系数 × 经验系数 × 学历系数 × 企业规模系数
波动 = (P75 - P25) / 2 × 城市系数
薪资 = random.gauss(中心, 波动)           # 高斯扰动，模拟真实分布
上限 = random.gauss(中心, 波动) × random(1.12, 1.25)
下限 = 上限 × random(0.78, 0.88)
结果截断在 [3K, 120K]
```

---

## 6. 核心实现原理

### 6.1 为什么用 raw socket 调 BOSS API？

BOSS直聘的搜索接口返回 JSON，比解析 HTML 更可靠。但 Python 的 `requests` 库和 `http.client` 对某些中文字符编码存在兼容问题。直接用 `socket + SSL` 构造原始 HTTP 请求可以：
- 完全控制请求格式
- 手动 URL 编码所有参数
- 绕过 http.client 的自动编码行为

### 6.2 Cookie 保活机制 (`start_heartbeat`)

BOSS Cookie 约 1 小时过期。后台心跳线程每 15 秒：
1. 检测是否被跳转到首页（Cookie 失效的标志）
2. 随机滚动页面（模拟人类浏览）
3. 随机点击一个岗位卡片（核心保活动作）
4. 同步更新 Cookie

### 6.3 多级降级策略

```
BOSS API 抓取 (最优先, 最快, 数据最准确)
    ↓ 失败或数据不足
智联 Selenium 抓取 (备选, 较慢, 需浏览器)
    ↓ 仍然失败
校准模拟数据 (兜底, 基于行业薪资报告+统计公式)
```

三者的数据在 `source` 字段中有明确标注，用户可在数据详情中看到每条数据的来源。

### 6.4 3-sigma 数据清洗

清洗公式：`保留 abs(x - mean) <= 3 × std 的数据`

适用于正态分布数据。薪资数据通常呈右偏分布，3-sigma 能有效去除极端异常值（如月薪标注为 1K 或 500K 的错误数据），同时保留合理范围内的真实高薪岗位。

### 6.5 平台筛选 vs 客户端筛选

**设计决策**：筛选完全依赖平台 API 参数，不做事后客户端过滤。

原因：平台 API 返回的结果已经按用户参数筛选过，但由于平台搜索的模糊匹配特性（如搜索"C++"可能返回标题中不包含"C++"的岗位），客户端二次筛选会造成大量误杀。经验/学历通过 API 参数传递（如 `experience=103`），关键词通过 `query` 参数传递，平台返回什么就展示什么。

---

## 7. 部署与运行

### 环境要求

- Windows 10/11
- Python 3.10+
- Microsoft Edge 浏览器
- Edge WebDriver（`msedgedriver.exe` 放在项目根目录）

### 安装步骤

```bash
# 1. 克隆项目
cd E:\project

# 2. 安装依赖
pip install -r requirements.txt

# 3. 确保 msedgedriver.exe 在项目目录下
# 下载地址: https://developer.microsoft.com/en-us/microsoft-edge/tools/webdriver/
# 版本需与 Edge 浏览器版本匹配

# 4. 运行
python main.py
```

### 目录结构

```
E:\project\
├── main.py              # 入口
├── gui.py               # GUI 界面
├── models.py            # 数据模型
├── config.py            # 配置与薪资基准
├── scraper.py           # 智联抓取 + 统一入口
├── boss_scraper.py      # BOSS直聘抓取
├── analyzer.py          # 数据分析
├── ai_analyzer.py       # AI 分析
├── reporter.py          # 报告导出
├── cookies.py           # Cookie 管理
├── msedgedriver.exe     # Edge WebDriver
├── requirements.txt     # 依赖清单
├── PROJECT.md           # 本文档
├── data/                # 运行时数据目录
│   ├── cookies_boss.json    # BOSS Cookie
│   ├── cookies_zhaopin.pkl  # 智联 Cookie
│   ├── deepseek_config.txt  # AI API Key
│   └── *.png / *.docx / *.pdf  # 生成的图表和报告
└── .claude/             # Claude Code 配置
```

### 首次使用

1. 运行 `python main.py` 启动程序
2. 点击「登录 BOSS」→ 在浏览器中完成登录 → 回到程序点击确认
3. 点击「登录 智联」→ 同上流程
4. 选择行业、地区，输入关键词
5. 点击「开始抓取与分析」
6. 在右侧 Tab 中查看结果
7. 可选：配置 DeepSeek API Key → 启用 AI 分析

---

## 8. 扩展指南

### 添加新的招聘平台

1. 在 `models.py` 中 `source` 字段新增平台标识
2. 创建新的 `xxx_scraper.py`，实现 `search(config) → list[JobListing]` 接口
3. 在 `scraper.py` 的 `scrape_jobs()` 中添加调用
4. 在 `gui.py` 中添加登录按钮和 Cookie 管理

### 添加新的分析维度

1. 在 `analyzer.py` 中添加对应的分组统计函数
2. 在 `reporter.py` 中添加对应的图表生成函数
3. 在 `gui.py` 的统计摘要中展示

### 调整薪资基准

编辑 `config.py` 中的：
- `JOB_SALARY_BASE` — 调整行业/岗位基准薪资
- `CITY_SALARY_MULTIPLIER` — 调整城市系数
- `EXPERIENCE_MULTIPLIER` — 调整经验系数
- `EDUCATION_MULTIPLIER` — 调整学历系数

### 添加新城市

1. 在 `config.py` 的 `REGIONS` 列表中添加城市名
2. 在 `CITY_SALARY_MULTIPLIER` 中添加对应系数
3. 在 `scraper.py` 和 `boss_scraper.py` 的 `CITY_CODES` 中添加城市编码
4. 在 `gui.py` 的城市选择器中添加对应首字母映射

---

*文档最后更新: 2026-05-11*
