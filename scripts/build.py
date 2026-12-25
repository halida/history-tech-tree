#!/usr/bin/env python3
"""构建三套科技树数据：
1. 完整版（2655 项，来自 historicaltechtree.com 原始抓取 + 中文内容）
2. 核心100（从完整版压缩精选 100 项，依赖关系自动压缩到最近选中祖先）
3. 文明2（89 项，来自 data/civ2/ 的 civ2_tech_tree_data_v2）
输出 app/data.js、app/data-core.js、app/data-civ2.js 及 data/techs*.json。
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import (  # noqa: E402
    ERAS, FIELD_ZH, TYPE_ZH, LINK_TYPE_ZH, DEP_TYPES, INITIAL_UNLOCKED_TITLES,
    CATEGORY_BY_ID, LINK_TYPE_ZH as LINK_ZH, category_for_fields, era_for_year,
    year_label_zh, year_short_zh,
)
from core100 import CORE_100_TITLES, CORE_100_PARENTS, CORE_100_ROOTS, CORE_NAME_OVERRIDES  # noqa: E402

RAW = ROOT / "data" / "raw"
ENR = ROOT / "data" / "enriched"
CIV2 = ROOT / "data" / "civ2"
APP = ROOT / "app"

# ---------------- 布局常量（app.js 里读取 meta 中的尺寸） ----------------
NODE_W, NODE_H = 156, 84
COLS = 3                 # 横轴最多 3 个一行（手机一屏正好放下三列）
GAP_X, GAP_Y = 22, 16
PITCH_X, PITCH_Y = NODE_W + GAP_X, NODE_H + GAP_Y
MARGIN_X = 26
ERA_PAD_TOP, ERA_PAD_BOTTOM, ERA_GAP = 44, 20, 26

# 少量面向孩子的名称润色（其余 2652 条使用模型译名）
NAME_OVERRIDES = {
    "Stone tool": "打制石器",
    "Control of fire": "控制用火",
    "Domestication of wheat": "驯化小麦",
}


def load(path: Path, default=None):
    if path.exists():
        return json.loads(path.read_text())
    return default


def hash_rng(key: str) -> random.Random:
    h = int(hashlib.sha256(key.encode()).hexdigest()[:12], 16)
    return random.Random(h)


def choose_quiz_options(tech: dict, all_techs: list[dict], by_idx: list[int]) -> tuple[list[int], int]:
    """给答案挑 3 个同领域/年代相近的干扰项，按 id 哈希确定性打乱。"""
    rng = hash_rng(tech["id"])
    answer_name = tech["name"]
    answer_year = tech["year"]
    scored = []
    used_names = {answer_name}
    for j in by_idx:
        if j == tech["idx"]:
            continue
        t = all_techs[j]
        nm = t["name"]
        if nm in used_names:
            continue
        if len(nm) >= 2 and (nm in answer_name or answer_name in nm):
            continue
        if len(answer_name) >= 2 and (nm[:2] == answer_name[:2]):
            continue
        same_cat = t["category"] == tech["category"]
        same_era = t["era"] == tech["era"]
        ydiff = abs(t["year"] - answer_year)
        # 年代差距用对数缩放，远古条目也能有相近的干扰项
        yscore = math.log10(ydiff + 10)
        score = (0 if same_cat else 1) * 10 + (0 if same_era else 1) * 2 + yscore * 0.35
        score += rng.random() * 6.0  # 增加变化，避免总是同几个邻居
        scored.append((score, j))
    scored.sort()
    distractors: list[int] = []
    for _, j in scored:
        nm = all_techs[j]["name"]
        if nm in used_names:
            continue
        distractors.append(j)
        used_names.add(nm)
        if len(distractors) == 3:
            break
    if len(distractors) < 3:
        for j in by_idx:
            nm = all_techs[j]["name"]
            if j != tech["idx"] and j not in distractors and nm not in used_names:
                distractors.append(j)
                used_names.add(nm)
                if len(distractors) == 3:
                    break
    options = distractors + [tech["idx"]]
    rng.shuffle(options)
    return options, options.index(tech["idx"])


def make_quiz_clue(tech: dict, raw_clue: str) -> str:
    clue = (raw_clue or "").strip()
    zh = tech["name"]
    spoiler = (len(zh) >= 2 and zh in clue) or (
        len(tech.get("nameEn", "")) >= 4 and tech["nameEn"].lower() in clue.lower()
    )
    if not spoiler and clue:
        return clue
    fallback = f"{tech.get('trouble', '')} {tech.get('spark', '')}".strip() + " 猜猜这是什么？"
    return fallback.replace(zh, "它") if len(zh) >= 2 else fallback


def finalize_tree(
    *,
    tree_id: str,
    title: str,
    source: str,
    source_author: str,
    recs: list[dict],
    era_defs: list[dict],
    categories: list[dict],
    link_types: list[dict],
    dep_type_indices: list[int],
    link_rows: list[dict],
    initial_ids: list[str],
    timeline_gaps: bool = True,
    has_real_years: bool = True,
    meta_extra: dict | None = None,
) -> dict:
    """统一排序布局、生成连线索引、猜题选项与最终数据结构。"""
    era_order = {e["id"]: i for i, e in enumerate(era_defs)}
    unknown = [t["nameEn"] for t in recs if t["era"] not in era_order]
    if unknown:
        raise SystemExit(f"[{tree_id}] 未知时代: {unknown[:5]}")
    recs.sort(key=lambda t: (era_order[t["era"]], t["year"], t["nameEn"].lower()))
    for i, t in enumerate(recs):
        t["idx"] = i
    by_id = {t["id"]: t["idx"] for t in recs}

    zones = []
    cur_y = 0
    for e in era_defs:
        group = [t for t in recs if t["era"] == e["id"]]
        if not group:
            continue
        rows = math.ceil(len(group) / COLS)
        y0 = cur_y
        h = ERA_PAD_TOP + max(rows - 1, 0) * PITCH_Y + NODE_H + ERA_PAD_BOTTOM
        for k, t in enumerate(group):
            r, col = divmod(k, COLS)
            t["x"] = MARGIN_X + col * PITCH_X
            t["y"] = y0 + ERA_PAD_TOP + r * PITCH_Y
        zones.append({
            "id": e["id"], "name": e["name"], "short": e["short"], "range": e["range"],
            "desc": e["desc"], "color": e["color"], "bg": e["bg"],
            "y": y0, "h": h, "count": len(group), "rows": rows,
        })
        cur_y = y0 + h + ERA_GAP
    world_w = MARGIN_X * 2 + COLS * NODE_W + (COLS - 1) * GAP_X
    world_h = cur_y - ERA_GAP + 26

    type_code = {lt["id"]: i for i, lt in enumerate(link_types)}
    links = []
    link_notes = {}
    link_notes_raw = {}
    seen_links: set[str] = set()
    for lr in link_rows:
        s, t = by_id.get(lr["source"]), by_id.get(lr["target"])
        if s is None or t is None or s == t:
            continue
        code = type_code.get(lr["type"], 0)
        key = f"{s}|{t}|{code}"
        if key in seen_links:
            continue
        seen_links.add(key)
        links.append([s, t, code])
        if lr.get("note"):
            link_notes[key] = lr["note"].strip()
        if lr.get("raw"):
            link_notes_raw[key] = lr["raw"].strip()

    all_idx = list(range(len(recs)))
    spoilers = []
    for t in recs:
        options, ans = choose_quiz_options(t, recs, all_idx)
        clue = make_quiz_clue(t, t.pop("quizClue", ""))
        if (len(t["name"]) >= 2 and t["name"] in clue) or (
            len(t["nameEn"]) >= 4 and t["nameEn"].lower() in clue.lower()
        ):
            spoilers.append(t["name"])
        t["quiz"] = {"clue": clue, "options": options, "answer": ans}

    initial_idx = []
    for i in initial_ids:
        if i not in by_id:
            raise SystemExit(f"[{tree_id}] 初始解锁 id 不在节点中: {i}")
        initial_idx.append(by_id[i])

    meta = {
        "title": title,
        "treeId": tree_id,
        "source": source,
        "sourceAuthor": source_author,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "nodeW": NODE_W, "nodeH": NODE_H, "cols": COLS,
        "worldW": world_w, "worldH": world_h,
        "total": len(recs), "linkCount": len(links),
        "initialUnlocked": initial_idx,
        "timelineGaps": timeline_gaps,
        "hasRealYears": has_real_years,
    }
    if meta_extra:
        meta.update(meta_extra)

    out = {
        "meta": meta,
        "eras": zones,
        "categories": categories,
        "linkTypes": link_types,
        "depTypeIndices": dep_type_indices,
        "techs": recs,
        "links": links,
        "linkNotesRaw": link_notes_raw,
    }
    if link_notes:
        out["linkNotes"] = link_notes
    dup_names = [nm for nm, c in Counter(t["name"] for t in recs).items() if c > 1]
    print(f"[{tree_id}] 节点 {len(recs)}，连线 {len(links)}，世界 {world_w}×{world_h}，"
          f"同名 {len(dup_names)}，剧透 {len(spoilers)}，初始：{[recs[i]['name'] for i in initial_idx]}")
    return out


UNUSED_TECH_FIELDS = ("countryZh", "countryHistZh", "type")


def slim_tech_record(t: dict) -> dict:
    """剔除前端未使用字段及空值键（"" / [] / None），减小 data*.js 体积。"""
    cleaned = {}
    for k, v in t.items():
        if k in UNUSED_TECH_FIELDS:
            continue
        if v is None or v == "" or v == []:
            continue
        cleaned[k] = v
    return cleaned


def slim_tree_payload(out: dict) -> dict:
    slim = dict(out)
    slim["techs"] = [slim_tech_record(t) for t in out["techs"]]
    if not slim.get("linkNotes"):
        slim.pop("linkNotes", None)
    if not slim.get("linkNotesRaw"):
        slim.pop("linkNotesRaw", None)
    return slim


def short_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def convert_png_to_webp(src: Path, dst: Path, quality: int = 88) -> None:
    """用 ImageMagick / cwebp 将原版 PNG 转为高质量 WebP，失败时回退复制原文件。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("magick"):
        subprocess.run(
            ["magick", str(src), "-quality", str(quality), str(dst)],
            check=True,
        )
        return
    if shutil.which("convert"):
        subprocess.run(
            ["convert", str(src), "-quality", str(quality), str(dst)],
            check=True,
        )
        return
    if shutil.which("cwebp"):
        subprocess.run(
            ["cwebp", "-quiet", "-q", str(quality), str(src), "-o", str(dst)],
            check=True,
        )
        return
    raise SystemExit("未找到 WebP 转换工具（magick / convert / cwebp）")


def update_index_asset_versions(hashes: dict[str, str]) -> None:
    index_path = APP / "index.html"
    if not index_path.exists():
        return
    html = index_path.read_text()

    def replace_attr(pattern: str, repl: str) -> None:
        nonlocal html
        new_html, n = re.subn(pattern, repl, html, count=1)
        if n:
            html = new_html

    replace_attr(r'href="style\.css(?:\?v=[^"]*)?"', f'href="style.css?v={hashes["style.css"]}"')
    replace_attr(r'src="data-core\.js(?:\?v=[^"]*)?"', f'src="data-core.js?v={hashes["data-core.js"]}"')
    replace_attr(r'src="app\.js(?:\?v=[^"]*)?"', f'src="app.js?v={hashes["app.js"]}"')

    ver_payload = json.dumps({
        "data-core.js": hashes["data-core.js"],
        "data-civ2.js": hashes["data-civ2.js"],
        "data.js": hashes["data.js"],
    }, separators=(",", ":"))
    ver_tag = f'<script>window.__ASSET_VER__={ver_payload};</script>'
    if re.search(r'<script>window\.__ASSET_VER__=.*?</script>', html):
        html = re.sub(r'<script>window\.__ASSET_VER__=.*?</script>', ver_tag, html, count=1)
    else:
        html = html.replace(
            f'<script src="data-core.js?v={hashes["data-core.js"]}"></script>',
            f'{ver_tag}\n  <script src="data-core.js?v={hashes["data-core.js"]}"></script>',
            1,
        )
    index_path.write_text(html)


def write_tree(out: dict, json_path: Path, js_path: Path, global_name: str) -> None:
    json_path.write_text(json.dumps(out, ensure_ascii=False))
    slim_out = slim_tree_payload(out)
    js = f"window.{global_name} = " + json.dumps(slim_out, ensure_ascii=False, separators=(",", ":")) + ";\n"
    js_path.write_text(js)


# ============================================================ 完整版
def build_full() -> dict:
    slim = load(RAW / "slim.json")
    details = load(RAW / "details.json")
    content = load(ENR / "tech_content.json", {})
    meta = load(ENR / "meta_zh.json", {})
    countries_zh = meta.get("countries", {})
    recog_zh = meta.get("recognition", {})
    origin_zh = meta.get("naturalOrigin", {})
    subfield_zh = meta.get("subfields", {})
    date_notes = meta.get("dateNotes", {})
    detail_notes = meta.get("notes", {})
    link_notes_zh = meta.get("linkNotes", {})

    detail_by_id = details["nodes"]
    types_all = []
    for l in slim["links"]:
        if l["type"] not in types_all:
            types_all.append(l["type"])
    types_ordered = [t for t in DEP_TYPES if t in types_all] + [t for t in types_all if t not in DEP_TYPES]
    type_idx = {t: i for i, t in enumerate(types_ordered)}
    dep_type_indices = [type_idx[t] for t in DEP_TYPES if t in type_idx]

    missing_content = [n["title"] for n in slim["nodes"] if n["id"] not in content]
    if missing_content:
        raise SystemExit(f"还有 {len(missing_content)} 条内容没生成，例如：{missing_content[:8]}")

    recs = []
    for n in slim["nodes"]:
        c = content[n["id"]]
        d = detail_by_id.get(n["id"], {})
        fields_en = list(n.get("fields") or [])
        fields_zh = [FIELD_ZH.get(f, f) for f in fields_en]
        category = category_for_fields(fields_en)
        subfields = [subfield_zh.get(s, s) for s in (n.get("subfields") or [])]
        recognitions = []
        for r in n.get("recognition") or []:
            name = recog_zh.get(r["name"], r["name"])
            for y in r.get("years") or [None]:
                recognitions.append({"name": name, "year": y})
        country = n.get("countryModern") or n.get("countryHistorical") or ""
        country_hist = n.get("countryHistorical") or ""
        location_parts = []
        if n.get("city"):
            location_parts.append(n["city"])
        if country_hist:
            location_parts.append(countries_zh.get(country_hist, country_hist))
        natural = origin_zh.get(d.get("naturalOrigin", ""), d.get("naturalOrigin") or "")
        recs.append({
            "id": n["id"],
            "name": NAME_OVERRIDES.get(n["title"], c["zh"].strip()),
            "nameEn": n["title"],
            "subtitle": n.get("subtitle") or "",
            "subtitleZh": (c.get("subZh") or "").strip(),
            "icon": c.get("icon", "✨").strip() or "✨",
            "year": n["year"],
            "yearLabel": year_label_zh(n["year"]),
            "yearShort": year_short_zh(n["year"]),
            "era": era_for_year(n["year"]),
            "category": category,
            "type": n["type"],
            "typeZh": TYPE_ZH.get(n["type"], n["type"]),
            "fields": fields_zh,
            "subfields": subfields,
            "def": c["def"].strip(),
            "trouble": c["trouble"].strip(),
            "spark": c["spark"].strip(),
            "impact": c["impact"].strip(),
            "quizClue": c["clue"].strip(),
            "img": "img/" + Path(n["localImage"]).name,
            "wiki": d.get("wikipedia", ""),
            "inventors": [x for x in (n.get("inventors") or []) if x and x != "unknown"],
            "orgs": list(n.get("organizations") or []),
            "location": " · ".join(location_parts),
            "countryZh": countries_zh.get(country, country),
            "countryHistZh": countries_zh.get(country_hist, country_hist),
            "recognition": recognitions,
            "naturalOrigin": natural,
            "dateNote": date_notes.get(n["id"], "").strip(),
            "detailNote": detail_notes.get(n["id"], "").strip(),
            "rawDate": (d.get("dateDetails") or "").strip(),
            "rawDetail": (d.get("details") or "").strip(),
        })

    raw_link_dets = details.get("links", {})
    link_rows = []
    for l in slim["links"]:
        key = f"{l['source']}|{l['target']}|{l['type']}"
        link_rows.append({
            "source": l["source"], "target": l["target"], "type": l["type"],
            "note": link_notes_zh.get(key, ""),
            "raw": (raw_link_dets.get(key) or {}).get("details", ""),
        })

    initial_ids = [n["id"] for n in slim["nodes"] if n["title"] in INITIAL_UNLOCKED_TITLES]
    if len(initial_ids) != len(INITIAL_UNLOCKED_TITLES):
        raise SystemExit(f"初始解锁缺失: {initial_ids}")
    link_types = [{"id": t, "name": LINK_ZH.get(t, t), "dep": t in DEP_TYPES} for t in types_ordered]
    out = finalize_tree(
        tree_id="full",
        title="历史科技树 · 少年探索手账",
        source="https://www.historicaltechtree.com/",
        source_author="Étienne Fortier-Dubois",
        recs=recs,
        era_defs=ERAS,
        categories=list(CATEGORY_BY_ID.values()),
        link_types=link_types,
        dep_type_indices=dep_type_indices,
        link_rows=link_rows,
        initial_ids=initial_ids,
    )
    return out


# ============================================================ 核心 100
def build_core(full_out: dict) -> dict:
    full_techs = full_out["techs"]
    by_title = defaultdict(list)
    for t in full_techs:
        by_title[t["nameEn"]].append(t)
    selected = []
    missing = []
    for title in CORE_100_TITLES:
        hits = by_title.get(title, [])
        if len(hits) != 1:
            missing.append((title, len(hits)))
        else:
            selected.append(hits[0])
    if missing:
        raise SystemExit(f"核心100 标题匹配失败（需唯一）：{missing}")

    id_by_title = {t["nameEn"]: t["id"] for t in selected}
    year_by_title = {t["nameEn"]: t["year"] for t in selected}
    edges = []
    for child_title, parent_titles in CORE_100_PARENTS.items():
        for parent_title in parent_titles:
            if year_by_title[parent_title] > year_by_title[child_title]:
                raise SystemExit(f"核心100 依赖向前: {parent_title} -> {child_title}")
            edges.append({
                "source": id_by_title[parent_title],
                "target": id_by_title[child_title],
                "type": "Prerequisite",
            })

    core_recs = []
    for t in selected:
        c = copy.deepcopy(t)
        c["name"] = CORE_NAME_OVERRIDES.get(t["nameEn"], t["name"])
        c["quizClue"] = t["quiz"]["clue"]
        for k in ("idx", "x", "y", "quiz"):
            c.pop(k, None)
        core_recs.append(c)

    initial_ids = [id_by_title[title] for title in CORE_100_ROOTS]
    if len(initial_ids) != 3:
        raise SystemExit(f"核心100 初始解锁异常: {initial_ids}")

    out = finalize_tree(
        tree_id="core",
        title="历史科技树 · 核心100",
        source="从完整版 2655 项中压缩精选的 100 个核心科技（内容复用完整版）",
        source_author="历史科技树（原始数据 Historical Tech Tree）",
        recs=core_recs,
        era_defs=ERAS,
        categories=list(CATEGORY_BY_ID.values()),
        link_types=[{"id": "Prerequisite", "name": LINK_ZH["Prerequisite"], "dep": True}],
        dep_type_indices=[0],
        link_rows=edges,
        initial_ids=initial_ids,
        meta_extra={"derivedFrom": "full"},
    )
    return out


# ============================================================ 文明2
CIV2_CATEGORIES = [
    {"id": "academic", "name": "学术", "emoji": "📚", "color": "#3B5B92"},
    {"id": "applied", "name": "应用", "emoji": "🛠️", "color": "#2F7F8A"},
    {"id": "military", "name": "军事", "emoji": "⚔️", "color": "#8C3B3B"},
    {"id": "economic", "name": "经济", "emoji": "💰", "color": "#C07C16"},
    {"id": "social", "name": "社会", "emoji": "🏛️", "color": "#7C4D9E"},
]
CIV2_CAT = {c["id"]: c for c in CIV2_CATEGORIES}
CIV2_ERA_META = {
    "ancient": {"name": "古代", "short": "古代", "color": "#9A6324", "bg": "#F6EDE1",
                "desc": "字母、青铜、车轮与早期文字，文明刚刚起步。"},
    "renaissance": {"name": "文艺复兴", "short": "文艺复兴", "color": "#3B5B92", "bg": "#EAF0FA",
                    "desc": "哲学、航海、火药与印刷把世界连成一片。"},
    "industrial": {"name": "工业时代", "short": "工业", "color": "#B84A39", "bg": "#FAECE9",
                   "desc": "蒸汽机、铁路、电力与工厂彻底改变生产与生活。"},
    "modern": {"name": "现代", "short": "现代", "color": "#1B8086", "bg": "#E5F5F6",
               "desc": "计算机、核能、航天与基因工程走向未来。"},
}
CIV2_UNLOCK_LABELS = [
    ("units", "解锁兵种"), ("improvements", "解锁建筑"), ("wonders", "解锁奇观"),
    ("governments", "解锁政体"), ("effects", "特殊效果"),
]


def build_civ2() -> dict:
    pack = load(CIV2 / "civ2_techs_with_wiki.json") or load(CIV2 / "civ2_techs.json")
    edges = load(CIV2 / "civ2_edges.json")["edges"]
    quiz = load(CIV2 / "civ2_quiz.json", {})
    techs = pack["technologies"]
    ids = {t["id"] for t in techs}

    # 复制本地资源：原版 Civilopedia 插图（转高质量 WebP）+ 原版时代×分类图标 + 卡片缩图
    dst_img = APP / "img" / "civ2"
    if dst_img.exists():
        shutil.rmtree(dst_img)
    src_civ = CIV2 / "images" / "civilopedia"
    dst_civ = dst_img / "civilopedia"
    converted = 0
    if src_civ.exists():
        dst_civ.mkdir(parents=True, exist_ok=True)
        for png in sorted(src_civ.glob("*.png")):
            convert_png_to_webp(png, dst_civ / f"{png.stem}.webp", quality=88)
            converted += 1
        print(f"[civ2] 已转换 {converted} 张原版插图为 WebP (quality=88)")
    for sub_src, sub_dst in (
        ("images/category_icons", "category"),
        ("thumbs", "thumbs"),
    ):
        src_dir = CIV2 / sub_src
        if src_dir.exists():
            shutil.copytree(src_dir, dst_img / sub_dst)

    epochs = pack["metadata"]["epochs"]
    epoch_order = {e["id"]: i for i, e in enumerate(epochs)}
    tiers_by_epoch = defaultdict(list)
    for t in techs:
        tiers_by_epoch[t["epoch"]].append(t["tier"])
    era_defs = []
    for e in epochs:
        m = CIV2_ERA_META[e["id"]]
        lo, hi = min(tiers_by_epoch[e["id"]]), max(tiers_by_epoch[e["id"]])
        era_defs.append({
            "id": e["id"], "name": m["name"], "short": m["short"],
            "range": f"文明2 · 第 {lo + 1}–{hi + 1} 层",
            "desc": m["desc"], "color": m["color"], "bg": m["bg"],
        })

    def unlock_lines(t: dict) -> list[str]:
        lines = []
        for key, label in CIV2_UNLOCK_LABELS:
            vals = t.get("unlocks", {}).get(key) or []
            if vals:
                lines.append(f"{label}：{'、'.join(vals)}")
        if t.get("obsoletes"):
            lines.append(f"过时淘汰：{'、'.join(t['obsoletes'])}")
        return lines

    # 计算每个 (时代, 层级) 内的顺序，再给合成 year，保证排序稳定
    within = defaultdict(int)
    recs = []
    for src in techs:
        cat = CIV2_CAT[src["category"]]
        ep = src["epoch"]
        tier = src["tier"]
        k = within[(ep, tier)]
        within[(ep, tier)] += 1
        year = (epoch_order[ep] + 1) * 100000 + tier * 1000 + k
        clue = quiz.get(src["id"]) or f"{src['summary_zh']} 猜猜这是什么科技？"
        has_civ_img = (CIV2 / "images" / "civilopedia" / f"{src['id']}.png").exists()
        has_thumb = (CIV2 / "thumbs" / f"{src['id']}.webp").exists()
        thumb_icon = (
            f"img/civ2/thumbs/{src['id']}.webp" if has_thumb
            else (f"img/civ2/civilopedia/{src['id']}.webp" if has_civ_img else "")
        )
        cat_icon_name = Path((src.get("assets") or {}).get("category_icon_local", "")).name
        has_cat_icon = bool(cat_icon_name) and (CIV2 / "images" / "category_icons" / cat_icon_name).exists()
        recs.append({
            "id": src["id"],
            "name": src["name_zh"],
            "nameEn": src["name_en"],
            "subtitle": "",
            "subtitleZh": "",
            "icon": cat["emoji"],
            "iconImg": thumb_icon,
            "year": year,
            "yearLabel": f"{src['epoch_zh']}时代 · 第 {tier + 1} 层",
            "yearShort": f"第 {tier + 1} 层",
            "era": ep,
            "category": src["category"],
            "type": "Civ2Tech",
            "typeZh": "文明2科技",
            "fields": [src["category_zh"]],
            "subfields": [],
            "def": src["summary_zh"],
            "trouble": "",
            "sparkTitle": "🌍 历史小传",
            "spark": src["description_zh"],
            "impactTitle": "🎮 在文明2里",
            "impact": src["gameplay_zh"],
            "unlockLines": unlock_lines(src),
            "quizClue": clue,
            "quizHint": f"它属于「{src['category_zh']}」领域，是{src['epoch_zh']}时代的科技。",
            "img": f"img/civ2/civilopedia/{src['id']}.webp" if has_civ_img else "",
            "categoryIconImg": f"img/civ2/category/{cat_icon_name}" if has_cat_icon else "",
            "wiki": (src.get("assets") or {}).get("wiki_url", ""),
            "wikiLabel": "🌐 去文明百科看更多（英文）→",
            "inventors": [],
            "orgs": [],
            "location": "《席德·梅尔的文明2》",
            "countryZh": "",
            "countryHistZh": "",
            "recognition": [],
            "naturalOrigin": "",
            "dateNote": "",
            "detailNote": "",
            "rawDate": "",
            "rawDetail": (src.get("civilopedia_en") or "").strip(),
            "tier": tier,
        })

    link_rows = []
    bad_edges = []
    for e in edges:
        if e["source"] not in ids or e["target"] not in ids:
            bad_edges.append(e)
            continue
        link_rows.append({"source": e["source"], "target": e["target"], "type": "Prerequisite"})
    if bad_edges:
        raise SystemExit(f"文明2 存在无效边: {bad_edges[:5]}")

    initial_ids = ["alphabet", "bronze_working", "pottery"]
    out = finalize_tree(
        tree_id="civ2",
        title="文明2 · 科技树",
        source="《席德·梅尔的文明2》RULES.TXT（@CIVILIZE）+ civ2_tech_tree_data_v2 数据包 + Civilization Wiki 原版 Civilopedia 插图与英文原文",
        source_author="数据整理自《文明2》规则与文明百科",
        recs=recs,
        era_defs=era_defs,
        categories=CIV2_CATEGORIES,
        link_types=[{"id": "Prerequisite", "name": LINK_ZH["Prerequisite"], "dep": True}],
        dep_type_indices=[0],
        link_rows=link_rows,
        initial_ids=initial_ids,
        timeline_gaps=False,
        has_real_years=False,
        meta_extra={"game": "Sid Meier's Civilization II"},
    )
    return out


def main() -> None:
    full = build_full()
    write_tree(full, ROOT / "data" / "techs.json", APP / "data.js", "TECH_DATA")
    core = build_core(full)
    write_tree(core, ROOT / "data" / "techs-core.json", APP / "data-core.js", "TECH_DATA_CORE")
    civ2 = build_civ2()
    write_tree(civ2, ROOT / "data" / "techs-civ2.json", APP / "data-civ2.js", "TECH_DATA_CIV2")
    hashes = {
        name: short_hash(APP / name)
        for name in ("style.css", "app.js", "data-core.js", "data-civ2.js", "data.js")
        if (APP / name).exists()
    }
    if all(k in hashes for k in ("style.css", "app.js", "data-core.js", "data-civ2.js", "data.js")):
        update_index_asset_versions(hashes)
        print("资源版本 hash：", ", ".join(f"{k}={v}" for k, v in hashes.items()))
    print("完成：app/data.js / data-core.js / data-civ2.js")


if __name__ == "__main__":
    main()
