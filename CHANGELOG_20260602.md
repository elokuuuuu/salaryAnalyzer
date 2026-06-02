# 更新日志 — 2026-06-02

---

## 1. 浏览器反检测增强

### 问题
BOSS直聘检测到 `navigator.webdriver=true`，弹出"自动化脚本接管"警告，导致验证/登录无法正常进行。

### 修复
**`boss_scraper.py` · `_ensure_browser()` (第418行)**
```python
self.page.run_cdp('Page.addScriptToEvaluateOnNewDocument', source='''
    Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
    Object.defineProperty(navigator, 'deviceMemory', {value: 8});
    Object.defineProperty(navigator, 'hardwareConcurrency', {value: 8});
    Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
    Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh']});
''')
```

**`scraper.py` · `_get_edge_driver()` (第87行)** — 同样注入 5 项反检测属性（原来只有 `webdriver` 一项）。

### 附加修复
- 去掉 `--no-sandbox` 标志 — 新版 Edge 已不支持，启动时报 "不受支持的命令行标志" 错误。
- 清除旧的浏览器持久化 profile（`data/boss_edge_profile/`、`data/edge_profile/`），避免缓存被检测状态。

---

## 2. 浏览器调试端口固定

### 问题
- BOSS 使用 `auto_port()`，每次打开浏览器端口不同。如果上一个浏览器进程未退出，新窗口无法正常弹出。
- 智联 Selenium 同样未固定端口，且注释中提到"释放 9222 端口给 DrissionPage"，两个浏览器容易端口冲突。

### 修复
**`boss_scraper.py` · `_ensure_browser()` (第399-423行)**
```python
_BOSS_DEBUG_PORT = 9527

def _ensure_browser(self, headless=False):
    co.set_local_port(self._BOSS_DEBUG_PORT)  # 固定端口，连接已有实例
```

**`scraper.py` · `_get_edge_driver()` (第47行)**
```python
options.add_argument("--remote-debugging-port=9528")  # 与BOSS的9527区分
```

| 浏览器 | 端口 | 技术 |
|--------|------|------|
| BOSS直聘 | **9527** | DrissionPage `set_local_port` |
| 智联招聘 | **9528** | Selenium `--remote-debugging-port` |

效果：每次启动都连接到同一端口，已有浏览器进程则复用，无则新建。

---

## 3. 浏览器日志静默

### 问题
控制台被浏览器进程日志刷屏：
```
DevTools listening on ws://127.0.0.1:9528/devtools/browser/...
ERROR: chrome/browser/importer/... QQBrowser user data path not found.
ERROR: services/network/p2p/socket_manager.cc:152 Failed to resolve address for stun...
ERROR: components/device_event_log/... USB: usb_service_win.cc:108 ...
```

### 修复
**`boss_scraper.py`** 和 **`scraper.py`** 的浏览器启动参数中新增：
```python
co.set_argument('--log-level=3')            # 只显示严重错误
co.set_argument('--disable-logging')         # 禁用Chrome调试日志
co.set_argument('--silent-debugger-extension-api')
options.add_experimental_option("excludeSwitches", ["enable-logging"])  # 智联 Selenium
```

**`main.py`** 新增：
```python
import warnings
warnings.filterwarnings("ignore", ".*urllib3.*")   # 抑制 requests/urllib3 版本警告
warnings.filterwarnings("ignore", ".*chardet.*")
```

业务日志（cookie加载、搜索进度、AI对话）保持 INFO 级别正常输出。

---

## 4. 验证/登录弹窗重构

### 4.1 BOSS直聘 `_handle_verify`

**问题**
- API 返回 `code=37`（环境异常）时，`_handle_verify` 强制关闭现有浏览器再开新的，导致：用户看到两个浏览器窗口，或弹窗根本不出现（因为 headless 浏览器 `self.page` 不为 None，`_ensure_browser` 直接返回 True 跳过）。
- 使用 `print()` + `input()` 阻塞终端，GUI 用户看不到提示。

**修复** — `boss_scraper.py` (第787-851行)
```python
def _handle_verify(self, city_code, query):
    import tkinter.messagebox as mb
    # 复用已有浏览器，不关闭
    if not self._ensure_browser(headless=False):
        return False
    self.page.get(verify_url)
    cur = self.page.url

    if 'passport' in cur or 'login' in cur:
        # Cookie过期 → 弹窗提示重新登录
        mb.showinfo("BOSS直聘 — 需要重新登录",
            "Cookie 已过期，请在浏览器中重新登录 BOSS直聘。\n\n"
            "登录完成后点击「确定」继续。")
    else:
        # 人机验证 → 弹窗提示完成验证
        mb.showinfo("BOSS直聘 — 人机验证",
            "请在浏览器中完成人机验证（滑动验证码等）。\n\n"
            "验证通过后点击「确定」继续。")
```

### 4.2 智联招聘 `_handle_verify`

**问题** — 同上，且 `search()` 中遇到验证码后 `close()` + `_kill_edge_processes()` 再重开 headless 浏览器，流程复杂且容易失败。

**修复** — `scraper.py` (第328-392行)
- 同样改为 `messagebox.showinfo` 弹窗
- 不关闭浏览器，验证通过后直接刷新当前页继续搜索
- `search()` 中验证后不再 `close()` + `_ensure_browser(headless=True)` 重建，改为 `driver.get(url)` 刷新

### 4.3 智联登录流程对齐 BOSS

**问题** — 智联的 `start_login()` 总是打开登录页面，返回 `bool`，GUI 无法判断是"已经登录自动同步"还是"需要用户手动登录"。

**修复** — `scraper.py` (第114-160行)
```python
def start_login(site="zhaopin") -> str:
    """返回值改为: 'already_logged_in' | 'need_login' | 'error' """
    # 1. 打开浏览器访问智联首页
    # 2. 注入已有Cookie
    # 3. 检测URL是否跳转到passport/login
    # 4. 已登录 → 自动同步Cookie → 关闭浏览器 → 返回 'already_logged_in'
    # 5. 未登录 → 导航到登录页 → 返回 'need_login'
```

新增 `zhaopin_verify_cookies()` (第165行) — 静默验证 Cookie 是否有效，不弹浏览器。

**`gui.py` · `_start_login()` (第1528行)** — 统一处理两个平台：
```python
# 刷新模式：先静默验证Cookie
has_cookies = boss_has_cookies() if is_boss else zhaopin_has_cookies()
verify_fn = boss_verify_cookies if is_boss else zhaopin_verify_cookies
login_fn = boss_login if is_boss else start_login

if has_cookies:
    if verify_fn():
        # Cookie有效，静默通过
        return
    else:
        # 过期，提示用户浏览几下即可刷新
        messagebox.askyesno("Cookie已过期",
            "浏览器打开后，只需浏览几下页面即可刷新Cookie，无需重新登录")
```

---

## 5. AI 对话多轮工具调用

### 问题
用户输入"对比广州和深圳的食品行业"时：
1. AI 第一次调用 `search_jobs("食品", "广州")` → 搜索成功
2. 搜索结果返回给 AI 后，AI 想再调用 `search_jobs("食品", "深圳")`
3. **递归调用 `ai_chat()` 时漏传 `tools=[SEARCH_TOOL]`** → AI 没有工具可用
4. AI 尝试用文本模拟工具调用，输出 `<|DSML|tool calls>` 垃圾
5. 同时 `_do_chat` 只取 `tool_calls[0]`，多个工具调用时其余被丢弃

### 修复

**新增 `_execute_one_search()` (第1200行)** — 可复用的单次搜索方法，返回 `(tool_call, result_text, jobs, df, summary)`。

**重写 `_do_chat_search()` (第1303行)** — 循环模式：
```
执行所有搜索 → 添加tool结果 → 调AI(tools=[SEARCH_TOOL])
    ↓
发现新 tool_calls? → 执行 → 添加结果 → 再调AI
    ↓
无更多工具调用 → 显示最终回复
```
最多 3 轮循环，防止无限递归。

**`ai_analyzer.py`** — `max_tokens: 800 → 2000`，AI 对比分析需要更多 tokens。

**`gui.py` · `_do_chat()` (第1103行)** — 支持 `pending_tool_calls` 参数，多工具调用一次传递。

---

## 6. AI 对话消息校验

### 问题
从历史记录恢复或保存中途的对话时，`chat_messages` 可能包含未完成的 tool_calls（只有 assistant 的 tool_calls 消息，没有对应的 tool 响应）。DeepSeek API 拒绝这种格式，报错：
```
400 Bad Request — "An assistant message with 'tool_calls' must be followed
by tool messages responding to each 'tool_call_id'."
```

### 修复
**新增 `_validate_chat_messages()` (第906行)** — 静态方法：
```python
@staticmethod
def _validate_chat_messages(messages: list) -> list:
    pending_tool_ids = set()
    # 遍历消息，跟踪每个 tool_call_id
    # assistant tool_calls → 加入 pending
    # tool 响应 → 从 pending 移除
    # 最后若有未完成的 tool_calls → 截断到该回合之前
```

在 3 处调用：`_do_chat`、`_do_chat_search`（递归）、`_load_history`（恢复）。

---

## 7. AI 消息 Markdown 渲染

### 问题
AI 回复中的 `**粗体**`、`## 标题`、`| 表格 |` 全部以原始字符显示，无格式化。

### 新增方法

**`_render_markdown_text()` (第872行)**
```python
def _render_markdown_text(self, text_widget, content, base_fg):
    # 支持格式：
    # # ## ### → 蓝色标题（不同字号）
    # **text** → 粗体
    # ```code``` → 深色背景等宽字体
    # - 列表 → • 圆点
    # 1. 有序列表 → 保留编号
```

**`_split_md_segments()` (第922行)** — 把文本按表格/非表格分段，返回 `[("table", lines), ("text", str), ...]`。

**`_render_table_treeview()` (第962行)** — 用 `ttk.Treeview` 原生表格组件渲染 markdown 表格：
- 逐列计算中文宽度
- 自动 `anchor="center"` 居中对齐
- 超过 10 行自动加滚动条
- 不再用 ASCII 字符画表格（中英文宽度不同永远对不齐）

**`_add_chat_bubble()` 重写 (第1013行)** — 调用 `_split_md_segments` 分段 → 表格走 `_render_table_treeview`，文字走 `_render_markdown_text`。

---

## 8. AI 消息界面优化

### 8.1 一键复制
`_add_chat_bubble()` (第1047行) — AI 消息头部右侧增加 📋 按钮：
```python
copy_btn.bind("<Button-1>", lambda e, t=text: self._copy_to_clipboard(t))
```
`_copy_to_clipboard()` (第1078行) 通过 `root.clipboard_append()` 复制。

### 8.2 选中高亮
`_setup_styles()` (第253行) — 全局设置 Text 组件选中色：
```python
self.root.option_add("*Text.selectBackground", "#c0d8f0")  # 柔和淡蓝
self.root.option_add("*Text.selectForeground", T.WHITE)
```
替代默认的刺眼亮蓝色。

### 8.3 消息完全展开
`_add_chat_bubble()` (第1064行) — Text 组件高度改为实际行数 `height=lc`，不再限制 40 行。长消息完整展示，无内部滚动条。

### 8.4 滚动防越界
**新增 `_scroll_chat_canvas()` (第1078行)** — Text 内的鼠标滚轮事件转发给外层 Canvas，并检查边界：
```python
if delta < 0 and y0 <= 0: return   # 已在顶部，不继续上滚
if delta > 0 and y1 >= 1: return   # 已在底部，不继续下滚
```
弹窗聊天同样加此检查 (`_pw_on_mousewheel`)。

---

## 9. 历史记录弹窗重构

### 问题
- 点击历史记录直接替换当前会话（数据、图表、AI对话全部覆盖）
- 无法同时查看多个历史记录
- 恢复后 AI 对话只显示一条欢迎消息（`_update_chat_welcome` 销毁所有气泡）

### 新增方法

**`_show_history_detail(search_id)` (第2707行)** — 弹窗展示历史：
- 数据独立加载，不修改 `self.*` 变量
- 4 个 Tab：数据详情 / 图表 / **可继续对话的 AI 聊天** / 岗位列表
- 底部"📥 恢复到主窗口"按钮（确认后才会替换当前会话）

**辅助构建方法：**
- `_build_history_data_tab()` (第2826行) — 薪资总览卡片 + 按经验/学历/规模分布表
- `_build_history_chart_tab()` (第2887行) — PIL 嵌入柱状图/箱线图/分布图
- `_build_history_jobs_tab()` (第2929行) — Treeview 岗位表格
- `_build_popup_chat_tab()` (第2957行) — **弹窗内完整 AI 对话功能**

### 弹窗 AI 对话
- 独立的消息列表 `dlg._chat_messages`、数据 `dlg._df`、`dlg._summary`
- 输入框 + 发送按钮 + Enter 快捷键
- 支持工具调用搜索（`_do_chat_popup` → `_do_chat_search_popup`）
- 支持 Markdown 渲染 + 表格 Treeview + 复制按钮
- **多开弹窗**：每个弹窗状态独立，互不干扰

### 辅助方法
- **`_add_bubble_to_frame()` (第3121行)** — 向任意 Frame 添加聊天气泡（弹窗复用）
- **`_rebuild_chat_panel()` (第1402行)** — 从 `chat_messages` 重建全部聊天气泡（恢复历史用）

---

## 10. Tab 页排序

### 修改
`_build_result()` (第646-715行) — 6 个 Tab 重新排序：

| 位置 | 旧 | 新 |
|------|-----|-----|
| 1 | 数据详情 | **AI 对话** |
| 2 | 图表分析 | 数据详情 |
| 3 | AI 洞察 | AI 洞察 |
| 4 | AI 对话 | 图表分析 |
| 5 | 帮助 | **历史记录** |
| 6 | 历史记录 | 帮助 |

`_load_history()` 中 `result_notebook.select(0)` 改为 `select(self.table_container)`，用名称引用避免硬编码索引。

---

## 涉及文件变更量

| 文件 | 新增 | 修改 | 删除 |
|------|------|------|------|
| `gui.py` | ~800 行 (15+ 方法) | ~200 行 | ~30 行 |
| `boss_scraper.py` | ~30 行 | ~40 行 | ~10 行 |
| `scraper.py` | ~60 行 | ~50 行 | ~20 行 |
| `ai_analyzer.py` | — | 1 行 (`max_tokens`) | — |
| `main.py` | 6 行 (日志+警告过滤) | — | — |
| `data/` | — | 清除旧 profile | — |
