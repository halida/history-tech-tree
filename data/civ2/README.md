# Civilization II (文明2) 完整科技树开发数据包 v2

本数据包基于《席德·梅尔的文明2》原版 `RULES.TXT` (`@CIVILIZE`) 规范整理，包含全部 **89 项科技**、**158 条依赖边**、**完整中文化详细历史与机制说明**、**89 张开箱即用的本地矢量图标 (`icons/*.svg`)**，以及用于一键拉取原版游戏 Civilopedia 插图与英文百科原文的零依赖脚本。

## 目录结构

```text
civ2_tech_tree_data_v2/
├── civ2_techs.json             # 89 项科技完整数据（含 summary_zh / description_zh / gameplay_zh / assets 映射）
├── civ2_techs.csv              # 扁平化表格（UTF-8 with BOM）
├── civ2_edges.json             # 158 条有向依赖边
├── civ2_edges.csv              # 边列表 CSV
├── civ2_tech_tree.svg          # 完整拓扑层级 DAG 矢量图
├── icons/                      # 89 张本地矢量卡片图标（icons/<tech_id>.svg），零外链立即可用
├── fetch_original_assets.py    # 零依赖 Python 3 脚本：一键拉取原版 89 张 Civilopedia PNG + 20 张分类图标 + 英文原文
└── README.md
```

## 一键拉取《文明2》原版游戏图片与英文 Civilopedia 原文

由于云端打包环境无法直接外联抓取第三方站点图片，数据包已内置 `fetch_original_assets.py`（仅使用 Python 标准库，无需 `pip install`）。解压后在本地终端执行：

```bash
python3 fetch_original_assets.py
# 如需走代理：
HTTPS_PROXY=http://127.0.0.1:7890 python3 fetch_original_assets.py
```

脚本将通过 Civilization Wiki 官方 MediaWiki API 自动下载：
1. 全部 **89 张原版 Civilopedia 科技插图** -> `images/civilopedia/<tech_id>.png`
2. 全部 **20 张原版时代×分类图标** -> `images/category_icons/<epoch>_<category>.png`
3. 抓取各词条英文 Civilopedia 原文并合并生成 `civ2_techs_with_wiki.json`。
