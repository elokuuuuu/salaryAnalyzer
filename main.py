"""行业薪酬洞察AI智能体 — 程序入口"""
import logging
import os
import sys
import warnings

warnings.filterwarnings("ignore", ".*urllib3.*")
warnings.filterwarnings("ignore", ".*chardet.*")

import paths

# 打包成无控制台 exe 后看不到 stdout，日志必须同时落文件，否则崩溃现场全丢
LOG_FILE = os.path.join(paths.DATA_DIR, "app.log")
os.makedirs(paths.DATA_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)

from gui import SalaryInsightApp


def _selftest() -> int:
    """打包自检：不联网、不抓取，用假数据跑通 分析 → 图表 → DOCX → PDF 全链路。

    打包后的 exe 没有控制台，结果同时写 data/selftest.log，退出码 0 表示通过。
    """
    import json
    import traceback

    report = {"ok": False, "steps": []}

    def _brief(value):
        """只保留可序列化的摘要，DataFrame / 统计对象不进 JSON。"""
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        if isinstance(value, dict) and all(
                isinstance(v, (str, int, float, bool)) for v in value.values()):
            return value
        if isinstance(value, (list, tuple)) and len(value) <= 10 and all(
                isinstance(v, (str, int, float)) for v in value):
            return list(value)
        return f"<{type(value).__name__}>"

    def step(name, fn):
        try:
            value = fn()
            report["steps"].append({"step": name, "ok": True, "value": _brief(value)})
            logging.info("[selftest] %s ok (%s)", name, type(value).__name__)
            return value
        except Exception as exc:
            report["steps"].append({
                "step": name, "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "trace": traceback.format_exc(),
            })
            logging.exception("[selftest] %s FAILED", name)
            raise

    try:
        from models import JobListing
        from analyzer import (jobs_to_dataframe, clean_salary_data,
                              percentile_analysis, analyze_by_dimension,
                              supply_demand_analysis)
        import reporter

        titles = ["Python开发", "算法工程师", "数据分析", "前端工程师", "测试工程师"]
        exps = ["1-3年", "3-5年", "5-10年", "经验不限", "应届生"]
        edus = ["本科", "硕士", "大专", "本科", "博士"]
        scales = ["100-499人", "500-999人", "1000-9999人", "10000人以上", "20-99人"]
        locs = ["北京", "上海", "深圳", "杭州", "成都"]

        def build_df():
            jobs = []
            for i in range(60):
                base = 12 + i % 30
                jobs.append(JobListing(
                    title=titles[i % 5], company=f"自检样例{i}", location=locs[i % 5],
                    salary_min=float(base), salary_max=float(base + 8),
                    experience=exps[i % 5], education=edus[i % 5],
                    company_scale=scales[i % 5], industry="互联网/IT",
                    source="selftest", job_type="全职",
                ))
            return clean_salary_data(jobs_to_dataframe(jobs))

        df = step("分析: 建表与清洗", build_df)

        def build_summary():
            return {
                "overall": percentile_analysis(df),
                "by_experience": analyze_by_dimension(df, "experience"),
                "by_education": analyze_by_dimension(df, "education"),
                "by_scale": analyze_by_dimension(df, "company_scale"),
                "by_title": analyze_by_dimension(df, "title"),
                "supply_demand": supply_demand_analysis(df),
                "summary_text": "自检数据，仅用于验证打包完整性。",
            }

        summary = step("分析: 统计汇总", build_summary)
        charts = step("渲染: matplotlib 图表", lambda: reporter.generate_all_charts(df))
        docx_path = step("导出: DOCX", lambda: reporter.export_to_docx(
            df, summary, charts,
            os.path.join(paths.DATA_DIR, "selftest_report.docx")))
        pdf_path = step("导出: PDF", lambda: reporter.export_to_pdf(
            df, summary, charts,
            os.path.join(paths.DATA_DIR, "selftest_report.pdf")))

        report.update({
            "ok": True,
            "charts": list(charts.keys()),
            "docx": docx_path,
            "docx_size": os.path.getsize(docx_path),
            "pdf": pdf_path,
            "pdf_size": os.path.getsize(pdf_path),
        })
        return 0
    except Exception:
        return 1
    finally:
        out = os.path.join(paths.DATA_DIR, "selftest.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        logging.info("[selftest] 结果写入 %s (ok=%s)", out, report["ok"])


def main():
    paths.ensure_dirs()
    import tkinter as tk

    root = tk.Tk()
    SalaryInsightApp(root)
    root.mainloop()


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    try:
        main()
    except Exception as exc:
        logging.exception("启动失败")
        try:
            import tkinter as tk
            from tkinter import messagebox

            r = tk.Tk()
            r.withdraw()
            messagebox.showerror(
                "启动失败",
                f"{type(exc).__name__}: {exc}\n\n详细日志：{LOG_FILE}",
            )
            r.destroy()
        except Exception:
            pass
        raise
