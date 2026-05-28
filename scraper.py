"""招聘数据抓取模块 — 智联招聘 Selenium + 校准数据降级"""
import json
import random
import time
import logging
import os
from typing import Optional

from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from models import JobListing, SearchConfig
from boss_scraper import _salary_in_range
from config import (
    USER_AGENTS, REQUEST_TIMEOUT, REQUEST_DELAY_MIN, REQUEST_DELAY_MAX,
    MAX_RETRIES, CITY_SALARY_MULTIPLIER,
    EXPERIENCE_MULTIPLIER, EDUCATION_MULTIPLIER, EXPERIENCE_LEVELS,
    EDUCATION_LEVELS, COMPANY_TIERS, COMPANY_TYPES, COMPANY_TYPE_CODES,
    get_company_names, get_job_titles, get_salary_range,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


# ============ Edge WebDriver 工厂 ============

def _get_edge_driver(headless: bool = True, for_login: bool = False):
    """创建Edge Selenium WebDriver实例
    for_login=True: 非headless + 持久化profile（用于登录）
    for_login=False: headless + 一次性会话（不再使用；智联需要持久化profile）
    """
    try:
        from selenium import webdriver
        from selenium.webdriver.edge.service import Service
        from selenium.webdriver.edge.options import Options
    except ImportError:
        raise ImportError("请安装 selenium: pip install selenium")

    options = Options()

    # 智联需要持久化profile来继承security clearance
    user_data = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "data", "edge_profile")
    options.add_argument(f"--user-data-dir={user_data}")
    options.add_argument("--profile-directory=Default")

    if headless:
        options.add_argument("--headless")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
    else:
        options.add_argument("--start-maximized")

    options.add_argument("--disable-gpu")
    prefs = {
        "profile.default_content_setting_values.notifications": 2,
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False,
    }
    options.add_experimental_option("prefs", prefs)

    ua = random.choice(USER_AGENTS)
    options.add_argument(f"--user-agent={ua}")

    driver_paths = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "msedgedriver.exe"),
        "msedgedriver.exe",
    ]
    service = None
    for dp in driver_paths:
        if os.path.exists(dp):
            try:
                service = Service(executable_path=dp)
                break
            except Exception:
                continue

    if service is None:
        logger.warning("无法找到Edge WebDriver")
        return None

    try:
        driver = webdriver.Edge(service=service, options=options)
        driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"}
        )
        return driver
    except Exception as e:
        logger.warning("Edge WebDriver初始化失败: %s", e)
        return None


# ============ 智联招聘 登录 & Cookie 持久化 ============

_zhaopin_spider: "SeleniumZhaopinScraper | None" = None


def start_login(site: str = "zhaopin") -> bool:
    global _zhaopin_spider
    _zhaopin_spider = SeleniumZhaopinScraper()
    return _zhaopin_spider._open_login()


def finish_login() -> bool:
    global _zhaopin_spider
    if _zhaopin_spider is None:
        return False
    try:
        _zhaopin_spider._sync_cookies()
        ok = len(_zhaopin_spider.cookies) >= 3
        if ok:
            _zhaopin_spider.save_cookies()
        _zhaopin_spider.close()
        return ok
    except Exception:
        return False


def cancel_login():
    global _zhaopin_spider
    if _zhaopin_spider:
        _zhaopin_spider.close()
    _zhaopin_spider = None


def zhaopin_has_cookies() -> bool:
    return os.path.exists(
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "data", "cookies_zhaopin.json"))


# ============ 智联招聘 Selenium 抓取器 ============

class SeleniumZhaopinScraper:
    """使用Edge浏览器抓取智联招聘"""

    BASE_URL = "https://www.zhaopin.com/sou"

    CITY_CODES = {
        "全国": "489", "北京": "530", "上海": "538", "广州": "738",
        "深圳": "765", "杭州": "653", "成都": "801", "武汉": "736",
        "南京": "635", "西安": "854", "长沙": "749", "苏州": "639",
        "重庆": "551", "天津": "531", "郑州": "719", "东莞": "769",
        "合肥": "591", "厦门": "682", "宁波": "654", "青岛": "703",
        "大连": "600", "济南": "702", "福州": "681", "无锡": "636",
        "佛山": "764", "沈阳": "599", "昆明": "831", "南宁": "811",
        "贵阳": "821", "海口": "813", "石家庄": "565", "太原": "577",
        "哈尔滨": "622", "长春": "613", "南昌": "697", "兰州": "854",
        "珠海": "768", "常州": "640", "温州": "660",
    }

    # 智联招聘 URL参数编码（基于API文档）
    # 学历 el: 不限=不传, 初中及以下=9, 高中=7, 中专/技校=12, 大专=5, 本科=4, 硕士=3, MBA=10, 博士=1
    EDU_CODES = {
        "学历不限": "", "初中及以下": "9", "中专/中技": "12", "高中": "7",
        "大专": "5", "本科": "4", "硕士": "3", "博士": "1",
    }
    # 经验 we: 不限=不传, 经验不限=-1, 一年以下=1001, 一到三年=0103, 三到五年=0305, 五到十年=0510, 十年以上=1099
    EXP_CODES = {
        "经验不限": "-1", "在校生": "1001", "应届生": "1001",
        "1年以内": "1001", "1-3年": "0103", "3-5年": "0305",
        "5-10年": "0510", "10年以上": "1099",
    }
    # 求职类型 et: 不限=不传, 全职=2, 兼职/临时=1, 实习=4, 校园=5
    JOB_TYPE_CODES = {
        "不限": "", "全职": "2", "兼职": "1", "实习": "4",
    }
    # 公司规模 cs: 不限=不传, 20人以下=1, 20-99=2, 100-299=3, 300-499=8, 500-999=4, 1000-9999=5, 10000以上=6
    SCALE_CODES = {
        "不限": "", "0-20人": "1", "20-99人": "2",
        "100-499人": "3", "500-999人": "4",
        "1000-9999人": "5", "10000人以上": "6",
    }

    def __init__(self):
        self.driver = None
        self.cookies: dict[str, str] = {}

    # ========== Cookie 持久化（JSON格式，同BOSS） ==========

    def _cookie_path(self) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "data", "cookies_zhaopin.json")

    def save_cookies(self):
        if self.cookies:
            os.makedirs(os.path.dirname(self._cookie_path()), exist_ok=True)
            with open(self._cookie_path(), "w", encoding="utf-8") as f:
                json.dump({"cookies": self.cookies, "saved_at": time.time()}, f)
            logger.info("智联Cookie已保存 (%d条)", len(self.cookies))

    def load_cookies(self) -> bool:
        path = self._cookie_path()
        # 迁移旧的pickle格式 → JSON格式
        old_path = os.path.join(os.path.dirname(path), "cookies_zhaopin.pkl")
        if not os.path.exists(path) and os.path.exists(old_path):
            try:
                import pickle
                with open(old_path, "rb") as f:
                    data = pickle.load(f)
                old_cookies = data.get("cookies", [])
                if old_cookies:
                    self.cookies = {c.get("name", ""): c.get("value", "")
                                    for c in old_cookies if c.get("name")}
                    self.save_cookies()
                    logger.info("已迁移旧Cookie: %d条 (pickle→json)", len(self.cookies))
            except Exception:
                pass
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.cookies = data.get("cookies", {})
            age_h = (time.time() - data.get("saved_at", 0)) / 3600
            if not self.cookies:
                return False
            if self._validate_cookies():
                logger.info("智联Cookie有效 (%d条, %.1f小时前)", len(self.cookies), age_h)
                return True
            else:
                logger.warning("智联Cookie已过期，删除")
                os.remove(path)
                self.cookies = {}
                return False
        except Exception:
            return False

    def _validate_cookies(self) -> bool:
        try:
            import requests as _r
            cookie_str = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Cookie": cookie_str,
            }
            resp = _r.get("https://www.zhaopin.com/sou/jl530/p1", headers=headers,
                         timeout=10, allow_redirects=True)
            return "passport" not in resp.url and "login" not in resp.url.lower()
        except Exception:
            return True

    def _ensure_browser(self, headless: bool = True) -> bool:
        if self.driver is not None:
            return True
        self.driver = _get_edge_driver(headless=headless, for_login=True)
        return self.driver is not None

    def _sync_cookies(self):
        if self.driver is None:
            return
        try:
            cookies_list = self.driver.get_cookies()
            for c in cookies_list:
                name, value = c.get("name", ""), c.get("value", "")
                if name:
                    self.cookies[name] = value
            self.save_cookies()
        except Exception as e:
            logger.warning("智联Cookie同步失败: %s", e)

    def _open_login(self) -> bool:
        if not self._ensure_browser(headless=False):
            return False
        try:
            self.driver.get("https://www.zhaopin.com/")
            time.sleep(2)
            self.driver.get("https://passport.zhaopin.com/login")
            return True
        except Exception as e:
            logger.warning("打开智联登录页失败: %s", e)
            return False

    def login(self) -> bool:
        if not self._ensure_browser(headless=False):
            return False
        try:
            self.driver.get("https://www.zhaopin.com/")
            time.sleep(2)
            if self.cookies:
                for name, value in self.cookies.items():
                    try:
                        self.driver.add_cookie({"name": name, "value": value, "domain": ".zhaopin.com"})
                    except Exception:
                        pass
                self.driver.get("https://www.zhaopin.com/sou/jl530/p1")
                time.sleep(2)
            cur = self.driver.current_url
            if "passport" not in cur and "login" not in cur.lower():
                self._sync_cookies()
                return True
            self.driver.get("https://passport.zhaopin.com/login")
            logger.info("请在浏览器窗口中完成智联招聘登录")
            print("\n" + "=" * 50)
            print("请在浏览器窗口中完成智联招聘登录")
            print("登录成功后按 Enter 继续...")
            print("=" * 50 + "\n")
            input()
            self.driver.get("https://www.zhaopin.com/sou/jl530/p1")
            time.sleep(3)
            self._sync_cookies()
            return len(self.cookies) >= 3
        except Exception as e:
            logger.warning("智联登录异常: %s", e)
            return False

    def ensure_login(self) -> bool:
        if self.load_cookies():
            return True
        return self.login()

    def close(self):
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
        # 确保 Edge 进程完全退出，释放 9222 端口给 DrissionPage
        self._kill_edge_processes()

    @staticmethod
    def _kill_edge_processes():
        """清理使用当前profile目录的Edge残留进程"""
        try:
            import subprocess
            profile_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "data", "edge_profile")
            profile_dir = os.path.abspath(profile_dir).replace("\\", "\\\\")
            result = subprocess.run(
                ['wmic', 'process', 'where', 'name="msedge.exe"', 'get', 'commandline,processid'],
                capture_output=True, text=True, timeout=5
            )
            for line in result.stdout.splitlines():
                if profile_dir in line:
                    parts = line.strip().rsplit(None, 1)
                    if parts:
                        pid = parts[-1]
                        if pid.isdigit():
                            subprocess.run(['taskkill', '/f', '/pid', pid],
                                          capture_output=True)
                            logger.info("已清理Edge残留进程 PID=%s", pid)
        except Exception:
            pass

    def search(self, config: SearchConfig) -> list[JobListing]:
        """Selenium搜索（持久化profile继承security clearance）"""
        if not self.cookies:
            if not self.ensure_login():
                return []

        jobs = []
        if not self._ensure_browser(headless=True):
            return jobs

        query = config.keywords or " ".join(get_job_titles(config.industry)[:3])
        city_code = self.CITY_CODES.get(config.region, "489")

        # 学历 el — 全选或包含"学历不限"时不传
        el_param = ""
        if config.education_levels and "学历不限" not in config.education_levels:
            codes = [self.EDU_CODES.get(l, "") for l in config.education_levels]
            codes = [c for c in codes if c]
            el_param = codes[0] if codes else ""
        # 经验 we — 全选或包含"经验不限"时不传
        we_param = ""
        if config.experience_levels and "经验不限" not in config.experience_levels:
            codes = [self.EXP_CODES.get(l, "") for l in config.experience_levels]
            codes = [c for c in codes if c]
            we_param = codes[0] if codes else ""
        # 求职类型 et
        et_param = ""
        if config.job_type and config.job_type != "不限":
            et_param = self.JOB_TYPE_CODES.get(config.job_type, "")
        # 公司性质 ct
        ct_param = ""
        if config.company_type and config.company_type != "不限":
            ct_param = COMPANY_TYPE_CODES.get(config.company_type, "")
        # 公司规模 cs
        cs_param = ""
        if config.company_scale and config.company_scale != "不限":
            cs_param = self.SCALE_CODES.get(config.company_scale, "")
        # 薪资范围 sl
        sl_param = ""
        if config.salary_min > 0 or config.salary_max > 0:
            smin = int(config.salary_min * 1000)
            smax = int(config.salary_max * 1000) if config.salary_max > 0 else 9999999
            sl_param = f"{smin},{smax}"

        try:
            # 先访问主页注入cookie（Selenium需要先在同域下才能add_cookie）
            self.driver.get("https://www.zhaopin.com/")
            time.sleep(2)
            for name, value in self.cookies.items():
                try:
                    self.driver.add_cookie({"name": name, "value": value, "domain": ".zhaopin.com"})
                except Exception:
                    pass
            logger.info("已注入智联登录Cookie (%d条)", len(self.cookies))

            for page in range(1, min(config.max_pages + 1, 6)):
                time.sleep(random.uniform(2, 4))
                query_params = [("kw", query)]
                if el_param:
                    query_params.append(("el", el_param))
                if we_param:
                    query_params.append(("we", we_param))
                if et_param:
                    query_params.append(("et", et_param))
                if ct_param:
                    query_params.append(("ct", ct_param))
                if cs_param:
                    query_params.append(("cs", cs_param))
                if sl_param:
                    query_params.append(("sl", sl_param))
                qs = "&".join(f"{quote(str(k))}={quote(str(v))}" for k, v in query_params)
                url = f"{self.BASE_URL}/jl{city_code}/p{page}?{qs}"
                logger.info("Selenium访问: %s", url)
                self.driver.get(url)
                # 等待客户端渲染：职位列表 或 空结果页
                try:
                    from selenium.webdriver.common.by import By
                    from selenium.webdriver.support.ui import WebDriverWait
                    from selenium.webdriver.support import expected_conditions as EC
                    WebDriverWait(self.driver, 10).until(
                        lambda d: (d.find_elements(By.CSS_SELECTOR, ".a-job-item") or
                                   d.find_elements(By.CSS_SELECTOR, ".page-empty") or
                                   d.find_elements(By.CSS_SELECTOR, ".joblist-box__item"))
                    )
                except Exception:
                    pass
                time.sleep(random.uniform(1, 2))
                self._scroll_page()

                # 检查是否被反爬拦截
                cur_url = self.driver.current_url
                if "passport" in cur_url or "login" in cur_url.lower():
                    logger.warning("Cookie失效，重定向到登录页: %s", cur_url[:100])
                    self.cookies = {}
                    break
                html = self.driver.page_source
                if "Security Verification" in html or ("captcha" in html.lower() and len(html) < 5000):
                    logger.warning("触发智联反爬验证码")
                    break

                page_jobs = self._parse_html(html, config)
                if page_jobs:
                    jobs.extend(page_jobs)
                    logger.info("智联第%d页抓取到%d条", page, len(page_jobs))
                else:
                    logger.info("智联第%d页无数据, URL=%s, HTML=%d字", page, cur_url[:100], len(html))
                    # 调试：保存HTML到文件以便分析页面结构
                    if page == 1:
                        dump_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                "data", "zhaopin_debug.html")
                        os.makedirs(os.path.dirname(dump_path), exist_ok=True)
                        with open(dump_path, "w", encoding="utf-8") as f:
                            f.write(html)
                        logger.info("  调试HTML已保存到: %s", dump_path)
                    for kw in ["joblist", "positionlist", "jobinfo", "jobcard", "job-card",
                               "job-item", "jobitem", "resultlist", "search-result"]:
                        cnt = html.lower().count(kw.lower())
                        if cnt > 0:
                            logger.info("  含'%s' x %d", kw, cnt)
                    break
        except Exception as e:
            logger.warning("智联抓取异常: %s", e)
        finally:
            if self.driver:
                try:
                    self.driver.quit()
                except Exception:
                    pass
                self.driver = None
            self._kill_edge_processes()

        return jobs

    def _scroll_page(self):
        try:
            for i in range(3):
                self.driver.execute_script(f"window.scrollTo(0, {i * 500})")
                time.sleep(0.5)
        except Exception:
            pass

    def _parse_html(self, html: str, config: SearchConfig) -> list[JobListing]:
        """解析智联搜索页，优先从 __INITIAL_STATE__ JSON 提取，其次从 DOM 提取"""
        jobs = self._parse_initial_state(html, config)
        if jobs:
            return jobs
        return self._parse_dom_items(html, config)

    def _parse_initial_state(self, html: str, config: SearchConfig) -> list[JobListing]:
        """从 __INITIAL_STATE__ JSON 提取职位数据"""
        try:
            pos = html.find("__INITIAL_STATE__=")
            if pos == -1:
                return []
            start = html.find("{", pos)
            if start == -1:
                return []
            depth = 0
            end = start
            for i in range(start, len(html)):
                if html[i] == "{":
                    depth += 1
                elif html[i] == "}":
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
            data = json.loads(html[start:end])
            position_list = data.get("positionList") or []
            if not position_list:
                return []

            jobs = []
            for item in position_list:
                try:
                    title = str(item.get("name") or item.get("title") or item.get("jobName") or "")
                    if not title or len(title) < 2:
                        continue
                    company = str(item.get("companyName") or item.get("company") or "未知")
                    salary_text = str(item.get("salary") or item.get("salary60") or item.get("salaryDisplay") or "面议")
                    salary_min, salary_max = _parse_zhaopin_salary(salary_text)

                    # 经验/学历 — 可能是中文文本，也可能是编码
                    exp_str = str(item.get("workingExp") or item.get("workExp") or item.get("experience") or "")
                    edu_str = str(item.get("educationLevel") or item.get("education") or item.get("eduLevel") or "")
                    experience = _extract_zhaopin_exp(exp_str) if exp_str else "经验不限"
                    education = _extract_zhaopin_edu(edu_str) if edu_str else "学历不限"
                    # 如果字段是编码而非文本，从 item 的 display 字段取
                    if experience and experience not in ["经验不限", "应届生", "1年以内", "1-3年", "3-5年", "5-10年", "10年以上"]:
                        for key in ["workingExpDisplay", "workingExpName", "workExpName"]:
                            if key in item:
                                experience = _extract_zhaopin_exp(str(item[key]))
                                break
                    if education and education not in ["学历不限", "初中及以下", "中专/中技", "高中", "大专", "本科", "硕士", "博士"]:
                        for key in ["educationLevelDisplay", "educationName", "eduLevelName"]:
                            if key in item:
                                education = _extract_zhaopin_edu(str(item[key]))
                                break

                    job_type_raw = str(item.get("jobType") or item.get("employType") or item.get("jobTypeName") or "")
                    job_type = _normalize_zhaopin_job_type(job_type_raw) if job_type_raw else (config.job_type if config.job_type and config.job_type != "不限" else "全职")

                    jobs.append(JobListing(
                        title=title, company=company, location=config.region,
                        salary_min=salary_min, salary_max=salary_max,
                        experience=experience, education=education,
                        company_scale=str(item.get("companySize") or ""),
                        industry=config.industry, source="智联招聘",
                        job_type=job_type,
                    ))
                except Exception:
                    continue
            return jobs
        except Exception as e:
            logger.warning("解析__INITIAL_STATE__失败: %s", e)
            return []

    def _parse_dom_items(self, html: str, config: SearchConfig) -> list[JobListing]:
        """从渲染后的 DOM 提取职位数据（降级方案）"""
        jobs = []
        soup = BeautifulSoup(html, "lxml")
        # 智联当前使用 a-job-item class
        items = soup.select(".a-job-item")
        if not items:
            items = soup.select("[class*='joblist-box__item']")
        if not items:
            items = soup.select("[class*='positionlist']")

        for item in items:
            try:
                title_el = (item.select_one(".a-job-item__name") or
                           item.select_one(".jobinfo__name") or
                           item.select_one("[class*='jobName']") or
                           item.select_one("a[href*='/job/']"))
                if not title_el:
                    continue
                title = title_el.get_text(strip=True)
                if not title or len(title) < 2:
                    continue

                company_el = (item.select_one(".a-job-item__company-name") or
                             item.select_one(".companyinfo__name") or
                             item.select_one("[class*='companyName']"))
                company = company_el.get_text(strip=True) if company_el else "未知"

                salary_el = (item.select_one(".a-job-item__salary") or
                            item.select_one(".jobinfo__salary") or
                            item.select_one("[class*='salary']"))
                salary_text = salary_el.get_text(strip=True) if salary_el else "面议"

                info_els = item.select(".a-job-item__description li")
                info_text = " ".join(el.get_text(strip=True) for el in info_els)
                if not info_text:
                    info_text = item.get_text(separator=" ", strip=True)

                salary_min, salary_max = _parse_zhaopin_salary(salary_text)
                experience = _extract_zhaopin_exp(info_text)
                education = _extract_zhaopin_edu(info_text)

                jobs.append(JobListing(
                    title=title, company=company, location=config.region,
                    salary_min=salary_min, salary_max=salary_max,
                    experience=experience, education=education,
                    company_scale="",
                    industry=config.industry, source="智联招聘",
                    job_type=config.job_type,
                ))
            except Exception:
                continue
        return jobs


def _parse_zhaopin_salary(text: str) -> tuple:
    """解析智联薪资: '6000-10000元' / '8千-1.2万' / '面议'"""
    text = text.replace(" ", "").replace("元", "").strip()
    try:
        if "-" in text:
            parts = text.split("-")
            low = _to_k(parts[0])
            high = _to_k(parts[1])
            return low, high
    except (ValueError, IndexError):
        pass
    return 0, 0


def _to_k(s: str) -> float:
    """转为月薪K: '6000' -> 6.0, '8千' -> 8.0, '1.2万' -> 12.0"""
    s = s.strip()
    if "万" in s:
        return float(s.replace("万", "")) * 10
    if "千" in s:
        return float(s.replace("千", ""))
    val = float(s)
    return val / 1000 if val > 100 else val


def _normalize_zhaopin_job_type(val) -> str:
    """智联职位类型映射到中文"""
    if not val:
        return ""
    s = str(val).strip()
    jt_map = {"全职": "全职", "实习": "实习", "兼职": "兼职", "校招": "校招",
              "2": "全职", "1": "兼职", "4": "实习", "5": "校招",
              "校园": "校招", "临时": "兼职", "合同": "全职"}
    return jt_map.get(s, s if len(s) <= 4 else "")


def _extract_zhaopin_exp(text: str) -> str:
    for level in EXPERIENCE_LEVELS:
        if level in text:
            return level
        stripped = level.replace("年", "")
        if stripped and stripped in text:
            return level
    if "经验不限" in text or "不限" in text:
        return "经验不限"
    for keyword, level in [("应届", "应届生"), ("1年", "1-3年"), ("1-3", "1-3年"),
                            ("3年", "3-5年"), ("3-5", "3-5年"),
                            ("5年", "5-10年"), ("5-10", "5-10年"),
                            ("10年", "10年以上"), ("十年", "10年以上"),
                            ("1以内", "应届生"), ("无经验", "应届生"),
                            ("在校", "应届生")]:
        if keyword in text:
            return level
    return "经验不限"


def _extract_zhaopin_edu(text: str) -> str:
    for level in EDUCATION_LEVELS:
        if level in text:
            return level
    if "研究生" in text or "硕士" in text:
        return "硕士"
    if "专科" in text or "大专" in text:
        return "大专"
    if "博士" in text:
        return "博士"
    if "本科" in text:
        return "本科"
    if "学历不限" in text or "不限" in text:
        return "学历不限"
    return "学历不限"


# ============ 校准数据引擎 ============

class MockDataGenerator:
    """基于行业薪资调查报告的校准模拟数据生成器"""

    def generate(self, config: SearchConfig, count: int = 200) -> list[JobListing]:
        jobs = []
        industry = config.industry
        region = config.region
        city_mult = CITY_SALARY_MULTIPLIER.get(region, 0.88)
        titles = get_job_titles(industry) if not config.keywords else [config.keywords]
        companies = get_company_names(industry)
        exp_levels_raw = list(config.experience_levels) if config.experience_levels else []
        exp_levels = EXPERIENCE_LEVELS if (not exp_levels_raw or "经验不限" in exp_levels_raw) else exp_levels_raw
        edu_levels_raw = list(config.education_levels) if config.education_levels else []
        edu_levels = EDUCATION_LEVELS if (not edu_levels_raw or "学历不限" in edu_levels_raw) else edu_levels_raw
        # 求职类型：有筛选用筛选值，否则随机分配
        job_types_pool = ["全职", "全职", "全职", "实习", "校招", "兼职"]  # 全职权重高
        tier_label_scale = [
            ("头部企业", "10000人以上"),
            ("中大型企业", "1000-9999人"),
            ("成长型企业", "100-499人"),
            ("初创/小型", "0-20人"),
        ]
        tier_labels = [t[0] for t in tier_label_scale]
        tier_weights = [0.15, 0.35, 0.30, 0.20]

        for _ in range(count):
            title = random.choice(titles)
            company = random.choice(companies)
            exp = random.choice(exp_levels)
            edu = random.choice(edu_levels)
            tier_label = random.choices(tier_labels, weights=tier_weights)[0]
            tier_mult = COMPANY_TIERS.get(tier_label, 1.0)
            exp_mult = EXPERIENCE_MULTIPLIER.get(exp, 1.0)
            edu_mult = EDUCATION_MULTIPLIER.get(edu, 1.0)
            scale_label = dict(tier_label_scale).get(tier_label, "")

            p25, p50, p75 = get_salary_range(industry, title)
            center = p50 * city_mult * exp_mult * edu_mult * tier_mult
            spread = (p75 - p25) / 2 * city_mult
            avg_salary = random.gauss(center, spread)
            avg_salary = max(3, min(120, avg_salary))

            low = round(avg_salary * random.uniform(0.78, 0.88), 1)
            high = round(avg_salary * random.uniform(1.12, 1.25), 1)

            job_type = config.job_type if config.job_type and config.job_type != "不限" else random.choice(job_types_pool)

            jobs.append(JobListing(
                title=title, company=company, location=region,
                salary_min=low, salary_max=high,
                experience=exp, education=edu,
                company_scale=scale_label,
                industry=industry, source="校准数据",
                job_type=job_type,
            ))

        logger.info("生成校准模拟数据 %d 条 (行业=%s, 城市=%s, 岗位数=%d)",
                    count, industry, region, len(titles))
        return jobs


# ============ 统一入口 ============


def scrape_jobs(config: SearchConfig) -> list[JobListing]:
    """
    抓取入口：
    1. BOSS直聘 DrissionPage + API（需登录Cookie）
    2. 智联招聘 Selenium 真实抓取（需登录Cookie）
    3. 校准数据降级补充（可选）
    """
    all_jobs = []
    platforms = set(config.platforms)
    logger.info("=" * 40)
    logger.info("抓取平台: %s, 校准数据兜底: %s", platforms, config.use_mock)

    # BOSS直聘 API抓取
    if "boss" in platforms:
        logger.info("BOSS直聘API抓取...")
        try:
            from boss_scraper import BossSpider
            boss = BossSpider()
            boss_jobs = boss.search(config)
            all_jobs.extend(boss_jobs)
            logger.info("BOSS直聘共抓取 %d 条", len(boss_jobs))
        except Exception as e:
            logger.warning("BOSS直聘抓取失败: %s", e)

    # 智联Selenium抓取
    if "zhaopin" in platforms:
        logger.info("智联招聘Selenium抓取...")
        try:
            zp = SeleniumZhaopinScraper()
            zp_jobs = zp.search(config)
            all_jobs.extend(zp_jobs)
            logger.info("智联共抓取 %d 条", len(zp_jobs))
        except Exception as e:
            logger.warning("智联Selenium抓取失败: %s", e)

    # 校准数据兜底（仅在启用且真实数据不足时）
    if config.use_mock and len(all_jobs) == 0:
        logger.info("真实数据为空，启用校准模拟数据...")
        try:
            mock_gen = MockDataGenerator()
            mock_jobs = mock_gen.generate(config, count=200)
            all_jobs.extend(mock_jobs)
            logger.info("生成校准模拟数据 %d 条", len(mock_jobs))
        except Exception as e:
            logger.warning("校准数据生成失败: %s", e)

    # 本地薪资二次筛选（对全部来源生效）
    if config.salary_min > 0 or config.salary_max > 0:
        before = len(all_jobs)
        all_jobs = [j for j in all_jobs
                    if _salary_in_range(j, config.salary_min, config.salary_max)]
        logger.info("薪资筛选: %d → %d 条 (%.0f–%.0fK)", before, len(all_jobs),
                    config.salary_min, config.salary_max)

    logger.info("最终数据总量: %d 条", len(all_jobs))
    logger.info("=" * 40)
    return all_jobs
