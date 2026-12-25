#!/usr/bin/env python3
"""用本机 LLM 网关为 2655 条科技生成儿童向中文内容。

输出/缓存：data/enriched/tech_content.json
    { "<id>": { "zh", "subZh", "icon", "def", "trouble", "spark", "impact", "clue" } }

支持断点续跑：已完成的 id 会跳过。
用法：
    python3 scripts/enrich_llm.py --limit 12            # 试跑
    python3 scripts/enrich_llm.py --workers 8           # 全量
    python3 scripts/enrich_llm.py --retry-invalid       # 检查并重做不合格条目
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import llm_client  # noqa: E402
from config import year_label_zh, FIELD_ZH, TYPE_ZH  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "enriched" / "tech_content.json"
MODEL = "ollama-cloud/deepseek-v4.1-flash:1214"

SYSTEM = "你是一位为10岁中国孩子写科普读物的儿童作家，文字准确、短小、亲切、有画面感。你只输出合法 JSON。"

PROMPT_TMPL = """请为下面每个英文科技条目写一张中文科技卡片。

输出严格为 JSON 对象：{{"items":[{{"id":"...","zh":"...","subZh":"...","icon":"...","def":"...","trouble":"...","spark":"...","impact":"...","clue":"..."}}]}}
items 的顺序必须与输入一致，每个输入条目对应一个输出，id 原样返回。

字段要求：
- zh：最常见的中文名称，简体，≤14字；没有通行译名时用简短准确的意译（如 YInMn blue → 钇铟锰蓝）。不要加括号英文。
- subZh：subtitle 的中文说明；型号、品牌、人名可保留英文；没有 subtitle 就填空字符串 ""。
- icon：最能代表它的 1 个 emoji，只放 emoji。
- def：一句话解释“它是什么”，≤38字，像跟10岁孩子说话。
- trouble：在它出现之前，人们碰到什么麻烦，或还不明白什么，≤42字；不要编造具体人名和数字。
- spark：人们是怎么想出、做出或发现它的，≤52字；只写可靠常识，不确定就概括描述，不编造人名和数字。
- impact：它给人类带来的改变，≤42字。
- clue：猜谜线索，45~85字。像给孩子猜谜：先描述难题，再描述它的本领或样子，最后可加“猜猜这是什么？”。绝对不能出现 zh 字段里的名称、英文 title，也不能直接点破答案；用“它”代替。
- 语言：全部简体中文，短句、口语化、积极正面；武器类用“打猎、保护家园”等儿童能理解的说法。
- 如果输入给了英文备注（note），只把它当参考，不要照抄英文，也不要在输出里出现英文句子。

输入条目：
{payload}
"""

REQUIRED = ["id", "zh", "subZh", "icon", "def", "trouble", "spark", "impact", "clue"]
LEN_LIMITS = {"zh": 16, "def": 48, "trouble": 56, "spark": 68, "impact": 52, "clue": 130}

_lock = threading.Lock()


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text())
    return default


def save_json(path: Path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1))
    tmp.replace(path)


def make_payload(rec: dict) -> dict:
    d = rec["details"]
    note_parts = []
    if d.get("details"):
        note_parts.append(str(d["details"])[:400])
    if d.get("dateDetails"):
        note_parts.append(str(d["dateDetails"])[:400])
    if d.get("naturalOrigin"):
        note_parts.append("naturalOrigin: " + str(d["naturalOrigin"])[:120])
    p = {
        "id": rec["id"],
        "title": rec["title"],
        "subtitle": rec.get("subtitle") or "",
        "year": year_label_zh(rec["year"]),
        "type": TYPE_ZH.get(rec["type"], rec["type"]),
        "field": "/".join(FIELD_ZH.get(f, f) for f in rec["fields"][:2]),
        "country": rec.get("countryHistorical") or "",
        "inventors": ", ".join(rec.get("inventors", [])[:4]),
        "orgs": ", ".join(rec.get("organizations", [])[:3]),
    }
    if note_parts:
        p["note"] = " | ".join(note_parts)
    return p


def valid_item(item: dict, rec: dict) -> bool:
    if not isinstance(item, dict):
        return False
    for k in REQUIRED:
        if k not in item or not isinstance(item[k], str):
            return False
    if not item["zh"] or not item["def"] or not item["clue"]:
        return False
    for k, lim in LEN_LIMITS.items():
        if len(item[k]) > lim:
            return False
    return True


def ask(items: list[dict], model: str, max_tokens: int) -> list[dict]:
    payload = json.dumps(items, ensure_ascii=False)
    prompt = PROMPT_TMPL.format(payload=payload)
    text, _usage = llm_client.chat(
        prompt, model=model, system=SYSTEM, temperature=0.5, max_tokens=max_tokens, timeout=420
    )
    data = llm_client.extract_json(text)
    if isinstance(data, dict):
        data = data.get("items", [])
    if not isinstance(data, list):
        raise ValueError("返回不是 items 数组")
    return data


def process_batch(batch: list[dict], model: str) -> dict[str, dict]:
    """返回 {id: item}；失败/不合格的 id 留给主流程二次重试。"""
    payload = [make_payload(r) for r in batch]
    by_id = {r["id"]: r for r in batch}
    result: dict[str, dict] = {}
    try:
        got = ask(payload, model, max_tokens=max(12000, len(payload) * 1500))
    except Exception as e:  # noqa: BLE001
        print(f"  ! 批次失败（{len(batch)} 条）: {str(e)[:160]}", flush=True)
        return result
    for item in got:
        if isinstance(item, dict) and item.get("id") in by_id and valid_item(item, by_id[item["id"]]):
            result[item["id"]] = {k: item[k].strip() for k in REQUIRED if k != "id"}
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--batch-size", type=int, default=12)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--retry-invalid", action="store_true", help="删除已缓存但不合格/触发剧透的条目重做")
    args = ap.parse_args()

    slim = load_json(RAW / "slim.json", {})
    details = load_json(RAW / "details.json", {})
    recs = []
    for n in slim["nodes"]:
        r = dict(n)
        r["details"] = details["nodes"].get(n["id"], {})
        recs.append(r)
    rec_by_id = {r["id"]: r for r in recs}

    cache = load_json(OUT, {})
    if args.retry_invalid:
        bad = []
        for i, item in list(cache.items()):
            r = rec_by_id.get(i)
            if not r or not valid_item({**item, "id": i}, r):
                bad.append(i)
            elif cache_has_spoiler(item, r):
                bad.append(i)
        for i in bad:
            cache.pop(i, None)
        print(f"清除不合格缓存: {len(bad)} 条")

    todo = [r for r in recs if r["id"] not in cache]
    # 先做历史时期和较有名的条目，便于尽早抽查
    todo.sort(key=lambda r: (r["year"] > 1900, r["year"]))
    if args.limit:
        todo = todo[: args.limit]
    print(f"待处理 {len(todo)} 条，已完成 {len(cache)}/{len(recs)}，workers={args.workers}", flush=True)

    batches = [todo[i : i + args.batch_size] for i in range(0, len(todo), args.batch_size)]
    start = time.time()
    done_count = 0
    failed: list[str] = []

    def run(batch):
        return process_batch(batch, args.model)

    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(run, b): b for b in batches}
        for fut in cf.as_completed(futs):
            b = futs[fut]
            try:
                got = fut.result()
            except Exception as e:  # noqa: BLE001
                print("  !! 批处理异常:", str(e)[:160], flush=True)
                got = {}
            with _lock:
                if got:
                    cache.update(got)
                    save_json(OUT, cache)
                done_count += len(b)
                failed.extend(r["id"] for r in b if r["id"] not in got)
                elapsed = time.time() - start
                print(
                    f"进度 {len(cache)}/{len(recs)}  本批 {len(got)}/{len(b)}  "
                    f"耗时 {elapsed:.0f}s",
                    flush=True,
                )

    if failed:
        print(f"首轮失败 {len(failed)} 条，开始逐条重试…", flush=True)
        retry_recs = [rec_by_id[i] for i in failed]

        def retry_one(r):
            try:
                got = process_batch([r], args.model)
                return r["id"], got.get(r["id"])
            except Exception as e:  # noqa: BLE001
                print(f"  ! 重试失败 {r['title']}: {str(e)[:120]}", flush=True)
                return r["id"], None

        still = []
        with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
            for rid, item in ex.map(retry_one, retry_recs):
                with _lock:
                    if item:
                        cache[rid] = item
                    else:
                        still.append(rid)
            save_json(OUT, cache)
        print(f"重试后仍失败 {len(still)} 条（可重跑续做）: {still[:10]}", flush=True)


def cache_has_spoiler(item: dict, rec: dict) -> bool:
    clue = item.get("clue", "")
    zh = item.get("zh", "")
    en = rec.get("title", "").lower()
    if zh and zh in clue:
        return True
    if len(en) >= 4 and en in clue.lower():
        return True
    return False


if __name__ == "__main__":
    main()
