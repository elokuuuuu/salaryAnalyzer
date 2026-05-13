"""tkinter图形界面 — 「精密数据终端」美学"""
import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt
import pandas as pd

from models import SearchConfig
from config import (INDUSTRIES, REGIONS, EXPERIENCE_LEVELS, EDUCATION_LEVELS,
                    JOB_TYPES, COMPANY_SCALES)
from scraper import scrape_jobs, start_login, finish_login, cancel_login
from analyzer import (
    jobs_to_dataframe, clean_salary_data, percentile_analysis,
    trend_comparison, analyze_by_dimension, supply_demand_analysis,
)
from reporter import (
    generate_bar_chart, generate_boxplot_chart, generate_distribution_chart,
    generate_all_charts, export_to_docx, export_to_pdf,
)
from cookies import exists as cookie_exists
from ai_analyzer import analyze as ai_analyze, has_api_key, save_api_key, load_config
from boss_scraper import boss_login, boss_finish_login, boss_cancel_login, boss_has_cookies


# ═══════════════════════════════════════════════════════════
#  配色体系 — 简约浅色
# ═══════════════════════════════════════════════════════════
class T:
    # Surfaces
    BASE   = "#f5f5f5"   # 主背景
    DARK   = "#ffffff"   # 侧栏/卡片
    CARD   = "#ffffff"   # 内容卡片
    HOVER  = "#f0f0f0"   # 悬停态
    # Accents
    CYAN   = "#3b82f6"   # 主交互色
    CYAN_B = "#2563eb"   # 深色
    AMBER  = "#f59e0b"   # 数据高亮
    AMBER_B= "#d97706"   # 深色
    GREEN  = "#22c55e"   # 成功/在线
    RED    = "#ef4444"   # 危险/错误
    # Borders
    LINE   = "#e5e5e5"   # 分隔线
    EDGE   = "#e0e0e0"   # 卡片边框
    # Text
    WHITE  = "#1a1a1a"   # 主文字
    GREY   = "#666666"   # 次文字
    MUTED  = "#aaaaaa"   # 弱文字


FONT = ("Microsoft YaHei", 10)
FONT_S = ("Microsoft YaHei", 9)
FONT_XS = ("Microsoft YaHei", 8)
FONT_B = ("Microsoft YaHei", 10, "bold")
FONT_H = ("Microsoft YaHei", 12, "bold")
FONT_T = ("Microsoft YaHei", 14, "bold")
FONT_MONO = ("Consolas", 10)


def _export_csv(df, output_path: str) -> str:
    df_sorted = df.sort_values("salary_avg", ascending=False)
    df_sorted.to_csv(output_path, index=False, encoding="utf-8-sig")
    return output_path


# ═══════════════════════════════════════════════════════════
#  辅助组件
# ═══════════════════════════════════════════════════════════

def _mk_btn(parent, text, color=T.CYAN, font=FONT, padx=14, pady=6,
            command=None, width=None, bold=False):
    """创建扁平风格按钮"""
    f = FONT_B if bold else font
    btn = tk.Label(parent, text=text, font=f,
                   bg=T.DARK, fg=color,
                   padx=padx, pady=pady,
                   cursor="hand2", relief=tk.FLAT,
                   width=width)
    if command:
        btn.bind("<Button-1>", lambda e: command())
    btn.bind("<Enter>", lambda e, b=btn, c=color: b.configure(
        bg=T.HOVER, fg=T.CYAN_B))
    btn.bind("<Leave>", lambda e, b=btn, c=color: b.configure(
        bg=T.DARK, fg=c))
    return btn


def _mk_primary_btn(parent, text, command=None, fill=tk.X, pady=(0, 0)):
    """主操作按钮 — 青色填充"""
    frm = tk.Frame(parent, bg=T.CYAN)
    frm.pack(fill=fill, padx=14, pady=pady)
    btn = tk.Label(frm, text=text, font=("Microsoft YaHei", 11, "bold"),
                   bg=T.CYAN, fg="#ffffff", padx=16, pady=8,
                   cursor="hand2", relief=tk.FLAT)
    btn.pack(fill=tk.X)
    if command:
        def _cmd(c=command):
            c()
        btn.bind("<Button-1>", lambda e: _cmd())
    btn.bind("<Enter>", lambda e, b=btn: b.configure(bg="#00e5ff"))
    btn.bind("<Leave>", lambda e, b=btn: b.configure(bg=T.CYAN))
    return btn, frm


def _section_label(parent, text, padtop=14):
    """分区标题"""
    tk.Label(parent, text=text.upper(), font=("Microsoft YaHei", 8),
             fg=T.MUTED, bg=T.DARK).pack(anchor=tk.W, padx=14, pady=(padtop, 6))


def _input_row(parent):
    """输入行容器"""
    frm = tk.Frame(parent, bg=T.BASE)
    frm.pack(fill=tk.X, padx=14, pady=(0, 6))
    return frm


# ═══════════════════════════════════════════════════════════
#  芯片组件
# ═══════════════════════════════════════════════════════════

class ChipGroup:
    """可选芯片组"""

    def __init__(self, parent, options: tuple, bg=T.DARK):
        self.bg = bg
        self.vars = {}
        self.chips = {}
        frame = tk.Frame(parent, bg=bg)
        frame.pack(fill=tk.X, padx=14, pady=(0, 6))
        for i, opt in enumerate(options):
            var = tk.BooleanVar(value=True)
            chip = tk.Label(frame, text=opt, font=FONT_XS,
                            bg=T.CARD, fg=T.GREY,
                            padx=10, pady=5,
                            cursor="hand2", relief=tk.FLAT)
            chip.grid(row=i // 2, column=i % 2, padx=2, pady=2, sticky="ew")
            chip.bind("<Button-1>", lambda e, v=var, c=chip: self._toggle(v, c))
            self._style(chip, var.get())
            self.vars[opt] = var
            self.chips[opt] = chip
        for i in range(2):
            frame.grid_columnconfigure(i, weight=1)
        self.frame = frame

    def _toggle(self, var, chip):
        new = not var.get()
        var.set(new)
        self._style(chip, new)

    def _style(self, chip, active):
        if active:
            chip.configure(bg="#eff6ff", fg=T.CYAN)
        else:
            chip.configure(bg=T.CARD, fg=T.MUTED)

    def selected(self) -> tuple:
        return tuple(k for k, v in self.vars.items() if v.get())


# ═══════════════════════════════════════════════════════════
#  主应用
# ═══════════════════════════════════════════════════════════

class SalaryInsightApp:
    """行业薪酬洞察 AI 智能体"""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("行业薪酬洞察 AI 智能体")
        self.root.geometry("1340x840")
        self.root.minsize(1120, 700)
        self.root.configure(bg=T.BASE)

        self.df: pd.DataFrame = pd.DataFrame()
        self.summary: dict = {}
        self.charts: dict = {}
        self._scraping_thread: threading.Thread | None = None

        self._setup_styles()
        self._build_layout()

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", font=FONT)
        style.configure("TFrame", background=T.BASE)
        style.configure("TLabel", background=T.BASE, foreground=T.WHITE, font=FONT)
        style.configure("TEntry", fieldbackground=T.CARD, foreground=T.WHITE,
                        insertcolor=T.WHITE, padding=8,
                        relief=tk.FLAT, borderwidth=0)
        style.configure("TSpinbox", fieldbackground=T.CARD, foreground=T.WHITE,
                        arrowcolor=T.GREY, padding=4,
                        relief=tk.FLAT, borderwidth=0)
        style.configure("TCombobox", fieldbackground=T.CARD, foreground=T.WHITE,
                        arrowcolor=T.GREY, padding=4,
                        relief=tk.FLAT, borderwidth=0)
        style.map("TCombobox",
                  fieldbackground=[("readonly", T.CARD)],
                  foreground=[("readonly", T.WHITE)])
        self.root.option_add("*TCombobox*Listbox.background", T.CARD)
        self.root.option_add("*TCombobox*Listbox.foreground", T.WHITE)
        self.root.option_add("*TCombobox*Listbox.selectBackground", "#eff6ff")
        self.root.option_add("*TCombobox*Listbox.selectForeground", T.CYAN)
        self.root.option_add("*TCombobox*Listbox.font", FONT)

        style.configure("TProgressbar", thickness=3,
                        background=T.CYAN, troughcolor=T.LINE)
        style.configure("TNotebook", background=T.BASE, borderwidth=0)
        style.configure("TNotebook.Tab", font=("Microsoft YaHei", 10),
                        padding=(20, 8),
                        background=T.BASE, foreground=T.GREY,
                        borderwidth=0)
        style.map("TNotebook.Tab",
                  background=[("selected", T.CARD)],
                  foreground=[("selected", T.CYAN)],
                  expand=[("selected", [0, 0, 0, 0])])

        style.configure("Treeview", font=FONT_S, rowheight=32,
                        background=T.CARD, fieldbackground=T.CARD,
                        foreground=T.WHITE, borderwidth=0)
        style.configure("Treeview.Heading", font=("Microsoft YaHei", 9, "bold"),
                        background=T.BASE, foreground=T.GREY,
                        padding=(10, 6), borderwidth=1, relief=tk.FLAT)
        style.map("Treeview",
                  background=[("selected", "#eff6ff")],
                  foreground=[("selected", T.CYAN)])

    # ============ 主布局 ============

    def _build_layout(self):
        # ── 顶栏 ──
        h = tk.Frame(self.root, bg=T.DARK, height=46)
        h.pack(fill=tk.X)
        h.pack_propagate(False)
        hi = tk.Frame(h, bg=T.DARK)
        hi.pack(fill=tk.BOTH, expand=True, padx=18)
        # Logo区
        tk.Label(hi, text="■", font=("Consolas", 18), fg=T.CYAN,
                 bg=T.DARK).pack(side=tk.LEFT, pady=8)
        tk.Label(hi, text=" 行业薪酬洞察", font=FONT_T,
                 fg=T.WHITE, bg=T.DARK).pack(side=tk.LEFT, pady=8)
        tk.Label(hi, text="AI TERMINAL", font=("Consolas", 9),
                 fg=T.CYAN, bg=T.DARK).pack(side=tk.LEFT, padx=(6, 0), pady=9)
        # 状态信息
        tk.Label(hi, text="实时数据  ·  智能分析  ·  一键报告",
                 font=FONT_XS, fg=T.MUTED, bg=T.DARK).pack(side=tk.RIGHT, pady=10)

        # ── 分隔线 ──
        tk.Frame(self.root, bg=T.CYAN, height=1).pack(fill=tk.X)

        # ── 主体 ──
        body = tk.Frame(self.root, bg=T.BASE)
        body.pack(fill=tk.BOTH, expand=True)
        body.grid_columnconfigure(0, weight=0)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        # 左侧边栏
        self._build_sidebar(body)

        # 右侧内容
        content = tk.Frame(body, bg=T.BASE)
        content.grid(row=0, column=1, sticky="nsew")
        self._build_content(content)

        # ── 底部状态栏 ──
        self._build_status()

    # ============ 侧边栏 ============

    def _build_sidebar(self, parent):
        sb = tk.Frame(parent, bg=T.DARK, width=292)
        sb.grid(row=0, column=0, sticky="ns")
        sb.pack_propagate(False)

        # 可滚动
        cv = tk.Canvas(sb, bg=T.DARK, highlightthickness=0, width=290)
        cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sf = tk.Frame(cv, bg=T.DARK)
        cv.create_window((0, 0), window=sf, anchor="nw", width=290)
        sf.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        def _mw(e):
            cv.yview_scroll(int(-1 * (e.delta / 120)), "units")
        cv.bind("<Enter>", lambda e: cv.bind_all("<MouseWheel>", _mw))
        cv.bind("<Leave>", lambda e: cv.unbind_all("<MouseWheel>"))

        # ── 标题 ──
        tk.Label(sf, text="搜索配置", font=FONT_H, fg=T.WHITE,
                 bg=T.DARK).pack(anchor=tk.W, padx=14, pady=(16, 4))
        tk.Label(sf, text="PARAMETERS", font=("Consolas", 8), fg=T.MUTED,
                 bg=T.DARK).pack(anchor=tk.W, padx=14, pady=(0, 10))

        # 行业
        _section_label(sf, "行业选择")
        row = _input_row(sf)
        self.industry_var = tk.StringVar(value=INDUSTRIES[0])
        ttk.Combobox(row, textvariable=self.industry_var,
                     values=INDUSTRIES, state="readonly",
                     font=FONT).pack(fill=tk.X, padx=8, pady=6)

        # 地区
        _section_label(sf, "目标地区")
        row = _input_row(sf)
        self.region_var = tk.StringVar(value=REGIONS[0])
        cb = ttk.Combobox(row, textvariable=self.region_var,
                          values=REGIONS, state="readonly", font=FONT)
        cb.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 4), pady=6)
        tk.Label(row, text="更多 ▸", font=FONT_XS, fg=T.CYAN, bg=T.CARD,
                 cursor="hand2", padx=8, pady=6).pack(side=tk.LEFT, padx=(0, 8))
        row.winfo_children()[-1].bind("<Button-1>",
                                      lambda e: self._show_city_picker())

        # 关键词
        _section_label(sf, "岗位关键词")
        row = _input_row(sf)
        self.keyword_var = tk.StringVar()
        e = tk.Entry(row, textvariable=self.keyword_var, font=FONT,
                     bg=T.CARD, fg=T.WHITE, insertbackground=T.CYAN,
                     relief=tk.FLAT, bd=0, highlightthickness=0)
        e.pack(fill=tk.X, padx=8, pady=6, ipady=2)
        e.bind("<FocusIn>",
               lambda ev: ev.widget.configure(bg="#e8f0fe"))
        e.bind("<FocusOut>",
               lambda ev: ev.widget.configure(bg=T.CARD))

        # 经验
        _section_label(sf, "经验要求")
        self.exp_chips = ChipGroup(sf, EXPERIENCE_LEVELS)

        # 学历
        _section_label(sf, "学历要求")
        self.edu_chips = ChipGroup(sf, EDUCATION_LEVELS)

        # 求职类型
        _section_label(sf, "求职类型")
        self.jobtype_chips = ChipGroup(sf, tuple(JOB_TYPES))

        # 公司规模
        _section_label(sf, "公司规模")
        self.scale_chips = ChipGroup(sf, tuple(COMPANY_SCALES))

        # 抓取平台
        _section_label(sf, "抓取平台")
        pf = tk.Frame(sf, bg=T.DARK)
        pf.pack(fill=tk.X, padx=14, pady=(0, 6))
        self.use_boss_var = tk.BooleanVar(value=True)
        self.use_zhaopin_var = tk.BooleanVar(value=True)
        for var, text in [(self.use_boss_var, "BOSS直聘"), (self.use_zhaopin_var, "智联招聘")]:
            cb = tk.Checkbutton(pf, text=text, variable=var,
                               font=FONT_S, bg=T.DARK, fg=T.GREY,
                               selectcolor=T.DARK, activebackground=T.DARK,
                               activeforeground=T.CYAN, relief=tk.FLAT)
            cb.pack(side=tk.LEFT, padx=(0, 12))

        # 校准数据开关
        row = _input_row(sf)
        self.use_mock_var = tk.BooleanVar(value=True)
        cb_mock = tk.Checkbutton(row, text="数据不足时启用校准模拟数据",
                                 variable=self.use_mock_var,
                                 font=FONT_S, bg=T.CARD, fg=T.GREY,
                                 selectcolor=T.CARD,
                                 activebackground=T.CARD,
                                 activeforeground=T.CYAN,
                                 relief=tk.FLAT)
        cb_mock.pack(anchor=tk.W, padx=6, pady=6)

        # 页数
        _section_label(sf, "最大抓取页数")
        row = _input_row(sf)
        self.pages_var = tk.IntVar(value=5)
        ttk.Spinbox(row, from_=1, to=20, textvariable=self.pages_var,
                    width=4, font=FONT).pack(side=tk.LEFT, padx=(8, 0), pady=6)
        tk.Label(row, text="页 (每页 20-30 条)", font=FONT_XS, fg=T.MUTED,
                 bg=T.CARD).pack(side=tk.LEFT, padx=6, pady=6)

        # AI 开关
        row = _input_row(sf)
        self.ai_enabled_var = tk.BooleanVar(value=False)
        cb_ai = tk.Checkbutton(row, text="启用 DeepSeek AI 分析",
                               variable=self.ai_enabled_var,
                               font=FONT_S, bg=T.CARD, fg=T.GREY,
                               selectcolor=T.CARD,
                               activebackground=T.CARD,
                               activeforeground=T.CYAN,
                               relief=tk.FLAT)
        cb_ai.pack(anchor=tk.W, padx=6, pady=6)

        # ── 搜索按钮 ──
        self.search_btn_frm = tk.Frame(sf, bg=T.CYAN)
        self.search_btn_frm.pack(fill=tk.X, padx=14, pady=(16, 0))
        self.search_btn_lbl = tk.Label(self.search_btn_frm,
                                        text="▶  开始抓取与分析",
                                        font=("Microsoft YaHei", 12, "bold"),
                                        bg=T.CYAN, fg="#ffffff", padx=16, pady=10,
                                        cursor="hand2", relief=tk.FLAT)
        self.search_btn_lbl.pack(fill=tk.X)
        self.search_btn_lbl.bind("<Button-1>", lambda e: self._start_search())
        self.search_btn_lbl.bind("<Enter>",
                                 lambda e: e.widget.configure(bg="#00e5ff"))
        self.search_btn_lbl.bind("<Leave>",
                                 lambda e: e.widget.configure(bg=T.CYAN))

        # ── 分隔 ──
        tk.Frame(sf, bg=T.LINE, height=1).pack(fill=tk.X, padx=14, pady=(12, 8))

        # ── 登录状态 ──
        tk.Label(sf, text="登录状态", font=FONT_XS, fg=T.MUTED,
                 bg=T.DARK).pack(anchor=tk.W, padx=14, pady=(0, 4))

        st_frame = tk.Frame(sf, bg=T.DARK)
        st_frame.pack(fill=tk.X, padx=14, pady=(2, 6))
        self._build_login_status(st_frame)

        _mk_btn(sf, "—  清除登录状态  —", T.RED, FONT_XS, 6, 2,
                command=self._clear_login).pack(fill=tk.X, padx=14, pady=(2, 16))

    def _build_login_status(self, parent):
        self._login_labels = {}
        self._login_btns = {}
        for name, ok, login_cmd in [
            ("BOSS直聘", boss_has_cookies(), lambda: self._start_login("boss")),
            ("智联招聘", cookie_exists("zhaopin"), lambda: self._start_login("zhaopin")),
        ]:
            row = tk.Frame(parent, bg=T.DARK)
            row.pack(fill=tk.X, pady=1)
            dot = tk.Label(row, text="●" if ok else "○", font=("Consolas", 10),
                           fg=T.GREEN if ok else T.MUTED, bg=T.DARK)
            dot.pack(side=tk.LEFT, padx=(0, 6))
            nl = tk.Label(row, text=name, font=FONT_S,
                          fg=T.WHITE if ok else T.MUTED, bg=T.DARK)
            nl.pack(side=tk.LEFT)
            sl = tk.Label(row, text="在线" if ok else "离线", font=FONT_XS,
                          fg=T.GREEN if ok else T.MUTED, bg=T.DARK)
            sl.pack(side=tk.LEFT, padx=(8, 0))
            btn = _mk_btn(row, "登录" if not ok else "刷新", T.CYAN, FONT_XS, 6, 2,
                          command=login_cmd)
            btn.pack(side=tk.RIGHT)
            self._login_labels[name] = (dot, nl, sl)
            self._login_btns[name] = btn

    # ============ 右侧内容 ============

    def _build_content(self, parent):
        # ── 工具栏 ──
        bar = tk.Frame(parent, bg=T.DARK)
        bar.pack(fill=tk.X, padx=8, pady=(8, 4))

        tk.Label(bar, text="DATA  ·", font=("Consolas", 9, "bold"),
                 fg=T.MUTED, bg=T.DARK).pack(side=tk.LEFT, padx=(14, 2))

        for fmt, lbl in [("csv", "CSV"), ("docx", "WORD"), ("pdf", "PDF")]:
            _mk_btn(bar, lbl, T.WHITE, FONT_S, 12, 4,
                    command=lambda f=fmt: self._export(f)).pack(
                side=tk.LEFT, padx=2)

        tk.Label(bar, text="·  AI", font=("Consolas", 9, "bold"),
                 fg=T.MUTED, bg=T.DARK).pack(side=tk.LEFT, padx=(14, 2))

        self.ai_btn = _mk_btn(bar, "DeepSeek 分析", T.CYAN, FONT_S, 12, 4,
                              command=self._start_ai_analysis)
        self.ai_btn.pack(side=tk.LEFT, padx=2)

        self.ai_key_btn = _mk_btn(bar, "API Key", T.GREY, FONT_S, 12, 4,
                                  command=self._configure_api_key)
        self.ai_key_btn.pack(side=tk.LEFT, padx=2)

        has = has_api_key()
        self._api_status = tk.Label(bar,
                                    text="◉ KEY" if has else "◎ KEY",
                                    font=("Consolas", 9),
                                    fg=T.GREEN if has else T.MUTED, bg=T.DARK)
        self._api_status.pack(side=tk.LEFT, padx=(4, 14))

        # ── 统计摘要 ──
        sm = tk.Frame(parent, bg=T.CARD)
        sm.pack(fill=tk.X, padx=8, pady=(0, 4))
        self.summary_text = tk.StringVar(
            value="等待指令 — 点击左侧「开始抓取与分析」启动数据采集")
        tk.Label(sm, textvariable=self.summary_text, font=("Microsoft YaHei", 11),
                 bg=T.CARD, fg=T.GREY, justify=tk.LEFT).pack(
            anchor=tk.W, padx=16, pady=14)

        # ── Notebook ──
        self.result_notebook = ttk.Notebook(parent)
        self.result_notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        # Tab 1: 数据详情
        self.table_container = tk.Frame(self.result_notebook, bg=T.CARD)
        self.result_notebook.add(self.table_container, text="  数据详情  ")
        self._build_table()

        # Tab 2: 图表分析
        self.chart_container = tk.Frame(self.result_notebook, bg=T.CARD)
        self.result_notebook.add(self.chart_container, text="  图表分析  ")
        tk.Label(self.chart_container, text="▯\n\n数据图表将在分析后显示",
                 font=("Consolas", 24), fg=T.MUTED, bg=T.CARD,
                 justify=tk.CENTER).pack(expand=True)

        # Tab 3: AI 洞察
        self.ai_container = tk.Frame(self.result_notebook, bg=T.CARD)
        self.result_notebook.add(self.ai_container, text="  AI 洞察  ")
        asc = tk.Scrollbar(self.ai_container, bg=T.CARD)
        asc.pack(side=tk.RIGHT, fill=tk.Y)
        self.ai_result_text = tk.Text(self.ai_container, wrap=tk.WORD,
                                      font=("Microsoft YaHei", 10),
                                      padx=18, pady=14,
                                      yscrollcommand=asc.set,
                                      spacing2=5, spacing3=3,
                                      bg=T.CARD, fg=T.WHITE,
                                      insertbackground=T.CYAN,
                                      relief=tk.FLAT, borderwidth=0,
                                      highlightthickness=0)
        self.ai_result_text.pack(fill=tk.BOTH, expand=True)
        asc.config(command=self.ai_result_text.yview)
        self.ai_result_text.tag_configure("h1",
                                          font=("Microsoft YaHei", 16, "bold"),
                                          foreground=T.WHITE,
                                          spacing1=12, spacing3=8)
        self.ai_result_text.tag_configure("h2",
                                          font=("Microsoft YaHei", 13, "bold"),
                                          foreground=T.CYAN,
                                          spacing1=10, spacing3=6)
        self.ai_result_text.tag_configure("h3",
                                          font=("Microsoft YaHei", 11, "bold"),
                                          foreground=T.AMBER,
                                          spacing1=8, spacing3=4)
        self.ai_result_text.tag_configure("bold",
                                          font=("Microsoft YaHei", 10, "bold"))
        self.ai_result_text.tag_configure("body",
                                          font=("Microsoft YaHei", 10),
                                          foreground=T.GREY)
        self.ai_result_text.insert("1.0",
                                   "▮ AI 分析就绪\n\n勾选左侧「启用 DeepSeek AI」并配置 API Key\n分析完成后结果将在此展示")
        self.ai_result_text.configure(state=tk.DISABLED)

        # Tab 4: 帮助
        help_tab = tk.Frame(self.result_notebook, bg=T.CARD)
        self.result_notebook.add(help_tab, text="  帮助  ")
        self._build_help(help_tab)

    def _build_table(self):
        cols = ("title", "company", "company_scale", "location", "salary_avg",
                "experience", "education", "source")
        self.tree = ttk.Treeview(self.table_container, columns=cols,
                                 show="headings", height=10)
        cfg = [
            ("title", "岗位名称", 190), ("company", "公司", 140),
            ("company_scale", "规模", 80), ("location", "地区", 70),
            ("salary_avg", "均薪(K)", 70), ("experience", "经验", 70),
            ("education", "学历", 60), ("source", "来源", 80),
        ]
        for cid, ctxt, cw in cfg:
            self.tree.heading(cid, text=ctxt)
            self.tree.column(cid, width=cw, anchor=tk.CENTER)

        sy = tk.Scrollbar(self.table_container, orient=tk.VERTICAL,
                          command=self.tree.yview, bg=T.DARK)
        sx = tk.Scrollbar(self.table_container, orient=tk.HORIZONTAL,
                          command=self.tree.xview, bg=T.DARK)
        self.tree.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        self.table_container.grid_rowconfigure(0, weight=1)
        self.table_container.grid_columnconfigure(0, weight=1)

    def _build_help(self, parent):
        tx = tk.Text(parent, wrap=tk.WORD, font=FONT, padx=22, pady=16,
                     spacing2=6, spacing3=4, bg=T.CARD, fg=T.GREY,
                     relief=tk.FLAT, borderwidth=0, highlightthickness=0)
        tx.pack(fill=tk.BOTH, expand=True)
        tx.tag_configure("t", font=FONT_T, foreground=T.WHITE,
                         spacing1=6, spacing3=14)
        tx.tag_configure("h", font=("Microsoft YaHei", 12, "bold"),
                         foreground=T.CYAN, spacing1=12, spacing3=6)
        tx.tag_configure("b", font=FONT, foreground=T.GREY,
                         lmargin1=22, lmargin2=22)
        tx.tag_configure("m", font=("Consolas", 10), foreground=T.AMBER)

        lines = [
            ("t", "▮  使用帮助\n"),
            ("h", "快速上手"),
            ("b", "1. 左侧选择行业、地区和关键词"),
            ("b", "2. 点选经验/学历芯片（选中 = 高亮）"),
            ("b", "3. 点击「开始抓取与分析」"),
            ("b", "4. 在右侧标签页查看图表、AI分析和数据详情\n"),
            ("h", "登录说明"),
            ("b", "• 点击「登录 BOSS」或「登录 智联」打开浏览器窗口"),
            ("b", "• 在浏览器中完成平台登录"),
            ("b", "• 登录后回到本窗口，点击弹窗中的「已完成登录」"),
            ("b", "• Cookie 有效期内无需重复登录\n"),
            ("h", "数据来源"),
            ("b", "• 优先 BOSS直聘 API 实时抓取"),
            ("b", "• 补充智联招聘搜索抓取"),
            ("b", "• 反爬时将使用校准模拟数据\n"),
            ("h", "AI 分析"),
            ("b", "• 勾选「启用 DeepSeek AI」并配置 API Key"),
            ("b", "• 点击「DeepSeek 分析」生成洞察报告"),
            ("b", "• 分析内容包含：薪资评估、供需分析、招聘建议\n"),
            ("h", "报告导出"),
            ("b", "• 支持 CSV / Word / PDF 三种格式"),
            ("b", "• 导出文件包含图表和 AI 分析内容"),
        ]
        for tag, text in lines:
            tx.insert(tk.END, text + "\n", tag)
        tx.configure(state=tk.DISABLED)

    # ============ 状态栏 ============

    def _build_status(self):
        bar = tk.Frame(self.root, bg=T.DARK, height=32)
        bar.pack(fill=tk.X, side=tk.BOTTOM)
        bar.pack_propagate(False)

        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=140)
        self.progress.pack(side=tk.LEFT, padx=(14, 8), pady=6)

        self.status_var = tk.StringVar(value="SYS READY")
        tk.Label(bar, textvariable=self.status_var, font=("Consolas", 9),
                 fg=T.GREY, bg=T.DARK).pack(side=tk.LEFT)

        tk.Label(bar, text="SALARY INSIGHT TERMINAL v2.0",
                 font=("Consolas", 8), fg=T.MUTED,
                 bg=T.DARK).pack(side=tk.RIGHT, padx=14)

    # ═══════════════════════════════════════════════════════
    #  业务逻辑 (business logic unchanged)
    # ═══════════════════════════════════════════════════════

    def _refresh_login_status(self):
        for name, ok in [("BOSS直聘", boss_has_cookies()),
                         ("智联招聘", cookie_exists("zhaopin"))]:
            labels = self._login_labels.get(name)
            if labels:
                dot, nl, sl = labels
                dot.configure(text="●" if ok else "○",
                              fg=T.GREEN if ok else T.MUTED)
                nl.configure(fg=T.WHITE if ok else T.MUTED)
                sl.configure(text="在线" if ok else "离线",
                             fg=T.GREEN if ok else T.MUTED)
            btn = self._login_btns.get(name)
            if btn:
                btn.configure(text="刷新" if ok else "登录")

    def _start_login(self, site: str):
        is_boss = (site == "boss")
        label = "BOSS直聘" if is_boss else "智联招聘"
        for btn in self._login_btns.values():
            btn.configure(fg=T.MUTED)
        self.status_var.set(f"启动 {label} 登录...")

        def _run():
            if is_boss:
                ok = boss_login()
            else:
                ok = start_login(site)
            if not ok:
                self.root.after(0,
                                lambda: self._on_login_fail(site, "浏览器启动失败"))
                return
            self.root.after(0,
                            lambda: self._show_login_dialog(site, label, is_boss))

        threading.Thread(target=_run, daemon=True).start()

    def _show_login_dialog(self, site: str, label: str, is_boss: bool = False):
        dlg = tk.Toplevel(self.root)
        dlg.title(f"{label} 登录")
        dlg.geometry("440x210")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.focus_force()
        dlg.configure(bg=T.DARK)

        tk.Label(dlg, text=f"请在浏览器中完成 {label} 登录",
                 font=FONT_H, bg=T.DARK, fg=T.WHITE).pack(pady=(24, 6))
        tk.Label(dlg, text="登录成功后点击下方按钮保存 Cookie",
                 font=FONT_S, bg=T.DARK, fg=T.MUTED).pack()

        result = {"done": False}

        bf = tk.Frame(dlg, bg=T.DARK)
        bf.pack(pady=18)
        btn_done = tk.Label(bf, text="已完成登录，保存 Cookie",
                            font=("Microsoft YaHei", 10, "bold"),
                            bg=T.CYAN, fg="#ffffff", padx=20, pady=8,
                            cursor="hand2", relief=tk.FLAT)
        btn_done.pack(side=tk.LEFT, padx=5)
        btn_done.bind("<Button-1>", lambda e: [result.update(done=True), dlg.destroy()])
        btn_done.bind("<Enter>", lambda e: btn_done.configure(bg="#00e5ff"))
        btn_done.bind("<Leave>", lambda e: btn_done.configure(bg=T.CYAN))

        btn_cancel = tk.Label(bf, text="取消", font=FONT,
                              bg=T.CARD, fg=T.GREY, padx=16, pady=8,
                              cursor="hand2", relief=tk.FLAT)
        btn_cancel.pack(side=tk.LEFT, padx=5)
        btn_cancel.bind("<Button-1>", lambda e: dlg.destroy())
        btn_cancel.bind("<Enter>", lambda e: btn_cancel.configure(bg=T.HOVER))
        btn_cancel.bind("<Leave>", lambda e: btn_cancel.configure(bg=T.CARD))

        self.root.wait_window(dlg)

        for btn in self._login_btns.values():
            btn.configure(fg=T.CYAN)

        if result["done"]:
            self.status_var.set(f"验证 {label} 登录状态...")
            success = boss_finish_login() if is_boss else finish_login()
            self._refresh_login_status()
            if success:
                self.status_var.set(f"{label} 登录成功")
                messagebox.showinfo("登录成功",
                                    f"{label} Cookie 已保存。\n现在可以开始抓取数据。")
            else:
                self.status_var.set(f"{label} 登录未完成")
                messagebox.showwarning("登录失败",
                                       "未检测到登录状态，请确保在浏览器中完成了登录。")
        else:
            if is_boss:
                boss_cancel_login()
            else:
                cancel_login()
            self.status_var.set(f"取消 {label} 登录")
            self._refresh_login_status()

    def _on_login_fail(self, site: str, reason: str):
        for btn in self._login_btns.values():
            btn.configure(fg=T.CYAN)
        self._refresh_login_status()
        self.status_var.set(f"登录失败: {reason}")
        messagebox.showerror("登录失败", reason)

    def _show_city_picker(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("选择城市")
        dlg.geometry("640x560")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.configure(bg=T.DARK)

        hdr = tk.Frame(dlg, bg=T.DARK)
        hdr.pack(fill=tk.X, padx=16, pady=(10, 6))
        tk.Label(hdr, text="当前城市：", font=FONT, bg=T.DARK,
                 fg=T.MUTED).pack(side=tk.LEFT)
        sv = tk.StringVar(value=self.region_var.get())
        tk.Label(hdr, textvariable=sv, font=FONT_H, bg=T.DARK,
                 fg=T.CYAN).pack(side=tk.LEFT, padx=6)

        all_cities = [
            "全国", "北京", "上海", "广州", "深圳", "杭州", "成都", "武汉",
            "南京", "西安", "长沙", "苏州", "重庆", "天津", "郑州", "东莞",
            "合肥", "厦门", "宁波", "青岛", "大连", "济南", "福州", "无锡",
            "佛山", "沈阳", "昆明", "南宁", "贵阳", "海口", "石家庄", "太原",
            "哈尔滨", "长春", "南昌", "兰州", "珠海", "常州", "温州",
            "鞍山", "安庆", "安阳", "安康", "安顺",
            "包头", "保定", "宝鸡", "北海", "蚌埠", "本溪", "滨州", "亳州",
            "沧州", "长治", "潮州", "滁州", "赤峰",
            "大庆", "大同", "丹东", "德阳", "德州", "东营", "达州", "大理",
            "抚顺", "阜阳",
            "桂林", "赣州", "广元", "贵港",
            "邯郸", "衡阳", "惠州", "湖州", "淮安",
            "呼和浩特", "河源", "菏泽", "黄石", "黄冈",
            "吉林", "济宁", "嘉兴", "江门", "金华", "荆州", "九江", "揭阳",
            "开封",
            "廊坊", "连云港", "临沂", "柳州", "洛阳", "泸州", "六安", "拉萨",
            "茂名", "绵阳", "马鞍山", "梅州",
            "南通", "南充", "宁德",
            "秦皇岛", "齐齐哈尔", "泉州", "清远",
            "日照",
            "汕头", "三亚",
            "唐山", "泰安", "台州", "泰州",
            "乌鲁木齐", "威海", "芜湖", "潍坊",
            "西宁", "咸阳", "徐州", "襄阳", "湘潭",
            "扬州", "烟台", "宜昌", "岳阳",
            "中山", "镇江", "肇庆", "淄博", "湛江",
        ]

        hot = ["全国", "北京", "上海", "广州", "深圳", "杭州", "成都",
               "武汉", "南京", "西安", "长沙", "苏州", "重庆", "天津"]

        pinyin = {
            "鞍": "A", "安": "A", "包": "B", "保": "B", "宝": "B", "北": "B",
            "蚌": "B", "本": "B", "滨": "B", "亳": "B", "沧": "C", "长": "C",
            "常": "C", "潮": "C", "成": "C", "滁": "C", "赤": "C", "重": "C",
            "大": "D", "丹": "D", "德": "D", "东": "D", "达": "D",
            "佛": "F", "福": "F", "抚": "F", "阜": "F",
            "广": "G", "桂": "G", "贵": "G", "赣": "G",
            "哈": "H", "海": "H", "邯": "H", "杭": "H", "合": "H", "衡": "H",
            "惠": "H", "湖": "H", "淮": "H", "呼": "H", "河": "H", "菏": "H",
            "黄": "H", "济": "J", "吉": "J", "嘉": "J", "江": "J", "金": "J",
            "荆": "J", "九": "J", "揭": "J",
            "昆": "K", "开": "K",
            "兰": "L", "廊": "L", "连": "L", "临": "L", "柳": "L", "洛": "L",
            "泸": "L", "六": "L", "拉": "L",
            "茂": "M", "绵": "M", "马": "M", "梅": "M",
            "南": "N", "宁": "N",
            "青": "Q", "秦": "Q", "齐": "Q", "泉": "Q", "清": "Q",
            "日": "R", "上": "S", "深": "S", "沈": "S", "石": "S", "苏": "S",
            "汕": "S", "三": "S", "太": "T", "唐": "T", "天": "T", "泰": "T",
            "台": "T", "温": "W", "武": "W", "无": "W", "乌": "W", "威": "W",
            "芜": "W", "潍": "W", "西": "X", "厦": "X", "咸": "X", "徐": "X",
            "襄": "X", "湘": "X", "银": "Y", "扬": "Y", "烟": "Y", "宜": "Y",
            "岳": "Y", "郑": "Z", "珠": "Z", "中": "Z", "镇": "Z", "肇": "Z",
            "淄": "Z", "湛": "Z",
        }

        def _init(city):
            if city in ["全国"]:
                return "A"
            return pinyin.get(city[0],
                              chr(ord(city[0]) if ord(city[0]) < 128 else 65))

        letter_grp = {}
        for city in sorted(set(all_cities)):
            if city in hot:
                continue
            letter_grp.setdefault(_init(city), []).append(city)

        tab_letters = {
            "ABCDE": ["A", "B", "C", "D", "E"],
            "FGHJ": ["F", "G", "H", "J"],
            "KLMN": ["K", "L", "M", "N"],
            "PQRST": ["P", "Q", "R", "S", "T"],
            "WXYZ": ["W", "X", "Y", "Z"],
        }

        nb = ttk.Notebook(dlg)
        nb.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)

        # 热门城市 tab
        hot_tab = tk.Frame(nb, bg=T.DARK)
        nb.add(hot_tab, text="  热门  ")
        self._city_grid(hot_tab, hot, sv)

        # 拼音字母 tabs
        for tn, letters in tab_letters.items():
            lt = tk.Frame(nb, bg=T.DARK)
            nb.add(lt, text=f"  {tn}  ")

            cv = tk.Canvas(lt, highlightthickness=0, height=310, bg=T.DARK)
            sb2 = tk.Scrollbar(lt, orient=tk.VERTICAL, command=cv.yview)
            sf2 = tk.Frame(cv, bg=T.DARK)
            sf2.bind("<Configure>",
                     lambda e, c=cv: c.configure(scrollregion=c.bbox("all")))
            wid = cv.create_window((0, 0), window=sf2, anchor="nw")
            cv.configure(yscrollcommand=sb2.set)

            def _mw(e, c=cv):
                c.yview_scroll(int(-1 * (e.delta / 120)), "units")
            cv.bind("<Enter>", lambda e: cv.bind_all("<MouseWheel>", _mw))
            cv.bind("<Leave>", lambda e: cv.unbind_all("<MouseWheel>"))
            cv.bind("<Configure>",
                    lambda e, c=cv, w=wid: c.itemconfig(w, width=e.width))

            for letter in letters:
                cities = letter_grp.get(letter, [])
                if not cities:
                    continue
                tk.Label(sf2, text=f"  {letter}", font=("Consolas", 14, "bold"),
                         bg=T.DARK, fg=T.CYAN).pack(anchor=tk.W, padx=14, pady=(10, 4))
                cg = tk.Frame(sf2, bg=T.DARK)
                cg.pack(fill=tk.X, padx=10, pady=(0, 6))
                for idx, city in enumerate(sorted(cities)):
                    is_sel = city == sv.get()
                    bg_c = T.CYAN if is_sel else T.CARD
                    fg_c = T.BASE if is_sel else T.GREY
                    btn = tk.Label(cg, text=city, font=FONT_XS,
                                   bg=bg_c, fg=fg_c, padx=9, pady=4,
                                   cursor="hand2", relief=tk.FLAT)
                    btn.grid(row=idx // 5, column=idx % 5, padx=2, pady=2,
                             sticky="nsew")
                    btn.bind("<Button-1>",
                             lambda e, c=city: sv.set(c))
                    btn.bind("<Enter>",
                             lambda e, b=btn, s=is_sel: b.configure(
                                 bg="#00e5ff" if not s else T.CYAN))
                    btn.bind("<Leave>",
                             lambda e, b=btn, s=is_sel: b.configure(
                                 bg=T.CYAN if s else T.CARD))
                for i in range(5):
                    cg.grid_columnconfigure(i, weight=1)

            cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            sb2.pack(side=tk.RIGHT, fill=tk.Y)

        def confirm():
            self.region_var.set(sv.get())
            dlg.destroy()

        bf = tk.Frame(dlg, bg=T.DARK)
        bf.pack(pady=(0, 10))
        btn_ok = tk.Label(bf, text="确认选择", font=("Microsoft YaHei", 10, "bold"),
                          bg=T.CYAN, fg="#ffffff", padx=22, pady=6,
                          cursor="hand2", relief=tk.FLAT)
        btn_ok.pack(side=tk.LEFT, padx=5)
        btn_ok.bind("<Button-1>", lambda e: confirm())
        btn_ok.bind("<Enter>", lambda e: btn_ok.configure(bg="#00e5ff"))
        btn_ok.bind("<Leave>", lambda e: btn_ok.configure(bg=T.CYAN))

        btn_no = tk.Label(bf, text="取消", font=FONT, bg=T.CARD, fg=T.GREY,
                          padx=18, pady=6, cursor="hand2", relief=tk.FLAT)
        btn_no.pack(side=tk.LEFT, padx=5)
        btn_no.bind("<Button-1>", lambda e: dlg.destroy())
        btn_no.bind("<Enter>", lambda e: btn_no.configure(bg=T.HOVER))
        btn_no.bind("<Leave>", lambda e: btn_no.configure(bg=T.CARD))

    def _city_grid(self, parent, cities, sv):
        wrap = tk.Frame(parent, bg=T.DARK)
        wrap.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)
        for idx, city in enumerate(cities):
            is_sel = city == sv.get()
            bg_c = T.CYAN if is_sel else T.CARD
            fg_c = T.BASE if is_sel else T.WHITE
            btn = tk.Label(wrap, text=city, font=FONT_B,
                           bg=bg_c, fg=fg_c, padx=16, pady=10,
                           cursor="hand2", relief=tk.FLAT)
            btn.grid(row=idx // 4, column=idx % 4, padx=5, pady=5, sticky="nsew")
            btn.bind("<Button-1>", lambda e, c=city: sv.set(c))
            btn.bind("<Enter>",
                     lambda e, b=btn, s=is_sel: b.configure(
                         bg="#00e5ff" if not s else T.CYAN, fg="#ffffff"))
            btn.bind("<Leave>",
                     lambda e, b=btn, s=is_sel: b.configure(
                         bg=T.CYAN if s else T.CARD,
                         fg="#ffffff" if s else T.WHITE))
        for i in range(4):
            wrap.grid_columnconfigure(i, weight=1)

    def _clear_login(self):
        from cookies import delete
        if messagebox.askyesno("确认", "清除所有平台登录状态？"):
            delete("zhaopin")
            boss_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     "data", "cookies_boss.json")
            if os.path.exists(boss_file):
                os.remove(boss_file)
            self._refresh_login_status()
            self.status_var.set("登录状态已清除")

    # ============ 搜索 ============

    def _start_search(self):
        if self._scraping_thread and self._scraping_thread.is_alive():
            messagebox.showwarning("提示", "正在抓取中，请稍后...")
            return

        platforms = []
        if self.use_boss_var.get():
            platforms.append("boss")
        if self.use_zhaopin_var.get():
            platforms.append("zhaopin")

        config = SearchConfig(
            keywords=self.keyword_var.get().strip(),
            industry=self.industry_var.get(),
            region=self.region_var.get(),
            experience_levels=self.exp_chips.selected(),
            education_levels=self.edu_chips.selected(),
            job_type=self.jobtype_chips.selected()[0] if self.jobtype_chips.selected() else "",
            company_scale=self.scale_chips.selected()[0] if self.scale_chips.selected() else "",
            max_pages=self.pages_var.get(),
            platforms=tuple(platforms),
            use_mock=self.use_mock_var.get(),
        )

        self._refresh_login_status()
        self.search_btn_lbl.configure(text="◎  抓取中...", bg=T.MUTED)
        self.search_btn_frm.configure(bg=T.MUTED)
        self.progress.start()
        self.status_var.set("ACQUIRING DATA...")

        self._scraping_thread = threading.Thread(target=self._do_search,
                                                  args=(config,), daemon=True)
        self._scraping_thread.start()

    def _do_search(self, config):
        try:
            jobs = scrape_jobs(config)
            df = jobs_to_dataframe(jobs)
            df = clean_salary_data(df)
            self.df = df
            self.summary = trend_comparison(df, config)
            self.charts = generate_all_charts(df)

            self.ai_result = ""
            if self.ai_enabled_var.get() and has_api_key() and not self.df.empty:
                self.root.after(0,
                                lambda: self.status_var.set("AI ANALYZING..."))
                self.ai_result = ai_analyze(self.summary, self.df)

            self.root.after(0, self._on_search_done)
        except Exception as e:
            err_msg = str(e)
            self.root.after(0,
                            lambda msg=err_msg: self._on_search_error(msg))

    def _on_search_done(self):
        self.progress.stop()
        self.search_btn_lbl.configure(text="▶  开始抓取与分析", bg=T.CYAN)
        self.search_btn_frm.configure(bg=T.CYAN)
        ts = datetime.now().strftime('%H:%M:%S')
        self.status_var.set(f"COMPLETE — {ts}")

        self._update_summary()
        self._update_chart()
        self._update_table()

        if self.ai_result and not self.ai_result.startswith("错误"):
            self._show_ai_result(self.ai_result)

    def _on_search_error(self, err_msg: str):
        self.progress.stop()
        self.search_btn_lbl.configure(text="▶  开始抓取与分析", bg=T.CYAN)
        self.search_btn_frm.configure(bg=T.CYAN)
        self.status_var.set(f"ERROR: {err_msg[:50]}")
        messagebox.showerror("抓取错误", f"数据抓取失败：\n{err_msg}")

    # ============ 结果更新 ============

    def _update_summary(self):
        overall = self.summary.get("overall")
        if not overall or overall.count == 0:
            self.summary_text.set("▯  暂无数据 — 请检查登录状态或调整搜索条件")
            return

        lines = [
            f"▮  共 {overall.count} 条  │  "
            f"均薪 {overall.mean}K  │  "
            f"中位 {overall.median}K  │  "
            f"P25 {overall.p25}K  │  "
            f"P75 {overall.p75}K  │  "
            f"P90 {overall.p90}K  │  "
            f"范围 {overall.min_val}K — {overall.max_val}K",
        ]

        by_exp = self.summary.get("by_experience", [])
        if by_exp:
            parts = [f"{s.dimension_value}: {s.mean}K" for s in by_exp]
            lines.append("    按经验  —  " + "  │  ".join(parts))

        by_edu = self.summary.get("by_education", [])
        if by_edu:
            parts = [f"{s.dimension_value}: {s.mean}K" for s in by_edu]
            lines.append("    按学历  —  " + "  │  ".join(parts))

        by_scale = self.summary.get("by_scale", [])
        if by_scale:
            parts = [f"{s.dimension_value}: {s.mean}K" for s in by_scale]
            lines.append("    按规模  —  " + "  │  ".join(parts))

        self.summary_text.set("\n".join(lines))

    def _update_chart(self):
        for w in self.chart_container.winfo_children():
            w.destroy()

        chart_path = (self.charts.get("bar_experience") or
                      self.charts.get("bar_education") or
                      self.charts.get("bar_company_scale") or
                      self.charts.get("bar_location") or
                      self.charts.get("distribution") or
                      self.charts.get("boxplot_exp"))
        if chart_path and os.path.exists(chart_path):
            try:
                from PIL import Image, ImageTk
                img = Image.open(chart_path)
                cw = max(self.chart_container.winfo_width(), 500)
                ch = max(self.chart_container.winfo_height(), 250)
                ratio = img.width / img.height
                if cw / ch > ratio:
                    nh = ch
                    nw = int(ch * ratio)
                else:
                    nw = cw
                    nh = int(cw / ratio)
                img = img.resize((nw, nh), Image.LANCZOS)
                self._chart_img = ImageTk.PhotoImage(img)
                tk.Label(self.chart_container, image=self._chart_img,
                         bg=T.CARD).pack(expand=True)
            except ImportError:
                tk.Label(self.chart_container,
                         text=f"▯ 图表已生成: {os.path.basename(chart_path)}",
                         font=FONT, bg=T.CARD, fg=T.GREY).pack(expand=True)
        else:
            tk.Label(self.chart_container, text="▯\n\n暂无图表数据",
                     font=("Consolas", 20), bg=T.CARD,
                     fg=T.MUTED).pack(expand=True)

    def _update_table(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        if self.df.empty:
            return
        display_df = self.df.head(200).sort_values("salary_avg", ascending=False)
        for _, row in display_df.iterrows():
            self.tree.insert("", tk.END, values=(
                row.get("title", ""),
                row.get("company", ""),
                row.get("company_scale", ""),
                row.get("location", ""),
                f'{row.get("salary_avg", 0):.1f}',
                row.get("experience", ""),
                row.get("education", ""),
                row.get("source", ""),
            ))

    # ============ 导出 ============

    def _export(self, fmt: str):
        if self.df.empty:
            messagebox.showwarning("提示", "请先执行数据分析")
            return

        exts = {"csv": ("CSV表格", "*.csv"),
                "docx": ("Word文档", "*.docx"),
                "pdf": ("PDF文档", "*.pdf")}
        desc, ext = exts.get(fmt, ("文件", "*.*"))
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = filedialog.asksaveasfilename(
            title=f"导出 {fmt.upper()}",
            defaultextension=f".{fmt}",
            initialfile=f"薪资数据_{ts}.{fmt}",
            filetypes=[(desc, ext)],
        )
        if not filename:
            return

        try:
            self.status_var.set(f"EXPORTING {fmt.upper()}...")
            self.progress.start()
            if fmt == "csv":
                output = _export_csv(self.df, filename)
            elif fmt == "docx":
                output = export_to_docx(self.df, self.summary, self.charts,
                                        filename,
                                        ai_text=getattr(self, 'ai_result', ''))
            else:
                output = export_to_pdf(self.df, self.summary, self.charts,
                                       filename,
                                       ai_text=getattr(self, 'ai_result', ''))
            self.progress.stop()
            self.status_var.set(f"EXPORTED → {output}")
            messagebox.showinfo("导出成功", f"文件已保存到:\n{output}")
        except ImportError as e:
            self.progress.stop()
            messagebox.showerror("缺少依赖", str(e))
        except Exception as e:
            self.progress.stop()
            self.status_var.set(f"导出失败: {str(e)[:50]}")
            messagebox.showerror("导出失败", str(e))

    # ============ AI 分析 ============

    def _configure_api_key(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("DeepSeek API 配置")
        dlg.geometry("500x330")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.configure(bg=T.DARK)

        tk.Label(dlg, text="DeepSeek API Key",
                 font=("Microsoft YaHei", 13, "bold"),
                 bg=T.DARK, fg=T.WHITE).pack(pady=(20, 4))
        tk.Label(dlg, text="在 platform.deepseek.com 注册获取 Key",
                 font=FONT_XS, bg=T.DARK, fg=T.MUTED).pack()

        kf = tk.Frame(dlg, bg=T.DARK)
        kf.pack(fill=tk.X, padx=24, pady=(18, 6))
        tk.Label(kf, text="API Key:", font=FONT, bg=T.DARK,
                 fg=T.GREY).pack(anchor=tk.W)
        self._key_var = tk.StringVar()
        tk.Entry(kf, textvariable=self._key_var, font=FONT,
                 width=50, bg=T.CARD, fg=T.WHITE,
                 insertbackground=T.CYAN, relief=tk.FLAT,
                 bd=0, highlightthickness=0).pack(
            fill=tk.X, pady=4, ipady=4, padx=2)

        uf = tk.Frame(dlg, bg=T.DARK)
        uf.pack(fill=tk.X, padx=24, pady=(0, 14))
        tk.Label(uf, text="Base URL:", font=FONT, bg=T.DARK,
                 fg=T.GREY).pack(anchor=tk.W)
        uv = tk.StringVar(value="https://api.deepseek.com")
        tk.Entry(uf, textvariable=uv, font=FONT,
                 width=50, bg=T.CARD, fg=T.WHITE,
                 insertbackground=T.CYAN, relief=tk.FLAT,
                 bd=0, highlightthickness=0).pack(
            fill=tk.X, pady=4, ipady=4, padx=2)

        current_key, _ = load_config()
        if current_key:
            self._key_var.set(current_key)

        def on_save():
            raw_key = self._key_var.get().strip()
            if not raw_key:
                messagebox.showwarning("提示", "请输入 API Key")
                return
            save_api_key(raw_key, uv.get().strip())
            dlg.destroy()
            self.status_var.set("API Key 已保存")
            self._refresh_api_status()
            messagebox.showinfo("成功", "API Key 已保存。")

        def on_clear():
            save_api_key("", "")
            self._key_var.set("")
            dlg.destroy()
            self.status_var.set("API Key 已清除")
            self._refresh_api_status()

        bf = tk.Frame(dlg, bg=T.DARK)
        bf.pack(pady=6)
        for text, cmd in [("保存", on_save), ("清除", on_clear), ("取消", dlg.destroy)]:
            is_primary = text == "保存"
            btn = tk.Label(bf, text=text, font=("Microsoft YaHei", 10, "bold") if is_primary else FONT,
                           bg=T.CYAN if is_primary else T.CARD,
                           fg="#ffffff" if is_primary else T.GREY,
                           padx=18, pady=6, cursor="hand2", relief=tk.FLAT)
            btn.pack(side=tk.LEFT, padx=4)
            btn.bind("<Button-1>", lambda e, c=cmd: c())
            if is_primary:
                btn.bind("<Enter>", lambda e, b=btn: b.configure(bg="#00e5ff"))
                btn.bind("<Leave>", lambda e, b=btn: b.configure(bg=T.CYAN))
            else:
                btn.bind("<Enter>", lambda e, b=btn: b.configure(bg=T.HOVER))
                btn.bind("<Leave>", lambda e, b=btn: b.configure(bg=T.CARD))

    def _refresh_api_status(self):
        if hasattr(self, '_api_status') and self._api_status:
            has = has_api_key()
            self._api_status.configure(
                text="◉ KEY" if has else "◎ KEY",
                fg=T.GREEN if has else T.MUTED)

    def _start_ai_analysis(self):
        if self.df.empty:
            messagebox.showwarning("提示", "请先执行数据分析")
            return
        if not has_api_key():
            messagebox.showwarning("提示", "请先配置 DeepSeek API Key")
            self._configure_api_key()
            return

        self.ai_btn.configure(text="分析中...", fg=T.MUTED)
        self.progress.start()
        self.status_var.set("AI ANALYZING...")
        threading.Thread(target=self._do_ai_analysis, daemon=True).start()

    def _do_ai_analysis(self):
        try:
            result = ai_analyze(self.summary, self.df)
        except Exception as e:
            result = f"AI分析异常: {str(e)}"
        self.root.after(0, lambda: self._show_ai_result(result))

    def _show_ai_result(self, text: str):
        self.ai_btn.configure(text="DeepSeek 分析", fg=T.CYAN)
        self.progress.stop()
        self.status_var.set("AI ANALYSIS COMPLETE")
        self.ai_result_text.configure(state=tk.NORMAL)
        self.ai_result_text.delete("1.0", tk.END)
        self._insert_formatted_ai(text)
        self.ai_result_text.configure(state=tk.DISABLED)
        self.result_notebook.select(self.ai_container)

    def _insert_formatted_ai(self, text: str):
        import re
        for line in text.split("\n"):
            stripped = line.strip()
            if not stripped:
                self.ai_result_text.insert(tk.END, "\n")
                continue
            if stripped.startswith("### "):
                self.ai_result_text.insert(tk.END, stripped[4:] + "\n", "h3")
            elif stripped.startswith("## "):
                self.ai_result_text.insert(tk.END, stripped[3:] + "\n", "h2")
            elif stripped.startswith("# "):
                self.ai_result_text.insert(tk.END, stripped[2:] + "\n", "h1")
            elif re.match(r"^\d+\.\s\*\*.*\*\*$", stripped):
                content = re.sub(r"\*\*(.*?)\*\*", r"\1", stripped)
                self.ai_result_text.insert(tk.END, content + "\n", "h3")
            elif re.match(r"^\d+\.\s", stripped):
                self.ai_result_text.insert(tk.END, stripped + "\n", "body")
            elif "**" in stripped:
                parts = re.split(r"(\*\*.*?\*\*)", stripped)
                for p in parts:
                    if p.startswith("**") and p.endswith("**"):
                        self.ai_result_text.insert(tk.END, p[2:-2], "bold")
                    else:
                        self.ai_result_text.insert(tk.END, p, "body")
                self.ai_result_text.insert(tk.END, "\n")
            elif stripped.startswith("- ") or stripped.startswith("—"):
                self.ai_result_text.insert(tk.END, stripped + "\n", "body")
            else:
                self.ai_result_text.insert(tk.END, stripped + "\n", "body")
