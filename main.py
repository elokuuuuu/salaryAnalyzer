"""行业薪酬洞察AI智能体 — 程序入口"""
import sys
import tkinter as tk

from gui import SalaryInsightApp


def main():
    root = tk.Tk()
    app = SalaryInsightApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
