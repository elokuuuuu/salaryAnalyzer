# 更新日志 — 2026-05-24

## 1. 求职类型映射修正

### 排查过程
- BOSS API 返回的 `jobType` 字段值为 `0/4/5/6`，**不是**搜索参数 `1901/1902/1903`
- 搜索参数 `jobType=1902`(实习)、`1903`(兼职) 传入内部API直接报 code=37

### 真实映射（通过关键词交叉验证）

| API `jobType` | 含义 | 验证方式 |
|:-:|:-:|------|
| **0** | 全职 | 无筛选23/30条；加全职筛选后30/30全是0 |
| **4** | 实习 | 搜"实习"关键词28/30条，全是日薪制（元/天） |
| **5** | 校招 | 标签含"无需/应届"，月薪制 |
| **6** | 兼职 | 搜"兼职"关键词27/30条，日薪+经验不限 |

### 双保险映射
- `boss_scraper.py`：抓取时 `{0:"全职", 4:"实习", 5:"校招", 6:"兼职"}`
- `analyzer.py`：DataFrame层 `_normalize_job_type()` 兜底
- 列名改为"求职类型"

## 2. 薪资筛选优化

- **单边空值处理**：min/max 为0时视为该侧不限
  - 只填 min=10K, max=0 → API 传 10K以上档位，本地筛 avg≥10
  - 只填 max=15K, min=0 → API 传 15K以下档位，本地筛 avg≤15
- **DataFrame 层兜底**：`_normalize_job_type()` 在 `jobs_to_dataframe` 时统一映射
- `scraper.py` 顶层导入 `_salary_in_range`，避免条件导入异常

## 3. GUI 调整

- 求职类型从 `Entry+Spinbox+复选框` 简化为 `IntVar+Spinbox`，默认 0=不限
- 表格列顺序调整：均薪(K) → 求职类型 → 经验 → 学历

## 4. 修改文件

| 文件 | 变更 |
|------|------|
| `boss_scraper.py` | jobType映射修正、薪资空值处理 |
| `analyzer.py` | DataFrame层job_type归一化、映射兜底 |
| `gui.py` | 求职类型列名、表格列顺序 |
| `models.py` | job_type字段 |
| `scraper.py` | _salary_in_range 顶层导入 |
