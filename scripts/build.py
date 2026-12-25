#!/usr/bin/env python3
"""合并原始数据 + LLM 中文内容 + 可选翻译元数据，计算布局与猜题选项，生成 app/data.js。"""
from __future__ import annotations

import hashlib
import json
import math
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import (  # noqa: E402
    ERAS, FIELD_ZH, TYPE_ZH, LINK_TYPE_ZH, DEP_TYPES, INITIAL_UNLOCKED_TITLES,
    CATEGORY_BY_ID, category_for_fields, era_for_year, year_label_zh, year_short_zh,
)

RAW = ROOT / "data" / "raw"
ENR = ROOT / "data" / "enriched"
APP = ROOT / "app"

# ---------------- 布局常量（app.js 里也会用到同样的尺寸） ----------------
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


def main() -> None:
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
    # 依赖类放前面，方便前端判断
    types_ordered = [t for t in DEP_TYPES if t in types_all] + [t for t in types_all if t not in DEP_TYPES]
    type_idx = {t: i for i, t in enumerate(types_ordered)}
    dep_type_indices = [type_idx[t] for t in DEP_TYPES if t in type_idx]

    missing_content = [n["title"] for n in slim["nodes"] if n["id"] not in content]
    if missing_content:
        raise SystemExit(f"还有 {len(missing_content)} 条内容没生成，例如：{missing_content[:8]}")

    # ---------- 组装基础节点 ----------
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
        subtitle = n.get("subtitle") or ""
        recs.append({
            "id": n["id"],
            "name": NAME_OVERRIDES.get(n["title"], c["zh"].strip()),
            "nameEn": n["title"],
            "subtitle": subtitle,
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

    # ---------- 按年代+时间排序，分配 idx / 行列 / 时代分区 ----------
    era_order = {e["id"]: i for i, e in enumerate(ERAS)}
    recs.sort(key=lambda t: (era_order[t["era"]], t["year"], t["nameEn"].lower()))
    for i, t in enumerate(recs):
        t["idx"] = i
    by_id = {t["id"]: t["idx"] for t in recs}

    zones = []
    cur_y = 0
    for e in ERAS:
        group = [t for t in recs if t["era"] == e["id"]]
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

    # ---------- 连线 ----------
    links = []
    link_notes = {}
    link_notes_raw = {}
    raw_link_dets = details.get("links", {})
    for l in slim["links"]:
        s, t = by_id.get(l["source"]), by_id.get(l["target"])
        if s is None or t is None:
            continue
        code = type_idx[l["type"]]
        links.append([s, t, code])
        key = f"{l['source']}|{l['target']}|{l['type']}"
        note = link_notes_zh.get(key)
        if note:
            link_notes[f"{s}|{t}|{code}"] = note.strip()
        raw_note = (raw_link_dets.get(key) or {}).get("details")
        if raw_note:
            link_notes_raw[f"{s}|{t}|{code}"] = raw_note.strip()

    # ---------- 猜题选项 ----------
    all_idx = list(range(len(recs)))
    for t in recs:
        options, ans = choose_quiz_options(t, recs, all_idx)
        clue = t.pop("quizClue")
        zh = t["name"]
        if (len(zh) >= 2 and zh in clue) or (len(t["nameEn"]) >= 4 and t["nameEn"].lower() in clue.lower()):
            # 谜面剧透了答案：退回到 trouble + spark 组合，并替换答案字样
            fallback = f"{t['trouble']} {t['spark']} 猜猜这是什么？"
            clue = fallback.replace(zh, "它") if len(zh) >= 2 else fallback
        t["quiz"] = {"clue": clue, "options": options, "answer": ans}

    # ---------- 输出 techs.json 与 app/data.js ----------
    initial_ids = [n["id"] for n in slim["nodes"] if n["title"] in INITIAL_UNLOCKED_TITLES]
    assert len(initial_ids) == len(INITIAL_UNLOCKED_TITLES), initial_ids
    out = {
        "meta": {
            "title": "历史科技树 · 少年探索手账",
            "source": "https://www.historicaltechtree.com/",
            "sourceAuthor": "Étienne Fortier-Dubois",
            "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "nodeW": NODE_W, "nodeH": NODE_H, "cols": COLS,
            "worldW": world_w, "worldH": world_h,
            "total": len(recs), "linkCount": len(links),
            "initialUnlocked": [by_id[i] for i in initial_ids],
        },
        "eras": zones,
        "categories": list(CATEGORY_BY_ID.values()),
        "linkTypes": [{"id": t, "name": LINK_TYPE_ZH.get(t, t), "dep": t in DEP_TYPES} for t in types_ordered],
        "depTypeIndices": dep_type_indices,
        "techs": recs,
        "links": links,
        "linkNotes": link_notes,
        "linkNotesRaw": link_notes_raw,
    }
    (ROOT / "data" / "techs.json").write_text(json.dumps(out, ensure_ascii=False))
    js = "window.TECH_DATA = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n"
    (APP / "data.js").write_text(js)

    # ---------- 报告 ----------
    dup_names = [nm for nm, c in Counter(t["name"] for t in recs).items() if c > 1]
    spoilers = [
        t["name"] for t in recs
        if (len(t["name"]) >= 2 and t["name"] in t["quiz"]["clue"])
        or (len(t["nameEn"]) >= 4 and t["nameEn"].lower() in t["quiz"]["clue"].lower())
    ]
    print(f"节点 {len(recs)}，连线 {len(links)}，世界 {world_w}×{world_h}")
    print("时代分布：", {z["short"]: z["count"] for z in zones})
    print(f"data.js {len(js) / 1024:.0f} KB；同名中文 {len(dup_names)} 组；线索剧透 {len(spoilers)}")
    print("初始解锁：", [recs[i]["name"] for i in out["meta"]["initialUnlocked"]])


if __name__ == "__main__":
    main()
