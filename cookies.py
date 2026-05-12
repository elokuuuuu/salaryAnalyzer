"""Cookie持久化：保存/加载/校验登录态"""
import os
import pickle
import logging
import time

logger = logging.getLogger(__name__)

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _cookie_path(site: str) -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.path.join(DATA_DIR, f"cookies_{site}.pkl")


def save(driver, site: str) -> str:
    """从Selenium driver保存Cookie到文件"""
    path = _cookie_path(site)
    cookies = driver.get_cookies()
    with open(path, "wb") as f:
        pickle.dump({"cookies": cookies, "saved_at": time.time()}, f)
    logger.info("Cookie已保存: %s (%d条)", path, len(cookies))
    return path


def save_dict(cookie_list: list[dict], site: str) -> str:
    """从dict列表保存Cookie（用于browser-cookie3等外部来源）"""
    path = _cookie_path(site)
    with open(path, "wb") as f:
        pickle.dump({"cookies": cookie_list, "saved_at": time.time()}, f)
    logger.info("Cookie已保存: %s (%d条)", path, len(cookie_list))
    return path


def load_dict(site: str) -> list[dict]:
    """加载Cookie列表"""
    path = _cookie_path(site)
    if not os.path.exists(path):
        return []
    try:
        with open(path, "rb") as f:
            data = pickle.load(f)
        cookies = data.get("cookies", [])
        age_hours = (time.time() - data.get("saved_at", 0)) / 3600
        if age_hours > 24:
            logger.info("Cookie已过期(%.1f小时): %s", age_hours, site)
        else:
            logger.info("Cookie加载成功: %s (%d条, %.1f小时前)", site, len(cookies), age_hours)
        return cookies
    except Exception as e:
        logger.warning("Cookie加载失败: %s", e)
        return []


def inject(driver, site: str) -> bool:
    """将Cookie注入到Selenium driver（需先访问目标域名）"""
    cookies = load_dict(site)
    if not cookies:
        return False
    for c in cookies:
        # Selenium要求cookie的domain与当前页面匹配
        try:
            # 去掉可能导致问题的字段
            c_clean = {k: v for k, v in c.items()
                       if k not in ("httpOnly", "expiry", "sameSite")}
            driver.add_cookie(c_clean)
        except Exception:
            pass
    logger.info("已注入%d条Cookie到 %s", len(cookies), site)
    return True


def exists(site: str) -> bool:
    return os.path.exists(_cookie_path(site))


def delete(site: str):
    path = _cookie_path(site)
    if os.path.exists(path):
        os.remove(path)
        logger.info("Cookie已删除: %s", site)
