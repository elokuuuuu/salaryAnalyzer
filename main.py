"""行业薪酬洞察AI智能体 — 程序入口"""
import sys
import tkinter as tk
import logging
import os
import warnings

# 抑制第三方库版本不匹配警告
warnings.filterwarnings("ignore", ".*urllib3.*")
warnings.filterwarnings("ignore", ".*chardet.*")

# 业务日志保留 INFO（cookie加载、搜索进度等有用信息）
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

from gui import SalaryInsightApp


def main():
    root = tk.Tk()
    app = SalaryInsightApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
