r"""运行期路径解析 — 同时兼容源码运行与 PyInstaller 打包运行。

三个概念：

- APP_DIR  可写根目录。存配置、Cookie、登录态 profile、历史库、报表。
           源码运行时 = 项目根目录；打包后 = exe 所在目录。
           这样换机器、换解压位置、程序装在 C:\Program Files 之外都能留存状态。
- RES_DIR  只读资源根目录。存 api/*.txt 编码表、msedgedriver.exe 等打进包的静态文件。
           打包后指向 sys._MEIPASS（onedir 下是 exe 同级的 _internal）。
- asset()  资源查找：先找 exe 同级目录下同名文件（允许外置替换、热更新编码表或驱动程序），
           找不到再回落到包里那份。

所有模块统一用 paths.data_path(...) / paths.asset(...)，不要再写
os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", ...)：
打包后 __file__ 指向 _internal 或临时解压目录，写进去的数据会随进程退出丢失。
"""
import os
import sys

FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    RES_DIR = APP_DIR

DATA_DIR = os.path.join(APP_DIR, "data")


def data_path(*parts: str) -> str:
    """返回 data/ 下某个可写路径，并顺带建好上级目录。"""
    target = os.path.join(DATA_DIR, *parts)
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return target


def asset(*parts: str) -> str:
    """返回只读资源路径：exe 同级的同名文件优先，其次包内资源。"""
    external = os.path.join(APP_DIR, *parts)
    if os.path.exists(external):
        return external
    return os.path.join(RES_DIR, *parts)


def ensure_dirs() -> None:
    """首次启动时把需要写入的子目录建出来。"""
    for sub in ("", "edge_profile", "boss_edge_profile", "reports"):
        os.makedirs(os.path.join(DATA_DIR, sub), exist_ok=True)
