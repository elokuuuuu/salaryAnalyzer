"""共享数据模型"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class JobListing:
    """单条招聘岗位数据"""
    title: str
    company: str
    location: str
    salary_min: float           # 月薪下限(千元)
    salary_max: float           # 月薪上限(千元)
    experience: str             # 经验要求
    education: str              # 学历要求
    company_scale: str = ""     # 公司规模
    industry: str = ""          # 所属行业
    source: str = ""            # 来源平台 (boss_zhipin / zhaopin / calibrated)
    job_type: str = ""          # 求职类型 (全职/兼职/实习)
    crawl_time: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    salary_avg: float = 0.0     # 月薪均值(千元)，清洗后填充

    def __post_init__(self):
        if self.salary_avg == 0.0:
            self.salary_avg = (self.salary_min + self.salary_max) / 2


@dataclass
class SalaryStats:
    """薪资统计结果"""
    count: int
    mean: float
    median: float
    p25: float
    p75: float
    p90: float
    min_val: float
    max_val: float
    dimension: str = ""         # 维度名称
    dimension_value: str = ""   # 维度值
    labels: list = field(default_factory=list)
    values: list = field(default_factory=list)


@dataclass
class SearchConfig:
    """搜索配置"""
    keywords: str = ""                    # 岗位关键词
    industry: str = "互联网/IT"           # 行业
    region: str = "全国"                   # 地区
    experience_levels: tuple = ()         # 经验要求
    education_levels: tuple = ()          # 学历要求
    job_type: str = ""                    # 求职类型 (全职/兼职/实习)
    company_scale: str = ""               # 公司规模
    salary_min: float = 0.0               # 薪资下限(K)
    salary_max: float = 0.0               # 薪资上限(K)
    financing_stage: str = ""             # 融资阶段
    company_type: str = ""                # 公司性质（智联招聘）
    position_codes: str = ""              # BOSS岗位编码（逗号分隔）
    industry_code: str = ""               # BOSS公司行业编码（从行业选择器选定）
    max_pages: int = 5                    # 最大抓取页数
    platforms: tuple = ("boss", "zhaopin")  # 抓取平台
    use_mock: bool = True                 # 是否启用校准数据兜底
