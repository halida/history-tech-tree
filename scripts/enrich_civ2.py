#!/usr/bin/env python3
"""为《文明2》89 项科技生成儿童向猜谜线索（缓存到 data/civ2/civ2_quiz.json）。"""
from __future__ import annotations

import concurrent.futures as cf
import json
import re
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import llm_client  # noqa: E402

SRC = ROOT / "data" / "civ2" / "civ2_techs.json"
OUT = ROOT / "data" / "civ2" / "civ2_quiz.json"
MODEL = "ollama-cloud/deepseek-v4.1-flash:1214"
_lock = threading.Lock()

SYSTEM = "你是为10岁中国孩子写科普猜谜的儿童作家，语言准确、短小、生动。只输出合法 JSON。"

PROMPT = """为下面每条《文明2》科技写一条猜谜线索（用于猜科技名的选择题）。

输出格式：{{"items":[{{"id":"原样返回","clue":"..."}}]}}
每条 clue 要求：
- 45~85 个汉字，2~3 句，像给孩子猜谜：先说它解决什么难题或它有什么本领，再给一两个生动特征，结尾可用“猜猜这是什么科技？”。
- 绝对不能出现答案的中文名（zh 字段）或其任何连续两字，也不能出现英文原名（en 字段）。
- 只用给定资料里的信息，不编造人名和年份；不要直接说“它是XXX”。
- 全部简体中文，短句、口语化、积极正面。
输入条目：
{payload}
"""


def valid(item: dict, rec: dict) -> bool:
    if not isinstance(item, dict):
        return False
    clue = str(item.get("clue") or "").strip()
    if not (35 <= len(clue) <= 120):
        return False
    zh = rec["name_zh"]
    if zh in clue:
        return False
    # 名称中任意连续两字也不应出现在谜面里
    for i in range(len(zh) - 1):
        if zh[i : i + 2] in clue:
            return False
    if re.search(r"[A-Za-z]{4,}", clue) and rec["name_en"].split()[0].lower() in clue.lower():
        return False
    return True


def ask(batch: list[dict]) -> dict[str, str]:
    payload = [
        {"id": x["id"], "zh": x["name_zh"], "en": x["name_en"], "epoch": x["epoch_zh"],
         "category": x["category_zh"], "summary": x["summary_zh"], "history": x["description_zh"]}
        for x in batch
    ]
    text, _ = llm_client.chat(
        PROMPT.format(payload=json.dumps(payload, ensure_ascii=False)),
        model=MODEL, system=SYSTEM, temperature=0.5, max_tokens=6000, timeout=240,
    )
    data = llm_client.extract_json(text)
    items = data.get("items", data) if isinstance(data, dict) else data
    by_id = {x["id"]: x for x in batch}
    out = {}
    for it in items or []:
        if isinstance(it, dict):
            tid = it.get("id")
            if tid in by_id and valid(it, by_id[tid]):
                out[tid] = str(it["clue"]).strip()
    return out


def main() -> None:
    data = json.loads(SRC.read_text())
    techs = data["technologies"]
    by_id = {t["id"]: t for t in techs}
    cache = json.loads(OUT.read_text()) if OUT.exists() else {}
    todo = [t for t in techs if t["id"] not in cache or not valid({"clue": cache[t["id"]]}, t)]
    batches = [todo[i : i + 8] for i in range(0, len(todo), 8)]
    print(f"待生成 {len(todo)} 条，{len(batches)} 批", flush=True)

    def run(batch):
        try:
            got = ask(batch)
        except Exception as e:  # noqa: BLE001
            print("  批次失败:", str(e)[:120], flush=True)
            got = {}
        missing = [x for x in batch if x["id"] not in got]
        for rec in missing:
            try:
                got.update(ask([rec]))
            except Exception:
                pass
        return got

    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for got in ex.map(run, batches):
            with _lock:
                cache.update(got)
                tmp = OUT.with_suffix(".tmp")
                tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
                tmp.replace(OUT)
                print(f"完成 {len(cache)}/{len(techs)}", flush=True)
    bad = [t["id"] for t in techs if t["id"] not in cache or not valid({"clue": cache[t["id"]]}, t)]
    print("无效/缺失:", len(bad), bad[:10])


if __name__ == "__main__":
    main()
