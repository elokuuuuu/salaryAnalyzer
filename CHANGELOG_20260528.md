# 更新日志 — 2026-05-28（未提交）

## 1. 平台选择器重构：三模式切换 + 单选/多选动态切换

### 平台选择器
- 用 **三按钮切换**（BOSS直聘 / 智联招聘 / 联合搜索）替换原来的双 checkbox
- `search_mode` 状态：`"boss"` | `"zhaopin"` | `"combined"`
- 平台选择器移至条件区顶部

### 条件分区分平台
| 模式 | BOSS专属 | 智联专属 | 通用条件 | 芯片组行为 |
|------|:--:|:--:|:--:|:--:|
| **BOSS直聘** | 显示 | 隐藏 | 显示 | 多选 |
| **智联招聘** | 隐藏 | 显示 | 显示 | 单选 |
| **联合搜索** | 隐藏 | 隐藏 | 显示 | 单选 |

- **BOSS 专属** → 公司行业、岗位分类、融资阶段
- **智联专属** → 公司性质（新增 ChipGroup）
- **通用条件** → 关键词、地区、经验、学历、求职类型、公司规模、薪资、页数

### ChipGroup 重构
- 新增 `switch_mode(single, default)` — 运行时动态切换单选/多选
- 单选模式：已选项不能取消；多选模式：自由切换
- `_on_platform_change()` 触发模式切换：BOSS→多选全部，智联/联合→单选默认"不限"

---

## 2. 智联招聘抓取器全面重构

### 2.1 Cookie 管理迁移（pickle → JSON）
- 弃用 `cookies.py` 模块（`exists()` / `save()` / `inject()` / `delete()`）
- JSON 格式持久化：`data/cookies_zhaopin.json`
- 兼容旧 `.pkl` 自动迁移
- 新增 `_validate_cookies()` HTTP 探测登录态
- `zhaopin_has_cookies()` 替代 `cookie_exists("zhaopin")`

### 2.2 登录流程整合
- 移除独立 `LoginSession` 类 → 全部整合进 `SeleniumZhaopinScraper`
- 新增 `login()` / `ensure_login()` / `close()` / `save_cookies()` / `load_cookies()`
- 登录进程清理：`close()` + `_kill_edge_processes()` 释放 9222 端口

### 2.3 反爬增强
- Edge driver 统一持久化 profile（继承 security clearance）
- Cookie 注入：先访问主页再逐条 `add_cookie()`
- 页面反爬检测：cookie 失效重定向检测、验证码拦截
- `WebDriverWait` 等待客户端渲染完成

### 2.4 URL 参数体系更新
- BASE URL → `https://www.zhaopin.com/sou`
- 路由格式：`/sou/jl{city_code}/p{page}?{params}`
- 城市编码全面更新，新增参数：

| 参数 | key | 映射 |
|------|:--:|------|
| 学历 | `el` | 本科=4, 硕士=3, 大专=5, … |
| 经验 | `we` | 1-3年=0103, 3-5年=0305, … |
| 求职类型 | `et` | 全职=2, 兼职=1, 实习=4 |
| 公司性质 | `ct` | 国企=1, 外企=2;3, … |
| 公司规模 | `cs` | 0-20=1, 1000-9999=5, … |
| 薪资范围 | `sl` | `min,max`（元） |

- **全选兜底**：学历/经验选"不限"时不传对应参数（避免 `el=9` 问题）

### 2.5 解析重构（`__INITIAL_STATE__` JSON）
- **主方案** `_parse_initial_state()` — 从页面 `<script>__INITIAL_STATE__</script>` 提取职位 JSON
- **降级方案** `_parse_dom_items()` — BeautifulSoup 解析渲染后的 `.a-job-item` DOM
- 新增 `_normalize_zhaopin_job_type()` 辅助函数
- 调试 HTML 导出：第1页无数据时保存 `data/zhaopin_debug.html`

---

## 3. BOSS 直聘改动

### 3.1 DrissionPage 浏览器隔离
- 独立用户目录（`temp/boss_edge_profile`）+ `auto_port()` 自动端口
- 避免与 Selenium（Zhaopin）的 profile/9222 端口冲突

### 3.2 慢爬策略
- 翻页间隔：`random.uniform(2, 4)` → `random.uniform(5, 8)` 秒

### 3.3 Zhaopin Selenium 退出清理
- `close()` 和 `search()` 结束后调用 `_kill_edge_processes()` 杀残留 Edge

---

## 4. 数据源中文化

| 原值 | 中文 |
|------|------|
| `boss_zhipin` | BOSS直聘 |
| `zhaopin` | 智联招聘 |
| `calibrated` | 校准数据 |

---

## 5. 其他修复

- **`_normalize_job_type`** — 处理"不限"和空值，未知值显示原始值
- **MockDataGenerator** — 未指定求职类型时随机生成（全职权重 50%）；"不限"默认值时用全量池
- **`gui.py`** — 移除 `cookies.py` 依赖，`_clear_login()` 直接删文件
- **`gui.py`** — 搜索平台根据 `search_mode` 判断，不再用 `use_boss_var` / `use_zhaopin_var`

---

## 6. 配置与模型

| 文件 | 变更 |
|------|------|
| `config.py` | 新增 `COMPANY_TYPES` / `COMPANY_TYPE_CODES`（智联公司性质） |
| `models.py` | `SearchConfig` 新增 `company_type: str` 字段 |

---

## 7. 修改文件汇总

| 文件 | 行变更 |
|------|:--:|
| `gui.py` | +227 |
| `scraper.py` | +615 |
| `boss_scraper.py` | +9 |
| `analyzer.py` | +5 |
| `config.py` | +9 |
| `models.py` | +1 |
| **合计** | **+639 / -227** |
