"""
搜索工具 — 包装 boss_scraper.BossSpider

MCP 工具: search_jobs
"""
import json
import logging
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp.types import Tool, TextContent

logger = logging.getLogger(__name__)

# ── 跨工具共享状态 ──
# search_jobs 的结果缓存到进程内，供 analyze / report 工具复用。
# 背景：ADK 的 outputKey 只在 Agent 之间传文本，无法可靠传递几十上百条 jobs 的大 JSON；
# 而 search / analyze / report 都运行在同一个 MCP 进程中，直接缓存即可，避免数据在 LLM 间失真。
_STATE = {"last_search_result": None}

# 结果缓存：相同查询在 TTL 内直接复用，避免重复打 BOSS 触发风控
_SEARCH_CACHE = {}  # cache_key -> (timestamp, result_dict)
SEARCH_CACHE_TTL = 300  # 5 分钟


def get_last_search_result():
    """返回最近一次 search_jobs 的完整结果 dict（无则 None）"""
    return _STATE["last_search_result"]


# ── 工具定义 ──

SEARCH_TOOLS = [
    Tool(
        name="search_jobs",
        description=(
            "在 BOSS直聘 上实时搜索岗位薪资数据。"
            "返回包含薪资范围、公司、地点、经验要求、学历要求等字段的真实岗位列表。"
            "最适合：了解某职位在某城市的真实市场薪资水平；对比不同城市/经验等级的薪资差异。"
            "注意：爬虫可能耗时10-30秒，请耐心等待。"
        ),
        input_schema={
            "type": "object",
            "properties": {
                "keywords": {
                    "type": "string",
                    "description": "搜索关键词，如 'Java开发'、'数据分析师'、'产品经理'",
                },
                "region": {
                    "type": "string",
                    "description": "城市名称",
                    "enum": [
                        "全国", "北京", "上海", "广州", "深圳", "杭州", "成都", "武汉",
                        "南京", "西安", "长沙", "苏州", "重庆", "天津", "郑州", "东莞",
                        "合肥", "厦门", "宁波", "青岛", "大连", "济南", "福州", "无锡",
                        "佛山", "沈阳", "昆明", "南宁", "贵阳", "海口", "石家庄",
                    ],
                    "default": "全国",
                },
                "experience": {
                    "type": "string",
                    "description": "经验要求",
                    "enum": [
                        "经验不限", "在校生", "应届生", "1年以内",
                        "1-3年", "3-5年", "5-10年", "10年以上",
                    ],
                    "default": "经验不限",
                },
                "education": {
                    "type": "string",
                    "description": "学历要求",
                    "enum": ["学历不限", "高中", "大专", "本科", "硕士", "博士"],
                    "default": "学历不限",
                },
                "industry": {
                    "type": "string",
                    "description": "目标行业（如果不确定用户意图，留空）",
                    "enum": [
                        "互联网/IT", "金融", "房地产/建筑", "教育培训", "医疗健康",
                        "制造业", "消费品/零售", "能源/环保", "物流/运输", "文化/传媒",
                        "汽车", "电子/半导体", "制药/生物工程", "专业服务(咨询/法律)",
                    ],
                },
                "job_type": {
                    "type": "string",
                    "description": "求职类型",
                    "enum": ["不限", "全职", "兼职", "实习"],
                    "default": "全职",
                },
                "company_scale": {
                    "type": "string",
                    "description": "公司规模",
                    "enum": [
                        "不限", "0-20人", "20-99人", "100-499人",
                        "500-999人", "1000-9999人", "10000人以上",
                    ],
                },
                "max_pages": {
                    "type": "integer",
                    "description": "最大抓取页数，每页约15条。越小越快，越大数据越全。默认3",
                    "default": 3,
                    "minimum": 1,
                    "maximum": 10,
                },
            },
            "required": ["keywords"],
        },
    ),
]


# ── 调度入口 ──

async def handle_search_call(name: str, arguments: dict) -> list[TextContent]:
    """分发到具体的搜索工具处理函数"""
    if name == "search_jobs":
        return await _search_jobs(arguments)
    else:
        raise ValueError(f"search_tools: unknown tool '{name}'")


# ── 实现 ──

async def _search_jobs(args: dict) -> list[TextContent]:
    """执行岗位搜索（仅 BOSS 直聘）"""
    from models import SearchConfig
    from boss_scraper import BossSpider, LoginRequiredException, AccountRestrictedException

    keywords = args.get("keywords", "")
    region = args.get("region", "全国")

    logger.info("[search_jobs] 搜索: kw=%s region=%s", keywords, region)

    # ── 参数别名标准化（复用原 AI 模块的标准化逻辑）──
    try:
        from ai_analyzer import _normalize_search_args
        normalized = _normalize_search_args(args)
    except Exception as e:
        logger.warning("参数标准化失败，使用原始参数: %s", e)
        normalized = args

    exp = normalized.get("experience", args.get("experience", "经验不限"))
    edu = normalized.get("education", args.get("education", "学历不限"))

    config = SearchConfig(
        keywords=normalized.get("keywords", keywords),
        region=normalized.get("region", region),
        experience_levels=(exp,) if exp and exp != "经验不限" else (),
        education_levels=(edu,) if edu and edu != "学历不限" else (),
        industry=args.get("industry", ""),
        job_type=args.get("job_type", "全职"),
        company_scale=args.get("company_scale", ""),
        max_pages=args.get("max_pages", 3),
        platforms=("boss",),
    )

    # ── 结果缓存：相同查询在 TTL 内直接返回，避免重复打 BOSS 触发风控 ──
    cache_key = (
        config.keywords, config.region, exp, edu,
        config.industry, config.job_type, config.company_scale, config.max_pages,
    )
    cached = _SEARCH_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < SEARCH_CACHE_TTL:
        logger.info("[search_jobs] 命中缓存(%d秒内相同查询)，跳过爬取", SEARCH_CACHE_TTL)
        _STATE["last_search_result"] = cached[1]
        return [TextContent(
            type="text",
            text=json.dumps(cached[1], ensure_ascii=False, indent=2),
        )]

    # ── 执行 ──
    start = time.time()
    try:
        boss = BossSpider()
        all_jobs = boss.search(config)
    except AccountRestrictedException as e:
        logger.warning("[search_jobs] 账号被风控限制: %s", e)
        result = {
            "success": False,
            "total": 0,
            "account_restricted": True,
            "reason": str(e),
            "keywords": keywords,
            "region": region,
            "experience": exp,
            "education": edu,
            "elapsed_seconds": round(time.time() - start, 1),
            "data_quality": "account_restricted",
            "jobs": [],
        }
        _STATE["last_search_result"] = result
        return [TextContent(
            type="text",
            text=json.dumps(result, ensure_ascii=False, indent=2),
        )]
    except LoginRequiredException as e:
        logger.warning("[search_jobs] 需要登录: %s", e)
        result = {
            "success": False,
            "total": 0,
            "need_login": True,
            "reason": str(e),
            "keywords": keywords,
            "region": region,
            "experience": exp,
            "education": edu,
            "elapsed_seconds": round(time.time() - start, 1),
            "data_quality": "need_login",
            "jobs": [],
        }
        _STATE["last_search_result"] = result
        return [TextContent(
            type="text",
            text=json.dumps(result, ensure_ascii=False, indent=2),
        )]
    except Exception as e:
        logger.error("BOSS爬虫异常: %s", e)
        all_jobs = []
    elapsed = time.time() - start

    # ── 序列化 ──
    jobs_json = []
    for job in all_jobs:
        jobs_json.append({
            "title": job.title,
            "company": job.company,
            "location": job.location,
            "salary_min": job.salary_min,
            "salary_max": job.salary_max,
            "salary_avg": job.salary_avg,
            "experience": job.experience,
            "education": job.education,
            "company_scale": job.company_scale,
            "industry": job.industry,
            "source": job.source,
            "job_type": job.job_type,
            "crawl_time": job.crawl_time,
        })

    result = {
        "success": len(all_jobs) > 0,
        "total": len(all_jobs),
        "keywords": keywords,
        "region": region,
        "experience": exp,
        "education": edu,
        "elapsed_seconds": round(elapsed, 1),
        "data_quality": (
            "real" if len(all_jobs) > 0
            else "no_data——请检查关键词/城市是否正确，或放宽筛选条件重试"
        ),
        "jobs": jobs_json,
    }

    _STATE["last_search_result"] = result

    # 仅缓存有结果的成功查询，下次相同查询在 TTL 内直接复用
    if len(all_jobs) > 0:
        _SEARCH_CACHE[cache_key] = (time.time(), result)

    logger.info("[search_jobs] 完成: total=%d elapsed=%.1fs", len(all_jobs), elapsed)
    return [TextContent(
        type="text",
        text=json.dumps(result, ensure_ascii=False, indent=2),
    )]

