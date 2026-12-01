# 行业薪酬洞察 AI 智能体

从 BOSS直聘 / 智联招聘 实时抓取岗位薪资，按经验、学历、城市、公司规模多维度统计，再由 DeepSeek 生成市场洞察，一键导出 CSV / Word / PDF 报告。

Windows 桌面应用（Python + tkinter），可打包成免安装 exe 直接分发。

![主界面](docs/gui_preview.png)

## 功能特性

| 功能 | 说明 |
|------|------|
| 多源抓取 | BOSS直聘（原生 API + DrissionPage）、智联招聘（Selenium），支持城市 / 经验 / 学历 / 岗位筛选 |
| 智能降级 | 平台反爬或登录态失效时，自动切换为基于行业薪资报告的校准模拟数据，保证流程不中断 |
| 统计分析 | 均值 / 中位数 / P25 / P75 / P90，按经验、学历、公司规模、岗位聚类对比 |
| AI 洞察 | DeepSeek Chat 生成薪资评估、供需分析、招聘建议；支持多轮工具调用（AI 自主发起搜索） |
| 可视化 | 柱状图、箱线图、薪资分布直方图，Agg 无头渲染 |
| 报告导出 | CSV / Word（python-docx）/ PDF（reportlab，内置中文字体回退） |
| 历史记录 | SQLite 持久化搜索记录，支持回溯与对比 |

## 快速开始

### 方式一：直接使用打包好的程序（无需 Python）

1. 解压整个 `SalaryInsight` 文件夹（**不要只拷贝 exe**，`_internal` 目录是运行依赖）
2. 双击 `SalaryInsight.exe`
3. 首次运行会在 exe 同级生成 `data/` 目录存放日志、Cookie、历史与导出报告

运行环境：Windows 10/11 x64，本机已安装 Microsoft Edge。

### 方式二：从源码运行

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

需要 Python 3.10+；智联抓取依赖 `msedgedriver.exe`，放在项目根目录（缺失时会尝试自动下载驱动）。

### 配置 AI

首次点击「AI 分析 / API Key」填入 DeepSeek API Key，保存在 `data/deepseek_config.txt`。
未配置时其余功能（抓取、统计、图表、Word/PDF 导出）照常可用，仅 AI 洞察不可用。

## 打包成 exe

```powershell
.\build.ps1          # 或双击 build.cmd
```

脚本自动完成：安装 PyInstaller（若缺失）→ 生成图标 `app.ico` → 按 `SalaryInsight.spec` 打包 → 输出 `dist\SalaryInsight\`。
产物为 onedir 形式（约 163 MB），启动快、依赖完整，整个目录即为可分发包。

打包后建议先自检：

```powershell
dist\SalaryInsight\SalaryInsight.exe --selftest
```

自检会跑完整链路（建表 → 统计 → 7 张图表 → Word → PDF），结果写入 `data\selftest.json`，退出码 0 即通过。
详见 [docs/打包与分发.md](docs/打包与分发.md)。

## 项目结构

```
├── main.py                  # 入口（日志、异常兜底、--selftest）
├── gui.py                   # tkinter 主界面
├── scraper.py               # 智联抓取 + 统一抓取入口 + 降级
├── boss_scraper.py          # BOSS直聘抓取（原生 API + Cookie 保活）
├── analyzer.py              # 清洗与统计
├── ai_analyzer.py           # DeepSeek 分析 / 聊天
├── reporter.py              # 图表 + Word/PDF 导出
├── history.py               # SQLite 历史
├── cookies.py               # Cookie 持久化
├── models.py / config.py    # 数据模型 / 配置与薪资基准
├── paths.py                 # 资源与数据目录定位（源码 & 冻结环境统一）
├── api/                     # 城市 / 行业 / 岗位编码表
├── tools/make_icon.py       # 生成 app.ico
├── SalaryInsight.spec       # PyInstaller 配置
└── build.ps1 / build.cmd    # 一键打包
```

运行期产生的 Cookie、数据库、日志、导出报告都在 `data/`（已在 `.gitignore` 中排除），不会进入版本库。

## 测试与自检

```powershell
python main.py --selftest        # 冻结环境自检（打包后同样适用）
python test_ai_bad_cases.py      # AI Bad Case 评测
python test_ai_enhancement.py    # AI 增强策略 A/B
python week4_system_test.py      # 系统回归测试
```

## 说明

本项目为课程实训作品，抓取逻辑仅用于学习研究，请遵守目标站点的服务条款与 robots 约定，控制访问频率。
