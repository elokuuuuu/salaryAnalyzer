"""tkinter图形界面 — 「精密数据终端」美学"""
import json
import logging
import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

logger = logging.getLogger(__name__)

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt
import pandas as pd

from models import SearchConfig
from config import (EXPERIENCE_LEVELS, EDUCATION_LEVELS,
                    JOB_TYPES, COMPANY_SCALES, FINANCING_STAGES,
                    COMPANY_TYPES)
from scraper import (scrape_jobs, start_login, finish_login, cancel_login,
                      zhaopin_has_cookies, zhaopin_verify_cookies)
from analyzer import (
    jobs_to_dataframe, clean_salary_data, percentile_analysis,
    trend_comparison, analyze_by_dimension, supply_demand_analysis,
)
from reporter import (
    generate_bar_chart, generate_boxplot_chart, generate_distribution_chart,
    generate_all_charts, export_to_docx, export_to_pdf,
)
from ai_analyzer import analyze as ai_analyze, has_api_key, save_api_key, load_config, chat as ai_chat, SEARCH_TOOL, _normalize_search_args
from boss_scraper import (boss_login, boss_finish_login, boss_cancel_login,
                          boss_has_cookies, boss_verify_cookies, get_all_city_names,
                          get_city_pinyin_key, HOT_CITIES,
                          get_position_hierarchy, get_industry_hierarchy)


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


def _safe_float(s: str) -> float:
    """安全转为float，空/非法输入返回0"""
    try:
        return float(str(s).strip())
    except (ValueError, TypeError):
        return 0.0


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
    """可选芯片组 — 支持单选/多选，可动态切换"""

    def __init__(self, parent, options: tuple, bg=T.DARK):
        self.bg = bg
        self.options = options
        self.single = False
        self._default = options[0] if options else ""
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
            chip.bind("<Button-1>", lambda e, v=var, c=chip, o=opt: self._toggle(v, c, o))
            self._style(chip, var.get())
            self.vars[opt] = var
            self.chips[opt] = chip
        for i in range(2):
            frame.grid_columnconfigure(i, weight=1)
        self.frame = frame

    def switch_mode(self, single: bool, default: str = ""):
        """切换单选/多选模式，单选时重置为只选中default"""
        self.single = single
        default = default or self._default
        if single:
            for o, v in self.vars.items():
                v.set(o == default)
            for o, c in self.chips.items():
                self._style(c, o == default)
        else:
            for o, v in self.vars.items():
                v.set(True)
            for o, c in self.chips.items():
                self._style(c, True)

    def _toggle(self, var, chip, opt):
        if self.single:
            if var.get():
                return
            for o, v in self.vars.items():
                v.set(o == opt)
            for o, c in self.chips.items():
                self._style(c, o == opt)
        else:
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
        self.chat_messages: list = []   # [{"role": "user"|"assistant", "content": "..."}]
        self.search_mode = "combined"  # "boss" | "zhaopin" | "combined"
        self.current_session_id: int | None = None  # 当前会话对应的历史记录ID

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
        # 全局文字选中色（柔和不刺眼）
        self.root.option_add("*Text.selectBackground", "#c0d8f0")
        self.root.option_add("*Text.selectForeground", T.WHITE)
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

        # ── 抓取平台（优先选择）──
        _section_label(sf, "抓取平台", padtop=6)
        self._build_platform_selector(sf)

        # ══ BOSS直聘 专属条件 ══
        self.boss_fields = tk.Frame(sf, bg=T.DARK)

        # 公司行业
        _section_label(self.boss_fields, "公司行业（可选）")
        row = _input_row(self.boss_fields)
        self.industry_var = tk.StringVar(value="不限")
        self.industry_btn = tk.Label(row, text="互联网/IT ▸", font=FONT_S,
                                     fg=T.CYAN, bg=T.CARD, cursor="hand2",
                                     padx=8, pady=6)
        self.industry_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8, pady=4)
        self.industry_btn.bind("<Button-1>", lambda e: self._show_industry_picker())
        self._selected_industry_code: str = ""
        self._selected_industry_name: str = "不限"

        # 岗位分类选择
        _section_label(self.boss_fields, "岗位分类（可选）")
        row = _input_row(self.boss_fields)
        self.position_var = tk.StringVar(value="")
        self.position_btn = tk.Label(row, text="选择岗位分类 ▸", font=FONT_S,
                                     fg=T.CYAN, bg=T.CARD, cursor="hand2",
                                     padx=8, pady=6)
        self.position_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8, pady=4)
        self.position_btn.bind("<Button-1>", lambda e: self._show_position_picker())
        self._selected_position_codes: list = []

        # 融资阶段
        _section_label(self.boss_fields, "融资阶段")
        self.stage_chips = ChipGroup(self.boss_fields, tuple(FINANCING_STAGES))

        # ══ 智联招聘 专属条件 ══
        self.zhaopin_fields = tk.Frame(sf, bg=T.DARK)

        # 公司性质
        _section_label(self.zhaopin_fields, "公司性质")
        self.company_type_chips = ChipGroup(self.zhaopin_fields, tuple(COMPANY_TYPES))

        # ══ 通用条件（双平台交集）══
        tk.Label(sf, text="通用条件", font=FONT_XS, fg=T.MUTED,
                 bg=T.DARK).pack(anchor=tk.W, padx=14, pady=(16, 4))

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

        # 地区
        _section_label(sf, "目标地区")
        row = _input_row(sf)
        self._city_list = get_all_city_names()
        hot_cities = [c for c in HOT_CITIES if c in self._city_list]
        self.region_var = tk.StringVar(value=hot_cities[0] if hot_cities else "全国")
        cb = ttk.Combobox(row, textvariable=self.region_var,
                          values=hot_cities, state="readonly", font=FONT)
        cb.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 4), pady=6)
        tk.Label(row, text="更多 ▸", font=FONT_XS, fg=T.CYAN, bg=T.CARD,
                 cursor="hand2", padx=8, pady=6).pack(side=tk.LEFT, padx=(0, 8))
        row.winfo_children()[-1].bind("<Button-1>",
                                      lambda e: self._show_city_picker())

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

        # 薪资范围（精确区间 K/月）
        _section_label(sf, "薪资范围（K/月）")
        row = _input_row(sf)
        self.salary_enabled_var = tk.BooleanVar(value=False)
        self._salary_cb = tk.Checkbutton(
            row, text="启用", variable=self.salary_enabled_var,
            command=self._toggle_salary_inputs,
            font=FONT_XS, bg=T.CARD, fg=T.GREY,
            selectcolor=T.CARD, activebackground=T.CARD,
            activeforeground=T.CYAN, relief=tk.FLAT)
        self._salary_cb.pack(side=tk.LEFT, padx=(8, 6), pady=6)
        tk.Label(row, text="最小", font=FONT_XS, fg=T.MUTED, bg=T.CARD).pack(
            side=tk.LEFT, padx=(2, 4), pady=6)
        self.salary_min_var = tk.StringVar(value="")
        self._salary_min_entry = tk.Entry(
            row, textvariable=self.salary_min_var, font=FONT,
            width=5, bg=T.CARD, fg=T.WHITE, insertbackground=T.CYAN,
            relief=tk.FLAT, bd=0, highlightthickness=0, state=tk.DISABLED)
        self._salary_min_entry.pack(side=tk.LEFT, ipady=2)
        tk.Label(row, text="—", font=FONT_XS, fg=T.MUTED, bg=T.CARD).pack(
            side=tk.LEFT, padx=2, pady=6)
        tk.Label(row, text="最大", font=FONT_XS, fg=T.MUTED, bg=T.CARD).pack(
            side=tk.LEFT, padx=2, pady=6)
        self.salary_max_var = tk.StringVar(value="")
        self._salary_max_entry = tk.Entry(
            row, textvariable=self.salary_max_var, font=FONT,
            width=5, bg=T.CARD, fg=T.WHITE, insertbackground=T.CYAN,
            relief=tk.FLAT, bd=0, highlightthickness=0, state=tk.DISABLED)
        self._salary_max_entry.pack(side=tk.LEFT, ipady=2)
        tk.Label(row, text="K", font=FONT_XS, fg=T.MUTED, bg=T.CARD).pack(
            side=tk.LEFT, padx=2, pady=6)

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

        # 初始状态：联合搜索默认显示BOSS专属字段
        self._on_platform_change("combined")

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

    def _build_platform_selector(self, parent):
        """构建平台选择器（BOSS直聘 / 智联招聘 / 联合搜索）"""
        pf = tk.Frame(parent, bg=T.DARK)
        pf.pack(fill=tk.X, padx=14, pady=(0, 6))
        pf.grid_columnconfigure(0, weight=1)
        pf.grid_columnconfigure(1, weight=1)
        pf.grid_columnconfigure(2, weight=1)

        self._platform_btns = {}
        modes = [
            ("boss", "BOSS直聘"),
            ("zhaopin", "智联招聘"),
            ("combined", "联合搜索"),
        ]
        for i, (mode, label) in enumerate(modes):
            btn = tk.Label(pf, text=label, font=FONT_S,
                          bg=T.CARD, fg=T.GREY,
                          padx=8, pady=7, cursor="hand2",
                          relief=tk.FLAT)
            btn.grid(row=0, column=i, padx=(0, 3) if i < 2 else (0, 0), sticky="ew")
            btn.bind("<Button-1>", lambda e, m=mode: self._on_platform_change(m))
            btn.bind("<Enter>", lambda e, b=btn: b.configure(bg=T.HOVER))
            btn.bind("<Leave>", lambda e, b=btn, m=mode: b.configure(
                bg=T.CYAN if self.search_mode == m else T.CARD))
            self._platform_btns[mode] = btn

    def _on_platform_change(self, mode: str):
        """切换平台模式：显示/隐藏对应搜索条件 + 切换单选/多选
        boss:     BOSS专属 + 交集（多选）
        zhaopin:  智联专属 + 交集（单选）
        combined: 仅交集（单选，取双平台共同能力）
        """
        self.search_mode = mode
        single = mode in ("zhaopin", "combined")
        for m, btn in self._platform_btns.items():
            if m == mode:
                btn.configure(bg=T.CYAN, fg="#ffffff")
            else:
                btn.configure(bg=T.CARD, fg=T.GREY)
        # BOSS专属字段
        if mode == "boss":
            self.boss_fields.pack(fill=tk.X, after=self._platform_btns["combined"].master)
        else:
            self.boss_fields.pack_forget()
        # 智联专属字段
        if mode == "zhaopin":
            self.zhaopin_fields.pack(fill=tk.X, after=self._platform_btns["combined"].master)
        else:
            self.zhaopin_fields.pack_forget()
        # 通用条件芯片组：BOSS多选，智联/联合单选
        self.exp_chips.switch_mode(single, "经验不限")
        self.edu_chips.switch_mode(single, "学历不限")
        self.jobtype_chips.switch_mode(single, "不限")
        self.scale_chips.switch_mode(single, "不限")
        # BOSS专属芯片组跟随BOSS模式（多选），否则单选
        self.stage_chips.switch_mode(not (mode == "boss"), "不限")
        # 智联专属芯片组始终单选
        self.company_type_chips.switch_mode(True, "不限")

    def _build_login_status(self, parent):
        self._login_labels = {}
        self._login_btns = {}
        for name, ok, login_cmd in [
            ("BOSS直聘", boss_has_cookies(), lambda: self._start_login("boss")),
            ("智联招聘", zhaopin_has_cookies(), lambda: self._start_login("zhaopin")),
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

        # Tab 1: AI 对话
        self.chat_container = tk.Frame(self.result_notebook, bg=T.CARD)
        self.result_notebook.add(self.chat_container, text="  AI 对话  ")
        self._build_chat_panel()

        # Tab 2: 数据详情
        self.table_container = tk.Frame(self.result_notebook, bg=T.CARD)
        self.result_notebook.add(self.table_container, text="  数据详情  ")
        self._build_table()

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

        # Tab 4: 图表分析
        self.chart_container = tk.Frame(self.result_notebook, bg=T.CARD)
        self.result_notebook.add(self.chart_container, text="  图表分析  ")
        tk.Label(self.chart_container, text="▯\n\n数据图表将在分析后显示",
                 font=("Consolas", 24), fg=T.MUTED, bg=T.CARD,
                 justify=tk.CENTER).pack(expand=True)

        # Tab 5: 历史记录
        self.history_tab = tk.Frame(self.result_notebook, bg=T.CARD)
        self.result_notebook.add(self.history_tab, text="  历史记录  ")
        self._build_history_tab()

        # Tab 6: 帮助
        help_tab = tk.Frame(self.result_notebook, bg=T.CARD)
        self.result_notebook.add(help_tab, text="  帮助  ")
        self._build_help(help_tab)

    def _build_table(self):
        cols = ("title", "company", "company_scale", "location", "salary_avg",
                "experience", "education", "job_type", "source")
        self.tree = ttk.Treeview(self.table_container, columns=cols,
                                 show="headings", height=10)
        cfg = [
            ("title", "岗位名称", 190), ("company", "公司", 140),
            ("company_scale", "规模", 80), ("location", "地区", 70),
            ("salary_avg", "均薪(K)", 70), ("experience", "经验", 70),
            ("education", "学历", 60), ("job_type", "求职类型", 60),
            ("source", "来源", 80),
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
            ("b", "• 筛选条件越具体结果越少\n"),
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

    def _build_chat_panel(self):
        """构建AI对话面板"""
        # 消息显示区
        cf = tk.Frame(self.chat_container, bg=T.CARD)
        cf.pack(fill=tk.BOTH, expand=True)

        cv = tk.Canvas(cf, bg=T.CARD, highlightthickness=0)
        scrollbar = tk.Scrollbar(cf, orient=tk.VERTICAL, command=cv.yview, bg=T.CARD)
        self.chat_msg_frame = tk.Frame(cv, bg=T.CARD)
        self.chat_msg_frame.bind("<Configure>",
            lambda e: cv.configure(scrollregion=cv.bbox("all")))

        cv.create_window((0, 0), window=self.chat_msg_frame, anchor="nw",
                         tags="chat_frame")
        cv.configure(yscrollcommand=scrollbar.set)

        cv.bind("<Configure>", lambda e: cv.itemconfig(
            "chat_frame", width=e.width))

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        def _on_mousewheel(ev):
            # 防止滚出内容区域（空页面）
            y0, y1 = cv.yview()
            delta = -1 * (ev.delta / 120)
            if delta < 0 and y0 <= 0:
                return  # 已在顶部，不继续上滚
            if delta > 0 and y1 >= 1:
                return  # 已在底部，不继续下滚
            cv.yview_scroll(int(delta), "units")

        def _bind_scroll(e):
            cv.bind_all("<MouseWheel>", _on_mousewheel)
        def _unbind_scroll(e):
            cv.unbind_all("<MouseWheel>")
        cv.bind("<Enter>", _bind_scroll)
        cv.bind("<Leave>", _unbind_scroll)

        # 占位提示
        self._add_chat_bubble(
            "AI",
            "你好，我是你的薪酬顾问助手。\n"
            "即使还没有搜索数据，你也可以直接告诉我你想了解什么，我来帮你操作：\n"
            "- 直接说「帮我搜广州的Python开发」我会自动抓取数据\n"
            "- 问「北京Java 3-5年经验薪资怎么样」我会帮你搜索并分析\n"
            "- 也可以聊聊薪酬策略、offer定价、招聘建议等话题",
        )

        # 输入区 — 用明显的边框突出
        input_frame = tk.Frame(self.chat_container, bg=T.CARD)
        input_frame.pack(fill=tk.X, side=tk.BOTTOM)

        # 分隔线
        sep = tk.Frame(input_frame, bg=T.LINE, height=1)
        sep.pack(fill=tk.X, side=tk.TOP)

        # 标题行
        header_row = tk.Frame(input_frame, bg=T.CARD)
        header_row.pack(fill=tk.X, padx=12, pady=(8, 4))
        tk.Label(header_row, text="▮ AI 薪酬顾问对话",
                 font=("Microsoft YaHei", 11, "bold"),
                 fg=T.CYAN, bg=T.CARD).pack(side=tk.LEFT)

        # 输入行
        input_row = tk.Frame(input_frame, bg=T.CARD, padx=10)
        input_row.pack(fill=tk.X, pady=(0, 10))

        # 输入框加边框
        entry_frame = tk.Frame(input_row, bg=T.LINE, padx=1, pady=1)
        entry_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.chat_input = tk.Entry(entry_frame, font=("Microsoft YaHei", 11),
                                   bg="#fafafa", fg=T.WHITE, relief=tk.FLAT,
                                   insertbackground=T.CYAN, insertwidth=2)
        self.chat_input.pack(fill=tk.X, ipady=8)
        self.chat_input.bind("<Return>", lambda e: self._send_chat_message())
        # placeholder
        self._chat_placeholder = "输入你的问题，按 Enter 发送..."
        self.chat_input.insert(0, self._chat_placeholder)
        self.chat_input.configure(fg=T.MUTED)
        self.chat_input.bind("<FocusIn>", self._on_chat_input_focus)
        self.chat_input.bind("<FocusOut>", self._on_chat_input_blur)

        send_btn = tk.Label(input_row, text="发送", font=("Microsoft YaHei", 11, "bold"),
                            fg=T.WHITE, bg=T.CYAN, padx=18, pady=8,
                            cursor="hand2")
        send_btn.pack(side=tk.RIGHT, padx=(10, 0))
        send_btn.bind("<Button-1>", lambda e: self._send_chat_message())
        send_btn.bind("<Enter>", lambda e: send_btn.configure(bg=T.CYAN_B))
        send_btn.bind("<Leave>", lambda e: send_btn.configure(bg=T.CYAN))

        self._chat_send_btn = send_btn

    def _on_chat_input_focus(self, event):
        if self.chat_input.get() == self._chat_placeholder:
            self.chat_input.delete(0, tk.END)
            self.chat_input.configure(fg=T.WHITE)

    def _on_chat_input_blur(self, event):
        if not self.chat_input.get().strip():
            self.chat_input.insert(0, self._chat_placeholder)
            self.chat_input.configure(fg=T.MUTED)

    def _render_markdown_text(self, text_widget: tk.Text, content: str,
                              base_fg: str = T.GREY):
        """将markdown内容渲染到Text组件（**粗体**、#标题、列表、代码块）"""
        import re as _re
        text_widget.tag_configure("m_bold", font=("Microsoft YaHei", 10, "bold"))
        text_widget.tag_configure("m_h1", font=("Microsoft YaHei", 14, "bold"),
                                  foreground=T.CYAN, spacing1=10, spacing3=4)
        text_widget.tag_configure("m_h2", font=("Microsoft YaHei", 12, "bold"),
                                  foreground=T.CYAN, spacing1=8, spacing3=3)
        text_widget.tag_configure("m_h3", font=("Microsoft YaHei", 10, "bold"),
                                  spacing1=6, spacing3=2)
        text_widget.tag_configure("m_code", font=("Consolas", 9),
                                  background="#2d2d2d", foreground="#e6e6e6")
        text_widget.tag_configure("m_body", font=("Microsoft YaHei", 10),
                                  foreground=base_fg)

        in_code = False
        for line in content.split("\n"):
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code = not in_code
                text_widget.insert(tk.END, stripped + "\n", "m_code")
                continue
            if in_code:
                text_widget.insert(tk.END, line + "\n", "m_code")
                continue
            if not stripped:
                text_widget.insert(tk.END, "\n", "m_body")
                continue
            if stripped.startswith("### "):
                text_widget.insert(tk.END, stripped[4:] + "\n", "m_h3")
            elif stripped.startswith("## "):
                text_widget.insert(tk.END, stripped[3:] + "\n", "m_h2")
            elif stripped.startswith("# "):
                text_widget.insert(tk.END, stripped[2:] + "\n", "m_h1")
            elif _re.match(r"^[-*]\s", stripped):
                text_widget.insert(tk.END, "  • " + stripped[2:] + "\n", "m_body")
            elif _re.match(r"^\d+[\.\)]\s", stripped):
                text_widget.insert(tk.END, stripped + "\n", "m_body")
            elif "**" in stripped:
                parts = _re.split(r"(\*\*.*?\*\*)", stripped)
                for p in parts:
                    if p.startswith("**") and p.endswith("**"):
                        text_widget.insert(tk.END, p[2:-2], "m_bold")
                    else:
                        text_widget.insert(tk.END, p, "m_body")
                text_widget.insert(tk.END, "\n")
            else:
                text_widget.insert(tk.END, stripped + "\n", "m_body")

    @staticmethod
    def _split_md_segments(text: str) -> list:
        """将markdown文本按表格/普通文本分段，返回[(type, content), ...]"""
        lines = text.split("\n")
        segments = []
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            if stripped.startswith("|") and stripped.endswith("|"):
                table_lines = [stripped]
                i += 1
                while i < len(lines):
                    s = lines[i].strip()
                    if s.startswith("|") and s.endswith("|"):
                        table_lines.append(s)
                        i += 1
                    else:
                        break
                has_sep = any(
                    all(c.strip() and all(ch in '-:' for ch in c.strip())
                        for c in tl.split("|")[1:-1] if c.strip())
                    for tl in table_lines
                )
                if len(table_lines) >= 2 and has_sep:
                    segments.append(("table", table_lines))
                else:
                    segments.append(("text", "\n".join(table_lines)))
                continue
            text_lines = []
            while i < len(lines):
                s = lines[i].strip()
                if s.startswith("|") and s.endswith("|"):
                    break
                text_lines.append(lines[i])
                i += 1
            if text_lines:
                segments.append(("text", "\n".join(text_lines)))
        return segments

    def _render_table_treeview(self, parent: tk.Frame, table_lines: list):
        """用ttk.Treeview渲染markdown表格（原生表格组件，无对齐问题）"""
        if len(table_lines) < 2:
            return
        rows = []
        col_count = 0
        for tl in table_lines:
            cells = [c.strip() for c in tl.split("|")[1:-1]]
            col_count = max(col_count, len(cells))
            rows.append(cells)

        header = rows[0]
        data_start = 1
        for ri in range(1, len(rows)):
            r = rows[ri]
            if all(c and all(ch in '-:' for ch in c) for c in r if c):
                data_start = ri + 1
                break
        data_rows = rows[data_start:]
        if not data_rows:
            return

        col_names = [header[ci] if ci < len(header) else f"c{ci}" for ci in range(col_count)]
        col_ids = [f"t{id(self):x}_{ci}" for ci in range(col_count)]

        container = tk.Frame(parent, bg=T.CARD, padx=12, pady=4)
        container.pack(fill=tk.X)

        tree = ttk.Treeview(container, columns=col_ids, show="headings",
                            height=min(len(data_rows) + 1, 12))
        for ci, (cname, cid) in enumerate(zip(col_names, col_ids)):
            tree.heading(cid, text=cname)
            max_w = len(cname)
            for row in data_rows:
                if ci < len(row):
                    max_w = max(max_w, sum(2 if ord(ch) > 127 else 1 for ch in row[ci]))
            tree.column(cid, width=max(60, min(max_w * 8 + 20, 280)), anchor="center")

        style = ttk.Style()
        style.configure("Treeview", font=("Microsoft YaHei", 9), rowheight=26)
        style.configure("Treeview.Heading", font=("Microsoft YaHei", 9, "bold"))

        for row in data_rows:
            vals = [row[ci] if ci < len(row) else "" for ci in range(col_count)]
            tree.insert("", tk.END, values=vals)

        tree.pack(fill=tk.X)

    def _add_chat_bubble(self, role: str, text: str):
        """添加聊天气泡（文本=tk.Text+markdown，表格=ttk.Treeview）

        AI消息右侧附带复制按钮。"""
        if not text:
            return  # 空内容不渲染

        bubble = tk.Frame(self.chat_msg_frame, bg=T.CARD, padx=6, pady=3)
        bubble.pack(fill=tk.X, padx=8, pady=2)

        if role == "user":
            tag_color, label_text = T.CYAN, "▎ 你"
        elif role == "系统":
            tag_color, label_text = T.GREEN, "▎ 系统"
        else:
            tag_color, label_text = T.AMBER, "▎ AI"

        # 头部行：标签 + 复制按钮
        header_frame = tk.Frame(bubble, bg=T.CARD)
        header_frame.pack(fill=tk.X)
        tk.Label(header_frame, text=label_text, font=("Microsoft YaHei", 10, "bold"),
                 fg=tag_color, bg=T.CARD, anchor=tk.W).pack(side=tk.LEFT)

        # AI消息添加复制按钮
        if role != "user" and role != "系统":
            copy_btn = tk.Label(header_frame, text="📋", font=("Microsoft YaHei", 8),
                               fg=T.MUTED, bg=T.CARD, cursor="hand2", padx=6)
            copy_btn.pack(side=tk.RIGHT)
            copy_btn.bind("<Button-1>", lambda e, t=text: self._copy_to_clipboard(t))
            copy_btn.bind("<Enter>", lambda e, b=copy_btn: b.configure(fg=T.CYAN))
            copy_btn.bind("<Leave>", lambda e, b=copy_btn: b.configure(fg=T.MUTED))

        # 按表格/文本分段
        segments = self._split_md_segments(text)
        for seg_type, seg_content in segments:
            if seg_type == "table":
                self._render_table_treeview(bubble, seg_content)
            else:
                if not seg_content.strip():
                    continue  # 跳过空白段
                lc = seg_content.count("\n") + 1
                ml = max((len(l) for l in seg_content.split("\n")), default=20)
                # 高度=实际行数，不设上限，消息完全展开不滚动
                tw = tk.Text(bubble, bg=T.CARD, fg=T.GREY,
                             font=("Microsoft YaHei", 10),
                             wrap=tk.WORD, relief=tk.FLAT,
                             borderwidth=0, highlightthickness=0,
                             width=min(max(ml // 2 + 2, 20), 80),
                             height=lc,
                             padx=12, pady=6)
                tw.pack(fill=tk.X, expand=True)
                # 禁止Text内部滚动，滚轮事件转发给父Canvas
                tw.bind("<MouseWheel>", lambda e: self._scroll_chat_canvas(e))
                self._render_markdown_text(tw, seg_content, base_fg=T.GREY)
                tw.configure(state=tk.DISABLED)

        bubble.after(100, lambda: self.chat_msg_frame.master.yview_moveto(1.0))

    @staticmethod
    def _scroll_chat_canvas(event):
        """将Text内的滚轮事件转发给外层Canvas滚动（防止滚入空白）"""
        w = event.widget
        while w:
            if isinstance(w, tk.Canvas):
                y0, y1 = w.yview()
                delta = -1 * (event.delta / 120)
                if delta < 0 and y0 <= 0:
                    return "break"  # 已在顶部
                if delta > 0 and y1 >= 1:
                    return "break"  # 已在底部
                w.yview_scroll(int(delta), "units")
                return "break"
            w = w.master
        return "break"

    @staticmethod
    def _copy_to_clipboard(text: str):
        """复制文本到剪贴板"""
        try:
            import tkinter as tk_root
            root = tk_root._default_root
            if root:
                root.clipboard_clear()
                root.clipboard_append(text)
        except Exception:
            pass

    @staticmethod
    def _validate_chat_messages(messages: list) -> list:
        """确保 tool_calls 都有对应 tool 响应，截断不完整回合

        防止API 400错误: "An assistant message with 'tool_calls' must be
        followed by tool messages responding to each 'tool_call_id'."
        """
        pending_tool_ids: set = set()
        valid = []
        for msg in messages:
            role = msg.get("role", "")
            if role == "assistant" and msg.get("tool_calls"):
                for tc in msg["tool_calls"]:
                    pending_tool_ids.add(tc.get("id", ""))
                valid.append(msg)
            elif role == "tool":
                tid = msg.get("tool_call_id", "")
                if tid in pending_tool_ids:
                    pending_tool_ids.discard(tid)
                    valid.append(msg)
                # 孤儿tool消息（无对应tool_call）直接丢弃
            else:
                valid.append(msg)
        # 如果有未完成的 tool_calls，截断到该消息之前
        if pending_tool_ids:
            for i in range(len(valid) - 1, -1, -1):
                m = valid[i]
                if m.get("role") == "assistant" and m.get("tool_calls"):
                    for tc in m["tool_calls"]:
                        if tc.get("id", "") in pending_tool_ids:
                            logger.warning(
                                "截断未完成的tool_calls回合(含%d个未响应工具调用)",
                                len(pending_tool_ids))
                            return valid[:i]
        return valid

    def _send_chat_message(self):
        """发送聊天消息"""
        text = self.chat_input.get().strip()
        if not text or text == self._chat_placeholder:
            return
        if not has_api_key():
            messagebox.showinfo("提示", "请先在侧边栏配置 DeepSeek API Key")
            return

        self.chat_input.delete(0, tk.END)
        self.chat_input.configure(state=tk.DISABLED)
        self._chat_send_btn.configure(fg=T.MUTED, bg=T.LINE, cursor="arrow")
        self._chat_send_btn.unbind("<Button-1>")
        self._chat_send_btn.unbind("<Enter>")
        self._chat_send_btn.unbind("<Leave>")

        self._add_chat_bubble("user", text)
        self.chat_messages.append({"role": "user", "content": text})

        threading.Thread(target=self._do_chat, args=(text,), daemon=True).start()

    def _do_chat(self, user_text: str):
        """后台执行AI对话，支持多轮工具调用"""
        try:
            # 校验消息列表，防止未完成的tool_calls导致API 400错误
            self.chat_messages = self._validate_chat_messages(self.chat_messages)
            result = ai_chat(self.summary, self.df, self.chat_messages,
                             tools=[SEARCH_TOOL])

            tool_calls = result.get("tool_calls")
            if tool_calls:
                # AI 要执行搜索（支持多工具调用：对比多个城市等）
                tc = tool_calls[0]
                args = json.loads(tc["arguments"]) if isinstance(tc["arguments"], str) else tc["arguments"]
                self.root.after(0, lambda: self._on_chat_search(tc, args, pending_tool_calls=tool_calls[1:]))
                return

            reply = result.get("message", "")
            self.chat_messages.append({"role": "assistant", "content": reply})
            # ── 持久化：AI回复后立即保存，避免最后一条消息丢失 ──
            self._save_chat_history()
            self.root.after(0, lambda: self._on_chat_done(reply))
        except Exception as e:
            err_msg = str(e)
            self.root.after(0, lambda msg=err_msg: self._on_chat_done(f"对话失败: {msg}"))

    def _on_chat_search(self, tool_call: dict, args: dict, pending_tool_calls: list | None = None):
        """AI请求搜索，在聊天中展示搜索状态并执行（支持多工具调用）"""
        normalized = _normalize_search_args(args)
        kw = normalized["keywords"]
        region = normalized["region"]

        logger.info("TOOL CALL args: 原始=%s → 归一化=%s", args, normalized)

        self._add_chat_bubble("AI",
            f"收到，正在搜索「{kw}」— {region} ...")

        # 收集所有 tool_calls
        all_tc = [tool_call]
        if pending_tool_calls:
            all_tc.extend(pending_tool_calls)

        # 构建 tool_calls 列表
        tc_list = []
        for tc in all_tc:
            a = _normalize_search_args(
                json.loads(tc["arguments"]) if isinstance(tc["arguments"], str) else tc["arguments"])
            tc_list.append({
                "id": tc["id"],
                "type": "function",
                "function": {
                    "name": tc["name"],
                    "arguments": json.dumps(a, ensure_ascii=False),
                }
            })
        self.chat_messages.append({
            "role": "assistant",
            "content": None,
            "tool_calls": tc_list,
        })

        # 后台执行搜索
        threading.Thread(target=self._do_chat_search,
                         args=(all_tc,),
                         daemon=True).start()

    # ── 智联反爬间隔控制（P2改进：两次请求最小间隔8秒）──
    _ZHAOPIN_LAST_REQUEST = 0.0
    _ZHAOPIN_MIN_INTERVAL = 8.0

    def _scrape_parallel(self, config, platforms: list) -> list:
        """并行抓取BOSS直聘+智联招聘（P5改进：缩短响应时间）"""
        import concurrent.futures
        all_jobs = []

        def _scrape_boss():
            try:
                from boss_scraper import BossSpider
                boss = BossSpider()
                return boss.search(config)
            except Exception as e:
                logger.warning("BOSS直聘抓取失败: %s", e)
                return []

        def _scrape_zhaopin():
            try:
                from scraper import SeleniumZhaopinScraper
                zp = SeleniumZhaopinScraper()
                return zp.search(config)
            except Exception as e:
                logger.warning("智联Selenium抓取失败: %s", e)
                return []

        tasks = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            if "boss" in platforms:
                tasks["boss"] = executor.submit(_scrape_boss)
            if "zhaopin" in platforms:
                tasks["zhaopin"] = executor.submit(_scrape_zhaopin)

            for source, future in tasks.items():
                try:
                    result = future.result(timeout=45)
                    all_jobs.extend(result)
                    logger.info("%s并行抓取完成: %d条", source, len(result))
                except Exception as e:
                    logger.warning("%s并行抓取异常: %s", source, e)

        # 薪资二次筛选
        if config.salary_min > 0 or config.salary_max > 0:
            from scraper import _salary_in_range
            before = len(all_jobs)
            all_jobs = [j for j in all_jobs
                        if _salary_in_range(j, config.salary_min, config.salary_max)]
            logger.info("薪资筛选: %d → %d 条", before, len(all_jobs))

        return all_jobs

    def _execute_one_search(self, tool_call: dict) -> tuple:
        """执行单次搜索，返回 (tool_call, result_text, jobs, df, summary)"""
        import time as _time
        args = _normalize_search_args(
            json.loads(tool_call["arguments"]) if isinstance(tool_call["arguments"], str)
            else tool_call["arguments"])
        kw = args["keywords"]
        region = args["region"]
        exp = args["experience"]
        edu = args["education"]

        # 智联反爬保护：检查距上次请求的间隔
        platforms_raw = getattr(self, 'search_mode', 'combined')
        if self.search_mode in ("zhaopin", "combined"):
            elapsed = _time.time() - self._ZHAOPIN_LAST_REQUEST
            if 0 < elapsed < self._ZHAOPIN_MIN_INTERVAL:
                wait = self._ZHAOPIN_MIN_INTERVAL - elapsed
                logger.info("智联反爬保护: 距上次请求%.1fs，等待%.1fs", elapsed, wait)
                self.root.after(0, lambda w=wait: self.status_var.set(
                    f"反爬保护: 等待 {w:.0f}s ..."))
                _time.sleep(wait)

        from scraper import scrape_jobs, get_available_platforms
        from analyzer import jobs_to_dataframe, clean_salary_data, trend_comparison
        from models import SearchConfig
        from reporter import generate_all_charts

        exp_tuple = () if exp in ("经验不限", "") else (exp,)
        edu_tuple = () if edu in ("学历不限", "") else (edu,)

        industry = getattr(self, 'industry_var', None)
        industry_str = industry.get() if industry else ""
        if industry_str in ("不限", ""):
            industry_str = ""

        platforms = []
        if self.search_mode in ("boss", "combined"):
            platforms.append("boss")
        if self.search_mode in ("zhaopin", "combined"):
            platforms.append("zhaopin")
        if not platforms:
            platforms = ["boss", "zhaopin"]
        platforms = get_available_platforms(region, platforms)

        config = SearchConfig(
            keywords=kw, industry=industry_str, region=region,
            experience_levels=exp_tuple, education_levels=edu_tuple,
            max_pages=2, platforms=tuple(platforms),
        )

        self.root.after(0, lambda: self.status_var.set(f"CHAT SEARCH: {kw} @ {region}..."))

        # ── 并行抓取 BOSS + 智联（P5改进：缩短P50/P95响应时间）──
        jobs = self._scrape_parallel(config, platforms)
        df = jobs_to_dataframe(jobs)
        df = clean_salary_data(df, stratified=True)
        summary = trend_comparison(df, config)
        charts = generate_all_charts(df)

        self.df = df
        self.summary = summary
        self.charts = charts

        from boss_scraper import get_city_code as boss_city_code
        from scraper import SeleniumZhaopinScraper
        overall = summary.get("overall", None)
        boss_count = len([j for j in jobs if j.source == "BOSS直聘"])
        zp_count = len([j for j in jobs if j.source == "智联招聘"])
        zp_city = SeleniumZhaopinScraper.CITY_CODES.get(region, "?")
        boss_cc = boss_city_code(region)

        mapping_text = (
            f"搜索参数映射：\n"
            f"  关键词: \"{kw}\"\n"
            f"  城市: \"{region}\" → BOSS编码: {boss_cc} / 智联编码: jl{zp_city}\n"
            f"  经验: {exp if exp else '不限(未筛选)'}\n"
            f"  学历: {edu if edu else '不限(未筛选)'}\n"
            f"  平台: {' + '.join(platforms) if platforms else '全部'}\n"
            f"  页数: 2"
        )

        if overall and overall.count > 0:
            parts = [f"共 {overall.count} 条"]
            if boss_count > 0:
                parts.append(f"BOSS: {boss_count}条")
            if zp_count > 0:
                parts.append(f"智联: {zp_count}条")
            result_text = (
                f"{mapping_text}\n\n"
                f"搜索结果：{' / '.join(parts)}。"
                f"均薪 {overall.mean}K，中位 {overall.median}K，"
                f"P25={overall.p25}K，P75={overall.p75}K。"
            )
            # ── 数据源完整性标识（P2改进）──
            if "zhaopin" in platforms and zp_count == 0 and boss_count > 0:
                result_text += (
                    "\n\n[数据源提示] 本次搜索仅包含BOSS直聘数据，"
                    "智联招聘因反爬保护暂未返回结果。"
                    "建议间隔10秒后重试，或切换为单平台模式以获取更准确的多源对比。"
                )
        else:
            hints = ["→ 编码映射正确，但无匹配结果",
                     "→ 可尝试：缩短关键词、放宽筛选条件、更换城市"]
            result_text = f"{mapping_text}\n\n搜索结果：0 条。\n" + "\n".join(hints)

        # 更新智联请求时间戳（P2改进）
        if "zhaopin" in platforms:
            self._ZHAOPIN_LAST_REQUEST = _time.time()

        return tool_call, result_text, jobs, df, summary

    def _do_chat_search(self, all_tool_calls: list):
        """执行AI触发的搜索，支持多轮工具调用

        流程：执行所有搜索 → 添加tool结果 → 调AI → 如有新tool_calls则循环
        """
        try:
            from models import SearchConfig
            from reporter import generate_all_charts
            from history import save_search

            # ── 执行所有搜索 ──
            for tc in all_tool_calls:
                _, result_text, jobs, _df, summary = self._execute_one_search(tc)
                self.root.after(0, lambda t=result_text: self._add_chat_bubble("系统", t))
                self.chat_messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result_text,
                })
                try:
                    cfg = summary.get("config", SearchConfig(keywords="", region="全国"))
                    save_search(cfg, jobs, summary, source='chat',
                                chat_messages=list(self.chat_messages))
                except Exception:
                    pass

            self.root.after(0, self._update_summary)
            self.root.after(0, self._update_chart)
            self.root.after(0, self._update_table)
            self.root.after(0, lambda: self._load_history_list(
                keyword=self.history_filter_var.get()))

            # ── 循环：调AI → 处理新的tool_calls → 直到无更多工具调用 ──
            max_rounds = 3
            for _ in range(max_rounds):
                self.chat_messages = self._validate_chat_messages(self.chat_messages)
                self.root.after(0, lambda: self.status_var.set("CHAT AI ANALYZING..."))
                result = ai_chat(self.summary, self.df, self.chat_messages,
                                 tools=[SEARCH_TOOL])

                new_tc = result.get("tool_calls")
                if not new_tc:
                    reply = result.get("message", "") if isinstance(result, dict) else str(result)
                    self.chat_messages.append({"role": "assistant", "content": reply})
                    # ── 持久化：AI最终回复后立即保存 ──
                    self._save_chat_history()
                    self.root.after(0, lambda r=reply: self._on_chat_done(r))
                    return

                logger.info("AI请求第%d轮搜索 (%d个工具调用)", _ + 2, len(new_tc))
                tc_list = []
                for tc in new_tc:
                    a = _normalize_search_args(
                        json.loads(tc["arguments"]) if isinstance(tc["arguments"], str)
                        else tc["arguments"])
                    # ── 参数差异日志（P1改进：便于排查参数污染）──
                    logger.info("TOOL CALL round=%d: keywords=%s region=%s exp=%s edu=%s",
                                _ + 2, a.get("keywords"), a.get("region"),
                                a.get("experience"), a.get("education"))
                    tc_list.append({
                        "id": tc["id"], "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(a, ensure_ascii=False),
                        }
                    })
                    self.root.after(0,
                        lambda a=a: self._add_chat_bubble(
                            "AI", f"收到，正在搜索「{a['keywords']}」— {a['region']} ..."))

                self.chat_messages.append({
                    "role": "assistant", "content": None, "tool_calls": tc_list,
                })

                for tc in new_tc:
                    _, rt, _, _, _ = self._execute_one_search(tc)
                    self.root.after(0, lambda t=rt: self._add_chat_bubble("系统", t))
                    self.chat_messages.append({
                        "role": "tool", "tool_call_id": tc["id"], "content": rt,
                    })

            reply = "分析已完成多轮，为避免循环，请提出更具体的问题。"
            self.chat_messages.append({"role": "assistant", "content": reply})
            # ── 持久化：循环耗尽兜底回复也保存 ──
            self._save_chat_history()
            self.root.after(0, lambda: self._on_chat_done(reply))

        except Exception as e:
            err_msg = str(e)
            logger.error("Chat search failed: %s", err_msg)
            self.root.after(0,
                lambda msg=err_msg: self._on_chat_done(f"搜索执行失败: {msg}"))

    def _on_chat_done(self, reply: str):
        """AI回复完成，刷新UI"""
        self._add_chat_bubble("AI", reply)

        self.chat_input.configure(state=tk.NORMAL, fg=T.WHITE)
        self._chat_send_btn.configure(fg=T.WHITE, bg=T.CYAN, cursor="hand2")
        self._chat_send_btn.bind("<Button-1>", lambda e: self._send_chat_message())
        self._chat_send_btn.bind("<Enter>",
                                 lambda e: self._chat_send_btn.configure(bg=T.CYAN_B))
        self._chat_send_btn.bind("<Leave>",
                                 lambda e: self._chat_send_btn.configure(bg=T.CYAN))

    def _save_chat_history(self):
        """持久化当前聊天记录到数据库，避免最后一条AI回复丢失"""
        try:
            from history import save_search
            from models import SearchConfig
            cfg = self.summary.get("config", SearchConfig(keywords="", region="全国")) \
                if self.summary else SearchConfig(keywords="", region="全国")
            save_search(cfg, [], self.summary or {}, source='chat',
                        chat_messages=list(self.chat_messages))
        except Exception:
            pass  # 保存失败不影响对话流程

    def _clear_chat_panel(self):
        """清空对话面板"""
        for w in self.chat_msg_frame.winfo_children():
            w.destroy()
        self.chat_input.configure(state=tk.NORMAL)
        self.chat_input.delete(0, tk.END)
        self.chat_input.insert(0, self._chat_placeholder)
        self.chat_input.configure(fg=T.MUTED)

    def _rebuild_chat_panel(self):
        """从 self.chat_messages 重建全部聊天气泡"""
        for w in self.chat_msg_frame.winfo_children():
            w.destroy()
        for msg in self.chat_messages:
            role = msg.get("role", "")
            content = msg.get("content", "")
            if role == "tool":
                continue  # 工具消息不展示
            if role == "user":
                self._add_chat_bubble("user", content or "")
            elif role == "assistant":
                # 跳过纯tool_calls消息（content为None）
                if content:
                    self._add_chat_bubble("AI", content)
            elif role == "system":
                if content:
                    self._add_chat_bubble("系统", content)
        # 滚动到底部
        self.chat_msg_frame.master.yview_moveto(1.0)

    def _update_chat_welcome(self):
        """基于当前分析数据生成有针对性的开场提问"""
        # 清除搜索中的占位消息
        for w in self.chat_msg_frame.winfo_children():
            w.destroy()

        overall = self.summary.get("overall")
        if not overall or overall.count == 0:
            self._add_chat_bubble("AI", "暂无数据，请先执行搜索分析。")
            return

        questions = []
        by_title = self.summary.get("by_title", [])
        by_exp = self.summary.get("by_experience", [])
        by_edu = self.summary.get("by_education", [])
        sd = self.summary.get("supply_demand", [])
        config = self.summary.get("config")

        # Q1: 基于最高薪/最热岗位
        if by_title:
            top = by_title[0]
            questions.append(
                f"- {top.dimension_value}建议薪资区间？（均{top.mean}K / P75={top.p75}K）")

        # Q2: 岗位对比
        if len(by_title) >= 2:
            a, b = by_title[0], by_title[1]
            questions.append(
                f"- {a.dimension_value}({a.mean}K) vs {b.dimension_value}({b.mean}K)，哪个性价比更高？")

        # Q3: 经验跃迁
        if len(by_exp) >= 2:
            sorted_exp = sorted(by_exp, key=lambda x: x.mean)
            lo, hi = sorted_exp[0], sorted_exp[-1]
            questions.append(
                f"- 从{lo.dimension_value}到{hi.dimension_value}，薪资成长路径是怎样的？")

        # Q4: 学历溢价
        if len(by_edu) >= 2:
            sorted_edu = sorted(by_edu, key=lambda x: x.mean)
            lo, hi = sorted_edu[0], sorted_edu[-1]
            questions.append(
                f"- {hi.dimension_value}相比{lo.dimension_value}的薪资溢价合理吗？")

        # Q5: 市场定位
        if config:
            industry = getattr(config, "industry", "")
            region = getattr(config, "region", "全国")
            questions.append(f"- {region}{industry}的薪资水平在市场上处于什么位置？")

        # Q6: 预算建议
        questions.append(f"- 当前市场P50={overall.median}K，offer该定多少才有竞争力？")

        # Q7: 招聘策略
        if sd and len(sd) >= 2:
            hot = sd[0]
            questions.append(
                f"- {hot['title']}需求量最大({hot['count']}个)，现在入场的薪资策略是什么？")

        lines = [f"分析完成！共 {overall.count} 条数据，均薪 {overall.mean}K，中位 {overall.median}K。"]
        lines.append("你可以问我：")
        lines.extend(questions[:5])
        lines.append("\n也可以直接输入你的具体问题。")

        self._add_chat_bubble("AI", "\n".join(lines))
        # 自动切换到对话面板
        self.result_notebook.select(self.chat_container)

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
                         ("智联招聘", zhaopin_has_cookies())]:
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

        # ── "刷新"模式：先静默验证Cookie，有效则不需要浏览器 ──
        has_cookies = boss_has_cookies() if is_boss else zhaopin_has_cookies()
        verify_fn = boss_verify_cookies if is_boss else zhaopin_verify_cookies
        login_fn = boss_login if is_boss else start_login

        if has_cookies:
            if verify_fn():
                self._refresh_login_status()
                self.status_var.set(f"{label} Cookie有效 ✓")
                return
            else:
                if not messagebox.askyesno(
                        f"{label} Cookie已过期",
                        f"保存的登录状态已失效，需要刷新{label}登录。\n\n"
                        "浏览器打开后，只需浏览几下页面即可刷新Cookie，\n"
                        "无需重新输入账号密码。是否现在打开浏览器？"):
                    return

        for btn in self._login_btns.values():
            btn.configure(fg=T.MUTED)
        self.status_var.set(f"启动 {label} 登录...")

        def _run():
            result = login_fn()
            if result == "error" or result is False:
                self.root.after(0,
                    lambda: self._on_login_fail(site, "浏览器启动失败"))
                return
            elif result == "already_logged_in":
                self.root.after(0, self._refresh_login_status)
                self.root.after(0,
                    lambda: self.status_var.set(f"{label} 已自动同步 ✓"))
                return
            # result == "need_login" — 需要用户手动登录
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
        dlg.geometry("680x580")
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

        all_cities = get_all_city_names()

        # 按拼音首字母分组（全部城市，含热门）
        letter_grp = {}
        for city in all_cities:
            key = get_city_pinyin_key(city)
            letter_grp.setdefault(key, []).append(city)

        tab_letters = {
            "ABCDE": ["A", "B", "C", "D", "E"],
            "FGHJ": ["F", "G", "H", "J"],
            "KLMN": ["K", "L", "M", "N"],
            "PQRST": ["P", "Q", "R", "S", "T"],
            "WXYZ": ["W", "X", "Y", "Z"],
        }

        nb = ttk.Notebook(dlg)
        nb.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)

        # 拼音字母 tabs（包含全部城市，热门城市在A和S组中优先排序）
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
                for idx, city in enumerate(sorted(cities, key=lambda n: (0 if n in HOT_CITIES else 1, n))):
                    is_sel = city == sv.get()
                    bg_c = "#eff6ff" if is_sel else T.CARD
                    fg_c = "#3b82f6" if is_sel else T.GREY
                    btn = tk.Label(cg, text=city, font=FONT_XS,
                                   bg=bg_c, fg=fg_c, padx=9, pady=4,
                                   cursor="hand2", relief=tk.FLAT)
                    btn.grid(row=idx // 5, column=idx % 5, padx=2, pady=2,
                             sticky="nsew")
                    btn.bind("<Button-1>",
                             lambda e, c=city: sv.set(c))
                    btn.bind("<Enter>",
                             lambda e, b=btn, s=is_sel: b.configure(
                                 bg="#dbeafe" if not s else "#eff6ff",
                                 fg="#3b82f6"))
                    btn.bind("<Leave>",
                             lambda e, b=btn, s=is_sel: b.configure(
                                 bg="#eff6ff" if s else T.CARD,
                                 fg="#3b82f6" if s else T.GREY))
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

    def _show_position_picker(self):
        """岗位分类选择弹窗 — 按行业分类层级树展示，支持多选"""
        hierarchy = get_position_hierarchy()
        if not hierarchy:
            messagebox.showinfo("提示", "岗位数据未加载，请检查api/cityForPosition.json.txt")
            return

        dlg = tk.Toplevel(self.root)
        dlg.title("选择岗位分类")
        dlg.geometry("780x580")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.configure(bg=T.DARK)

        hdr = tk.Frame(dlg, bg=T.DARK)
        hdr.pack(fill=tk.X, padx=16, pady=(10, 6))
        selected_label = tk.StringVar(value="未选择岗位")
        tk.Label(hdr, text="已选：", font=FONT, bg=T.DARK,
                 fg=T.MUTED).pack(side=tk.LEFT)
        tk.Label(hdr, textvariable=selected_label, font=FONT_B, bg=T.DARK,
                 fg=T.CYAN, wraplength=500).pack(side=tk.LEFT, padx=6)

        # 选中的position codes
        sel_codes: dict = {}  # code → name
        sel_btns: dict = {}   # code → button widget

        # 主内容区: 左侧行业分类tab, 右侧岗位列表
        main = tk.Frame(dlg, bg=T.DARK)
        main.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)

        # 左侧分类列表
        left = tk.Frame(main, bg=T.DARK, width=200)
        left.grid(row=0, column=0, sticky="ns")
        left.pack_propagate(False)
        cv_left = tk.Canvas(left, bg=T.DARK, highlightthickness=0, width=195)
        cv_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sf_left = tk.Frame(cv_left, bg=T.DARK)
        cv_left.create_window((0, 0), window=sf_left, anchor="nw")
        sf_left.bind("<Configure>", lambda e: cv_left.configure(scrollregion=cv_left.bbox("all")))

        # 右侧岗位区
        right = tk.Frame(main, bg=T.DARK)
        right.grid(row=0, column=1, sticky="nsew")
        cv_right = tk.Canvas(right, bg=T.DARK, highlightthickness=0)
        cv_right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_right = tk.Scrollbar(right, orient=tk.VERTICAL, command=cv_right.yview)
        sb_right.pack(side=tk.RIGHT, fill=tk.Y)
        sf_right = tk.Frame(cv_right, bg=T.DARK)
        wid_right = cv_right.create_window((0, 0), window=sf_right, anchor="nw")
        sf_right.bind("<Configure>", lambda e: cv_right.configure(scrollregion=cv_right.bbox("all")))
        cv_right.configure(yscrollcommand=sb_right.set)
        cv_right.bind("<Configure>", lambda e: cv_right.itemconfig(wid_right, width=e.width))

        def _mw_l(e, c=cv_left):
            c.yview_scroll(int(-1 * (e.delta / 120)), "units")
        def _mw_r(e, c=cv_right):
            c.yview_scroll(int(-1 * (e.delta / 120)), "units")
        cv_left.bind("<Enter>", lambda e: cv_left.bind_all("<MouseWheel>", _mw_l))
        cv_left.bind("<Leave>", lambda e: cv_left.unbind_all("<MouseWheel>"))
        cv_right.bind("<Enter>", lambda e: cv_right.bind_all("<MouseWheel>", _mw_r))
        cv_right.bind("<Leave>", lambda e: cv_right.unbind_all("<MouseWheel>"))

        def _show_category(cat):
            """在右侧显示该分类下的岗位树"""
            for w in sf_right.winfo_children():
                w.destroy()
            for sub in cat.get("subs", []):
                sub_name = sub["name"]
                tk.Label(sf_right, text=sub_name, font=("Microsoft YaHei", 10, "bold"),
                         bg=T.DARK, fg=T.AMBER, anchor=tk.W, padx=14).pack(
                    fill=tk.X, pady=(10, 2))
                cg = tk.Frame(sf_right, bg=T.DARK)
                cg.pack(fill=tk.X, padx=8, pady=(0, 4))
                row_idx = 0
                for pos in sub.get("positions", []):
                    code = pos["code"]
                    name = pos["name"]
                    is_sel = code in sel_codes
                    bg_c = "#eff6ff" if is_sel else T.CARD
                    fg_c = "#3b82f6" if is_sel else T.GREY
                    btn = tk.Label(cg, text=name, font=FONT_XS,
                                   bg=bg_c, fg=fg_c,
                                   padx=8, pady=3, cursor="hand2", relief=tk.FLAT)
                    btn.grid(row=row_idx // 4, column=row_idx % 4, padx=2, pady=2,
                             sticky="nsew")
                    btn.bind("<Button-1>", lambda e, c=code, n=name, b=None:
                             _toggle_pos(c, n))
                    sel_btns[code] = btn
                    row_idx += 1
                for i in range(4):
                    cg.grid_columnconfigure(i, weight=1)

        def _toggle_pos(code, name):
            if code in sel_codes:
                del sel_codes[code]
            else:
                sel_codes[code] = name
            # 更新选中标签
            if sel_codes:
                names = list(sel_codes.values())[:8]
                selected_label.set("、".join(names) + (f" ...共{len(sel_codes)}个" if len(sel_codes) > 8 else ""))
            else:
                selected_label.set("未选择岗位")
            # 刷新当前分类视图
            for ci in sf_left.winfo_children():
                if isinstance(ci, tk.Label) and ci.cget("fg") == T.CYAN:
                    cat_name = ci.cget("text").replace("  ", "").strip()
                    for cat in hierarchy:
                        if cat["name"] == cat_name:
                            _show_category(cat)
                            break

        # 构建左侧分类列表
        for cat in hierarchy:
            cat_name = cat["name"]
            lbl = tk.Label(sf_left, text=f"  {cat_name}", font=FONT_S,
                          bg=T.DARK, fg=T.GREY, anchor=tk.W, padx=14, pady=5,
                          cursor="hand2")
            lbl.pack(fill=tk.X)
            lbl.bind("<Button-1>", lambda e, c=cat, l=lbl: _select_cat(c, l))
            lbl.bind("<Enter>", lambda e, l=lbl: l.configure(bg=T.HOVER) if l.cget("fg") != T.CYAN else None)
            lbl.bind("<Leave>", lambda e, l=lbl: l.configure(bg=T.DARK) if l.cget("fg") != T.CYAN else None)

        def _select_cat(cat, lbl):
            for w in sf_left.winfo_children():
                if isinstance(w, tk.Label):
                    w.configure(bg=T.DARK, fg=T.GREY)
            lbl.configure(bg="#eff6ff", fg="#3b82f6")
            _show_category(cat)

        # 默认选中第一个分类
        if hierarchy:
            first_lbl = sf_left.winfo_children()[0]
            if isinstance(first_lbl, tk.Label):
                _select_cat(hierarchy[0], first_lbl)

        def confirm():
            self._selected_position_codes = list(sel_codes.keys())
            if self._selected_position_codes:
                names = [sel_codes.get(c, c) for c in self._selected_position_codes[:5]]
                self.position_btn.configure(
                    text="、".join(names) + (f" ...共{len(self._selected_position_codes)}个"
                                             if len(self._selected_position_codes) > 5 else ""),
                    fg=T.CYAN)
            else:
                self.position_btn.configure(text="选择岗位分类 ▸", fg=T.GREY)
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

        btn_clr = tk.Label(bf, text="清除选择", font=FONT, bg=T.CARD, fg=T.RED,
                           padx=14, pady=6, cursor="hand2", relief=tk.FLAT)
        btn_clr.pack(side=tk.LEFT, padx=5)
        btn_clr.bind("<Button-1>", lambda e: [sel_codes.clear(),
                                               selected_label.set("未选择岗位"),
                                               confirm()])

        btn_no = tk.Label(bf, text="取消", font=FONT, bg=T.CARD, fg=T.GREY,
                          padx=18, pady=6, cursor="hand2", relief=tk.FLAT)
        btn_no.pack(side=tk.LEFT, padx=5)
        btn_no.bind("<Button-1>", lambda e: dlg.destroy())
        btn_no.bind("<Enter>", lambda e: btn_no.configure(bg=T.HOVER))
        btn_no.bind("<Leave>", lambda e: btn_no.configure(bg=T.CARD))

    def _show_industry_picker(self):
        """公司行业选择弹窗 — 二级层级：行业大类 → 子行业"""
        hierarchy = get_industry_hierarchy()
        if not hierarchy:
            messagebox.showinfo("提示", "行业数据未加载，请检查api/industry.txt")
            return

        dlg = tk.Toplevel(self.root)
        dlg.title("选择公司行业")
        dlg.geometry("620x500")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.configure(bg=T.DARK)

        hdr = tk.Frame(dlg, bg=T.DARK)
        hdr.pack(fill=tk.X, padx=16, pady=(10, 6))
        tk.Label(hdr, text="当前行业：", font=FONT, bg=T.DARK,
                 fg=T.MUTED).pack(side=tk.LEFT)
        sel_var = tk.StringVar(value=self._selected_industry_name)
        tk.Label(hdr, textvariable=sel_var, font=FONT_H, bg=T.DARK,
                 fg=T.CYAN).pack(side=tk.LEFT, padx=6)

        # 主内容：左侧大类，右侧子行业
        main = tk.Frame(dlg, bg=T.DARK)
        main.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)

        left = tk.Frame(main, bg=T.DARK, width=210)
        left.grid(row=0, column=0, sticky="ns")
        left.pack_propagate(False)
        cv_l = tk.Canvas(left, bg=T.DARK, highlightthickness=0, width=205)
        cv_l.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sf_l = tk.Frame(cv_l, bg=T.DARK)
        cv_l.create_window((0, 0), window=sf_l, anchor="nw")
        sf_l.bind("<Configure>", lambda e: cv_l.configure(scrollregion=cv_l.bbox("all")))

        right = tk.Frame(main, bg=T.DARK)
        right.grid(row=0, column=1, sticky="nsew")
        cv_r = tk.Canvas(right, bg=T.DARK, highlightthickness=0)
        cv_r.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        cv_r.bind("<Configure>", lambda e: cv_r.itemconfig(wid_r, width=e.width))
        sf_r = tk.Frame(cv_r, bg=T.DARK)
        wid_r = cv_r.create_window((0, 0), window=sf_r, anchor="nw")
        sf_r.bind("<Configure>", lambda e: cv_r.configure(scrollregion=cv_r.bbox("all")))

        def _mw_l(e, c=cv_l):
            c.yview_scroll(int(-1 * (e.delta / 120)), "units")
        cv_l.bind("<Enter>", lambda e: cv_l.bind_all("<MouseWheel>", _mw_l))
        cv_l.bind("<Leave>", lambda e: cv_l.unbind_all("<MouseWheel>"))

        def _show_subs(cat):
            for w in sf_r.winfo_children():
                w.destroy()
            subs = cat.get("subs", [])
            cg = tk.Frame(sf_r, bg=T.DARK)
            cg.pack(fill=tk.X, padx=14, pady=12)
            for idx, sub in enumerate(subs):
                code = sub["code"]
                name = sub["name"]
                is_sel = (code == self._selected_industry_code)
                bg_c = "#eff6ff" if is_sel else T.CARD
                fg_c = "#3b82f6" if is_sel else T.WHITE
                btn = tk.Label(cg, text=name, font=FONT,
                               bg=bg_c, fg=fg_c, padx=14, pady=8,
                               cursor="hand2", relief=tk.FLAT)
                btn.grid(row=idx // 2, column=idx % 2, padx=4, pady=4, sticky="nsew")
                btn.bind("<Button-1>", lambda e, c=code, n=name:
                         _select_industry(c, n))
                btn.bind("<Enter>", lambda e, b=btn, s=is_sel:
                         b.configure(bg="#dbeafe" if not s else "#eff6ff", fg="#3b82f6"))
                btn.bind("<Leave>", lambda e, b=btn, s=is_sel:
                         b.configure(bg="#eff6ff" if s else T.CARD,
                                     fg="#3b82f6" if s else T.WHITE))
            for i in range(2):
                cg.grid_columnconfigure(i, weight=1)

        def _clear_industry():
            self._selected_industry_code = ""
            self._selected_industry_name = "不限"
            sel_var.set("不限")
            # 清除右侧高亮
            for w in sf_l.winfo_children():
                if isinstance(w, tk.Label) and w.cget("fg") != T.MUTED:
                    w.configure(bg=T.DARK, fg=T.GREY)
            clear_lbl.configure(bg="#eff6ff", fg="#3b82f6")
            for w in sf_r.winfo_children():
                w.destroy()

        def _select_industry(code, name):
            self._selected_industry_code = code
            self._selected_industry_name = name
            sel_var.set(name)
            # 清除"不限"高亮
            clear_lbl.configure(bg=T.DARK, fg=T.MUTED)
            # 刷新右侧
            for cat in hierarchy:
                for sub in cat.get("subs", []):
                    if sub["code"] == code:
                        _show_subs(cat)
                        return

        # 左侧大类列表：顶部放"不限"清除选项
        clear_lbl = tk.Label(sf_l, text="  ◇ 不限（清除选择）", font=FONT_S,
                            bg=T.DARK, fg=T.MUTED, anchor=tk.W, padx=14, pady=6,
                            cursor="hand2")
        clear_lbl.pack(fill=tk.X)
        clear_lbl.bind("<Button-1>", lambda e: _clear_industry())
        clear_lbl.bind("<Enter>", lambda e: clear_lbl.configure(bg=T.HOVER, fg=T.CYAN))
        clear_lbl.bind("<Leave>", lambda e: clear_lbl.configure(bg=T.DARK, fg=T.MUTED))

        tk.Frame(sf_l, bg=T.LINE, height=1).pack(fill=tk.X, padx=10)

        for cat in hierarchy:
            cat_name = cat["name"]
            lbl = tk.Label(sf_l, text=f"  {cat_name}", font=FONT_S,
                          bg=T.DARK, fg=T.GREY, anchor=tk.W, padx=14, pady=5,
                          cursor="hand2")
            lbl.pack(fill=tk.X)
            lbl.bind("<Button-1>", lambda e, c=cat, l=lbl: _on_cat_click(c, l))
            lbl.bind("<Enter>", lambda e, l=lbl: l.configure(bg=T.HOVER) if l.cget("fg") != T.CYAN else None)
            lbl.bind("<Leave>", lambda e, l=lbl: l.configure(bg=T.DARK) if l.cget("fg") != T.CYAN else None)

        def _on_cat_click(cat, lbl):
            for w in sf_l.winfo_children():
                if isinstance(w, tk.Label):
                    w.configure(bg=T.DARK, fg=T.GREY)
            lbl.configure(bg="#eff6ff", fg="#3b82f6")
            _show_subs(cat)

        # 默认选中第一个
        if hierarchy:
            first = sf_l.winfo_children()[0]
            if isinstance(first, tk.Label):
                _on_cat_click(hierarchy[0], first)

        def confirm():
            self.industry_var.set(self._selected_industry_name)
            self.industry_btn.configure(text=f"{self._selected_industry_name} ▸", fg=T.CYAN)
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

    def _toggle_salary_inputs(self):
        enabled = self.salary_enabled_var.get()
        state = tk.NORMAL if enabled else tk.DISABLED
        bg = T.CARD if enabled else T.LINE
        self._salary_min_entry.configure(state=state, bg=bg)
        self._salary_max_entry.configure(state=state, bg=bg)

    def _clear_login(self):
        if messagebox.askyesno("确认", "清除所有平台登录状态？"):
            zp_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "data", "cookies_zhaopin.json")
            if os.path.exists(zp_file):
                os.remove(zp_file)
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

        desired_platforms = []
        if self.search_mode in ("boss", "combined"):
            desired_platforms.append("boss")
        if self.search_mode in ("zhaopin", "combined"):
            desired_platforms.append("zhaopin")

        # 根据城市编码可用性自动适配平台
        from scraper import get_available_platforms
        platforms = get_available_platforms(
            self.region_var.get(), desired_platforms)

        config = SearchConfig(
            keywords=self.keyword_var.get().strip(),
            industry=self.industry_var.get(),
            industry_code=self._selected_industry_code,
            region=self.region_var.get(),
            experience_levels=self.exp_chips.selected(),
            education_levels=self.edu_chips.selected(),
            job_type=self.jobtype_chips.selected()[0] if self.jobtype_chips.selected() else "",
            company_scale=self.scale_chips.selected()[0] if self.scale_chips.selected() else "",
            salary_min=_safe_float(self.salary_min_var.get()) if self.salary_enabled_var.get() else 0.0,
            salary_max=_safe_float(self.salary_max_var.get()) if self.salary_enabled_var.get() else 0.0,
            financing_stage=self.stage_chips.selected()[0] if self.stage_chips.selected() else "",
            company_type=self.company_type_chips.selected()[0] if self.company_type_chips.selected() else "",
            position_codes=",".join(self._selected_position_codes) if self._selected_position_codes else "",
            max_pages=self.pages_var.get(),
            platforms=tuple(platforms),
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
            # 不再清空AI对话——用户可在AI对话tab继续保持对话
            jobs = scrape_jobs(config)
            df = jobs_to_dataframe(jobs)
            df = clean_salary_data(df)
            self.df = df
            self.summary = trend_comparison(df, config)
            self.charts = generate_all_charts(df)

            # ── 保存搜索历史 ──
            self.current_session_id = None
            try:
                from history import save_search
                sid = save_search(config, jobs, self.summary, source='manual',
                                  chat_messages=list(self.chat_messages))
                if sid:
                    self.current_session_id = sid
            except Exception:
                pass  # 历史保存失败不应影响主流程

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

        # 仅在无对话历史时显示欢迎提问（有对话则不打扰）
        if not self.df.empty and not self.chat_messages:
            self._update_chat_welcome()

        # 刷新历史列表（新搜索已保存）
        try:
            self._load_history_list(keyword=self.history_filter_var.get())
        except Exception:
            pass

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
                row.get("job_type", ""),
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

    # ============ 历史记录 ============

    def _build_history_tab(self):
        """构建历史记录 Tab"""
        # ── 顶部工具栏 ──
        bar = tk.Frame(self.history_tab, bg=T.DARK)
        bar.pack(fill=tk.X)

        tk.Label(bar, text="🔍", font=FONT_S, bg=T.DARK, fg=T.CYAN).pack(
            side=tk.LEFT, padx=(14, 4), pady=8)

        self.history_filter_var = tk.StringVar()
        self.history_filter_var.trace_add("write", self._on_history_filter)
        self.history_search_entry = tk.Entry(
            bar, textvariable=self.history_filter_var,
            font=FONT_S, bg=T.CARD, fg=T.WHITE,
            insertbackground=T.CYAN, relief=tk.FLAT,
            width=24)
        self.history_search_entry.pack(side=tk.LEFT, pady=8)

        _mk_btn(bar, "清空全部", T.RED, FONT_XS, 8, 2,
                command=self._confirm_clear_history).pack(
            side=tk.RIGHT, padx=(0, 14), pady=6)

        # ── 分隔线 ──
        tk.Frame(self.history_tab, bg=T.LINE, height=1).pack(fill=tk.X)

        # ── 列表区（Canvas + 内嵌Frame滚动） ──
        list_area = tk.Frame(self.history_tab, bg=T.CARD)
        list_area.pack(fill=tk.BOTH, expand=True)

        self.history_canvas = tk.Canvas(list_area, bg=T.CARD,
                                        highlightthickness=0)
        hs = tk.Scrollbar(list_area, orient=tk.VERTICAL,
                          command=self.history_canvas.yview, bg=T.CARD)

        self.history_list_frame = tk.Frame(self.history_canvas, bg=T.CARD)
        self.history_list_frame.bind("<Configure>",
            lambda e: self.history_canvas.configure(
                scrollregion=self.history_canvas.bbox("all")))

        self.history_canvas_window = self.history_canvas.create_window(
            (0, 0), window=self.history_list_frame, anchor="nw",
            tags="history_frame")

        self.history_canvas.configure(yscrollcommand=hs.set)

        self.history_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        hs.pack(side=tk.RIGHT, fill=tk.Y)

        self.history_canvas.bind("<Configure>",
            lambda e: self.history_canvas.itemconfig(
                self.history_canvas_window, width=e.width))

        # 鼠标滚轮滚动
        self.history_canvas.bind("<Enter>",
            lambda e: self.history_canvas.bind_all(
                "<MouseWheel>",
                lambda ev: self.history_canvas.yview_scroll(
                    int(-1 * (ev.delta / 120)), "units")))
        self.history_canvas.bind("<Leave>",
            lambda e: self.history_canvas.unbind_all("<MouseWheel>"))

        # ── 底部状态栏 ──
        self.history_footer = tk.Frame(self.history_tab, bg=T.DARK)
        self.history_footer.pack(fill=tk.X, side=tk.BOTTOM)
        self.history_footer_label = tk.Label(
            self.history_footer, text="", font=FONT_XS,
            fg=T.MUTED, bg=T.DARK)
        self.history_footer_label.pack(side=tk.LEFT, padx=14, pady=6)

        # ── 首次加载 ──
        self._load_history_list()

    def _on_history_filter(self, *args):
        """搜索框内容变化 → 刷新列表"""
        self._load_history_list(keyword=self.history_filter_var.get())

    def _load_history_list(self, keyword: str = ""):
        """从数据库加载历史列表并渲染"""
        for w in self.history_list_frame.winfo_children():
            w.destroy()

        try:
            from history import get_history
            rows, total = get_history(limit=200, keyword=keyword)
        except Exception as e:
            self.history_footer_label.configure(text=f"加载失败: {e}")
            return

        if not rows:
            placeholder = tk.Label(
                self.history_list_frame,
                text="暂无搜索记录\n\n在左侧执行搜索或通过AI对话搜索后\n记录将自动出现在这里",
                font=FONT_S, fg=T.MUTED, bg=T.CARD, justify=tk.CENTER)
            placeholder.pack(expand=True, pady=60)
            self.history_footer_label.configure(text="共 0 条")
            return

        for i, row in enumerate(rows):
            is_current = (self.current_session_id is not None and
                          row["id"] == self.current_session_id)
            self._create_history_row(row, i % 2 == 0, is_current=is_current)

        self.history_footer_label.configure(
            text=f"共 {total} 条" if not keyword else f"共 {total} 条（筛选: {keyword}）")

    def _create_history_row(self, row: dict, even: bool, is_current: bool = False):
        """创建单条历史记录行"""
        # 当前会话高亮
        if is_current:
            bg = "#e8f4fd"  # 淡蓝背景标记当前
        else:
            bg = T.CARD if even else "#fafafa"

        card = tk.Frame(self.history_list_frame, bg=bg, cursor="hand2")
        card.pack(fill=tk.X, padx=8, pady=1)

        sid = row["id"]

        # 整行点击 → 弹窗查看详情（不替换当前会话）
        def _on_click(e=None, _sid=sid):
            self._show_history_detail(_sid)

        def _on_enter(e=None, f=card):
            f.configure(bg=T.HOVER)

        def _on_leave(e=None, f=card, b=bg):
            f.configure(bg=b)

        card.bind("<Button-1>", _on_click)
        card.bind("<Enter>", _on_enter)
        card.bind("<Leave>", _on_leave)

        # ── 左侧信息 ──
        info = tk.Frame(card, bg=bg)
        info.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=12, pady=8)
        info.bind("<Button-1>", _on_click)
        info.bind("<Enter>", _on_enter)
        info.bind("<Leave>", _on_leave)

        # 第一行：时间 · 关键词 · 城市
        line1 = tk.Frame(info, bg=bg)
        line1.pack(fill=tk.X)
        line1.bind("<Button-1>", _on_click)

        time_str = (row.get("created_at") or "")[:16]
        tk.Label(line1, text=time_str, font=("Consolas", 9),
                 fg=T.MUTED, bg=bg).pack(side=tk.LEFT)

        kw = (row.get("keywords") or "")[:20]
        tk.Label(line1, text=f" {kw}", font=FONT_B,
                 fg=T.WHITE, bg=bg).pack(side=tk.LEFT)

        region = row.get("region") or "全国"
        tk.Label(line1, text=f" ─ {region}", font=FONT_S,
                 fg=T.GREY, bg=bg).pack(side=tk.LEFT)

        # 来源badge
        source = row.get("source") or "manual"
        badge_color = T.CYAN if source == "chat" else T.GREEN
        badge_text = "AI对话" if source == "chat" else "手动搜索"
        tk.Label(line1, text=f" {badge_text} ", font=("Consolas", 7),
                 fg="#ffffff", bg=badge_color, padx=4).pack(
            side=tk.LEFT, padx=(8, 0))

        # 当前会话标记
        if is_current:
            tk.Label(line1, text=" 当前 ", font=("Consolas", 7, "bold"),
                     fg="#ffffff", bg=T.CYAN, padx=4).pack(
                side=tk.LEFT, padx=(6, 0))

        # 第二行：数据统计
        line2 = tk.Frame(info, bg=bg)
        line2.pack(fill=tk.X)
        line2.bind("<Button-1>", _on_click)

        count = row.get("job_count", 0) or 0
        mean_s = row.get("mean_salary", 0) or 0
        median_s = row.get("median_salary", 0) or 0

        stats_parts = [f"{count}条"]
        if mean_s > 0:
            stats_parts.append(f"均薪 {mean_s}K")
        if median_s > 0:
            stats_parts.append(f"中位 {median_s}K")

        exp = row.get("experience") or ""
        edu = row.get("education") or ""
        if exp and exp != "经验不限":
            stats_parts.append(f"· {exp}")
        if edu and edu != "学历不限":
            stats_parts.append(f"· {edu}")

        tk.Label(line2, text="  " + "  ".join(stats_parts),
                 font=FONT_XS, fg=T.GREY, bg=bg).pack(side=tk.LEFT)

        # ── 右侧删除按钮 ──
        del_btn = tk.Label(card, text="×", font=("Consolas", 12),
                           fg=T.MUTED, bg=bg, cursor="hand2",
                           padx=10, pady=8)
        del_btn.pack(side=tk.RIGHT)

        def _on_del(e=None, _sid=sid):
            self._confirm_delete_history(_sid)

        def _on_del_enter(e=None, b=del_btn):
            b.configure(fg=T.RED, bg=T.HOVER)

        def _on_del_leave(e=None, b=del_btn, bg2=bg):
            b.configure(fg=T.MUTED, bg=bg2)

        del_btn.bind("<Button-1>", _on_del)
        del_btn.bind("<Enter>", _on_del_enter)
        del_btn.bind("<Leave>", _on_del_leave)

    def _show_history_detail(self, search_id: int):
        """弹窗展示历史搜索——数据详情 + 图表 + 可继续对话的AI聊天（支持多开）"""
        try:
            from history import get_search
            import json as _json
            from models import JobListing, SalaryStats, SearchConfig
            from analyzer import jobs_to_dataframe, clean_salary_data
            from reporter import generate_all_charts

            data = get_search(search_id)
            if not data:
                messagebox.showwarning("提示", "该历史记录已不存在")
                return

            # ── 重建数据（局部变量，作为popup属性存储） ──
            jobs_data = _json.loads(data.get("jobs_json", "[]"))
            jobs = [JobListing(**d) for d in jobs_data]
            df = jobs_to_dataframe(jobs)
            df = clean_salary_data(df)

            raw_summary = _json.loads(data.get("summary_json", "{}"))
            summary = {}
            for key in ("overall",):
                if key in raw_summary and isinstance(raw_summary[key], dict):
                    summary[key] = SalaryStats(**raw_summary[key])
                else:
                    summary[key] = raw_summary.get(key)
            for key in ("by_experience", "by_education", "by_scale",
                        "by_title", "by_industry"):
                items = raw_summary.get(key, [])
                summary[key] = [
                    SalaryStats(**item) if isinstance(item, dict) else item
                    for item in items
                ]
            summary["supply_demand"] = raw_summary.get("supply_demand", [])
            summary["summary_text"] = raw_summary.get("summary_text", "")
            config_dict = raw_summary.get("config")
            if isinstance(config_dict, dict):
                summary["config"] = SearchConfig(**config_dict)
            else:
                summary["config"] = config_dict

            charts = generate_all_charts(df)
            chat_msgs = self._validate_chat_messages(
                _json.loads(data.get("chat_messages_json", "[]")))

            kw = (data.get("keywords") or "")[:30]
            ts = (data.get("created_at") or "")[:16]

            # ── 构建弹窗 ──
            dlg = tk.Toplevel(self.root)
            dlg.title(f"历史 — {kw} — {ts}")
            dlg.geometry("880x700")
            dlg.configure(bg=T.DARK)

            # 将数据存为popup属性（每个弹窗独立）
            dlg._df = df
            dlg._summary = summary
            dlg._charts = charts
            dlg._chat_messages = list(chat_msgs)
            dlg._search_id = search_id

            # ── Notebook ──
            notebook = ttk.Notebook(dlg)
            notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=(8, 0))

            # ═══ Tab 1: 数据详情 ═══
            tab_data = ttk.Frame(notebook)
            notebook.add(tab_data, text="  数据详情  ")
            self._build_history_data_tab(tab_data, kw, ts, summary)

            # ═══ Tab 2: 图表 ═══
            tab_chart = ttk.Frame(notebook)
            notebook.add(tab_chart, text="  图表  ")
            self._build_history_chart_tab(tab_chart, charts)

            # ═══ Tab 3: AI对话（可继续对话） ═══
            tab_chat = ttk.Frame(notebook)
            notebook.add(tab_chat, text="  AI对话  ")
            self._build_popup_chat_tab(dlg, tab_chat)

            # ═══ Tab 4: 岗位列表 ═══
            tab_jobs = ttk.Frame(notebook)
            notebook.add(tab_jobs, text="  岗位列表  ")
            self._build_history_jobs_tab(tab_jobs, df)

            # ── 底部 ──
            bottom = tk.Frame(dlg, bg=T.DARK)
            bottom.pack(fill=tk.X, padx=16, pady=12)

            def _restore():
                if messagebox.askyesno("恢复会话",
                    "将用此历史记录替换当前所有数据，当前未保存的数据将丢失。\n确定恢复？"):
                    self._load_history(search_id)

            restore_btn = tk.Label(bottom, text="📥 恢复到主窗口",
                                   font=("Microsoft YaHei", 10, "bold"),
                                   bg=T.CYAN, fg="#ffffff",
                                   padx=20, pady=8, cursor="hand2")
            restore_btn.pack(side=tk.LEFT)
            restore_btn.bind("<Button-1>", lambda e: _restore())
            restore_btn.bind("<Enter>", lambda e, b=restore_btn: b.configure(bg="#00e5ff"))
            restore_btn.bind("<Leave>", lambda e, b=restore_btn: b.configure(bg=T.CYAN))

            close_btn = tk.Label(bottom, text="关闭", font=FONT, bg=T.CARD,
                                 fg=T.GREY, padx=18, pady=8, cursor="hand2")
            close_btn.pack(side=tk.RIGHT)
            close_btn.bind("<Button-1>", lambda e: dlg.destroy())
            close_btn.bind("<Enter>", lambda e, b=close_btn: b.configure(bg=T.HOVER))
            close_btn.bind("<Leave>", lambda e, b=close_btn: b.configure(bg=T.CARD))

            logger.info("已打开历史详情弹窗: id=%d kw=%s", search_id, kw)

        except Exception as e:
            logger.error("打开历史详情(%d)失败: %s", search_id, e)
            messagebox.showerror("加载失败", str(e))

    # ── 弹窗子页构建辅助 ──

    def _build_history_data_tab(self, parent: tk.Frame, kw: str, ts: str, summary: dict):
        """构建数据详情 Tab"""
        data_canvas = tk.Canvas(parent, bg=T.CARD, highlightthickness=0)
        data_scroll = tk.Scrollbar(parent, orient=tk.VERTICAL, command=data_canvas.yview)
        data_frame = tk.Frame(data_canvas, bg=T.CARD)
        data_frame.bind("<Configure>",
            lambda e: data_canvas.configure(scrollregion=data_canvas.bbox("all")))
        data_canvas.create_window((0, 0), window=data_frame, anchor=tk.NW, width=850)
        data_canvas.configure(yscrollcommand=data_scroll.set)
        data_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        data_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        overall = summary.get("overall")
        if not overall or overall.count == 0:
            tk.Label(data_frame, text="暂无数据", font=("Microsoft YaHei", 14),
                     bg=T.CARD, fg=T.MUTED).pack(expand=True, pady=80)
            return

        title_frame = tk.Frame(data_frame, bg=T.CARD)
        title_frame.pack(fill=tk.X, pady=(16, 12), padx=20)
        tk.Label(title_frame, text=f"📊 {kw}",
                 font=("Microsoft YaHei", 16, "bold"), bg=T.CARD, fg=T.WHITE).pack(side=tk.LEFT)
        tk.Label(title_frame, text=f"  {ts}  ·  {overall.count}条",
                 font=FONT_XS, bg=T.CARD, fg=T.MUTED).pack(side=tk.LEFT, padx=10)

        ov_frame = tk.Frame(data_frame, bg=T.HOVER)
        ov_frame.pack(fill=tk.X, padx=20, pady=(4, 12))
        for label, value in [
            ("均薪", f"{overall.mean}K"), ("中位", f"{overall.median}K"),
            ("P25", f"{overall.p25}K"), ("P75", f"{overall.p75}K"),
            ("P90", f"{overall.p90}K"), ("范围", f"{overall.min_val}K—{overall.max_val}K"),
        ]:
            cell = tk.Frame(ov_frame, bg=T.HOVER)
            cell.pack(side=tk.LEFT, expand=True, padx=1, pady=1)
            tk.Label(cell, text=label, font=FONT_XS, bg=T.HOVER, fg=T.MUTED).pack(pady=(6, 0))
            tk.Label(cell, text=value, font=("Consolas", 18, "bold"),
                     bg=T.HOVER, fg=T.CYAN).pack(pady=(0, 6))

        for sec_title, items in [
            ("按经验", summary.get("by_experience", [])),
            ("按学历", summary.get("by_education", [])),
            ("按规模", summary.get("by_scale", [])),
        ]:
            if not items:
                continue
            tk.Label(data_frame, text=f"▎{sec_title}",
                     font=("Microsoft YaHei", 11, "bold"),
                     bg=T.CARD, fg=T.GREY).pack(anchor=tk.W, padx=20, pady=(8, 4))
            tbl = tk.Frame(data_frame, bg=T.CARD)
            tbl.pack(fill=tk.X, padx=20, pady=(0, 12))
            for ci, cn in enumerate(["维度", "数量", "均薪", "中位", "P25", "P75", "P90", "最小", "最大"]):
                tk.Label(tbl, text=cn, font=FONT_XS, bg=T.CARD, fg=T.MUTED,
                         width=10, anchor=tk.W).grid(row=0, column=ci, padx=2, pady=2)
            for ri, s in enumerate(items[:12], 1):
                for ci, v in enumerate([s.dimension_value[:12], str(s.count),
                    f"{s.mean}K", f"{s.median}K", f"{s.p25}K", f"{s.p75}K",
                    f"{s.p90}K", f"{s.min_val}K", f"{s.max_val}K"]):
                    tk.Label(tbl, text=v, font=FONT_XS, bg=T.CARD,
                             fg=T.WHITE if ci == 0 else T.GREY,
                             width=10, anchor=tk.W).grid(row=ri, column=ci, padx=2, pady=2)

    def _build_history_chart_tab(self, parent: tk.Frame, charts: dict):
        """构建图表 Tab"""
        if not charts:
            tk.Label(parent, text="暂无图表数据", font=("Microsoft YaHei", 14),
                     bg=T.CARD, fg=T.MUTED).pack(expand=True, pady=80)
            return
        chart_canvas = tk.Canvas(parent, bg=T.CARD, highlightthickness=0)
        chart_scroll = tk.Scrollbar(parent, orient=tk.VERTICAL, command=chart_canvas.yview)
        chart_frame = tk.Frame(chart_canvas, bg=T.CARD)
        chart_frame.bind("<Configure>",
            lambda e: chart_canvas.configure(scrollregion=chart_canvas.bbox("all")))
        chart_canvas.create_window((0, 0), window=chart_frame, anchor=tk.NW, width=840)
        chart_canvas.configure(yscrollcommand=chart_scroll.set)
        chart_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        chart_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        name_map = {
            "bar_experience": "按经验薪资柱状图", "bar_education": "按学历薪资柱状图",
            "bar_company_scale": "按规模薪资柱状图", "bar_title": "按岗位薪资柱状图",
            "bar_industry": "按行业薪资柱状图", "boxplot_experience": "按经验薪资箱线图",
            "boxplot_education": "按学历薪资箱线图", "distribution": "薪资分布直方图",
        }
        try:
            from PIL import Image, ImageTk
            for chart_name, chart_path in charts.items():
                if not chart_path or not os.path.exists(chart_path):
                    continue
                tk.Label(chart_frame, text=name_map.get(chart_name, chart_name),
                         font=("Microsoft YaHei", 11, "bold"),
                         bg=T.CARD, fg=T.GREY).pack(anchor=tk.W, padx=20, pady=(16, 4))
                img = Image.open(chart_path)
                r = img.width / img.height
                dw = 780
                img = img.resize((dw, min(int(dw / r), 500)), Image.LANCZOS)
                photo = ImageTk.PhotoImage(img)
                lbl = tk.Label(chart_frame, image=photo, bg=T.CARD)
                lbl.image = photo
                lbl.pack(padx=20, pady=(0, 8))
        except ImportError:
            tk.Label(chart_frame, text="需安装 Pillow 库显示图表",
                     font=FONT, bg=T.CARD, fg=T.MUTED).pack(pady=40)

    def _build_history_jobs_tab(self, parent: tk.Frame, df):
        """构建岗位列表 Tab"""
        if df.empty:
            tk.Label(parent, text="暂无岗位数据", font=("Microsoft YaHei", 14),
                     bg=T.CARD, fg=T.MUTED).pack(expand=True, pady=80)
            return
        tree_frame = tk.Frame(parent, bg=T.CARD)
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        columns = ("title", "company", "location", "salary_avg", "experience", "education", "source")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=20)
        for col, label in zip(columns, ["岗位", "公司", "地点", "均薪(K)", "经验", "学历", "来源"]):
            tree.heading(col, text=label)
        widths = [200, 120, 80, 60, 60, 60, 80]
        for col, w in zip(columns, widths):
            tree.column(col, width=w)
        for _, row in df.head(200).sort_values("salary_avg", ascending=False).iterrows():
            tree.insert("", tk.END, values=(
                row.get("title", ""), row.get("company", ""), row.get("location", ""),
                f'{row.get("salary_avg", 0):.1f}', row.get("experience", ""),
                row.get("education", ""), row.get("source", ""),
            ))
        vsb = tk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        tk.Label(parent, text=f"共 {len(df)} 条（最多显示200条）",
                 font=FONT_XS, bg=T.CARD, fg=T.MUTED).pack(side=tk.BOTTOM, pady=4)

    def _build_popup_chat_tab(self, dlg: tk.Toplevel, parent: tk.Frame):
        """在弹窗中构建可继续对话的AI聊天面板"""
        # ── 聊天消息区 ──
        cf = tk.Frame(parent, bg=T.CARD)
        cf.pack(fill=tk.BOTH, expand=True)

        cv = tk.Canvas(cf, bg=T.CARD, highlightthickness=0)
        scrollbar = tk.Scrollbar(cf, orient=tk.VERTICAL, command=cv.yview, bg=T.CARD)
        dlg._popup_chat_frame = tk.Frame(cv, bg=T.CARD)
        dlg._popup_chat_frame.bind("<Configure>",
            lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0, 0), window=dlg._popup_chat_frame, anchor=tk.NW, width=830)
        cv.configure(yscrollcommand=scrollbar.set)
        cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 鼠标滚轮（防止滚出内容区域）
        def _pw_on_mousewheel(ev):
            y0, y1 = cv.yview()
            delta = -1 * (ev.delta / 120)
            if delta < 0 and y0 <= 0:
                return
            if delta > 0 and y1 >= 1:
                return
            cv.yview_scroll(int(delta), "units")
        def _pw_bind(e):
            cv.bind_all("<MouseWheel>", _pw_on_mousewheel)
        def _pw_unbind(e):
            cv.unbind_all("<MouseWheel>")
        cv.bind("<Enter>", _pw_bind)
        cv.bind("<Leave>", _pw_unbind)

        # ── 重建历史对话气泡 ──
        for msg in dlg._chat_messages:
            role = msg.get("role", "")
            content = msg.get("content", "")
            if role == "tool":
                continue
            if role == "user":
                self._add_bubble_to_frame(dlg._popup_chat_frame, "user", content or "")
            elif role == "assistant" and content:
                self._add_bubble_to_frame(dlg._popup_chat_frame, "AI", content)
            elif role == "system" and content:
                self._add_bubble_to_frame(dlg._popup_chat_frame, "系统", content)

        # ── 输入区 ──
        input_frame = tk.Frame(parent, bg=T.CARD)
        input_frame.pack(fill=tk.X, side=tk.BOTTOM)

        sep = tk.Frame(input_frame, bg=T.LINE, height=1)
        sep.pack(fill=tk.X)

        header_row = tk.Frame(input_frame, bg=T.CARD)
        header_row.pack(fill=tk.X)
        tk.Label(header_row, text="💬 继续对话", font=("Microsoft YaHei", 9),
                 fg=T.CYAN, bg=T.CARD).pack(side=tk.LEFT, padx=10, pady=(6, 0))

        input_row = tk.Frame(input_frame, bg=T.CARD, padx=10)
        input_row.pack(fill=tk.X, pady=(4, 10))

        entry_frame = tk.Frame(input_row, bg=T.LINE, padx=1, pady=1)
        entry_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)
        chat_input = tk.Entry(entry_frame, font=("Microsoft YaHei", 10),
                              bg="#fafafa", fg=T.WHITE, relief=tk.FLAT,
                              insertbackground=T.CYAN, insertwidth=2)
        chat_input.pack(fill=tk.X, ipady=6, padx=8, pady=4)
        chat_input.bind("<Return>", lambda e: _send())
        dlg._popup_input = chat_input

        def _send():
            text = chat_input.get().strip()
            if not text:
                return
            chat_input.delete(0, tk.END)
            chat_input.configure(state=tk.DISABLED)
            send_btn.configure(fg=T.MUTED, bg=T.LINE, state=tk.DISABLED)

            self._add_bubble_to_frame(dlg._popup_chat_frame, "user", text)
            dlg._chat_messages.append({"role": "user", "content": text})

            threading.Thread(target=_do_chat_popup, args=(text,), daemon=True).start()

        send_btn = tk.Label(input_row, text="发送", font=("Microsoft YaHei", 10, "bold"),
                            fg=T.WHITE, bg=T.CYAN, padx=18, pady=8, cursor="hand2")
        send_btn.pack(side=tk.RIGHT, padx=(8, 0))
        send_btn.bind("<Button-1>", lambda e: _send())
        send_btn.bind("<Enter>", lambda e: send_btn.configure(bg=T.CYAN_B))
        send_btn.bind("<Leave>", lambda e: send_btn.configure(bg=T.CYAN))

        dlg._popup_send_btn = send_btn

        # ── 后台AI对话（弹窗独立版本） ──
        def _do_chat_popup(user_text: str):
            try:
                dlg._chat_messages = self._validate_chat_messages(dlg._chat_messages)
                result = ai_chat(dlg._summary, dlg._df, dlg._chat_messages,
                                 tools=[SEARCH_TOOL])
                tool_calls = result.get("tool_calls")
                if tool_calls:
                    tc = tool_calls[0]
                    args = json.loads(tc["arguments"]) if isinstance(tc["arguments"], str) else tc["arguments"]
                    normalized = _normalize_search_args(args)
                    self._add_bubble_to_frame(dlg._popup_chat_frame, "AI",
                        f"收到，正在搜索「{normalized['keywords']}」— {normalized['region']} ...")
                    dlg._chat_messages.append({
                        "role": "assistant", "content": None,
                        "tool_calls": [{
                            "id": tc["id"], "type": "function",
                            "function": {"name": tc["name"],
                                "arguments": json.dumps(normalized, ensure_ascii=False)},
                        }]
                    })
                    _do_chat_search_popup(tc, normalized)
                    return

                reply = result.get("message", "")
                dlg._chat_messages.append({"role": "assistant", "content": reply})
                dlg.after(0, lambda: _on_chat_done_popup(reply))
            except Exception as e:
                dlg.after(0, lambda msg=str(e): _on_chat_done_popup(f"对话失败: {msg}"))

        def _do_chat_search_popup(tool_call: dict, args: dict):
            """弹窗内执行搜索并继续AI对话"""
            try:
                from scraper import scrape_jobs, get_available_platforms
                from analyzer import jobs_to_dataframe, clean_salary_data, trend_comparison
                from models import SearchConfig
                kw = args["keywords"]; region = args["region"]
                exp = args["experience"]; edu = args["education"]
                exp_tuple = () if exp in ("经验不限", "") else (exp,)
                edu_tuple = () if edu in ("学历不限", "") else (edu,)

                industry = getattr(self, 'industry_var', None)
                industry_str = industry.get() if industry else ""
                if industry_str in ("不限", ""):
                    industry_str = ""

                platforms = []
                if self.search_mode in ("boss", "combined"):
                    platforms.append("boss")
                if self.search_mode in ("zhaopin", "combined"):
                    platforms.append("zhaopin")
                if not platforms:
                    platforms = ["boss", "zhaopin"]
                platforms = get_available_platforms(region, platforms)

                config = SearchConfig(keywords=kw, industry=industry_str, region=region,
                    experience_levels=exp_tuple, education_levels=edu_tuple,
                    max_pages=2, platforms=tuple(platforms))
                jobs = scrape_jobs(config)
                df2 = jobs_to_dataframe(jobs)
                df2 = clean_salary_data(df2)
                sum2 = trend_comparison(df2, config)

                dlg._df = df2; dlg._summary = sum2
                overall = sum2.get("overall", None)
                if overall and overall.count > 0:
                    rt = f"搜索「{kw}」— {region}：共 {overall.count} 条，均薪 {overall.mean}K"
                else:
                    rt = f"搜索「{kw}」— {region}：0 条结果"
                dlg.after(0, lambda: self._add_bubble_to_frame(dlg._popup_chat_frame, "系统", rt))
                dlg._chat_messages.append({"role": "tool", "tool_call_id": tool_call["id"], "content": rt})

                dlg._chat_messages = self._validate_chat_messages(dlg._chat_messages)
                result2 = ai_chat(dlg._summary, dlg._df, dlg._chat_messages,
                                  tools=[SEARCH_TOOL])
                reply2 = result2.get("message", "") if isinstance(result2, dict) else str(result2)
                dlg._chat_messages.append({"role": "assistant", "content": reply2})
                dlg.after(0, lambda r=reply2: _on_chat_done_popup(r))
            except Exception as e:
                dlg.after(0, lambda msg=str(e): _on_chat_done_popup(f"搜索失败: {msg}"))

        def _on_chat_done_popup(reply: str):
            self._add_bubble_to_frame(dlg._popup_chat_frame, "AI", reply)
            chat_input.configure(state=tk.NORMAL)
            send_btn.configure(fg=T.WHITE, bg=T.CYAN)

        # 滚动到底部
        parent.after(100, lambda: cv.yview_moveto(1.0))

    def _add_bubble_to_frame(self, parent_frame: tk.Frame, role: str, text: str):
        """向指定Frame添加聊天气泡（弹窗复用）"""
        if not text:
            return
        bubble = tk.Frame(parent_frame, bg=T.CARD, padx=6, pady=3)
        bubble.pack(fill=tk.X, padx=8, pady=2)

        if role == "user":
            tag_color, label_text = T.CYAN, "▎ 你"
        elif role == "系统":
            tag_color, label_text = T.GREEN, "▎ 系统"
        else:
            tag_color, label_text = T.AMBER, "▎ AI"

        header_frame = tk.Frame(bubble, bg=T.CARD)
        header_frame.pack(fill=tk.X)
        tk.Label(header_frame, text=label_text, font=("Microsoft YaHei", 10, "bold"),
                 fg=tag_color, bg=T.CARD, anchor=tk.W).pack(side=tk.LEFT)
        if role == "AI":
            copy_btn = tk.Label(header_frame, text="📋", font=("Microsoft YaHei", 8),
                               fg=T.MUTED, bg=T.CARD, cursor="hand2", padx=6)
            copy_btn.pack(side=tk.RIGHT)
            copy_btn.bind("<Button-1>", lambda e, t=text: self._copy_to_clipboard(t))
            copy_btn.bind("<Enter>", lambda e, b=copy_btn: b.configure(fg=T.CYAN))
            copy_btn.bind("<Leave>", lambda e, b=copy_btn: b.configure(fg=T.MUTED))

        segments = self._split_md_segments(text)
        for seg_type, seg_content in segments:
            if seg_type == "table":
                self._render_table_treeview(bubble, seg_content)
            else:
                if not seg_content.strip():
                    continue
                lc = seg_content.count("\n") + 1
                ml = max((len(l) for l in seg_content.split("\n")), default=20)
                # 高度=实际行数，不设上限，消息完全展开不滚动
                tw = tk.Text(bubble, bg=T.CARD, fg=T.GREY,
                             font=("Microsoft YaHei", 10),
                             wrap=tk.WORD, relief=tk.FLAT,
                             borderwidth=0, highlightthickness=0,
                             width=min(max(ml // 2 + 2, 20), 80),
                             height=lc,
                             padx=12, pady=6)
                tw.pack(fill=tk.X, expand=True)
                # 禁止Text内部滚动，滚轮事件转发给父Canvas
                tw.bind("<MouseWheel>", lambda e: self._scroll_chat_canvas(e))
                self._render_markdown_text(tw, seg_content, base_fg=T.GREY)
                tw.configure(state=tk.DISABLED)

    def _load_history(self, search_id: int):
        """从数据库加载历史搜索数据并刷新全部视图

        加载前自动保存当前会话到历史，确保当前数据不会丢失。
        恢复时同时恢复AI对话记录。
        """
        try:
            from history import get_search, save_search
            import json as _json
            from models import JobListing, SalaryStats, SearchConfig
            from analyzer import jobs_to_dataframe, clean_salary_data
            from reporter import generate_all_charts

            data = get_search(search_id)
            if not data:
                messagebox.showwarning("提示", "该历史记录已不存在")
                return

            # ── 自动保存当前会话（避免切换后丢失） ──
            if self.df is not None and not self.df.empty and self.summary:
                # 如果当前会话还没保存过，或对话有更新，先保存
                current_config = None
                raw_cfg = self.summary.get("config")
                if raw_cfg:
                    current_config = raw_cfg
                if current_config and hasattr(self, 'current_session_id'):
                    pass  # 已保存过
                elif current_config:
                    try:
                        # 重建 jobs 列表
                        current_jobs = [JobListing(
                            title=row.get("title", row.get("岗位名称", "")),
                            company=row.get("company", row.get("公司", "")),
                            location=row.get("location", row.get("地区", "")),
                            salary_min=float(row.get("salary_min", 0) or 0),
                            salary_max=float(row.get("salary_max", 0) or 0),
                            experience=row.get("experience", row.get("经验", "")),
                            education=row.get("education", row.get("学历", "")),
                            company_scale=row.get("company_scale", row.get("规模", "")),
                            industry=row.get("industry", row.get("行业", "")),
                            source=row.get("source", row.get("来源", "BOSS直聘")),
                        ) for _, row in self.df.iterrows()]
                        sid = save_search(
                            current_config, current_jobs,
                            self.summary, source='manual',
                            chat_messages=list(self.chat_messages))
                        if sid:
                            self.current_session_id = sid
                    except Exception:
                        pass  # 自动保存失败不影响加载

            # 重建 JobListing 列表
            jobs_data = _json.loads(data.get("jobs_json", "[]"))
            jobs = [JobListing(**d) for d in jobs_data]

            # 重建 DataFrame
            df = jobs_to_dataframe(jobs)
            df = clean_salary_data(df)

            # 重建 summary（dict → dataclass 实例）
            raw_summary = _json.loads(data.get("summary_json", "{}"))
            summary = {}
            for key in ("overall",):
                if key in raw_summary and isinstance(raw_summary[key], dict):
                    summary[key] = SalaryStats(**raw_summary[key])
                else:
                    summary[key] = raw_summary.get(key)
            for key in ("by_experience", "by_education", "by_scale",
                        "by_title", "by_industry"):
                items = raw_summary.get(key, [])
                summary[key] = [
                    SalaryStats(**item) if isinstance(item, dict) else item
                    for item in items
                ]
            summary["supply_demand"] = raw_summary.get("supply_demand", [])
            summary["summary_text"] = raw_summary.get("summary_text", "")
            config_dict = raw_summary.get("config")
            if isinstance(config_dict, dict):
                summary["config"] = SearchConfig(**config_dict)
            else:
                summary["config"] = config_dict

            # 更新主数据
            self.df = df
            self.summary = summary
            self.charts = generate_all_charts(df)

            # 记录上一个会话ID（用于"返回之前对话"）
            prev_id = self.current_session_id

            # ── 恢复AI对话记录（重建全部气泡）──
            try:
                saved_messages = _json.loads(data.get("chat_messages_json", "[]"))
                self.chat_messages = self._validate_chat_messages(saved_messages)
                self._rebuild_chat_panel()
            except Exception:
                self.chat_messages = []
                self._update_chat_welcome()

            # ── "返回之前对话" 横幅 ──
            if prev_id and prev_id != search_id:
                banner = tk.Frame(self.chat_msg_frame, bg="#e8f4fd", cursor="hand2")
                banner.pack(fill=tk.X, padx=8, pady=(6, 2), before=self.chat_msg_frame.winfo_children()[0])
                tk.Label(banner, text="◀ 返回之前的对话",
                         font=("Microsoft YaHei", 9, "bold"),
                         fg=T.CYAN, bg="#e8f4fd", padx=12, pady=6).pack(side=tk.LEFT)
                tk.Label(banner, text=f"已恢复历史会话",
                         font=("Microsoft YaHei", 8),
                         fg=T.MUTED, bg="#e8f4fd", padx=6, pady=6).pack(side=tk.RIGHT)
                def _go_back(e=None, _pid=prev_id):
                    self._load_history(_pid)
                banner.bind("<Button-1>", _go_back)
                for child in banner.winfo_children():
                    child.bind("<Button-1>", _go_back)

            # 标记当前加载的历史ID
            self.current_session_id = search_id

            # 刷新所有 UI
            self._update_summary()
            self._update_chart()
            self._update_table()

            # 切换到数据详情 Tab
            self.result_notebook.select(self.table_container)

            logger.info("已加载历史搜索: id=%d kw=%s count=%d (已自动保存当前会话)",
                        search_id,
                        data.get("keywords", "") or "",
                        data.get("job_count", 0) or 0)
        except Exception as e:
            logger.error("加载历史搜索(%d)失败: %s", search_id, e)
            messagebox.showerror("加载失败", str(e))

    def _confirm_delete_history(self, search_id: int):
        """确认删除单条历史"""
        if messagebox.askyesno("确认", "确定删除这条搜索记录？"):
            try:
                from history import delete_search
                delete_search(search_id)
                self._load_history_list(keyword=self.history_filter_var.get())
            except Exception as e:
                messagebox.showerror("删除失败", str(e))

    def _confirm_clear_history(self):
        """确认清空全部历史"""
        if messagebox.askyesno("确认", "确定删除全部搜索记录？\n此操作不可撤销。"):
            try:
                from history import delete_all
                delete_all()
                self._load_history_list()
            except Exception as e:
                messagebox.showerror("清空失败", str(e))
