# 历史科技树 · 少年探索手账

面向 10 岁孩子的中文 HTML 科普应用，现在包含 **3 棵可切换的科技树**：

| 科技树 | 节点 | 依赖连线 | 时代 | 说明 |
|---|---|---|---|---|
| 🌱 **核心100**（默认） | 100 | 161 | 7 | 面向孩子精选的 100 个文明核心里程碑；3 个起点、100% 可达 |
| 🏛️ **文明2** | 89 | 158 | 4（古代/文艺复兴/工业/现代） | 《席德·梅尔的文明2》数据包 + Civilization Wiki 原版 Civilopedia 插图与英文原文，含历史小传、游戏内说明与解锁内容 |
| 📚 **完整版** | 2,655 | 4,921（依赖 4,418） | 7 | Historical Tech Tree 全量数据（按需动态加载） |

- 完整版原始数据来自 [Historical Tech Tree](https://www.historicaltechtree.com/)（作者 Étienne Fortier-Dubois），是非官方儿童向改编。
- 文明2数据来自本地 `civ2_tech_tree_data_v2` 数据包（基于《文明2》`RULES.TXT` 规范与文明百科中文化整理），并用包内 `fetch_original_assets.py` 从 Civilization Wiki 拉取了 89 张原版 Civilopedia 插图、20 张原版时代×分类图标和 89 条英文 Civilopedia 原文，保存在 `data/civ2/`。
- 纯本地静态站：无外部 JS/CSS/字体/CDN，所有数据、图片、图标都在 `app/` 内；支持 PWA 添加到主屏幕离线体验。

项目文档：[doc/README.md](doc/README.md)（`requirements.md` 需求与验收标准、`design.md` 设计与取舍）。

**在线访问**：
- Cloudflare Pages：<https://history-tech-tree.pages.dev/>
- GitHub Pages：<https://halida.github.io/history-tech-tree/>（自动跳转到自定义域名）
- 源码仓库：<https://github.com/halida/history-tech-tree>

## 立即体验

直接双击打开 **`app/index.html`** 即可，不需要联网，也不需要安装任何东西。

想在手机上玩，可以在项目根目录启动本地服务器：

```bash
python3 -m http.server 8765 --bind 0.0.0.0 --directory app
# 浏览器打开 http://127.0.0.1:8765/
```

## 怎么玩

- **科技树类型切换栏**：顶部三个标签 `🌱 核心100` / `🏛️ 文明2` / `📚 完整版`，随时切换；每棵树有独立的解锁进度（分别存 `localStorage`），并记住上次选择。
- **🌳 科技树**：每行最多 3 个节点的竖向树，拖动平移、滚轮/双指缩放；顶部时代胶囊可一键跳到对应时代。
  - 灰色虚线 `???`：还差前置科技才能解锁。
  - 橙色 `未知发明`：点击后根据谜面从 4 个选项中猜出它；答对解锁并自动展示详情。
  - 右下角 `🎯`：定位并聚焦下一项可探索的未知发明。
- **⏳ 时间轴**：列出当前树全部项目，支持搜索、按当前树的时代筛选、只看可探索。完整版/核心100显示年份和间隔；文明2没有真实年份，改为按「时代 + 科技层级」排序并隐藏年份间隔标记。
- **探索手账（详情抽屉）**：
  - 完整版 / 核心100：`一句话看懂`、`以前多麻烦`、`灵光一现`、`改变了什么`、历史图片（支持点击放大 Lightbox）、前置/后续/其他关联（刚变为可探索的子科技标出 `✨ 新解锁`）、探索档案、英文原始资料折叠区、维基百科链接、语音朗读、相近年份对照、`🌳 在科技树中查看` 联动定位。
  - 文明2：`一句话看懂`、`历史小传`、`在文明2里`、`在文明2里解锁`、原版 Civilopedia 插图（244×181 WebP，支持点击放大）、原版时代×分类像素图标、`原始资料（英文，来自文明百科）`折叠区（Civilopedia 英文原文）、前置/后续科技、相邻科技对照、文明百科链接、语音朗读；科技树卡片缩图、时间轴与关联 chip 均使用由原版插图生成的 128×96 WebP 缩图。
  - 时代 100% 或整棵树全部解锁时弹出阶段成就提示；桌面端支持 `Esc` 关闭弹窗/抽屉/大图、`+`/`-` 缩放。
- **👀 家长预览**：点击后先弹出「家长验证」——随机出一道成人计算题（「折后满减」与「涨跌回本百分比」两种题型轮流出现），答对才能透视当前树全部项目；答错 3 次自动换题，「取消」不进入；退出预览无需验证。
- **↺ 重置**：只重置当前选中科技树的进度（核心100 回到 打制石器/控制用火/驯化小麦；文明2 回到 字母/青铜冶炼/制陶术；完整版同理）。

## 核心100 的压缩方式

- 100 项清单在 `scripts/core100.py` 的 `CORE_100_TITLES`（按完整版英文名精确匹配），覆盖 7 个时代：14 / 13 / 11 / 11 / 16 / 17 / 18 项；`CORE_NAME_OVERRIDES` 给孩子常见叫法（如 造纸术/电灯/电池/互联网/智能手机/生成式AI）。
- 依赖关系手工压缩成 `CORE_100_PARENTS`：每项指向 1~2 个核心内前置，只有 3 个起点无前置；构建时校验「前置年份不晚于子项」且 100 项全部可达。
- 名称、四段故事、图片、原始资料和猜谜线索复用完整版内容；猜题干扰项重新在当前这 100 项内生成。

## 目录结构

```
2026_12_24_历史科技树/
├── README.md
├── doc/                       # 项目文档：requirements.md（需求）/ design.md（设计）/ README.md（索引）
├── .github/workflows/deploy-pages.yml  # push main 后自动把 app/ 发布到 GitHub Pages
├── app/                       # 可直接打开的 HTML App（支持 PWA）
│   ├── index.html             # 首屏仅同步加载核心100，其余树按需动态加载
│   ├── manifest.json          # PWA 清单与本地图标（icon.svg / icon-192.png / icon-512.png）
│   ├── style.css
│   ├── app.js                 # 三棵树的切换、渲染与交互
│   ├── data.js                # 完整版（约 3.5 MB，按需加载）
│   ├── data-core.js           # 核心100（约 125 KB，首屏加载）
│   ├── data-civ2.js           # 文明2（约 222 KB，按需加载）
│   └── img/                   # 2655 张历史图片 + img/civ2/（civilopedia/ 89 张 244×181 WebP 原版插图、category/ 20 张原版分类图标、thumbs/ 89 张 128×96 WebP 缩图）
├── data/
│   ├── raw/                   # Historical Tech Tree 原始 API 数据
│   ├── enriched/              # LLM 中文内容缓存与翻译
│   ├── civ2/                  # 文明2数据包：civ2_techs.json / civ2_edges.json / icons/ / civ2_quiz.json
│   │                          #   + fetch_original_assets.py / images/（89 插图 + 20 分类图标）/ thumbs/（89 缩图）/ civ2_techs_with_wiki.json
│   ├── techs.json             # 完整版合并数据
│   ├── techs-core.json        # 核心100 合并数据
│   └── techs-civ2.json        # 文明2 合并数据
└── scripts/
    ├── fetch_data.py          # 下载 Historical Tech Tree API 与图片
    ├── config.py              # 完整版的时代、领域分类、术语表、年份格式化
    ├── core100.py             # 核心100 清单与手工压缩依赖
    ├── enrich_llm.py          # 为完整版 2655 项生成中文内容
    ├── enrich_civ2.py         # 为文明2 89 项生成猜谜线索
    ├── translate_meta.py      # 翻译结构化元数据与备注
    ├── build.py               # 统一构建三棵树，输出 app/data*.js
    ├── llm_client.py          # 读取本机 OpenCode magpie 网关的极简客户端
    └── e2e_test.py            # 用 chromedriver 做三棵树的桌面/手机端测试
```

## 数据来源与加工说明

1. **完整版**：`https://www.historicaltechtree.com/api/inventions/slim`、`.../details` 与 `https://images.historicaltechtree.com/tech-images/*.webp`，原始 JSON 与图片在 `data/raw/`、`app/img/`；中文名、四段故事和猜谜由本机 LLM 网关批量生成。
2. **文明2**：`data/civ2/civ2_techs_with_wiki.json` 提供 89 项中文名、`summary_zh`、`description_zh`、`gameplay_zh`、解锁内容与 89 条英文 Civilopedia 原文；`civ2_edges.json` 提供 158 条依赖边；`civ2_quiz.json` 是批量生成的谜面（已校验不含答案名）。原版 89 张 Civilopedia 插图（源文件 244×181 PNG，构建时转为高质量 WebP 输出到 `app/img/civ2/civilopedia/`）、20 张时代×分类像素图标（36×20 PNG）与 89 张 128×96 WebP 卡片缩图（`data/civ2/thumbs/`，由原版插图生成）由 `data/civ2/fetch_original_assets.py` 从 Civilization Wiki 拉取并处理；构建时输出到 `app/img/civ2/`，映射「历史小传 / 在文明2里 / 解锁内容 / 原版插图 / 原版分类图标 / 英文 Civilopedia 原文」，卡片缩图、时间轴与关联 chip 使用缩图路径，并分配合成年份用于排序和相邻对照。
3. **核心100**：`CORE_100_TITLES` + `CORE_100_PARENTS` 定义清单与依赖；`build.py` 从完整版复制内容并重新生成布局与猜题干扰项。
4. **依赖边**：完整版把 `Prerequisite / Component / Improvement / Inspiration` 四类关系视为依赖；核心100 与文明2统一用 `Prerequisite`。
5. **声明**：Historical Tech Tree 与《文明2》原始资料版权归各自作者/权利人所有，本项目仅作个人教育学习用途；模型生成内容个别条目可能有偏差，欢迎对照原始数据修正。

## 重新生成与部署

```bash
# 1. 下载完整版原始数据与图片（已存在会跳过）
python3 scripts/fetch_data.py

# 2. 生成完整版中文卡片内容（断点续跑）
python3 scripts/enrich_llm.py --workers 10 --batch-size 8

# 3. 翻译术语表
python3 scripts/translate_meta.py --only countries,recognition,subfields,naturalOrigin,notes --workers 6

# 4.（可选）重新生成文明2猜谜线索
python3 scripts/enrich_civ2.py

# 4b. 重新拉取文明2原版 Civilopedia 插图 / 分类图标 / 英文原文（已有图片会跳过）
(cd data/civ2 && python3 fetch_original_assets.py --workers 6)

# 5. 一次生成三棵树：app/data.js / data-core.js / data-civ2.js 与 data/techs*.json
python3 scripts/build.py

# 6. 端到端冒烟测试
python3 scripts/e2e_test.py --shots /tmp/opencode/htt/shots

# 7. Cloudflare Pages 部署（本机 wrangler 已配置好授权）
wrangler pages deploy app --project-name history-tech-tree --branch main --commit-dirty=true
```

说明：
- LLM 脚本默认使用 `ollama-cloud/deepseek-v4.1-flash:1214`，可通过 `--model` 调整；`llm_client.py` 从本机 `~/.config/opencode/opencode.json` 的 `magpie` 配置读取地址与密钥，不写死密钥。
- 布局常量在 `scripts/build.py`：节点 156×84、每行最多 3 列、行距 100、分区间距 26；三棵树共用同一套 3 列竖向布局，切换树时重新渲染。
- 完整版原有 localStorage key `kids_history_tech_tree_v1` 保持不变；核心100 用 `kids_history_tech_tree_core_v1`，文明2 用 `kids_history_tech_tree_civ2_v1`，当前选中树记在 `kids_history_tech_tree_selected_v2`。

## 测试结果

`scripts/e2e_test.py` 用真实 Chromium（chromedriver）在 1440×900 桌面和 390×844 手机视口下测试，当前 **82/82 项通过**，覆盖：

- 默认核心100：首屏仅加载核心100（未加载 `TECH_DATA`）、100 节点 / 161 连线 / 7 时代 / 3 列布局 / 初始 3/100、可探索 5；猜题提示、解锁 → 4/100、详情四段故事、图片 Lightbox 放大/关闭、`Esc` 快捷键关闭抽屉、独立 `localStorage`、相近年份对照、时间轴 100 项/8 筛选/搜索/只看可探索/信息时代 18 项、`🌳 在科技树中查看` 联动定位；
- 朗读（模拟语音引擎）：首句同步 `speak`、空闲时不先 `cancel`、长文本拆短句依次读完并恢复按钮、朗读中可 `cancel` 停止；
- 文明2：按需加载成功、89 节点 / 158 连线 / 4 时代 / 5 筛选 / 无年份间隔 / 现代 28 项；未解锁节点「相邻科技」不剧透名称；原版插图生成的卡片缩图（128×95 WebP）与原版 Civilopedia 插图（244×181 WebP）加载；猜题 → 4/89；详情「历史小传 / 在文明2里 / 原版插图 / 原版分类图标 / 英文 Civilopedia 原文」与「相邻科技对照」；
- 完整版：按需加载成功、2655 节点 / 4418 依赖连线 / 3 列 / 世界 564×89318 / 初始 3/2655、可探索 381；猜题 → 4/2655；时间轴 2655 项、搜索、筛选、信息时代 305 项；家长验证全套；重置只影响完整版；
- 三棵树进度互不影响、刷新后记住上次所选树；
- 手机端：3 个切换标签完整可见、无横向溢出、核心100 一屏完整 3 列、文明2 详情原版插图与英文原文、完整版加载、家长验证弹窗适配。
