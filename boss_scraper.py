"""BOSS直聘抓取模块 — DrissionPage + raw socket API"""
import logging
import os
import socket
import ssl
import time
import json
import random
import threading
from urllib.parse import quote

from models import JobListing, SearchConfig
from config import (
    EXPERIENCE_LEVELS, EDUCATION_LEVELS,
    get_job_titles, get_company_names,
)

logger = logging.getLogger(__name__)

# BOSS直聘城市编码
CITY_CODES = {
    "全国": "100010000", "北京": "101010100", "上海": "101020100",
    "广州": "101280100", "深圳": "101280600", "杭州": "101210100",
    "成都": "101270100", "武汉": "101200100", "南京": "101190100",
    "西安": "101110100", "长沙": "101250100", "苏州": "101190400",
    "重庆": "101040100", "天津": "101030100", "郑州": "101180100",
    "东莞": "101281600", "合肥": "101220100", "厦门": "101230200",
    "宁波": "101210400", "青岛": "101120200", "大连": "101070200",
    "济南": "101120100", "福州": "101230100", "无锡": "101190200",
    "佛山": "101280800", "沈阳": "101070100", "昆明": "101290100",
    "南宁": "101300100", "贵阳": "101260100", "海口": "101310100",
    "石家庄": "101090100", "太原": "101100100", "哈尔滨": "101050100",
    "长春": "101060100", "南昌": "101240100", "兰州": "101160100",
    "珠海": "101280700", "常州": "101191100", "温州": "101210700",
}

EDGE_PATH = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'

# BOSS直聘经验/学历参数编码
BOSS_EXP_CODES = {
    "经验不限": "101", "在校生": "108", "应届生": "102",
    "1年以内": "103", "1-3年": "104", "3-5年": "105",
    "5-10年": "106", "10年以上": "107",
}
BOSS_DEGREE_CODES = {
    "学历不限": "", "初中及以下": "209", "中专/中技": "208",
    "高中": "206", "大专": "202", "本科": "204", "硕士": "205", "博士": "203",
}
BOSS_SCALE_CODES = {
    "不限": "", "0-20人": "301", "20-99人": "302",
    "100-499人": "303", "500-999人": "304",
    "1000-9999人": "305", "10000人以上": "306",
}
BOSS_JOBTYPE_CODES = {
    "不限": "", "全职": "1901", "实习": "1902", "兼职": "1903",
}


class BossSpider:
    """BOSS直聘抓取器 — DrissionPage维护Cookie + raw socket调API"""

    def __init__(self):
        self.page = None
        self.cookies = {}
        self._lock = threading.Lock()

    def _ensure_browser(self, headless: bool = False):
        """启动或获取DrissionPage浏览器实例"""
        if self.page is not None:
            return True
        try:
            from DrissionPage import ChromiumPage, ChromiumOptions
            co = ChromiumOptions()
            co.set_browser_path(EDGE_PATH)
            co.set_argument('--no-sandbox')
            if headless:
                co.set_argument('--headless')
            co.set_argument('--window-size', '1920,1080')
            self.page = ChromiumPage(co)
            self.page.run_cdp('Page.addScriptToEvaluateOnNewDocument', source='''
                Object.defineProperty(navigator, 'deviceMemory', {value: 8});
                Object.defineProperty(navigator, 'hardwareConcurrency', {value: 8});
            ''')
            return True
        except Exception as e:
            logger.warning("DrissionPage启动失败: %s", e)
            return False

    def is_logged_in(self) -> bool:
        return os.path.exists(self._cookie_path())

    def _cookie_path(self) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "data", "cookies_boss.json")

    def save_cookies(self):
        if self.cookies:
            os.makedirs(os.path.dirname(self._cookie_path()), exist_ok=True)
            with open(self._cookie_path(), "w") as f:
                json.dump({"cookies": self.cookies, "saved_at": time.time()}, f)
            logger.info("BOSS Cookie已保存 (%d条)", len(self.cookies))

    def load_cookies(self) -> bool:
        """加载Cookie并验证是否有效"""
        path = self._cookie_path()
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r") as f:
                data = json.load(f)
            self.cookies = data.get("cookies", {})
            age_h = (time.time() - data.get("saved_at", 0)) / 3600
            if not self.cookies:
                return False
            # 快速验证：试调一次API
            result = self._api_call("Java", "100010000", 1)
            if result and result.get("code") == 0:
                logger.info("BOSS Cookie有效 (%d条, %.1f小时前)", len(self.cookies), age_h)
                return True
            else:
                logger.warning("BOSS Cookie已过期，删除")
                os.remove(path)
                self.cookies = {}
                return False
        except Exception:
            return False

    def _sync_cookies(self):
        """从DrissionPage同步Cookie到内存"""
        cookies_list = self.page.cookies()
        for c in cookies_list:
            name, value = c.get('name', ''), c.get('value', '')
            self.cookies[name] = value
        self.save_cookies()

    def login(self) -> bool:
        """打开浏览器弹窗登录BOSS直聘"""
        if not self._ensure_browser():
            return False
        try:
            start_url = 'https://www.zhipin.com/web/geek/jobs?city=101010100&query=Java'
            self.page.get(start_url)
            time.sleep(3)
            cur = self.page.url
            if 'passport' in cur or 'web/user' in cur:
                logger.info("请在浏览器窗口中完成BOSS直聘登录")
                print("\n" + "=" * 50)
                print("请在浏览器窗口中完成BOSS直聘登录（手机号+验证码）")
                print("登录成功后按 Enter 继续...")
                print("=" * 50 + "\n")
                input()
                self.page.get(start_url)
                time.sleep(3)
            self._sync_cookies()
            if len(self.cookies) >= 3:
                self.start_heartbeat()
                return True
            return False
        except Exception as e:
            logger.warning("登录异常: %s", e)
            return False

    def ensure_login(self) -> bool:
        """确保已登录：先加载保存的Cookie，如无则弹窗登录"""
        if self.load_cookies():
            # 不启动浏览器，直接用保存的Cookie调API（Cookie约1小时有效）
            return True
        return self.login()

    def search(self, config: SearchConfig) -> list[JobListing]:
        """通过raw socket POST API搜索岗位"""
        if not self.cookies:
            if not self.ensure_login():
                return []

        jobs = []
        query = config.keywords or " ".join(get_job_titles(config.industry)[:2])
        city_code = CITY_CODES.get(config.region, "100010000")

        # 计算筛选API参数（多选时逗号拼接，全部选中时不传参）
        exp_code = ""
        if config.experience_levels and len(config.experience_levels) < len(EXPERIENCE_LEVELS):
            codes = [BOSS_EXP_CODES.get(l, "") for l in config.experience_levels]
            codes = [c for c in codes if c]
            exp_code = ",".join(codes) if codes else ""
        degree_code = ""
        if config.education_levels and len(config.education_levels) < len(EDUCATION_LEVELS):
            codes = [BOSS_DEGREE_CODES.get(l, "") for l in config.education_levels]
            codes = [c for c in codes if c]
            degree_code = ",".join(codes) if codes else ""
        job_type_code = ""
        if config.job_type:
            job_type_code = BOSS_JOBTYPE_CODES.get(config.job_type, "")
        scale_code = ""
        if config.company_scale:
            scale_code = BOSS_SCALE_CODES.get(config.company_scale, "")

        for page in range(1, min(config.max_pages + 1, 5)):
            time.sleep(random.uniform(2, 4))
            result = self._api_call(query, city_code, page, exp_code, degree_code,
                                    job_type_code, scale_code)
            if result is None:
                break
            if result.get("code") != 0:
                logger.info("BOSS API返回code=%s, msg=%s, full=%s",
                            result.get("code"), result.get("message", ""),
                            str(result)[:300])
                break

            job_list = result.get("zpData", {}).get("jobList", [])
            if not job_list:
                break

            for item in job_list:
                try:
                    title = item.get("jobName", "")
                    company = item.get("brandName", "") or "未知"
                    salary_desc = item.get("salaryDesc", "面议")
                    exp_desc = item.get("jobExperience", "")
                    edu_desc = item.get("jobDegree", "")

                    smin, smax = _parse_boss_salary(salary_desc)
                    exp = _map_boss_field(exp_desc, EXPERIENCE_LEVELS, "经验不限")
                    edu = _map_boss_field(edu_desc, EDUCATION_LEVELS, "学历不限")

                    scale_name = item.get("brandScaleName", "") or ""
                    jobs.append(JobListing(
                        title=title, company=company, location=config.region,
                        salary_min=smin, salary_max=smax,
                        experience=exp, education=edu,
                        company_scale=scale_name,
                        industry=config.industry, source="boss_zhipin",
                    ))
                except Exception:
                    continue

            logger.info("BOSS API第%d页: %d条", page, len(job_list))
            if len(job_list) < 20:
                break

        return jobs

    def _api_call(self, query: str, city: str, page: int,
                  experience: str = "", degree: str = "",
                  job_type: str = "", scale: str = "") -> dict | None:
        """用raw socket POST调用BOSS搜索API"""
        cookie_str = '; '.join(f'{k}={v}' for k, v in self.cookies.items())
        params = [('page', str(page)), ('pageSize', '30'), ('city', city),
                   ('query', query), ('scene', '1')]
        if experience:
            params.append(('experience', experience))
        if degree:
            params.append(('degree', degree))
        if job_type:
            params.append(('jobType', job_type))
        if scale:
            params.append(('scale', scale))
        body = '&'.join(f'{quote(str(k))}={quote(str(v))}'
                        for k, v in params)
        encoded_query = quote(query)
        host = 'www.zhipin.com'

        raw = (
            f'POST /wapi/zpgeek/search/joblist.json HTTP/1.1\r\n'
            f'Host: {host}\r\n'
            f'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36\r\n'
            f'Content-Type: application/x-www-form-urlencoded\r\n'
            f'Referer: https://www.zhipin.com/web/geek/jobs?city={city}&query={encoded_query}\r\n'
            f'Cookie: {cookie_str}\r\n'
            f'Content-Length: {len(body.encode())}\r\n'
            f'Connection: close\r\n'
            f'\r\n'
            f'{body}'
        )

        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(20)
            ctx = ssl.create_default_context()
            ssock = ctx.wrap_socket(sock, server_hostname=host)
            ssock.connect((host, 443))
            ssock.sendall(raw.encode())

            response = b''
            while True:
                try:
                    chunk = ssock.recv(4096)
                    if not chunk:
                        break
                    response += chunk
                except socket.timeout:
                    break

            header_end = response.find(b'\r\n\r\n')
            if header_end == -1:
                return None
            resp_body = response[header_end + 4:]
            return json.loads(resp_body.decode('utf-8', errors='replace'))
        except Exception as e:
            logger.warning("BOSS API请求异常: %s", e)
            return None
        finally:
            try:
                sock.close()
            except Exception:
                pass

    # ============ 心跳保活 ============

    def start_heartbeat(self, interval: int = 15, city: str = "101010100", query: str = "Java"):
        """后台心跳线程：定时滚动+点击岗位，保持Cookie有效"""
        start_url = f'https://www.zhipin.com/web/geek/jobs?city={city}&query={query}'
        self._heartbeat_stop = threading.Event()

        def _loop():
            logger.info("[心跳] 启动，每%ds执行一次拟人操作", interval)
            time.sleep(5)  # 等待页面稳定
            while not self._heartbeat_stop.is_set():
                try:
                    # 检查是否跳转首页
                    cur_url = self.page.url
                    if cur_url == "https://www.zhipin.com/":
                        logger.info("[心跳] 检测到首页跳转，重新加载列表页")
                        self.page.get(start_url)
                        time.sleep(3)
                        self._sync_cookies()
                        self._heartbeat_stop.wait(timeout=interval)
                        continue

                    # 随机滚动
                    if random.random() > 0.2:
                        for _ in range(3):
                            self.page.scroll.down(random.randint(10, 15))
                        time.sleep(1)

                    # 随机点击岗位（核心保活动作）
                    try:
                        job_list = self.page.ele('.rec-job-list', timeout=5)
                        if job_list:
                            jobs = job_list.eles('.job-card-box')
                            job = random.choice(jobs)
                            job_name = job.ele('.job-name', timeout=2)
                            if job_name:
                                job.click()
                                time.sleep(2)
                                self._sync_cookies()
                    except Exception as e:
                        logger.debug("[心跳] 点击异常: %s", e)

                except Exception as e:
                    logger.debug("[心跳] 异常: %s", e)

                self._heartbeat_stop.wait(timeout=interval)

        t = threading.Thread(target=_loop, daemon=True)
        t.start()

    def stop_heartbeat(self):
        if hasattr(self, '_heartbeat_stop'):
            self._heartbeat_stop.set()

    def close(self):
        self.stop_heartbeat()
        if self.page:
            try:
                self.page.quit()
            except Exception:
                pass
            self.page = None


# ============ GUI接口 ============

_boss_spider: BossSpider | None = None


def boss_login() -> bool:
    """GUI调用的BOSS登录入口"""
    global _boss_spider
    _boss_spider = BossSpider()
    if not _boss_spider._ensure_browser(headless=False):
        return False
    # 导航到搜索页触发登录
    _boss_spider.page.get('https://www.zhipin.com/web/geek/jobs?city=101010100&query=Java')
    time.sleep(2)
    return True


def boss_finish_login() -> bool:
    """GUI调用的登录完成确认"""
    global _boss_spider
    if _boss_spider is None:
        return False
    try:
        _boss_spider._sync_cookies()
        ok = len(_boss_spider.cookies) >= 3
        if ok:
            _boss_spider.save_cookies()
        _boss_spider.close()
        return ok
    except Exception:
        return False


def boss_cancel_login():
    global _boss_spider
    if _boss_spider:
        _boss_spider.close()
    _boss_spider = None


def boss_has_cookies() -> bool:
    return os.path.exists(
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "data", "cookies_boss.json"))


# ============ 工具函数 ============

def _parse_boss_salary(desc: str) -> tuple:
    """解析BOSS薪资: '17-30K' / '200-400元/天' / '面议'"""
    text = desc.replace(" ", "").split("·")[0]
    try:
        if "元/天" in text:
            # 日薪转月薪（按22天算）
            text = text.replace("元/天", "")
            if "-" in text:
                parts = text.split("-")
                return round(float(parts[0]) * 22 / 1000, 1), round(float(parts[1]) * 22 / 1000, 1)
            return round(float(text) * 22 / 1000, 1), round(float(text) * 22 / 1000, 1)
        if "-" in text and "K" in text.upper():
            parts = text.upper().replace("K", "").split("-")
            return float(parts[0]), float(parts[1])
        if "-" in text and "万" in text:
            parts = text.replace("万", "").split("-")
            return float(parts[0]) * 10, float(parts[1]) * 10
        if "-" in text:
            parts = text.split("-")
            a, b = float(parts[0]), float(parts[1])
            return (a / 1000, b / 1000) if a > 100 else (a, b)
    except Exception:
        pass
    return 0, 0


def _map_boss_field(desc: str, candidates: tuple, default: str) -> str:
    """将BOSS返回的经验/学历描述映射到标准值"""
    text = desc.strip()
    # 精确匹配
    for c in candidates:
        if c in text:
            return c
        stripped = c.replace("年", "")
        if stripped and stripped in text:
            return c
    if "不限" in text:
        return "经验不限"
    # 经验关键词兜底
    for keyword, level in [("应届", "应届生"), ("1年", "1-3年"), ("1-3", "1-3年"),
                            ("3年", "3-5年"), ("3-5", "3-5年"),
                            ("5年", "5-10年"), ("5-10", "5-10年"),
                            ("10年", "10年以上"), ("十年", "10年以上"),
                            ("1以内", "应届生"), ("无经验", "应届生"),
                            ("在校", "应届生")]:
        if keyword in text:
            return level
    if "不限" in text:
        return "学历不限"
    # 学历关键词兜底
    if "研究生" in text or "硕士" in text:
        return "硕士"
    if "专科" in text or "大专" in text:
        return "大专"
    if "博士" in text:
        return "博士"
    if "本科" in text:
        return "本科"
    return default
