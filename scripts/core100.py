#!/usr/bin/env python3
"""核心 100 科技：面向 10 岁孩子的 100 个人类文明核心里程碑。

- CORE_100_TITLES：从完整版 2655 项中按 nameEn 精确选取（覆盖 7 个时代）
- CORE_NAME_OVERRIDES：核心版面向孩子/更通用的中文显示名（其余沿用完整版译名）
- CORE_100_PARENTS：手工压缩的核心前置（1~2 个），只保留 3 个起点
"""
from __future__ import annotations

# 顺序仅用于阅读；构建时会按时代与年份重新排序、按下面依赖校验。
CORE_100_TITLES = [
    # 远古时代（14）
    "Stone tool", "Control of fire", "Hand axe", "Bow and arrow", "Pottery",
    "Domestication of wheat", "Domestication of rice", "Domestication of the horse",
    "Wheel", "Sail (Mediterranean)", "Irrigation", "Copper smelting", "Silk",
    "Writing (Mesopotamia)",
    # 古代文明（13）
    "Writing (China)", "Glass", "Tin bronze", "Bloomery and wrought iron", "Paper",
    "Abacus", "Euclidean geometry", "Solar calendar", "Watermill", "Concrete",
    "True arch bridge", "Stirrup", "Coins",
    # 中世纪与文艺复兴（11）
    "Gunpowder", "Compass", "Movable type (China)", "Porcelain", "Post windmill",
    "Eyeglasses", "Fully mechanical clock", "Algebra",
    "Positional decimal numerals and true zero", "Copernican heliocentrism", "Caravel",
    # 科学革命与启蒙（11）
    "Telescope", "Compound microscope", "Mercury thermometer", "Barometer",
    "Voltaic pile", "Lightning rod", "Watt steam engine", "Calculus",
    "Newton's laws of motion and gravitation", "Manned hot air balloon", "Smallpox vaccine",
    # 工业革命（16）
    "Steam locomotive", "Rail transport", "Electric telegraph", "Telephone",
    "Photographic camera", "Phonograph", "Light bulb", "Electric motor",
    "Electric generator", "Internal combustion engine", "Automobile", "Pedal bicycle",
    "Bessemer steel", "X-ray", "Wireless telegraphy", "Surgery under anesthesia",
    # 电气与原子时代（17）
    "Airplane", "Synthetic plastic", "Haber process", "Penicillin", "Television set",
    "Radar", "Electronic general purpose computer", "Transistor", "Structure of DNA",
    "Nuclear power plant", "Solar cell", "Artificial satellite",
    "Monolithic integrated circuit", "Laser", "High-speed rail", "Industrial robot",
    "Crewed Moon landing",
    # 信息与智能时代（18）
    "Microprocessor", "Home computer", "Internet protocol suite", "World Wide Web",
    "Search engine", "Cellular network", "Multi-touch smartphone", "Wi-Fi",
    "Lithium-ion battery", "GPU", "Recombinant DNA", "DNA sequencing",
    "Cloud computing", "Deep learning", "LLM chatbot", "CRISPR gene editing",
    "mRNA vaccine", "Quantum computer",
]

# 核心版中文显示名：更贴近孩子日常叫法，避免"锡青铜/块炼铁与熟铁"这类生僻译名
CORE_NAME_OVERRIDES = {
    "Domestication of rice": "驯化水稻",
    "Tin bronze": "青铜冶炼",
    "Bloomery and wrought iron": "铁器",
    "Paper": "造纸术",
    "Watermill": "水车",
    "Coins": "货币",
    "Post windmill": "风车",
    "Fully mechanical clock": "机械钟",
    "Algebra": "代数",
    "Positional decimal numerals and true zero": "阿拉伯数字",
    "Copernican heliocentrism": "日心说",
    "Caravel": "大航海帆船",
    "Compound microscope": "显微镜",
    "Mercury thermometer": "温度计",
    "Voltaic pile": "电池",
    "Watt steam engine": "蒸汽机",
    "Newton's laws of motion and gravitation": "万有引力",
    "Manned hot air balloon": "热气球",
    "Steam locomotive": "蒸汽火车",
    "Rail transport": "铁路",
    "Electric telegraph": "电报",
    "Light bulb": "电灯",
    "Electric generator": "发电机",
    "Pedal bicycle": "自行车",
    "Bessemer steel": "炼钢",
    "Wireless telegraphy": "无线电",
    "Synthetic plastic": "塑料",
    "Haber process": "合成氨",
    "Electronic general purpose computer": "电子计算机",
    "Monolithic integrated circuit": "集成电路",
    "Laser": "激光",
    "Home computer": "个人电脑",
    "Internet protocol suite": "互联网",
    "Cellular network": "移动通信",
    "Multi-touch smartphone": "智能手机",
    "Wi-Fi": "Wi-Fi",
    "Recombinant DNA": "基因工程",
    "LLM chatbot": "生成式AI",
    "CRISPR gene editing": "基因编辑",
    "mRNA vaccine": "mRNA疫苗",
}

CORE_100_ROOTS = ["Stone tool", "Control of fire", "Domestication of wheat"]

# 压缩依赖：每个非起点节点指向 1~2 个核心内前置（均早于或同年于子项）
CORE_100_PARENTS = {
    # 远古
    "Hand axe": ["Stone tool"],
    "Bow and arrow": ["Hand axe"],
    "Pottery": ["Control of fire"],
    "Domestication of rice": ["Domestication of wheat"],
    "Domestication of the horse": ["Domestication of wheat", "Bow and arrow"],
    "Wheel": ["Pottery"],
    "Sail (Mediterranean)": ["Hand axe", "Domestication of wheat"],
    "Irrigation": ["Domestication of wheat", "Domestication of rice"],
    "Copper smelting": ["Pottery"],
    "Silk": ["Domestication of wheat"],
    "Writing (Mesopotamia)": ["Domestication of wheat", "Pottery"],
    # 古代
    "Writing (China)": ["Writing (Mesopotamia)"],
    "Glass": ["Pottery"],
    "Tin bronze": ["Copper smelting", "Pottery"],
    "Bloomery and wrought iron": ["Tin bronze"],
    "Paper": ["Writing (China)", "Domestication of rice"],
    "Abacus": ["Writing (Mesopotamia)"],
    "Euclidean geometry": ["Abacus"],
    "Solar calendar": ["Domestication of wheat"],
    "Watermill": ["Wheel"],
    "Concrete": ["Pottery"],
    "True arch bridge": ["Concrete"],
    "Stirrup": ["Bloomery and wrought iron", "Domestication of the horse"],
    "Coins": ["Tin bronze"],
    # 中世纪与文艺复兴
    "Gunpowder": ["Pottery"],
    "Compass": ["Bloomery and wrought iron"],
    "Movable type (China)": ["Paper", "Writing (China)"],
    "Porcelain": ["Pottery", "Glass"],
    "Post windmill": ["Sail (Mediterranean)", "Wheel"],
    "Eyeglasses": ["Glass"],
    "Fully mechanical clock": ["Wheel", "Tin bronze"],
    "Positional decimal numerals and true zero": ["Abacus"],
    "Algebra": ["Positional decimal numerals and true zero"],
    "Copernican heliocentrism": ["Solar calendar", "Euclidean geometry"],
    "Caravel": ["Sail (Mediterranean)", "Compass"],
    # 科学革命与启蒙
    "Telescope": ["Eyeglasses", "Glass"],
    "Compound microscope": ["Telescope", "Glass"],
    "Barometer": ["Glass"],
    "Mercury thermometer": ["Glass", "Barometer"],
    "Calculus": ["Algebra", "Euclidean geometry"],
    "Newton's laws of motion and gravitation": ["Calculus", "Copernican heliocentrism"],
    "Lightning rod": ["Glass", "Bloomery and wrought iron"],
    "Voltaic pile": ["Lightning rod", "Tin bronze"],
    "Watt steam engine": ["Barometer", "Watermill"],
    "Manned hot air balloon": ["Silk", "Control of fire"],
    "Smallpox vaccine": ["Compound microscope"],
    # 工业革命
    "Steam locomotive": ["Watt steam engine", "Wheel"],
    "Rail transport": ["Steam locomotive", "Bloomery and wrought iron"],
    "Electric telegraph": ["Voltaic pile"],
    "Telephone": ["Electric telegraph", "Voltaic pile"],
    "Photographic camera": ["Telescope", "Glass"],
    "Phonograph": ["Telephone"],
    "Light bulb": ["Voltaic pile", "Glass"],
    "Electric motor": ["Voltaic pile", "Compass"],
    "Electric generator": ["Electric motor", "Compass"],
    "Internal combustion engine": ["Watt steam engine"],
    "Pedal bicycle": ["Wheel", "Fully mechanical clock"],
    "Automobile": ["Internal combustion engine", "Pedal bicycle"],
    "Bessemer steel": ["Bloomery and wrought iron"],
    "X-ray": ["Light bulb", "Photographic camera"],
    "Wireless telegraphy": ["Electric telegraph", "Electric generator"],
    "Surgery under anesthesia": ["Compound microscope"],
    # 电气与原子时代
    "Airplane": ["Internal combustion engine", "Pedal bicycle"],
    "Synthetic plastic": ["Bessemer steel"],
    "Haber process": ["Bessemer steel", "Watt steam engine"],
    "Penicillin": ["Compound microscope"],
    "Television set": ["Wireless telegraphy", "Photographic camera"],
    "Radar": ["Wireless telegraphy", "Airplane"],
    "Electronic general purpose computer": ["Electric telegraph", "Telephone"],
    "Transistor": ["Light bulb", "Electronic general purpose computer"],
    "Structure of DNA": ["X-ray", "Compound microscope"],
    "Nuclear power plant": ["Watt steam engine", "Electric generator"],
    "Solar cell": ["Voltaic pile", "Glass"],
    "Artificial satellite": ["Newton's laws of motion and gravitation", "Wireless telegraphy"],
    "Monolithic integrated circuit": ["Transistor", "Photographic camera"],
    "Laser": ["Light bulb", "Glass"],
    "High-speed rail": ["Rail transport", "Electric motor"],
    "Industrial robot": ["Electronic general purpose computer", "Electric motor"],
    "Crewed Moon landing": ["Artificial satellite", "Electronic general purpose computer"],
    # 信息与智能时代
    "Microprocessor": ["Monolithic integrated circuit", "Electronic general purpose computer"],
    "Home computer": ["Microprocessor", "Television set"],
    "Internet protocol suite": ["Electronic general purpose computer", "Electric telegraph"],
    "World Wide Web": ["Internet protocol suite", "Home computer"],
    "Search engine": ["Internet protocol suite"],
    "Cellular network": ["Telephone", "Wireless telegraphy"],
    "Multi-touch smartphone": ["Cellular network", "Microprocessor"],
    "Wi-Fi": ["Internet protocol suite", "Wireless telegraphy"],
    "Lithium-ion battery": ["Voltaic pile", "Synthetic plastic"],
    "GPU": ["Microprocessor", "Television set"],
    "Recombinant DNA": ["Structure of DNA"],
    "DNA sequencing": ["Structure of DNA", "Recombinant DNA"],
    "Cloud computing": ["Internet protocol suite", "Home computer"],
    "Deep learning": ["GPU", "Internet protocol suite"],
    "LLM chatbot": ["Deep learning", "World Wide Web"],
    "CRISPR gene editing": ["Recombinant DNA", "DNA sequencing"],
    "mRNA vaccine": ["Recombinant DNA", "Smallpox vaccine"],
    "Quantum computer": ["Electronic general purpose computer", "Laser"],
}

assert len(CORE_100_TITLES) == 100 and len(set(CORE_100_TITLES)) == 100
assert set(CORE_100_PARENTS) | set(CORE_100_ROOTS) == set(CORE_100_TITLES)
assert not (set(CORE_100_PARENTS) & set(CORE_100_ROOTS))
assert set(CORE_NAME_OVERRIDES) <= set(CORE_100_TITLES)
for _child, _parents in CORE_100_PARENTS.items():
    assert 1 <= len(_parents) <= 2 and set(_parents) <= set(CORE_100_TITLES)
