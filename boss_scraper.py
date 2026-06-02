"""BOSS直聘抓取模块 — DrissionPage + requests API"""
import logging
import os
import time
import json
import random
import threading
from urllib.parse import quote

import requests

from models import JobListing, SearchConfig
from config import (
    EXPERIENCE_LEVELS, EDUCATION_LEVELS,
    get_job_titles,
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
    "高中": "206", "大专": "202", "本科": "203", "硕士": "204", "博士": "205",
}
BOSS_SCALE_CODES = {
    "不限": "", "0-20人": "301", "20-99人": "302",
    "100-499人": "303", "500-999人": "304",
    "1000-9999人": "305", "10000人以上": "306",
}
BOSS_JOBTYPE_CODES = {
    "不限": "", "全职": "1901", "实习": "1902", "兼职": "1903",
}
BOSS_SALARY_CODES = {
    "不限": "", "3K以下": "402", "3-5K": "403", "5-10K": "404",
    "10-20K": "405", "20-50K": "406", "50K以上": "407",
}
BOSS_STAGE_CODES = {
    "不限": "", "未融资": "801", "天使轮": "802", "A轮": "803",
    "B轮": "804", "C轮": "805", "D轮及以上": "806",
    "已上市": "807", "不需要融资": "808",
}
# BOSS行业编码: app行业名 → BOSS行业code
BOSS_INDUSTRY_CODES = {
    "互联网/IT": "100000", "金融": "100200", "房地产/建筑": "100700",
    "教育培训": "100300", "医疗健康": "100400",
    "制造业": "100900", "消费品/零售": "101000",
    "能源/环保": "101200", "物流/运输": "100500",
    "文化/传媒": "100100", "汽车": "100800",
    "电子/半导体": "101400", "制药/生物工程": "100400",
    "专业服务(咨询/法律)": "100600",
}


def _load_city_codes() -> dict:
    """从api/site.json.txt加载完整城市编码映射"""
    import json as _json
    site_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "api", "site.json.txt")
    codes = {}
    try:
        with open(site_path, "r", encoding="utf-8") as f:
            data = _json.load(f)
        for province in data.get("zpData", {}).get("siteList", []):
            for city in province.get("subLevelModelList", []):
                name = city.get("name", "")
                code = str(city.get("code", ""))
                if name and code:
                    codes[name] = code
        # 补充hotCitySites中的城市（可能覆盖subLevel）
        hot = data.get("zpData", {}).get("hotCitySites", [])
        for city in hot:
            name = city.get("name", "")
            code = str(city.get("code", ""))
            if name and code:
                codes[name] = code
        # 补充otherCitySites
        other = data.get("zpData", {}).get("otherCitySites", [])
        for city in other:
            name = city.get("name", "")
            code = str(city.get("code", ""))
            if name and code:
                codes[name] = code
        logger.info("已加载%d个城市编码", len(codes))
    except Exception as e:
        logger.warning("加载城市编码失败: %s", e)
    return codes


def _load_industry_codes() -> dict:
    """从api/industry.txt加载BOSS行业编码 (行业名→code)"""
    import json as _json
    ind_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "api", "industry.txt")
    codes = {}
    try:
        with open(ind_path, "r", encoding="utf-8") as f:
            data = _json.load(f)
        for cat in data.get("zpData", []):
            name = cat.get("name", "")
            code = str(cat.get("code", ""))
            if name and code:
                codes[name] = code
            for sub in cat.get("subLevelModelList", []):
                sname = sub.get("name", "")
                scode = str(sub.get("code", ""))
                if sname and scode:
                    codes[sname] = scode
        logger.info("已加载%d个行业编码", len(codes))
    except Exception as e:
        logger.warning("加载行业编码失败: %s", e)
    return codes


# 模块加载时初始化数据缓存
_CITY_CODES_FROM_FILE = {}
_INDUSTRY_CODES_FROM_FILE = {}
_POSITION_CODES_FROM_FILE = {}


def _init_data():
    global _CITY_CODES_FROM_FILE, _INDUSTRY_CODES_FROM_FILE, _POSITION_CODES_FROM_FILE
    _CITY_CODES_FROM_FILE = _load_city_codes()
    _INDUSTRY_CODES_FROM_FILE = _load_industry_codes()
    _POSITION_CODES_FROM_FILE = _load_position_codes()
    _load_position_hierarchy()
    _load_industry_hierarchy()


def _load_position_codes() -> dict:
    """从api/cityForPosition.json.txt加载岗位编码 (岗位名→code)"""
    import json as _json
    pos_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "api", "cityForPosition.json.txt")
    codes = {}
    try:
        with open(pos_path, "r", encoding="utf-8") as f:
            data = _json.load(f)
        for cat in data.get("zpData", {}).get("position", []):
            for sub in cat.get("subLevelModelList", []):
                for pos in sub.get("subLevelModelList", []):
                    name = pos.get("name", "")
                    code = str(pos.get("code", ""))
                    if name and code:
                        codes[name] = code
        logger.info("已加载%d个岗位编码", len(codes))
    except Exception as e:
        logger.warning("加载岗位编码失败: %s", e)
    return codes


def get_industry_hierarchy() -> list:
    """返回公司行业层级结构 [{'name': '互联网/AI', 'code': '100000',
       'subs': [{'name': '互联网', 'code': '100020'}, ...]}]"""
    return _INDUSTRY_HIERARCHY


_INDUSTRY_HIERARCHY = []


def _load_industry_hierarchy():
    """加载公司行业层级结构"""
    global _INDUSTRY_HIERARCHY
    import json as _json
    ind_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "api", "industry.txt")
    result = []
    try:
        with open(ind_path, "r", encoding="utf-8") as f:
            data = _json.load(f)
        for cat in data.get("zpData", []):
            entry = {"name": cat.get("name", ""), "code": str(cat.get("code", "")),
                     "subs": []}
            for sub in cat.get("subLevelModelList", []):
                entry["subs"].append({
                    "name": sub.get("name", ""),
                    "code": str(sub.get("code", "")),
                })
            if entry["subs"]:
                result.append(entry)
        logger.info("已加载公司行业层级: %d个分类", len(result))
    except Exception as e:
        logger.warning("加载公司行业层级失败: %s", e)
    _INDUSTRY_HIERARCHY = result


def get_position_hierarchy() -> list:
    """返回岗位层级结构 [{'name': '互联网/AI', 'code': '1010000',
       'subs': [{'name': '后端开发', 'code': '1000020',
         'positions': [{'name': 'Java', 'code': '100101'}, ...]}]}]
    """
    return _POSITION_HIERARCHY


def get_position_categories() -> list:
    """返回岗位顶层分类名列表"""
    return [c["name"] for c in _POSITION_HIERARCHY]


_POSITION_HIERARCHY = []


def _load_position_hierarchy():
    """加载岗位层级结构到_POSITION_HIERARCHY"""
    global _POSITION_HIERARCHY
    import json as _json
    pos_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "api", "cityForPosition.json.txt")
    result = []
    try:
        with open(pos_path, "r", encoding="utf-8") as f:
            data = _json.load(f)
        for cat in data.get("zpData", {}).get("position", []):
            entry = {"name": cat.get("name", ""), "code": str(cat.get("code", "")),
                     "subs": []}
            for sub in cat.get("subLevelModelList", []):
                sub_entry = {"name": sub.get("name", ""), "code": str(sub.get("code", "")),
                            "positions": []}
                for pos in sub.get("subLevelModelList", []):
                    sub_entry["positions"].append({
                        "name": pos.get("name", ""),
                        "code": str(pos.get("code", "")),
                    })
                if sub_entry["positions"]:
                    entry["subs"].append(sub_entry)
            if entry["subs"]:
                result.append(entry)
        logger.info("已加载岗位层级: %d个分类", len(result))
    except Exception as e:
        logger.warning("加载岗位层级失败: %s", e)
    _POSITION_HIERARCHY = result


def match_position_codes(keywords: str) -> str:
    """将搜索关键词匹配到BOSS岗位编码，返回逗号分隔的code字符串"""
    if not keywords or not _POSITION_CODES_FROM_FILE:
        return ""
    matched = []
    kw_lower = keywords.lower()
    for name, code in _POSITION_CODES_FROM_FILE.items():
        # 关键词包含岗位名 或 岗位名包含关键词
        if name.lower() in kw_lower or any(
            k.strip().lower() in name.lower()
            for k in keywords.replace(",", " ").replace("，", " ").replace("/", " ").split()
            if len(k.strip()) >= 2
        ):
            if code not in matched:
                matched.append(code)
    if matched:
        logger.info("关键词'%s'匹配到%d个岗位编码: %s", keywords, len(matched), ",".join(matched[:10]))
    return ",".join(matched[:20])  # 最多20个


def get_all_city_names() -> list:
    """返回所有已加载的城市名称列表（供GUI城市选择器使用）"""
    names = set(CITY_CODES.keys())
    if _CITY_CODES_FROM_FILE:
        names.update(_CITY_CODES_FROM_FILE.keys())
    # 按拼音排序，常用城市优先
    priority = {"全国": 0, "北京": 1, "上海": 2, "广州": 3, "深圳": 4,
                "杭州": 5, "成都": 6, "武汉": 7, "南京": 8, "西安": 9,
                "长沙": 10, "苏州": 11, "重庆": 12, "天津": 13}
    names = sorted(names, key=lambda n: (priority.get(n, 99), n))
    return names


# 城市名首字→拼音首字母映射（覆盖全国城市名首字）
_CITY_FIRST_CHAR_PINYIN = {
    "全": "Q", "北": "B", "上": "S", "广": "G", "深": "S", "杭": "H",
    "成": "C", "武": "W", "南": "N", "西": "X", "长": "C", "苏": "S",
    "重": "C", "天": "T", "郑": "Z", "东": "D", "合": "H", "厦": "X",
    "宁": "N", "青": "Q", "大": "D", "济": "J", "福": "F", "无": "W",
    "佛": "F", "沈": "S", "昆": "K", "贵": "G", "海": "H", "石": "S",
    "太": "T", "哈": "H", "南": "N", "兰": "L", "珠": "Z", "常": "C",
    "温": "W", "鞍": "A", "安": "A", "阿": "A", "包": "B", "保": "B",
    "宝": "B", "蚌": "B", "本": "B", "滨": "B", "亳": "B", "白": "B",
    "巴": "B", "百": "B", "毕": "B", "沧": "C", "潮": "C", "滁": "C",
    "赤": "C", "昌": "C", "郴": "C", "池": "C", "楚": "C", "崇": "C",
    "澄": "C", "大": "D", "丹": "D", "德": "D", "东": "D", "达": "D",
    "定": "D", "迪": "D", "儋": "D", "大": "D", "鄂": "E", "恩": "E",
    "抚": "F", "阜": "F", "防": "F", "桂": "G", "赣": "G", "广": "G",
    "甘": "G", "固": "G", "邯": "H", "衡": "H", "惠": "H", "湖": "H",
    "淮": "H", "呼": "H", "河": "H", "菏": "H", "黄": "H", "黑": "H",
    "鹤": "H", "葫": "H", "贺": "H", "怀": "H", "红": "H", "吉": "J",
    "嘉": "J", "江": "J", "金": "J", "荆": "J", "九": "J", "揭": "J",
    "锦": "J", "晋": "J", "佳": "J", "鸡": "J", "酒": "J", "焦": "J",
    "景": "J", "开": "K", "昆": "K", "克": "K", "喀": "K", "廊": "L",
    "连": "L", "临": "L", "柳": "L", "洛": "L", "泸": "L", "六": "L",
    "拉": "L", "辽": "L", "丽": "L", "娄": "L", "乐": "L", "凉": "L",
    "来": "L", "龙": "L", "茂": "M", "绵": "M", "马": "M", "梅": "M",
    "牡": "M", "眉": "M", "南": "N", "宁": "N", "那": "N", "怒": "N",
    "莆": "P", "萍": "P", "攀": "P", "普": "P", "平": "P", "濮": "P",
    "盘": "P", "齐": "Q", "泉": "Q", "清": "Q", "秦": "Q", "庆": "Q",
    "衢": "Q", "曲": "Q", "钦": "Q", "黔": "Q", "琼": "Q", "七": "Q",
    "潜": "Q", "日": "R", "三": "S", "汕": "S", "宿": "S", "绍": "S",
    "上": "S", "遂": "S", "韶": "S", "双": "S", "商": "S", "十": "S",
    "随": "S", "神": "S", "松": "S", "朔": "S", "石": "S", "山": "S",
    "唐": "T", "泰": "T", "台": "T", "通": "T", "铁": "T", "铜": "T",
    "塔": "T", "吐": "T", "图": "T", "天": "T", "屯": "T", "乌": "W",
    "潍": "W", "芜": "W", "威": "W", "渭": "W", "武": "W", "梧": "W",
    "文": "W", "万": "W", "五": "W", "吴": "W", "西": "X", "厦": "X",
    "咸": "X", "徐": "X", "襄": "X", "湘": "X", "邢": "X", "忻": "X",
    "新": "X", "许": "X", "信": "X", "锡": "X", "香": "X", "孝": "X",
    "仙": "X", "宣": "X", "银": "Y", "扬": "Y", "烟": "Y", "宜": "Y",
    "岳": "Y", "玉": "Y", "运": "Y", "延": "Y", "榆": "Y", "阳": "Y",
    "伊": "Y", "营": "Y", "雅": "Y", "云": "Y", "永": "Y", "益": "Y",
    "鹰": "Y", "郑": "Z", "珠": "Z", "中": "Z", "镇": "Z", "肇": "Z",
    "淄": "Z", "湛": "Z", "遵": "Z", "自": "Z", "资": "Z", "张": "Z",
    "昭": "Z", "漳": "Z", "株": "Z", "舟": "Z", "周": "Z", "驻": "Z",
    "枣": "Z", "张家界": "Z",
}


def get_city_pinyin_key(city_name: str) -> str:
    """获取城市名的拼音首字母，用于分组"""
    if not city_name:
        return "A"
    first = city_name[0]
    return _CITY_FIRST_CHAR_PINYIN.get(first, "A")


def get_salary_api_codes(min_k: float, max_k: float) -> str:
    """将用户薪资区间(min/max K)映射到BOSS API的salary参数codes"""
    if min_k <= 0 and max_k <= 0:
        return ""
    codes = []
    effective_max = max_k if max_k > 0 else float("inf")
    # BOSS薪资档位: 402=3K以下, 403=3-5K, 404=5-10K, 405=10-20K, 406=20-50K, 407=50K以上
    bands = [
        ("402", 0, 3),
        ("403", 3, 5),
        ("404", 5, 10),
        ("405", 10, 20),
        ("406", 20, 50),
        ("407", 50, float("inf")),
    ]
    for code, lo, hi in bands:
        if min_k < hi and effective_max > lo:
            codes.append(code)
    return ",".join(codes)


# 热门城市列表（用于城市选择器优先展示）
HOT_CITIES = ["全国", "北京", "上海", "广州", "深圳", "杭州", "成都",
              "武汉", "南京", "西安", "长沙", "苏州", "重庆", "天津"]


def get_city_code(city_name: str) -> str:
    """获取BOSS城市编码，优先从文件数据获取，fallback到硬编码"""
    if _CITY_CODES_FROM_FILE:
        code = _CITY_CODES_FROM_FILE.get(city_name, "")
        if code:
            return code
    return CITY_CODES.get(city_name, "100010000")


def get_industry_code(industry_name: str) -> str:
    """获取BOSS行业编码，优先映射表，fallback到industry文件"""
    code = BOSS_INDUSTRY_CODES.get(industry_name, "")
    if code:
        return code
    if _INDUSTRY_CODES_FROM_FILE:
        return _INDUSTRY_CODES_FROM_FILE.get(industry_name, "")
    return ""


class BossSpider:
    """BOSS直聘抓取器 — DrissionPage维护Cookie + raw socket调API"""

    def __init__(self):
        self.page = None
        self.cookies = {}
        self._lock = threading.Lock()

    # BOSS浏览器固定调试端口（避免每次auto_port产生不同端口）
    _BOSS_DEBUG_PORT = 9527

    def _ensure_browser(self, headless: bool = False):
        """启动或获取DrissionPage浏览器实例（固定端口+持久化profile）"""
        if self.page is not None:
            return True
        try:
            from DrissionPage import ChromiumPage, ChromiumOptions
            co = ChromiumOptions()
            co.set_browser_path(EDGE_PATH)
            if headless:
                co.set_argument('--headless')
            co.set_argument('--window-size', '1920,1080')
            co.set_argument('--log-level=3')          # 只显示严重错误
            co.set_argument('--disable-logging')       # 禁用Chrome日志
            co.set_argument('--silent-debugger-extension-api')
            # 持久化用户目录，保留BOSS登录状态
            import os as _os
            user_data = _os.path.join(_os.path.dirname(
                _os.path.abspath(__file__)), "data", "boss_edge_profile")
            _os.makedirs(user_data, exist_ok=True)
            co.set_user_data_path(user_data)
            # 固定调试端口，确保每次连接到同一个浏览器实例
            try:
                co.set_local_port(self._BOSS_DEBUG_PORT)
            except Exception:
                pass  # 端口已被占用则回退到auto
                co.auto_port()
            self.page = ChromiumPage(co)
            self.page.run_cdp('Page.addScriptToEvaluateOnNewDocument', source='''
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'deviceMemory', {value: 8});
                Object.defineProperty(navigator, 'hardwareConcurrency', {value: 8});
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh']});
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
        """加载Cookie并验证是否有效

        验证策略：
        - code=0 → 有效
        - code=1 或 message含"登录" → 确认过期，删除cookie文件
        - 网络错误 / code=3(限流) / 其他非auth错误 → 保留cookie，下次重试
        避免因网络抖动或限流误删有效cookie。
        """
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
            if result is None:
                # 网络错误 — 保留cookie，可能是临时问题
                logger.warning("BOSS Cookie验证网络失败，保留Cookie(%d条, %.1f小时前)",
                               len(self.cookies), age_h)
                return True  # 乐观假设有效
            code = result.get("code", -1)
            if code == 0:
                logger.info("BOSS Cookie有效 (%d条, %.1f小时前)", len(self.cookies), age_h)
                return True
            elif code == 1:
                # code=1 确认是登录过期
                logger.warning("BOSS Cookie已过期(code=1)，删除 (%d条, %.1f小时前)",
                               len(self.cookies), age_h)
                os.remove(path)
                self.cookies = {}
                return False
            else:
                msg = result.get("message", "")[:60]
                if code == 37:
                    # code=37 环境异常 — 弹窗让用户人机验证
                    logger.warning("BOSS环境异常(code=37)在Cookie验证时触发，弹窗等待用户操作...")
                    if self._handle_verify("100010000", "Java"):
                        logger.info("验证通过，Cookie已同步")
                        return True
                    else:
                        logger.warning("验证超时/失败，保留Cookie文件继续")
                        return True
                else:
                    # code=3(限流) 或其他非auth错误 — 不删除cookie
                    logger.warning("BOSS Cookie验证返回code=%s msg=%s，保留Cookie",
                                   code, msg)
                    return True  # 乐观假设有效
        except Exception as e:
            logger.warning("BOSS Cookie加载异常: %s，保留文件", e)
            return False

    def _sync_cookies(self):
        """从DrissionPage同步Cookie到内存"""
        cookies_list = self.page.cookies()
        for c in cookies_list:
            name, value = c.get('name', ''), c.get('value', '')
            self.cookies[name] = value
        self.save_cookies()

    def login(self) -> bool:
        """打开浏览器弹窗登录BOSS直聘（CLI用，含input等待）"""
        if not self._ensure_browser():
            return False
        try:
            start_url = 'https://www.zhipin.com/web/geek/jobs?city=101010100&query=Java'
            self.page.get(start_url)
            time.sleep(4)
            cur = self.page.url
            if 'passport' in cur or 'web/user' in cur or 'login' in cur:
                logger.info("请在浏览器窗口中完成BOSS直聘登录")
                print("\n" + "=" * 50)
                print("请在浏览器窗口中完成BOSS直聘登录（手机号+验证码）")
                print("登录成功后按 Enter 继续...")
                print("=" * 50 + "\n")
                input()
                self.page.get(start_url)
                time.sleep(3)
            else:
                logger.info("浏览器已有登录会话，自动同步Cookie")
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
        city_code = get_city_code(config.region)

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
        # 新增: 行业编码（优先用户选择的行业code）
        industry_code = config.industry_code if config.industry_code else get_industry_code(config.industry)
        # 薪资范围编码：映射到BOSS API salary codes
        salary_code = get_salary_api_codes(config.salary_min, config.salary_max)
        # 新增: 融资阶段编码
        stage_code = ""
        if config.financing_stage:
            stage_code = BOSS_STAGE_CODES.get(config.financing_stage, "")
        # 岗位编码：仅当用户在GUI中明确选择时才传递给API
        position_code = config.position_codes

        logger.info("BOSS搜索: query=%s city=%s page=1-%d exp=%s degree=%s industry=%s salary=%s position=%s",
                    query, city_code, min(config.max_pages, 4),
                    exp_code or "-", degree_code or "-",
                    industry_code or "-", salary_code or "-",
                    position_code or "-")

        for page in range(1, min(config.max_pages + 1, 5)):
            time.sleep(random.uniform(5, 8))
            result = self._api_call(query, city_code, page, exp_code, degree_code,
                                    job_type_code, scale_code,
                                    industry_code, salary_code, stage_code,
                                    position_code)
            if result is None:
                logger.warning("BOSS API第%d页: 请求失败(None)", page)
                break
            code = result.get("code", -1)
            if code != 0:
                msg = result.get("message", "")
                logger.warning("BOSS API code=%s msg=%s", code, msg[:100])
                # code=37: 环境异常，弹窗让用户人工验证后重试
                if code == 37:
                    if self._handle_verify(city_code, query):
                        logger.info("验证后重试第%d页API调用...", page)
                        time.sleep(random.uniform(3, 5))
                        result = self._api_call(query, city_code, page,
                                                exp_code, degree_code,
                                                job_type_code, scale_code,
                                                industry_code, salary_code,
                                                stage_code, position_code)
                        if result and result.get("code") == 0:
                            pass  # 重试成功，继续处理
                        else:
                            logger.warning("验证后重试仍失败: code=%s",
                                           result.get("code") if result else "None")
                            break
                    else:
                        break
                else:
                    break

            job_list = result.get("zpData", {}).get("jobList", [])
            if not job_list:
                zpdata_keys = list(result.get("zpData", {}).keys()) if isinstance(result.get("zpData"), dict) else "N/A"
                logger.info("BOSS API第%d页: jobList为空, code=%s, zpData_keys=%s, full=%s",
                            page, result.get("code"), zpdata_keys,
                            str(result)[:500])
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
                    # BOSS API返回jobType: 0=全职, 4=实习, 5=校招, 6=兼职
                    jt_map = {0: "全职", 4: "实习", 5: "校招", 6: "兼职"}
                    job_type = jt_map.get(item.get("jobType"), "")
                    jobs.append(JobListing(
                        title=title, company=company, location=config.region,
                        salary_min=smin, salary_max=smax,
                        experience=exp, education=edu,
                        company_scale=scale_name,
                        industry=config.industry, source="BOSS直聘",
                        job_type=job_type,
                    ))
                except Exception:
                    continue

            logger.info("BOSS API第%d页: %d条", page, len(job_list))
            if len(job_list) < 20:
                break

        # 本地二次筛选：按用户精确薪资区间过滤
        if config.salary_min > 0 or config.salary_max > 0:
            before = len(jobs)
            jobs = [j for j in jobs
                    if _salary_in_range(j, config.salary_min, config.salary_max)]
            logger.info("薪资本地筛选: %d -> %d 条 (区间 %.0f-%.0fK)",
                        before, len(jobs), config.salary_min, config.salary_max)

        return jobs

    def _api_call(self, query: str, city: str, page: int,
                  experience: str = "", degree: str = "",
                  job_type: str = "", scale: str = "",
                  industry: str = "", salary: str = "",
                  stage: str = "", position: str = "") -> dict | None:
        """调用BOSS搜索API"""
        url = "https://www.zhipin.com/wapi/zpgeek/search/joblist.json"
        cookie_str = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        params = {
            "page": str(page), "pageSize": "30", "city": city,
            "query": query, "scene": "1",
        }
        if experience:
            params["experience"] = experience
        if degree:
            params["degree"] = degree
        if job_type:
            params["jobType"] = job_type
        if scale:
            params["scale"] = scale
        if industry:
            params["industry"] = industry
        if salary:
            params["salary"] = salary
        if stage:
            params["stage"] = stage
        if position:
            params["position"] = position

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": f"https://www.zhipin.com/web/geek/jobs?city={city}&query={quote(query)}",
            "Cookie": cookie_str,
        }

        try:
            r = requests.post(url, data=params, headers=headers, timeout=20)
            if r.status_code != 200:
                logger.warning("BOSS API HTTP %d: %s", r.status_code, r.text[:300])
                return None
            data = r.json()
            code = data.get("code", -1)
            if code != 0:
                logger.warning("BOSS API code=%s msg=%s", code,
                               data.get("message", "")[:100])
            return data
        except requests.RequestException as e:
            logger.warning("BOSS API请求失败: %s", e)
            return None
        except json.JSONDecodeError as e:
            logger.warning("BOSS API JSON解析失败: %s", e)
            return None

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

    def _handle_verify(self, city_code: str, query: str) -> bool:
        """BOSS环境异常(code=37)时弹窗让用户人工处理

        不关闭浏览器——如果已有浏览器窗口则复用，只弹tkinter提示。
        """
        import tkinter.messagebox as mb
        logger.info("[验证] 准备弹窗提示用户...")
        # 确保浏览器存在且可见（已有则复用，不开新的）
        if not self._ensure_browser(headless=False):
            return False
        try:
            verify_url = (
                f'https://www.zhipin.com/web/geek/jobs'
                f'?city={city_code}&query={quote(query)}'
            )
            self.page.get(verify_url)
            time.sleep(4)
            cur = self.page.url

            if 'passport' in cur or 'login' in cur:
                logger.warning("[验证] BOSS跳转到登录页，Cookie已过期")
                mb.showinfo("BOSS直聘 — 需要重新登录",
                    "Cookie 已过期，请在浏览器中重新登录 BOSS直聘。\n\n"
                    "登录完成后点击「确定」继续。")
                self.page.get(verify_url)
                time.sleep(3)
                self._sync_cookies()
                self.save_cookies()
                if len(self.cookies) >= 3:
                    self.start_heartbeat()
                    return True
                mb.showwarning("BOSS直聘", "未检测到登录状态，请重试。")
                return False

            # 人机验证场景
            logger.info("[验证] 等待用户完成人机验证...")
            mb.showinfo("BOSS直聘 — 人机验证",
                "请在浏览器中完成人机验证（滑动验证码等）。\n\n"
                "验证通过后点击「确定」继续。")
            # 等待一会儿确认
            for i in range(12):
                time.sleep(5)
                try:
                    cur = self.page.url
                except Exception:
                    continue
                if 'geek/jobs' in cur and 'passport' not in cur:
                    logger.info("[验证] 页面已恢复正常，同步Cookie")
                    self._sync_cookies()
                    self.save_cookies()
                    self.start_heartbeat()
                    return True
            logger.warning("[验证] 等待超时")
            mb.showwarning("BOSS直聘", "验证等待超时，请重试。")
            return False
        except Exception as e:
            logger.warning("[验证] 异常: %s", e)
            return False

    def close(self):
        self.stop_heartbeat()
        if self.page:
            try:
                self.page.quit()
            except Exception:
                pass
            self.page = None


# ============ GUI接口 ============

# 模块加载时初始化数据
try:
    _init_data()
except Exception:
    pass

_boss_spider: BossSpider | None = None


def boss_login() -> str:
    """打开浏览器获取BOSS登录状态。

    返回值:
      'already_logged_in' — 浏览器已有有效会话，已自动保存Cookie
      'need_login'        — 需要用户在浏览器中手动登录
      'error'             — 浏览器启动失败
    """
    global _boss_spider
    _boss_spider = BossSpider()
    if not _boss_spider._ensure_browser(headless=False):
        return "error"
    _boss_spider.page.get('https://www.zhipin.com/web/geek/jobs?city=101010100&query=Java')
    time.sleep(4)
    cur = _boss_spider.page.url
    if 'passport' in cur or 'login' in cur:
        logger.info("BOSS浏览器：需要手动登录 (url=%s)", cur[:80])
        return "need_login"
    else:
        # 已登录 — 自动同步cookie，无需弹窗
        logger.info("BOSS浏览器：检测到已有登录会话，自动同步Cookie")
        _boss_spider._sync_cookies()
        if len(_boss_spider.cookies) >= 3:
            _boss_spider.save_cookies()
            _boss_spider.start_heartbeat()
            _boss_spider.close()
            _boss_spider = None
            return "already_logged_in"
        else:
            return "need_login"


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


def boss_verify_cookies() -> bool:
    """静默验证已保存的Cookie是否有效（不删除文件，不弹浏览器）"""
    if not boss_has_cookies():
        return False
    b = BossSpider()
    return b.load_cookies()


# ============ 工具函数 ============

def _salary_in_range(job, min_k: float, max_k: float) -> bool:
    """判断岗位均薪是否落在用户指定区间内（0侧=不限）"""
    if job.salary_avg == 0:
        return True  # 面议的保留
    if min_k > 0 and job.salary_avg < min_k:
        return False
    if max_k > 0 and job.salary_avg > max_k:
        return False
    return True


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
