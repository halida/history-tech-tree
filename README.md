# 历史科技树 · 少年探索手账

面向 10 岁孩子的中文 HTML 科普应用：沿着 **2655 项科技、4922 条关联**，从 330 万年前的石器一路探索到 2025 年的人工智能。

界面与玩法沿用原型《人类科技树 · 少年探索手账》，数据全部来自 [Historical Tech Tree](https://www.historicaltechtree.com/)（作者 Étienne Fortier-Dubois），是一份非官方的儿童向改编。

**在线访问（GitHub Pages）**：<https://halida.github.io/history-tech-tree/>

源码仓库：<https://github.com/halida/history-tech-tree>

## 立即体验

直接双击打开 **`app/index.html`** 即可，不需要联网，也不需要安装任何东西（数据、图片、脚本都在 `app/` 里）。

想在手机上玩，可以在项目根目录启动本地服务器，用同一 Wi-Fi 下的手机访问电脑 IP：

```bash
python3 -m http.server 8765 --bind 0.0.0.0 --directory app
# 浏览器打开 http://127.0.0.1:8765/
```

## 怎么玩

- **🌳 科技树**：按 7 个时代分区的竖向科技树。拖动平移、滚轮/双指缩放；顶部时代胶囊可一键跳到对应时代。
  - 灰色虚线 `???`：还差前置科技才能解锁。
  - 橙色 `未知发明`：可以挑战，点击后根据谜面从 4 个选项中猜出它；答对即解锁，解锁后自动展示详情。
  - 右下角 `🎯`：自动跳到并聚焦下一项可探索的未知发明。
- **⏳ 时间轴**：按年代从远到近列出全部 2655 项，支持搜索（中英文名、年份、发明家、机构、领域）、按 7 个时代筛选、只看可探索。
- **探索手账（详情抽屉）**：
  - `💡 一句话看懂`、`😫 以前多麻烦`、`💡 灵光一现`、`🌍 改变了什么` 四段儿童向讲解；
  - 历史图片、前置科技 / 催生了什么 / 其他关联（点击可跳转）；
  - 探索档案：年代、类型、领域、地点、发明人、机构、荣誉、自然来源、英文名、维基百科链接；
  - `📚 原始资料（英文）` 折叠区：保留网站原文里的年代说明、补充说明和关系备注；
  - `🔊 朗读这段科技故事`（浏览器中文语音合成）；`⏳ 相近年份` 对照同年附近的 5 项科技。
- **👀 家长预览**：点击后先弹出「家长验证」——随机出一道成人计算题（「折后满减」与「涨跌回本百分比」两种题型轮流出现），答对才能临时透视全部 2655 项；答错 3 次自动换题，「取消」不进入；退出预览无需验证。再点一次恢复孩子进度。
- **↺ 重置**：清空进度，回到最初起点（打制石器、控制用火、驯化小麦）。
- 进度自动存在浏览器 `localStorage`，刷新不丢；初始解锁 3 项，其余通过猜谜解锁。

## 数据规模

| 项目 | 数量 |
|---|---|
| 科技节点 | 2,655 项（时间跨度约公元前 330 万年 – 2025 年） |
| 网站关联 | 4,922 条（12 种关系） |
| 科技树依赖连线 | 4,419 条（Prerequisite / Component / Improvement / Inspiration） |
| 历史图片 | 2,655 张（本地 `app/img/`） |
| 时代分区 | 7 个 |
| 中文故事与猜题 | 2,655 套（每项含名称、四段讲解、猜谜线索、4 选 1 选项） |
| 初始可探索 | 381 项（没有前置，或前置已全部解锁的科技） |

## 目录结构

```
2026_12_24_历史科技树/
├── README.md
├── .github/workflows/deploy-pages.yml  # push main 后自动把 app/ 发布到 GitHub Pages
├── app/                       # 可直接打开的 HTML App
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   ├── data.js                # 由 scripts/build.py 生成（约 3 MB）
│   └── img/                   # 2,655 张历史图片
├── data/
│   ├── raw/                   # 网站原始 API 数据（slim.json / details.json）
│   ├── enriched/
│   │   ├── tech_content.json  # LLM 生成的 2655 条中文内容（缓存，可断点续跑）
│   │   ├── meta_zh.json       # 国家、奖项、子领域、自然来源、条目补充说明的翻译
│   │   └── *.log              # 生成过程日志
│   └── techs.json             # 合并后的完整数据（与 app/data.js 内容一致）
└── scripts/
    ├── fetch_data.py          # 下载网站 API 与图片
    ├── config.py              # 时代、领域分类、术语表、年份格式化
    ├── llm_client.py          # 读取本机 OpenCode magpie 网关的极简客户端
    ├── enrich_llm.py          # 为 2655 项生成中文名、四段故事、猜谜线索
    ├── translate_meta.py      # 翻译结构化元数据与备注
    ├── build.py               # 合并数据、计算布局与猜题选项，输出 app/data.js
    └── e2e_test.py            # 用 chromedriver 做桌面/手机端冒烟测试与截图
```

## 数据来源与加工说明

1. **原始数据**：来自网站的公开接口
   - `https://www.historicaltechtree.com/api/inventions/slim`
   - `https://www.historicaltechtree.com/api/inventions/details`
   - 图片来自 `https://images.historicaltechtree.com/tech-images/*.webp`
   - 原始 JSON 与图片原样保存在 `data/raw/` 与 `app/img/`，`scripts/fetch_data.py` 可重新下载。
2. **中文内容**：通过本机 LLM 网关（OpenCode `magpie` provider 的 DeepSeek 系列模型）批量生成：
   - 中文名称、一句话定义、以前多麻烦、灵光一现、改变了什么、猜谜线索、代表 emoji；
   - 国家/古文明、奖项、子领域、自然来源、167 条补充说明的翻译；
   - 猜题干扰项由 `build.py` 从同领域、年代相近的其他科技中确定性挑选，避免同名与答案包含关系。
3. **原始英文资料**：网站里的 `dateDetails`（1079 条）、`details`（167 条）和关系备注（2177 条）保留英文原文，放在 App 详情页的「📚 原始资料（英文）」折叠区，不丢信息也方便家长/老师核对。
4. **关系与解锁**：`Prerequisite`、`Component`、`Improvement`、`Inspiration` 四类有向关系视为「依赖」并画进科技树；其余 8 类（副产品、需求推动、淘汰、推测等）在详情页「其他关联」里展示。所有依赖边在年份上都不倒退，因此按年代排序不会出现循环。
5. **声明**：原始科技资料版权归 Historical Tech Tree 原作者所有，本项目仅作个人/教育学习用途；中文故事与猜题由模型批量生成，个别生僻条目可能有表述偏差，欢迎对照原始数据修正。

## 重新生成

```bash
# 1. 下载原始数据与图片（已存在会跳过；--force 重下 JSON）
python3 scripts/fetch_data.py

# 2. 生成中文卡片内容（断点续跑，已完成的 id 会跳过）
python3 scripts/enrich_llm.py --workers 10 --batch-size 8

# 3. 翻译术语表（notes 即 167 条补充说明；其余阶段按需）
python3 scripts/translate_meta.py --only countries,recognition,subfields,naturalOrigin,notes --workers 6

# 4. 合并并生成 app/data.js
python3 scripts/build.py

# 5. 端到端冒烟测试（需系统有 chromium 和 chromedriver）
python3 scripts/e2e_test.py --shots /tmp/opencode/htt/shots
```

说明：

- LLM 脚本默认使用 `ollama-cloud/deepseek-v4.1-flash:1214`，可用 `--model` 换成网关里的其他模型（`llm_client.py` 读取 `~/.config/opencode/opencode.json` 里 `magpie` 的 `baseURL` 与 `apiKey`，不写死密钥）。
- `scripts/enrich_llm.py` 只重做缓存里缺失的条目；想重做某条可把它从 `data/enriched/tech_content.json` 删除后重跑。
- 布局常量（节点 156×84、每行最多 3 列即 `COLS = 3`、行距 100、分区间距 26）在 `scripts/build.py` 与 `scripts/config.py` 中保持一致，改布局时需同时看 `app.js` 里读取的 `meta`。

## 设计说明（面向 2655 项规模）

- **画布布局**：为容纳 2655 个节点，把原型的手工 4 时代/24 节点布局改成「7 时代 × 3 列按年代行优先排布」的竖向网格 —— 横轴最多并排 3 个节点，世界约 564×89318 px。手机初始缩放 0.62 时整宽约 350px，正好一屏放下 3 列不横向滚动；桌面初始缩放 1.1（窄屏 0.92）居中显示。
- **性能**：节点和依赖连线只创建、不全量重建；解锁只更新状态变化的节点；未聚焦的「可探索」节点不再逐个跑脉冲动画，避免数百个节点同时动画卡顿；时间轴卡片启用 `content-visibility: auto`。
- **选中高亮**：原型对 24 个节点高亮整条祖先/后代链；在 2655 项里「石器」这样的元老有 1800+ 后代，因此当祖先+后代超过 60 个时只高亮直接邻居，避免整屏变色。
- **连线密度**：默认连线半透明细线，两端都解锁后变深；选中因果链时其余连线淡出。线索剧透（谜面包含答案名）在构建时自动回退为「难题 + 原理」组合；`e2e_test.py` 校验所有 2655 个猜题选项唯一且答案下标正确。

## 测试结果

`scripts/e2e_test.py` 用真实 Chromium（chromedriver）分别在 1440×900 桌面和 390×844 手机视口下测试，当前 **46/46 项通过**，覆盖：

- 2655 个节点、4419 条依赖连线、每行最多 3 个节点（共 3 列）、初始 3/2655 进度与 381 项可探索；
- 🎯 聚焦、点击可探索项出猜题、答错给领域/年代提示、答对加进度并写入 `localStorage`、自动打开详情；
- 详情四段故事、图片、档案、英文原始资料折叠区、因果链高亮/选中、相近年份 5 项；
- 时间轴 2655 张卡片、7 个时代筛选计数、搜索「望远镜」、只看可探索、信息时代 305 项；
- 家长验证：点 👀 不直接进入、两种题型随机/轮流出现、答错不进入预览、连续错 3 次换题、答对进入 2655/2655 无锁定、退出无需验证、再次进入重新答题、取消不进入；
- 重置弹窗与确认重置、缩放、时代快捷跳转；
- 手机端无横向溢出、一屏完整放下 3 列科技树、手机端猜题→答对→详情全流程。
