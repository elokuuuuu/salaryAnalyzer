"""招聘数据抓取模块 — 智联招聘 Selenium + 校准数据降级"""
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
    EDUCATION_LEVELS, COMPANY_TIERS,
    get_company_names, get_job_titles, get_salary_range,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


# ============ Edge WebDriver 工厂 ============

def _get_edge_driver(headless: bool = True, for_login: bool = False):
    """创建Edge Selenium WebDriver实例"""
    try:
        from selenium import webdriver
        from selenium.webdriver.edge.service import Service
        from selenium.webdriver.edge.options import Options
    except ImportError:
        raise ImportError("请安装 selenium: pip install selenium")

    options = Options()

    if for_login:
        user_data = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "data", "edge_profile")
        options.add_argument(f"--user-data-dir={user_data}")
        options.add_argument("--profile-directory=Default")
        options.add_argument("--start-maximized")
        options.add_argument("--disable-gpu")
    else:
        options.add_argument("--headless")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1920,1080")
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
        if not for_login:
            driver.execute_cdp_cmd(
                "Page.addScriptToEvaluateOnNewDocument",
                {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"}
            )
        return driver
    except Exception as e:
        logger.warning("Edge WebDriver初始化失败: %s", e)
        return None


# ============ 登录流程 ============

class LoginSession:
    """智联招聘登录会话"""

    def __init__(self):
        self.driver = None

    def start(self) -> bool:
        logger.info("启动智联招聘登录窗口...")
        self.driver = _get_edge_driver(headless=False, for_login=True)
        if self.driver is None:
            return False
        try:
            self.driver.get("https://sou.zhaopin.com/")
            time.sleep(2)
            self.driver.get("https://passport.zhaopin.com/login")
            return True
        except Exception as e:
            logger.warning("打开登录页失败: %s", e)
            return False

    def check_done(self) -> bool:
        if self.driver is None:
            return False
        try:
            self.driver.get("https://sou.zhaopin.com/")
            time.sleep(2)
            cur = self.driver.current_url
            return "passport" not in cur and "login" not in cur.lower()
        except Exception:
            return False

    def save_and_close(self) -> bool:
        import cookies
        if self.driver is None:
            return False
        try:
            ok = self.check_done()
            if ok:
                cookies.save(self.driver, "zhaopin")
                logger.info("智联登录成功，Cookie已保存")
            else:
                logger.warning("智联登录未成功")
            return ok
        finally:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None


_login_session: LoginSession | None = None


def start_login(site: str = "zhaopin") -> bool:
    global _login_session
    _login_session = LoginSession()
    return _login_session.start()


def finish_login() -> bool:
    global _login_session
    if _login_session is None:
        return False
    result = _login_session.save_and_close()
    _login_session = None
    return result


def cancel_login():
    global _login_session
    if _login_session and _login_session.driver:
        try:
            _login_session.driver.quit()
        except Exception:
            pass
    _login_session = None


# ============ 智联招聘 Selenium 抓取器 ============

class SeleniumZhaopinScraper:
    """使用Edge浏览器抓取智联招聘"""

    BASE_URL = "https://sou.zhaopin.com"

    CITY_CODES = {
        "全国": "0", "北京": "530", "上海": "538", "广州": "763",
        "深圳": "765", "杭州": "653", "成都": "801", "武汉": "736",
        "南京": "635", "西安": "854", "长沙": "749", "苏州": "639",
        "重庆": "551", "天津": "533", "郑州": "559", "东莞": "769",
        "合肥": "591", "厦门": "682", "宁波": "658", "青岛": "590",
        "大连": "600", "济南": "598", "福州": "681", "无锡": "642",
        "佛山": "764", "沈阳": "599", "昆明": "831", "南宁": "811",
        "贵阳": "821", "海口": "813", "石家庄": "565", "太原": "577",
        "哈尔滨": "589", "长春": "613", "南昌": "697", "兰州": "854",
        "珠海": "768", "常州": "640", "温州": "660",
    }

    # 智联招聘经验/学历URL参数编码
    EXP_CODES = {
        "经验不限": "", "应届生": "1", "1-3年": "3",
        "3-5年": "4", "5-10年": "5", "10年以上": "6",
    }
    EDU_CODES = {
        "学历不限": "", "大专": "3", "本科": "4", "硕士": "5", "博士": "6",
    }

    def __init__(self):
        self.driver = None

    def search(self, config: SearchConfig) -> list[JobListing]:
        jobs = []
        self.driver = _get_edge_driver(headless=True)
        if self.driver is None:
            return jobs

        query = config.keywords or " ".join(get_job_titles(config.industry)[:3])
        city_code = self.CITY_CODES.get(config.region, "0")

        # 计算经验/学历URL参数（多选时取第一个）
        el_param = ""
        if config.experience_levels:
            codes = [self.EXP_CODES.get(l, "") for l in config.experience_levels]
            codes = [c for c in codes if c]
            el_param = codes[0] if codes else ""
        xl_param = ""
        if config.education_levels:
            codes = [self.EDU_CODES.get(l, "") for l in config.education_levels]
            codes = [c for c in codes if c]
            xl_param = codes[0] if codes else ""

        try:
            import cookies
            self.driver.get("https://www.zhaopin.com/")
            time.sleep(2)
            has_cookies = cookies.inject(self.driver, "zhaopin")
            if has_cookies:
                logger.info("已注入智联登录Cookie")

            for page in range(1, min(config.max_pages + 1, 6)):
                params = [("jl", city_code), ("kw", query), ("p", str(page))]
                if el_param:
                    params.append(("el", el_param))
                if xl_param:
                    params.append(("xl", xl_param))
                url = self.BASE_URL + "/?" + "&".join(
                    f"{quote(str(k))}={quote(str(v))}" for k, v in params)
                logger.info("Selenium访问: %s", url)
                self.driver.get(url)
                time.sleep(random.uniform(3, 5))
                self._scroll_page()

                page_jobs = self._parse_dom(config)
                if page_jobs:
                    jobs.extend(page_jobs)
                    logger.info("智联第%d页(Selenium)抓取到%d条", page, len(page_jobs))
                else:
                    # 调试：检查页面状态
                    cur_url = self.driver.current_url
                    html = self.driver.page_source
                    logger.info("智联第%d页无数据, URL=%s, HTML=%d字", page, cur_url[:100], len(html))
                    for kw in ["安全验证", "verify", "captcha", "passport", "login",
                                "joblist", "positionlist", "jobinfo"]:
                        cnt = html.lower().count(kw.lower())
                        if cnt > 0:
                            logger.info("  含'%s' x %d", kw, cnt)
                    break
        except Exception as e:
            logger.warning("Selenium抓取智联异常: %s", e)
        finally:
            if self.driver:
                try:
                    self.driver.quit()
                except Exception:
                    pass

        return jobs

    def _scroll_page(self):
        try:
            for i in range(3):
                self.driver.execute_script(f"window.scrollTo(0, {i * 500})")
                time.sleep(0.5)
        except Exception:
            pass

    def _parse_dom(self, config: SearchConfig) -> list[JobListing]:
        jobs = []
        try:
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC
        except ImportError:
            return jobs

        try:
            WebDriverWait(self.driver, 8).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".joblist-box__item, .jobinfo"))
            )
        except Exception:
            pass

        html = self.driver.page_source
        soup = BeautifulSoup(html, "lxml")

        items = soup.select(".joblist-box__item")
        if not items:
            items = soup.select(".positionlist__list")

        for item in items:
            try:
                title_el = item.select_one(".jobinfo__name")
                if not title_el:
                    continue
                title = title_el.get_text(strip=True)
                if not title or len(title) < 2:
                    continue

                company_el = item.select_one(".companyinfo__name")
                company = company_el.get_text(strip=True) if company_el else "未知"

                salary_el = item.select_one(".jobinfo__salary")
                salary_text = salary_el.get_text(strip=True) if salary_el else "面议"

                info_items = item.select(".jobinfo__other-info-item")
                info_text = " ".join(el.get_text(strip=True) for el in info_items)

                salary_min, salary_max = _parse_zhaopin_salary(salary_text)
                experience = _extract_zhaopin_exp(info_text)
                education = _extract_zhaopin_edu(info_text)

                jobs.append(JobListing(
                    title=title, company=company, location=config.region,
                    salary_min=salary_min, salary_max=salary_max,
                    experience=experience, education=education,
                    company_scale="",
                    industry=config.industry, source="zhaopin",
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
        exp_levels = list(config.experience_levels) if config.experience_levels else EXPERIENCE_LEVELS
        edu_levels = list(config.education_levels) if config.education_levels else EDUCATION_LEVELS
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

            jobs.append(JobListing(
                title=title, company=company, location=region,
                salary_min=low, salary_max=high,
                experience=exp, education=edu,
                company_scale=scale_label,
                industry=industry, source="calibrated",
                job_type=config.job_type,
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
