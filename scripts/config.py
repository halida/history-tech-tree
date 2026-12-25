#!/usr/bin/env python3
"""历史科技树的数据字典、时代划分与分类映射（构建脚本与内容生成共用）。"""
from __future__ import annotations

# ---------------------------------------------------------------- 时代
# year 为负数表示公元前；区间左闭右开。
ERAS = [
    {
        "id": "prehistoric", "name": "远古时代", "short": "远古",
        "range": "约330万年前 – 前3000年", "start": None, "end": -3000,
        "color": "#9A6324", "bg": "#F6EDE1",
        "desc": "人类学会打制石器、驯服火焰，并开始种地和养牲畜。",
    },
    {
        "id": "ancient", "name": "古代文明", "short": "古代",
        "range": "前3000 – 公元500年", "start": -3000, "end": 500,
        "color": "#7C4D9E", "bg": "#F3EAF8",
        "desc": "文字、城市、青铜与铁器出现，大河流域孕育出早期文明。",
    },
    {
        "id": "medieval", "name": "中世纪与文艺复兴", "short": "中世纪",
        "range": "500 – 1600年", "start": 500, "end": 1600,
        "color": "#3B5B92", "bg": "#EAF0FA",
        "desc": "造纸、印刷、指南针与火药传遍世界，科学悄悄萌芽。",
    },
    {
        "id": "science", "name": "科学革命与启蒙", "short": "科学革命",
        "range": "1600 – 1800年", "start": 1600, "end": 1800,
        "color": "#5C7A2E", "bg": "#EEF4E3",
        "desc": "望远镜、显微镜和实验方法让人类开始用科学理解世界。",
    },
    {
        "id": "industrial", "name": "工业革命", "short": "工业革命",
        "range": "1800 – 1900年", "start": 1800, "end": 1900,
        "color": "#B84A39", "bg": "#FAECE9",
        "desc": "蒸汽机、铁路、电报和工厂把世界连成了一张网。",
    },
    {
        "id": "electric", "name": "电气与原子时代", "short": "电气时代",
        "range": "1900 – 1970年", "start": 1900, "end": 1970,
        "color": "#C07C16", "bg": "#FBF1DC",
        "desc": "电灯、汽车、飞机、抗生素和计算机改变每个人的生活。",
    },
    {
        "id": "digital", "name": "信息与智能时代", "short": "信息时代",
        "range": "1970年 – 今天", "start": 1970, "end": None,
        "color": "#1B8086", "bg": "#E5F5F6",
        "desc": "互联网、智能手机、基因编辑和人工智能走进千家万户。",
    },
]

# ---------------------------------------------------------------- 领域与分类
FIELD_ZH = {
    "Chemistry": "化学", "Communication": "通信", "Manufacturing": "制造",
    "Computing": "计算", "Weaponry": "武器", "Medicine": "医学",
    "Visual media": "视觉媒体", "Physics": "物理", "Food": "食物",
    "Transportation": "交通", "Electricity": "电学", "Construction": "建筑",
    "Music": "音乐", "Energy": "能源", "Electronics": "电子", "Sailing": "航海",
    "Metallurgy": "冶金", "Textiles": "纺织", "Measurement": "测量",
    "Biology": "生物", "Optics": "光学", "Agriculture": "农业",
    "Lighting": "照明", "Flying": "飞行", "Hydraulics": "水利",
    "Security": "安防", "Astronomy": "天文", "Mining": "采矿",
    "Timekeeping": "计时", "Sanitation": "卫生", "Recreation": "娱乐",
    "Mathematics": "数学", "Cooling": "制冷", "Space": "航天",
    "Safety": "安全", "Meteorology": "气象", "Commerce": "商业",
    "Diving": "潜水", "Geography": "地理", "Misc": "其他",
}

# 11 条主题泳道（用于取分类、图标底色与筛选）
CATEGORIES = [
    {"id": "food", "name": "食物与农业", "emoji": "🌾", "color": "#6B8E23",
     "fields": ["Food", "Agriculture", "Domestication"]},
    {"id": "daily", "name": "衣物与日常", "emoji": "🧵", "color": "#A8558C",
     "fields": ["Textiles", "Recreation", "Sanitation", "Safety", "Commerce", "Misc"]},
    {"id": "chem", "name": "化学与材料", "emoji": "⚗️", "color": "#6F53A3",
     "fields": ["Chemistry", "Metallurgy", "Mining"]},
    {"id": "build", "name": "制造与建筑", "emoji": "🛠️", "color": "#8A6A3B",
     "fields": ["Manufacturing", "Construction", "Hydraulics"]},
    {"id": "weapon", "name": "武器与防护", "emoji": "🛡️", "color": "#8C3B3B",
     "fields": ["Weaponry", "Security", "Diving"]},
    {"id": "energy", "name": "能源与动力", "emoji": "⚡", "color": "#C98A1B",
     "fields": ["Energy", "Electricity", "Lighting", "Cooling"]},
    {"id": "transport", "name": "交通与航天", "emoji": "🚂", "color": "#2E6F9E",
     "fields": ["Transportation", "Sailing", "Flying", "Space"]},
    {"id": "info", "name": "信息与艺术", "emoji": "🎨", "color": "#B5523B",
     "fields": ["Communication", "Visual media", "Music", "Timekeeping"]},
    {"id": "bio", "name": "医学与生命", "emoji": "🩺", "color": "#2F8F6B",
     "fields": ["Medicine", "Biology"]},
    {"id": "physics", "name": "物理与测量", "emoji": "🔭", "color": "#4E5D94",
     "fields": ["Physics", "Optics", "Measurement", "Astronomy", "Mathematics", "Meteorology", "Geography"]},
    {"id": "compute", "name": "计算与电子", "emoji": "💻", "color": "#1B8086",
     "fields": ["Computing", "Electronics"]},
]

FIELD_TO_CATEGORY = {f: c["id"] for c in CATEGORIES for f in c["fields"]}
CATEGORY_BY_ID = {c["id"]: c for c in CATEGORIES}

TYPE_ZH = {
    "Tool": "工具", "Technique": "技术", "Part": "部件", "Discovery": "发现",
    "Consumable": "消耗品", "Material": "材料", "Weapon": "武器",
    "Infrastructure": "基础设施", "Standard": "标准", "Theory": "理论",
    "Domestication": "驯化", "Idea": "想法", "Experiment": "实验",
    "Tool,Weapon": "工具 / 武器", "Technique,Tool": "技术 / 工具",
    "Domestication,Technique": "驯化 / 技术",
}

LINK_TYPE_ZH = {
    "Prerequisite": "前置条件", "Component": "组成部件", "Improvement": "改进",
    "Inspiration": "灵感来源", "Byproduct": "副产品", "Induced demand": "需求推动",
    "Response": "回应", "Obsolescence": "淘汰", "Speculative": "推测",
    "Concurrent development": "同时发展", "Independently invented": "独立发明",
    "Alternate design": "另一种设计",
}

# 视为“依赖/养成”关系的连线类型（用于解锁前置、科技树连线、因果链高亮）
DEP_TYPES = ("Prerequisite", "Component", "Improvement", "Inspiration")
DEP_TYPE_ZH = {k: LINK_TYPE_ZH[k] for k in DEP_TYPES}

# 初始已解锁（对应原型的 打制石器 / 控制用火 / 早期农业）
INITIAL_UNLOCKED_TITLES = ["Stone tool", "Control of fire", "Domestication of wheat"]


# ---------------------------------------------------------------- 年份格式
def _num_zh(n: int) -> str:
    """按中文习惯给年份数字：>=10000 用“万”。"""
    if n >= 10000:
        w = n / 10000
        if abs(w - round(w)) < 1e-9:
            return f"{int(round(w))}万"
        return f"{w:.1f}万".replace(".0万", "万")
    return str(n)


def era_for_year(year: int) -> str:
    for e in ERAS:
        if e["start"] is not None and year < e["start"]:
            continue
        if e["end"] is not None and year >= e["end"]:
            continue
        return e["id"]
    return ERAS[-1]["id"]


def year_label_zh(year: int) -> str:
    """完整年代：约公元前330万年 / 公元1776年 / 2025年。"""
    if year < 0:
        a = -year
        if a >= 10000:
            return f"约公元前{_num_zh(a)}年"
        return f"约公元前{a}年"
    if year < 1000:
        return f"公元{year}年"
    return f"{year}年"


def year_short_zh(year: int) -> str:
    """节点卡片用短年代：公元前330万年 / 1776年。"""
    if year < 0:
        a = -year
        return f"公元前{_num_zh(a)}年" if a >= 10000 else f"公元前{a}年"
    return f"{year}年"


def era_by_id(era_id: str) -> dict:
    for e in ERAS:
        if e["id"] == era_id:
            return e
    raise KeyError(era_id)


def category_for_fields(fields: list[str]) -> str:
    for f in fields:
        if f in FIELD_TO_CATEGORY:
            return FIELD_TO_CATEGORY[f]
    return "daily"
