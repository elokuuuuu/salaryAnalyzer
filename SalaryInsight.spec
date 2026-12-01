# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置 —— onedir + 无控制台窗口。

用法（在项目根目录）：
    .venv\\Scripts\\pyinstaller.exe --noconfirm --clean SalaryInsight.spec

产物：dist\\SalaryInsight\\SalaryInsight.exe
目录结构：
    SalaryInsight.exe        入口
    _internal\\              运行时、依赖、api 编码表、msedgedriver.exe
    data\\                    首次启动自动创建（Cookie / 配置 / 历史 / 报表）
"""
import os

ROOT = os.path.dirname(os.path.abspath(SPEC))  # noqa: F821  (SPEC 由 PyInstaller 注入)

datas = [
    (os.path.join(ROOT, "api"), "api"),                    # 城市/行业/岗位编码表
    (os.path.join(ROOT, "msedgedriver.exe"), "."),         # Edge 驱动，随包分发免下载
]

hiddenimports = [
    "DrissionPage",
    "selenium.webdriver.edge.service",
    "selenium.webdriver.edge.options",
    "selenium.webdriver.common.by",
    "webdriver_manager.microsoft",
    "matplotlib.backends.backend_tkagg",
    "reportlab.pdfbase.ttfonts",
    "reportlab.pdfbase._fontdata",
    "docx",
    "tkinter",
    "tkinter.filedialog",
    "tkinter.messagebox",
    "tkinter.ttk",
]

excludes = [
    "PyQt5", "PyQt6", "PySide2", "PySide6",
    "IPython", "jupyter", "notebook", "nbconvert", "jedi",
    "pytest", "_pytest", "sphinx", "sphinx_rtd_theme",
    "torch", "tensorflow", "scipy", "sklearn",
    "matplotlib.tests", "numpy.tests", "pandas.tests",
    "sqlite3.test", "test", "unittest.test",
]

icon = os.path.join(ROOT, "app.ico")

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SalaryInsight",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon if os.path.exists(icon) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SalaryInsight",
)
