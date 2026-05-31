"""搜索历史持久化模块 — SQLite"""
import json
import logging
import os
import sqlite3
from dataclasses import asdict, is_dataclass
from datetime import datetime

from models import JobListing, SearchConfig, SalaryStats

logger = logging.getLogger(__name__)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "data", "search_history.db")

# ── 数据库初始化 ──

def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """首次调用时自动建表"""
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS searches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keywords TEXT NOT NULL,
                region TEXT DEFAULT '全国',
                experience TEXT DEFAULT '经验不限',
                education TEXT DEFAULT '学历不限',
                industry TEXT DEFAULT '',
                platforms TEXT DEFAULT 'combined',
                source TEXT DEFAULT 'manual',
                job_count INTEGER DEFAULT 0,
                mean_salary REAL DEFAULT 0,
                median_salary REAL DEFAULT 0,
                p25 REAL DEFAULT 0,
                p75 REAL DEFAULT 0,
                p90 REAL DEFAULT 0,
                config_json TEXT DEFAULT '{}',
                summary_json TEXT DEFAULT '{}',
                jobs_json TEXT DEFAULT '[]',
                chat_messages_json TEXT DEFAULT '[]',
                created_at TEXT DEFAULT (datetime('now','localtime')),
                updated_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        # 兼容旧表：添加 chat_messages_json 列
        try:
            conn.execute(
                "ALTER TABLE searches ADD COLUMN chat_messages_json TEXT DEFAULT '[]'")
        except sqlite3.OperationalError:
            pass  # 列已存在
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_searches_created
            ON searches(created_at DESC)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_searches_keywords
            ON searches(keywords)
        """)
    logger.info("搜索历史数据库已就绪: %s", DB_PATH)


# ── 序列化辅助 ──

def _to_serializable(obj):
    """将 dataclass 或其他对象递归转为可 JSON 序列化的 dict/list"""
    if is_dataclass(obj):
        return {k: _to_serializable(v) for k, v in asdict(obj).items()}
    elif isinstance(obj, dict):
        return {k: _to_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [_to_serializable(v) for v in obj]
    else:
        return obj


def _jobs_to_json(jobs: list[JobListing]) -> str:
    """JobListing 列表 → JSON 字符串"""
    return json.dumps([asdict(j) for j in jobs], ensure_ascii=False)


def _config_to_json(config: SearchConfig) -> str:
    """SearchConfig → JSON 字符串"""
    return json.dumps(asdict(config), ensure_ascii=False)


# ── API ──

def save_search(config: SearchConfig, jobs: list[JobListing],
                summary: dict, source: str = "manual",
                chat_messages: list | None = None) -> int | None:
    """保存一次搜索的所有数据，返回 search_id，失败返回 None"""
    init_db()
    try:
        overall = summary.get("overall")
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 从 config 提取筛选条件
        exp = config.experience_levels[0] if config.experience_levels else "经验不限"
        edu = config.education_levels[0] if config.education_levels else "学历不限"
        platforms = ",".join(config.platforms) if config.platforms else "combined"

        with _get_conn() as conn:
            cur = conn.execute("""
                INSERT INTO searches
                    (keywords, region, experience, education, industry,
                     platforms, source, job_count,
                     mean_salary, median_salary, p25, p75, p90,
                     config_json, summary_json, jobs_json,
                     chat_messages_json,
                     created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                config.keywords,
                config.region,
                exp,
                edu,
                config.industry,
                platforms,
                source,
                overall.count if overall else 0,
                overall.mean if overall else 0,
                overall.median if overall else 0,
                overall.p25 if overall else 0,
                overall.p75 if overall else 0,
                overall.p90 if overall else 0,
                _config_to_json(config),
                json.dumps(_to_serializable(summary), ensure_ascii=False),
                _jobs_to_json(jobs),
                json.dumps(chat_messages or [], ensure_ascii=False),
                now,
                now,
            ))
            search_id = cur.lastrowid
        logger.info("搜索历史已保存: id=%d kw=%s region=%s count=%d",
                     search_id, config.keywords, config.region,
                     overall.count if overall else 0)
        return search_id
    except Exception as e:
        logger.error("保存搜索历史失败: %s", e)
        return None


def get_history(limit: int = 50, offset: int = 0,
                keyword: str = "") -> tuple[list[dict], int]:
    """获取历史搜索列表和总数。keyword 非空时按关键词模糊搜索"""
    init_db()
    try:
        with _get_conn() as conn:
            if keyword.strip():
                kw = f"%{keyword.strip()}%"
                total_row = conn.execute(
                    "SELECT COUNT(*) as cnt FROM searches WHERE keywords LIKE ?",
                    (kw,)).fetchone()
                total = total_row["cnt"] if total_row else 0
                rows = conn.execute("""
                    SELECT id, keywords, region, experience, education,
                           industry, platforms, source, job_count,
                           mean_salary, median_salary, p25, p75, p90,
                           created_at
                    FROM searches
                    WHERE keywords LIKE ?
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                """, (kw, limit, offset)).fetchall()
            else:
                total_row = conn.execute(
                    "SELECT COUNT(*) as cnt FROM searches").fetchone()
                total = total_row["cnt"] if total_row else 0
                rows = conn.execute("""
                    SELECT id, keywords, region, experience, education,
                           industry, platforms, source, job_count,
                           mean_salary, median_salary, p25, p75, p90,
                           created_at
                    FROM searches
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                """, (limit, offset)).fetchall()
        return [dict(r) for r in rows], total
    except Exception as e:
        logger.error("获取搜索历史失败: %s", e)
        return [], 0


def get_search(search_id: int) -> dict | None:
    """加载完整搜索结果（含 jobs_json、summary_json、config_json）"""
    init_db()
    try:
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM searches WHERE id = ?", (search_id,)
            ).fetchone()
        if row:
            data = dict(row)
            # 标记为已查看（更新 updated_at）
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with _get_conn() as conn:
                conn.execute(
                    "UPDATE searches SET updated_at = ? WHERE id = ?",
                    (now, search_id))
            return data
        return None
    except Exception as e:
        logger.error("加载搜索历史(%d)失败: %s", search_id, e)
        return None


def delete_search(search_id: int) -> bool:
    """删除单条搜索记录"""
    init_db()
    try:
        with _get_conn() as conn:
            cur = conn.execute("DELETE FROM searches WHERE id = ?", (search_id,))
        deleted = cur.rowcount > 0
        if deleted:
            logger.info("已删除搜索历史: id=%d", search_id)
        return deleted
    except Exception as e:
        logger.error("删除搜索历史(%d)失败: %s", search_id, e)
        return False


def delete_all() -> int:
    """清空全部搜索历史，返回删除条数"""
    init_db()
    try:
        with _get_conn() as conn:
            cur = conn.execute("DELETE FROM searches")
        count = cur.rowcount
        logger.info("已清空全部搜索历史: %d条", count)
        return count
    except Exception as e:
        logger.error("清空搜索历史失败: %s", e)
        return 0
