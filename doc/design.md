# 历史科技树 · 设计文档

> 记录实现方案、设计思考、关键取舍与踩坑。与 `doc/requirements.md` 配套；需求「做什么」看 requirements，本文件说明「怎么实现、为什么这么选」。

## 1. 总体架构

**一句话：纯静态前端 + Python 离线数据管线 + 多数据集切换 + 两套静态托管。**

```
外部数据源
├── historicaltechtree.com API / 图片
│     └─ scripts/fetch_data.py
│           ├─ data/raw/slim.json, details.json
│           └─ app/img/*.webp (2655)
├── scripts/enrich_llm.py → data/enriched/tech_content.json (故事+猜谜)
├── scripts/translate_meta.py → data/enriched/meta_zh.json (术语/说明)
└── civ2_tech_tree_data_v2 + Civilization Wiki
      ├─ data/civ2/civ2_techs.json / civ2_edges.json / icons/
      ├─ data/civ2/fetch_original_assets.py
      │     ├─ images/civilopedia/*.png (89，原版插图)
      │     ├─ images/category_icons/*.png (20，原版分类图标)
      │     ├─ thumbs/*.webp (89，卡片缩图)
      │     └─ civ2_techs_with_wiki.json (含英文 Civilopedia)
      └─ scripts/enrich_civ2.py → data/civ2/civ2_quiz.json (89 条谜面)
                    │
                    ▼
             scripts/build.py
             ├─ data/techs.json      → app/data.js       (window.TECH_DATA, 完整版)
             ├─ data/techs-core.json → app/data-core.js  (window.TECH_DATA_CORE, 核心100)
             └─ data/techs-civ2.json → app/data-civ2.js  (window.TECH_DATA_CIV2, 文明2)
                    │
                    ▼
             app/index.html + style.css + app.js + manifest.json（纯静态、相对路径、无外部 JS）
                    │
                    ├─ GitHub Pages (workflow 部署 app/)
                    └─ Cloudflare Pages 项目 history-tech-tree（wrangler 直传 app/）
```

### 1.1 为什么是纯静态无框架

- 原型是单 HTML，用户要求沿用样式与玩法；无需 npm/构建工具，双击 `app/index.html` 即可使用，适合分享/部署给家长和孩子。
- 全部数据预生成成三个 JS 全局变量，`file://` 和任意静态服务器都能直接加载，避免 `fetch` 的跨域/协议限制。
- 没有外部 JS/CSS/字体/CDN，满足中国访问与离线需求；页面运行时零网络请求（只有点击文明百科/维基外链）。
- 代价：`data.js` 约 3.5MB、完整版画布约 8.9 万像素高；通过首屏按需动态加载（仅同步加载 `data-core.js`）、O(1) 选中高亮（`.has-selection` + 集合 diff）、`content-visibility`、事件委托与局部解锁更新解决。
- 静态资源防缓存：`scripts/build.py` 按内容生成 8 位 hash，自动更新 `app/index.html` 中 `style.css` / `data-core.js` / `app.js` 的 `?v=<hash>` 及 `window.__ASSET_VER__`，供按需加载 `data-civ2.js` / `data.js` 时拼接版本参数。
- 离线 PWA：`app/manifest.json` 与本地 `icon.svg` / `icon-192.png` / `icon-512.png`，支持添加到主屏幕（不引入外部资源）。

### 1.2 三棵树的数据组织

- 三个数据文件由 `build.py` 用同一个 `finalize_tree()` 生成，共享同一套 schema 与前端渲染器：
  `meta / eras / categories / linkTypes / depTypeIndices / techs / links / linkNotes / linkNotesRaw`
- 输出 `app/data*.js` 前自动剔除前端未使用字段（`countryZh` / `countryHistZh` / `type`）及空值键（`""` / `[]` / `None`）；`data/techs*.json` 仍保留本地生成供排查，但已加入 `.gitignore` 停止 Git 追踪。
- 连线去重使用独立的 `seen_links: set[str]`，避免无 `note` 的重复边漏过。
- 每个 tech 统一字段（缺失时用空值/空数组）：`id, idx, name, nameEn, subtitle, subtitleZh, icon, iconImg, img, year, yearLabel, yearShort, era, category, type, typeZh, fields, subfields, def, trouble, spark, sparkTitle, impact, impactTitle, unlockLines, quizHint, quizClue, wiki, wikiLabel, inventors, orgs, location, recognition, naturalOrigin, rawDate, rawDetail, x, y, quiz{clue,options,answer}`
- 前端 `loadTreeData(treeId)` 整体替换当前树的 `DATA/TECHS/ERAS/CATEGORIES/LINKS/...` 等变量并重建树 DOM；不在每棵树里复制一套逻辑。
- 每棵树独立进度 key；`scripts/build.py` 按树的尺寸生成 `meta.worldW/worldH/nodeW/nodeH/cols`，前端从 meta 读取，避免写死布局。

## 2. 数据管线与关键设计

### 2.1 完整版（2655 项）

- 原始 API：`slim.json`（科技基础信息）+ `details.json`（位置、年代说明、自然来源、百科等）+ 官网 2655 张图片。
- 中文内容：本机 OpenCode `magpie` 网关（DeepSeek 系列）批量生成，脚本支持断点续跑，缓存 `data/enriched/tech_content.json`；术语（国家、奖项、子领域、自然来源、167 条补充说明）单独翻译缓存。
- 猜谜：`trouble + spark` 式儿童故事不做关键词匹配题，而是让模型给每条写 45–85 字谜面；构建时校验谜面不含答案中文名（≥2 字）或英文名，违规回退为 `trouble + spark + 猜猜这是什么？` 并替换答案字样。
- 干扰项：`choose_quiz_options()` 用 id 的 SHA-256 生成确定性随机数；评分优先同 `category`、同 `era`、`log10(|Δyear|+10)` 相近，排除同名/包含关系；选项乱序后记录 `answer`。保证结果可重现（不同机器构建同一 id 结果一致）。
- 依赖连线：原始 12 种关系中，`Prerequisite / Component / Improvement / Inspiration` 四类作为「依赖」；其余 8 类（副产品、需求推动、淘汰、推测等）只在详情「其他关联」展示。四类依赖在年份上不倒退，因此天然无环。
- 原始英文资料：`rawDate/rawDetail` 与 `linkNotesRaw` 随数据保留，详情页用 `<details>` 折叠，不干扰儿童阅读但信息不丢。
- 布局（后改为三列）：早期尝试 14 列网格，手机端横向太长；现为 `COLS=3`，宽 564px、行距 100px；完整版高 89318px。每棵树按 `(era, year, nameEn)` 排入 3 列行优先网格。

### 2.2 核心100（重做后的方案）

**第一版的教训**：最初用「核心清单 + 自动 BFS 找最近选中祖先」生成依赖，虽然结构合法，但出现两个问题：一是选入了颜料、衣服、编织与编篮、榫卯、星盘、纺车、焦炭炼铁等过于细碎/偏门的条目；二是自动依赖出现「甲骨文 ← 手斧」「雷达 ← 铁路」这类无语义边。用户明确否定「乱七八糟，不是核心100」。

**第二版原则**：

1. **先定义「文明主干」**：覆盖生存（火/农业/畜牧）、材料（青铜/铁/玻璃/钢/塑料/半导体）、能源（蒸汽/电/内燃/核/光伏）、交通（轮/帆/火车/汽车/飞机/高铁/卫星/登月）、信息（文字/印刷/电报/电话/无线电/电视/计算机/互联网/手机/AI）、医学与生命（疫苗/青霉素/DNA/基因编辑/mRNA）、科学基础（几何/微积分/万有引力/望远镜/显微镜）七条主线。
2. **每项必须是里程碑而非细分改进**：例如保留「电灯」而不保留「碳丝灯泡」；保留「蒸汽机」而不保留「高压蒸汽机」；保留「电话」而不保留「电话交换机」。
3. **显示名说孩子话**：`CORE_NAME_OVERRIDES` 把「锡青铜→青铜冶炼」「块炼铁与熟铁→铁器」「纸→造纸术」「伏打电堆→电池」「白炽灯泡→电灯」「电子通用计算机→电子计算机」「互联网协议套件→互联网」「大语言模型聊天机器人→生成式AI」等改短、改常用。
4. **依赖必须手工压缩**：`CORE_100_PARENTS` 为每个节点指定 1~2 个同在这 100 项中的前置。约束：
   - 仅 3 个起点（打制石器/控制用火/驯化小麦）无前置；
   - 前置年份不得晚于子项（构建时硬校验，发现反例如「驯化小麦 → 驯化绵羊」年份倒置，改为「弓箭 → 驯化绵羊」后调整方案）；
   - 全部 100 项从 3 个起点可达；当前 161 条边，初始可探索 5 项；
   - 逻辑链示例：打制石器→手斧→弓箭→马的驯化；陶器→铜冶炼→青铜冶炼→铁器→炼钢；纸+甲骨文→活字印刷术；电池+指南针→电动机→发电机；电灯+电子计算机→晶体管→集成电路→微处理器→个人电脑→互联网→万维网；GPU+互联网→深度学习→生成式AI。
5. **清单**：固定 100 项，按 7 个时代 14/13/11/11/16/17/18 分布，清单与依赖集中在 `scripts/core100.py`，方便人工审查与后续替换；内容、图片、原始资料、谜面复用完整版，猜题干扰项在核心 100 内重新生成。

### 2.3 文明2（89 项）

- 数据包 `civ2_tech_tree_data_v2`：`civ2_techs.json`（89 项中文 summary/description/gameplay/unlocks/obsolete/epoch/category/tier/图标路径）、`civ2_edges.json`（158 条 source→target 依赖）。
- **没有真实年份**：引入合成年份 `year = (eraIndex+1)*100000 + tier*1000 + 同层序号` 用于排序、完整版通用布局与相邻对比；`yearLabel = "{时代}时代 · 第{tier+1}层"`，`yearShort = "第 {tier+1} 层"`。`meta.hasRealYears=false`，时间轴不显示间隔标记，相邻对照改为展示「同层 / 早 N 层 / 晚 N 个时代」。
- **内容映射**：`def=summary_zh`；`spark=description_zh`，标题改为「🌍 历史小传」；`impact=gameplay_zh`，标题改为「🎮 在文明2里」；`trouble` 留空，前端按字段存在性决定是否渲染故事框；`unlockLines` 把 unlocks/obsoletes 拼成中文标签行，详情单独展示「🎁 在文明2里解锁」。
- **猜谜**：`scripts/enrich_civ2.py` 用 LLM 为 89 项生成 45–85 字谜面，校验不含答案中文名或连续两字/英文名词，缓存 `data/civ2/civ2_quiz.json`；提示改为「领域 + 时代」。
- **原版图片与英文原文**：运行数据包脚本 `fetch_original_assets.py`：
  - 发现 Fandom 的 MediaWiki 不支持 `prop=extracts`，原脚本抓到 0 条英文文本；改为 `prop=revisions&rvslots=main` 拉 wikitext，提取 `== Civilopedia entry ==` 段落并清理 wiki 标记，最终 **89/89** 成功；
  - 发现原数据包中 industrial 时代图标文件名写成 `File:Industrial ...`，Wiki 实际为 `File:Industrial Revolution ...`，增加 `wiki_file_for_asset()` 映射，补齐 5 张分类图标（20/20）；
  - Fandom 对 `.png` URL 实际返回 WebP 字节（RIFF/WEBP）；脚本增加检测，若本机有 ImageMagick 则转换为真正的 PNG（否则原样保存也能被浏览器解码）；
  - 额外从 89 张原版插图生成 `thumbs/<id>.webp`（128×96，质量 82，共约 400KB），避免在科技树中加载 4.5MB 大图并使用旧 SVG 图标；
  - 详情大图由原版 244×181 PNG 经 `scripts/build.py` 转为高质量 WebP（`app/img/civ2/civilopedia/*.webp`, quality=88，4.4MB→1.6MB，`object-fit: contain` 完整显示），原始 `data/civ2/images/civilopedia/*.png` 保留不动；档案展示 36×20 原版分类图标（`image-rendering: pixelated` 放大），英文原文进入「📚 原始资料（英文，来自文明百科）」折叠区。
- **旧的 SVG 图标如何处置**：原数据包自带 89 张 SVG 图标，第一版用于卡片与详情 hero；用户指出「图片应替换成原始图片」「缩图没更新」后，构建时不再复制 `icons/` 到 `app/img/civ2/`，节点、时间轴、关联 chip、详情标题统一走 `iconImg = img/civ2/thumbs/<id>.webp`，detail hero 走 `img = img/civ2/civilopedia/<id>.png`。保留 `data/civ2/icons/` 原始包内容但不用于前端展示。
- **文明2分类**：数据包 5 类（academic/applied/military/economic/social）映射为 5 个分类色与 emoji；4 个时代单独配色（古代棕、文艺复兴蓝、工业红、现代青）。

## 3. 前端设计

### 3.1 状态与切换

- 全局状态：`currentTreeId, savedUnlocked, isParentPreview, selectedNodeId, currentView, tlFilter, tlAvailOnly, tlQuery, focusedAvailId, currentSheetTech, sheetMode, verifyQuestion/Attempts/Turn, cam, dragState, pinchState, needCameraReset` 等。
- `switchTree(treeId, force)`（异步 + `switchSeq` 防竞态）：
  1. 若目标树数据未加载，先经 `ensureTreeData(treeId)` 动态插入 `<script src="data-xxx.js?v=...">`（兼容 `file://`），加载期间 Toast 提示；
  2. 关闭语音、清计时器、关闭验证/重置/Lightbox/底部抽屉、清除预览状态与选中态；
  3. 保存 `kids_history_tech_tree_selected_v2`，`loadTreeData(treeId)` → `loadProgress()` → 更新切换栏、标题、搜索框 placeholder；
  4. 重建画布尺寸、时代分区、连线、节点、时代跳转与时间轴筛选；
  5. 重算可见状态并重置相机；若当前在时间轴视图，仅重渲列表并标记 `needCameraReset=true`，等切回树时再重置相机。
- 交互增强：详情支持「🌳 在科技树中查看」联动定位、图片点击全屏 Lightbox、猜谜解锁时代/整树 100% 成就横幅与「✨ 新解锁」子科技标记、桌面快捷键（`Esc` 按优先级关闭弹窗/抽屉，`+`/`=`/`-` 缩放）。
- 启动：`initTreeSwitcher / initNodesDelegation / initTimelineDelegation / initGestures / initKeyboardShortcuts`，读取上次选中树（默认 `core`），`switchTree(initial, true)`。
- 防止切换树后旧闭包引用旧数组：所有渲染函数读的是模块级 `let` 变量（`TECHS/ERAS/LINKS/...`），切换时整体替换；DOM 节点数组 `nodeEls/edgeEls` 随树重建。

### 3.2 3 列布局与相机

- `build.py` 布局常量：`NODE_W=156, NODE_H=84, COLS=3, GAP_X=22, PITCH_X=178, PITCH_Y=100, MARGIN_X=26, ERA_PAD_TOP=44, ERA_PAD_BOTTOM=20, ERA_GAP=26`。世界宽恒为 564px。
- 为什么最大 3 列：原型手机竖屏 570px 放 3 列；14 列在 390px 手机一屏只能显示 2–3 列但横轴有十几个节点，拖动找节点很痛苦。改为 3 列后：
  - 手机初始 `scale=0.62`，全宽 350px，一屏正好 3 列（左右各约 20px 留白）；
  - 桌面 `scale=1.1` 居中，卡片约 170×92 可读；
  - 代价是完整版世界高约 89318px（约 890 行），依靠时代胶囊、🎯 聚焦、缩略时间轴和缩放找节点；时间轴视图承担全量检索。
- 相机：`applyCamera()` 每次动态 clamp；`ww<=vw` 水平居中，`wh>vh` 限制上下边距（顶部最多 44px 留给时代胶囊栏）；时代跳转把该时代上部约 170px 置于视口中线；`focusNextAvailable` 循环遍历可探索项并保证缩放不低于 0.7。
- 性能：
  - `buildEdges/buildNodes` 只在切换树或重置时建 DOM；`#nodes-layer` 采用单一 click 事件委托；猜谜解锁调用 `updateTreeAvailabilityFor(techIdx)` 局部更新该节点及 `DEP_OUT` 邻居与相连边；切树/预览/重置仍走全量 `updateTreeAvailability()`。
  - 选中高亮：给 `#canvas-world` 切换 `.has-selection` 类，由 CSS 自动淡出非高亮节点/边；JS 仅维护 `highlightedNodes` / `highlightedEdges` 集合做 O(1) 级增删；移除 `.edge-path` 全局 CSS `transition`，`#canvas-world` 使用 `translate3d(...) scale(...)` 与 `will-change: transform`。
  - 音效：`playUnlockSound()` 复用模块级单例 `unlockAudioCtx`，挂起时先 `resume()`，避免泄漏 `AudioContext`。
  - 连线 4419 条在完整版中若全部实色会喧宾夺主：默认 `stroke-width:1.2; opacity:0.34`，两端解锁的边加深，选中因果链高亮其余淡出；祖先+后代超过 60 个时只高亮直接邻居（石器这类元老有 1800+ 后代，否则整屏变色）。
  - 数百个可探索节点不做无限脉冲动画，只有 🎯 聚焦的那一个加 `.focus-pulse`。
  - 时间轴卡片/间隔用 `content-visibility:auto; contain-intrinsic-size:auto ...` 减少 2655 项布局开销；每次筛选/搜索/切树重渲列表。
- 超长世界（~89318px）在 Chromium 的 SVG 与 CSS transform 下正常；已验证跳转到数字时代后节点可点、连线正常。
- 线路径：不同行用纵向三次贝塞尔（源底部→目标顶部）；同一行用横向贝塞尔（侧边连接）；文字/HTML 全部经 `esc()` 转义再进 `innerHTML`。

### 3.3 锁与解锁

- `stateOf(tech, active)`：已解锁→`unlocked`；否则所有 `DEP_IN` 都已解锁→`available`；否则 `locked`。
- `available` 提示：无前置显示「从零开始的探索」；≤2 项显示 `由「A + B」引发`；更多显示前 2 项 + 共 N 项。
- 家长预览时 `getActiveUnlocked()` 返回 `ALL_IDS`，不写 localStorage、不改 `savedUnlocked`；关闭后恢复孩子进度。
- 重置只重建当前树 `savedUnlocked = INITIAL_IDS`。

### 3.4 图标与媒体渲染

- 数据字段：`icon`（emoji 兜底/占位）、`iconImg`（有则显示图片图标）、`img`（详情主图）。
- `nodeInnerHtml()`：unlocked 时若 `iconImg` 存在，渲染 44×33 圆角缩图（`.node-icon.has-img`/`.node-icon-img` 等比 cover）；否则显示分类色背景 + emoji。available/locked 保持 ❓/🔒 emoji。
- `iconNameHtml()`：用于时间轴标题、详情关系 chip、相邻列表；有 `iconImg` 时输出 24×18 inline 图片 + 名称。
- 详情：
  - `setSheetTechIcon()`：标题图标优先 `iconImg`（56×42 缩图），否则 emoji；
  - `heroHtml`：有 `img` 则用 `.detail-img`（文明2加 `.civ2-art`：`object-fit: contain; max-height:230px;` 完整显示 4:3 原图；完整版/核心100维持 `cover` 档案照片风格）；无 `img` 才退回 112×112 图标 hero；
  - 故事框按字段存在条件渲染（文明2没有 trouble；spark/impact 用数据自带标题）；
  - 探索档案按字段条件追加；文明2额外显示原版分类图标；wiki 链接文案按 `wikiLabel`；
  - 原始资料折叠区按 `META.treeId === 'civ2'` 调整标题与字段标签（`Civilopedia（英文原文）` / `📚 原始资料（英文，来自文明百科）`）。
- 时间轴/相邻对照适配文明2：无年份间隔、排序说明「按科技层级从低到高排列」、相邻按钮文案和标题改「相邻科技」、差异标签按层级/时代计算。

### 3.5 家长验证设计

- 需求是「只有大人算得出来的计算题」；只靠大数四则运算孩子用草稿纸/计算器就能算，成人反而心算慢，所以选择**成人生活概念 + 两步整数运算**：
  - 折后满减：原价 100 的倍数 × 折扣（70/75/80/85/90 的整数百分比）必为整数，再减 20/30/40/50；成人熟悉「几折 + 满减」，孩子通常未熟练掌握三位数×小数/百分数；
  - 涨跌回本：用成对整数比例（20↔25、50↔100），考察「百分比基数不同」的成人思维；计算器按键也未必能想明白列式。
- 交互：`onParentPreviewClick()` 关闭预览无需验证、开启则 `openParentVerify()`；`makeVerifyQuestion()` 用 `verifyTurn % 2` 轮流切题型；输入清洗全角数字、`．`、逗号、元/%/空格；整数容差 1e-9；答错 `shakeVerifyCard()`；3 次换题时会自然切到另一题型；成功后 `setParentPreview(true)` 并显示 Toast。
- 不把答案/题目固定写死；不发网络请求；不存 localStorage，刷新后需重答。
- 关闭预览/重置/切树时清理验证状态和计时器，防止竞态。

### 3.6 新功能对旧功能的兼容

- 原有完整版 localStorage key 不变，老用户进度保留；三棵树 key 独立。
- 切树时保留 `currentView`；若正在时间轴视图，`needCameraReset` 标记延迟到切回树时重置相机，否则隐藏的 `#tree-view` `clientWidth=0` 会让 `resetCamera()` 失效（踩坑）。
- `confirmReset()` 同样处理「在时间轴视图重置」的相机重置。
- 文明2的 `id` 是数据包短横线 id（如 `the_wheel`），完整版是 `rec...`，统一走 `data-id` / `Map`，不混用 DOM id 选择器。

### 3.7 语音朗读（iOS Safari / iOS Firefox 兼容）

- 症状：手机 iOS + Firefox 点击「朗读」无声且按钮停在「停止朗读」。根因不是 Firefox 没有 Web Speech API（iOS 所有浏览器共用 WebKit 语音），而是原实现每次朗读前都无条件 `speechSynthesis.cancel()`；**iOS WebKit 在引擎空闲时被 cancel 后会让紧接着的 `speak()` 静默失败**。此外 `openDetailSheet` 等入口的 `stopSpeech()` 也会在空闲时反复 cancel，进一步毒化引擎。
- 修复方案：
  1. `stopSpeech()` 仅当 `isSpeaking || synth.speaking || synth.pending` 时才 `cancel()`；空闲时只重置本地状态，绝不 cancel；cancel 后若 `synth.paused` 则 `resume()`；
  2. 第一句 `speak()` 必须在点击事件的同步调用栈执行：不 `await getVoices()`、不等 `voiceschanged`、不放进 `setTimeout`；先同步 `resume()`（唤醒被后台挂起的引擎），设置 `navigator.audioSession.type='playback'`（支持时）以避开静音键；
  3. 同步读取已缓存 voice 列表挑选中文 voice（`zh-CN/zh-Hans/zh`），拿不到就不设 voice、只设 `utter.lang='zh-CN'`，让系统选默认中文语音；
  4. 文本按标点拆成 ≤60 字短句逐条朗读（`splitSpeechText`），每句只放一个 utterance，`onend` 接下一句，规避 iOS 长句截断/中段静音；保留 utterance 引用防止 GC 丢失 `end` 事件；`speechToken` 代际号丢弃旧事件；
  5. 看门狗：3 秒内没有触发 `onstart` 判定未能开始，`stopSpeech()` 恢复按钮并 Toast 提示检查静音键/音量/系统中中文语音；成功 `onstart` 后清除计时器；
  6. 用户中途点「停止」才 cancel 当前朗读；关闭/切换详情会 stop 当前朗读并重置 UI。
- 静音开关根因（iPhone Chrome / iOS 27 实测）：`speechSynthesis` 在 iOS 上走 ambient 音频通道，侧边静音开关打开时被静音；Safari 可用 `navigator.audioSession.type='playback'` 切到 playback 通道，但 iOS Chrome（WKWebView）没有 `navigator.audioSession`，原代码的 try/catch 直接跳过，因此静音开关下无声、去掉静音即可朗读。修复：`unlockIOSAudio()` 在点击手势同步执行——有 `navigator.audioSession` 时设为 `playback`，同时 iPhone/iPad 上复用播放一段 100ms 静音 WAV 的 `<audio loop>`（非 muted，volume=0.01）并 `resume()` 一个共享 `AudioContext`，把 WKWebView 音频会话切到 playback 通道；停止/读完时暂停该静音音频。
- 实测该静音音频方案在用户 iPhone Chrome（iOS 27）仍未绕过静音开关，暂停继续攻克；当前改为在 iPhone/iPad 上于朗读按钮内（主文案下方）显示灰色极小字「请取消静音」提示用户关掉侧边静音开关（`.speech-hint`，`isIOSDevice()` 判断；`updateSpeechButton` 只更新 `.speech-label`，保留提示）。
- 测试：`e2e_test.py` 注入模拟语音引擎校验「首句同步 speak 且空闲不 cancel」「拆句读完自动恢复按钮」「朗读中可 cancel 停止」「iOS Chrome 无 audioSession 时同步播放静音音频切 playback 并继续朗读」，以及 iPhone 详情显示「请取消静音」，全部通过（总计 84 项）。

## 4. 部署与访问设计

- **GitHub Pages**：`.github/workflows/deploy-pages.yml` 在 push main 后用 `actions/upload-pages-artifact@v3` 上传 `app/`，`actions/deploy-pages@v4` 发布；Pages 使用账号自定义域名，`halida.github.io/history-tech-tree/` 会跳转到 `blog.linjunhalida.com/history-tech-tree/`。
- **Cloudflare Pages**：项目 `history-tech-tree`，生产分支 `main`，直接 `wrangler pages deploy app --project-name history-tech-tree --branch main --commit-dirty=true` 上传静态目录（`app/`）；生产地址 `https://history-tech-tree.pages.dev/`，每次生成一个 `<hash>.history-tech-tree.pages.dev`；未操作 DNS/自定义域名（用户自行绑 `htt.llj.click`）。
- **本机授权**：全局安装并已登录的是 Cloudflare 新 CLI `cf`（OAuth 存在 `~/.config/cloudflare/config/default.enc`）；上游 `wrangler` 未单独登录。`~/.local/bin/wrangler` 是本地适配封装：用 node 导入 `cf` 的 auth-token 模块取当前 OAuth token 放进 `CLOUDFLARE_API_TOKEN` 再 `exec npx -y wrangler "$@"`；凭据不落项目、不写入文档。`wrangler whoami` 已验证可用。
- **wrangler 4.177+ 的坑**：新建 Pages 项目默认会委托给 Workers 部署，报 `Missing entry-point to Worker script or to assets directory`；对 `pages project create` 加 `--force` 可创建旧版 Pages 项目，提示明确说仅创建时用一次，后续 `pages deploy` 不再需要 `--force`。
- **路径兼容**：上线前检查 `app/index.html`/`app.js`/`style.css`/`data.js`：只有相对引用 `style.css`、`data.js`、`data-core.js`、`data-civ2.js`、`img/...`；无 `/history-tech-tree/`、`<base>`、`baseURL`、`publicPath`、`location.pathname` 逻辑。README 中的 GitHub 链接不属于发布目录。
- **中国访问分析**：
  - 页面零外部 JS/CSS/字体/请求；唯一外链是详情里的维基/文明百科超链接（点击才打开）。
  - 免备案只能选非大陆节点；Cloudflare Pages 免费版无大陆节点、无 China Network；用户若要「国内很快 + 自有域名」，可选 EdgeOne Pages 国际站（全球可用区不含大陆，默认预览域名大陆返回 401，需绑自有域名）、香港/海外优化线路 VPS；阿里云 ESA「不含中国大陆」区域同理；大陆节点/含大陆区域均需 ICP 备案。此结论写入全局知识库 `~/Dropbox/projects/my_agents/doc/cloudflare-pages.md`。
- **隐私/安全**：
  - 前端无任何密钥；`scripts/llm_client.py` 运行时从 `~/.config/opencode/opencode.json` 读 `magpie` 地址与 key，不写死；文档不出现 token。
  - `.gitignore` 排除 `__pycache__`、`data/enriched/*.log`、`*.tmp`；本地 `.git/info/exclude` 另排除 `.wrangler/`（含账号缓存）；`data/civ2/` 保留脚本与结果。
  - 公开仓库只暴露提交者邮箱 `linjunhalida@gmail.com`（Git 元数据），代码/数据/图片中无邮箱或私密路径；如需隐藏可将 git 身份改为 GitHub noreply 并改写提交（属后续可选项）。

## 5. 测试设计

- 工具：`scripts/e2e_test.py` 直接通过 chromedriver 的 WebDriver HTTP 协议驱动系统 Chromium（不依赖 Selenium/Playwright）；启动本地 `http.server` 服务 `app/`；截图输出到 `--shots`。
- 视口：桌面 1440×900，手机 390×844（`Emulation.setDeviceMetricsOverride`）。
- 当前 **84 项通过**，覆盖：
  1. 默认核心100：100 节点/161 连线/7 时代/每行≤3 列/初始 3、可探索 5；🎯；猜题→答错提示→答对→4/100 详情→独立 localStorage→相近年份；朗读模拟引擎（首句同步 speak 且空闲不 cancel、分句读完恢复、中途取消）；时间轴 100 项/8 筛选/搜索望远镜/只看可探索/信息时代 18 项。
  2. 文明2：89 节点/158 连线/4 时代/5 筛选/现代 28 项/0 间隔；切换保留时间轴视图；缩图来自 `img/civ2/thumbs/*.webp`（naturalWidth 128）；猜题→4/89；详情原版 Civilopedia 插图（naturalWidth 244）、`历史小传`/`在文明2里`、原版分类图标、英文 Civilopedia 折叠区；相邻科技对照「同层/早/晚」。
  3. 完整版：2655 节点/4419 连线/3 列/世界 564×89318/初始 381；猜题→4/2655、详情四段+图片+档案+原始英文资料；时间轴 2655 项/8 筛选/214 间隔/搜索/只看可探索/信息时代 305 项。
  4. 家长验证：先弹验证不直接进；整数题目；答错不进；3 次换题（题型轮换）；答对 2655/2655 且无锁定；退出无需验证并恢复 4/2655；再次进入重新答题；取消不进。
  5. 重置：只重置完整版到 3/2655；切回核心100仍 4/100、文明2仍 4/89；刷新后记住文明2。
  6. 手机端：无横向溢出、3 个树标签完整可见、核心100 一屏 3 列、时间轴 100 项、核心猜题→详情、文明2 原版缩图与详情原图/英文原文、完整版 2655 项加载、家长验证弹窗在视口内。
- 另有构建级校验（`build.py` 内置断言 + 验证脚本）：三棵树 quiz 题目/答案下标/选项唯一性/无剧透、核心100 前置年份不晚于子项且 100% 可达、所有图片/缩图文件存在且为真实 PNG/WebP。
- 线上检查：每次 Cloudflare 部署后用 curl 检查 `index.html/style.css/app.js/data*.js/img/...` 200，并用 headless Chromium 验证生产地址的树切换、新数据与图片加载。

## 6. 关键取舍记录

| 议题 | 选择 | 原因 | 放弃的方案 |
|---|---|---|---|
| 前端形态 | 单页纯静态 HTML+CSS+JS | 可离线双击打开、零外部依赖、易部署 | React/Vite、服务端渲染 |
| 树布局 | 3 列竖排 + 时代分区 | 手机一屏 3 列、保持原型观感 | 14 列横轴（太长）、D3 自由力导向（不稳定） |
| 多棵树 | 三个 JS 全局数据 + 统一 schema + 运行时切换 | 实现简单、可离线、复用渲染器 | 三套独立页面/重复代码 |
| 核心100 | 人工清单 + 人工压缩依赖 | 第一版自动依赖语义混乱且条目偏门；用户要求真正核心 | 按图中心性自动选、BFS 自动补祖先 |
| 文明2时间 | 合成年份（时代+层级）+ 无年份间隔 | 数据包无真实年份，需要排序和相邻对照 | 硬编年份（不准确）、不给时间轴排序 |
| 文明2图片 | 原版 Civilopedia PNG 做详情图；原版插图生成 128×96 WebP 做缩图；原版 36×20 分类图标入档案；SVG 退出前端 | 用户明确要求用原版图片且缩图要更新；原图 244×181 适合大图，缩图控制体积与清晰度 | 直接用 4.5MB 原图做 30px 卡片、继续用 SVG 占位 |
| 文明2数据补全 | 修 fetch 脚本用 MediaWiki revisions 取 wikitext；补 Industrial Revolution 图标映射；WebP→PNG 转换 | Fandom 无 TextExtracts、数据包 icon 文件名有误、返回格式是 WebP；必须让脚本可复现 | 不拉英文原文、手工修文件不可复现 |
| 家长验证 | 折后满减 / 跌涨回本 两类整数题轮换 | 成人生活经验 + 多步计算；孩子易卡住；答案整数无歧义 | 大数四则（算草纸可解）、简单问答题、固定题 |
| 进度存储 | 每棵树独立 localStorage + 选中树 key | 切换树互不影响；保留完整版旧 key 不丢进度 | 单一进度 key |
| 托管 | GitHub Pages + Cloudflare Pages 直传 | 用户先 GitHub Pages，后要求中国可访问且免备案；Cloudflare 直传不依赖 GitHub push | 仅 GitHub Pages、国内节点/备案方案、操作 DNS |
| 外链/字体 | 全部本地，无外部 JS/CSS/fonts | 中国访问与离线要求；避免外部 JS 被墙导致故障 | Google Fonts/CDN、统计脚本 |
| 文档 | 项目 `doc/` 分 requirements/design，全局知识库存 Cloudflare Pages 经验 | 用户要求沉淀；全局规范要求索引化 | 只写 README |

## 7. 已知限制与后续可选项

- **核心100有主观性**：当前按文明主干与 10 岁认知人工筛选；若要再调，只需改 `scripts/core100.py` 后重跑 `build.py` 与测试。
- **模型生成内容**：2655 项中文故事/谜面、文明2谜面由 LLM 批量生成，个别生僻条目可能有表述偏差；原始英文资料已保留可核对；中文译文未逐条人工校对。
- **文明2原版资料**：英文 Civilopedia 原文保留英文（折叠区）；20 张分类图标仅 36×20 像素，适合作「原版档案」元素而非主视觉；详情里的历史小传/游戏说明来自中文数据包，可能与原版英文细节略有差异。
- **性能与兼容**：完整版世界高约 8.9 万像素，首次加载需解析约 4MB `data.js`；mobile 低端机切换树/展开时间轴 2655 项可能有短暂耗时；未做虚拟列表。
- **托管**：`htt.llj.click` 自定义域名仍由用户自行绑定；Cloudflare Pages 国内访问速度受运营商和边缘节点影响（无大陆节点）；GitHub Pages 域名会跳转到账号自定义域名。
- **后续可选**：压缩/缩放大图、给每棵树增加成就徽章或“已探索 100% 庆祝”、把英文原文加中文翻译、用浏览器持久化保存家长验证频次、考虑 Workers Static Assets 或国内备案托管。
