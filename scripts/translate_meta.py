#!/usr/bin/env python3
"""翻译网站原始资料里的专有名词与英文备注，写入 data/enriched/meta_zh.json。

阶段（--only 可指定多个）：
    countries     国家/古文明名
    recognition   奖项名称
    subfields     子领域
    naturalOrigin 自然来源
    notes         条目简短补充（167 条）
    dateNotes     年代说明（1079 条）
    linkNotes     关系备注（2177 条）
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

RAW = ROOT / "data" / "raw"
ENR = ROOT / "data" / "enriched"
OUT = ENR / "meta_zh.json"
MODEL = "ollama-cloud/deepseek-v4.1-flash:1214"

SYS = "你是严谨的科技史翻译，把英文翻译成自然、准确的简体中文。只输出 JSON，不要解释。"

_lock = threading.Lock()


def load(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(path: Path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1))
    tmp.replace(path)


LIST_PROMPT = """把下面每一条英文翻译成自然、准确的简体中文，适合10岁中国孩子阅读。
要求：
- 输出 JSON 对象：{{"items":["译文1","译文2",...]}}，数组长度与输入完全一致，顺序一致。
- 人名、机构名、型号保留英文；地名、文明名、奖项名、领域名译成通行中文。
- 简洁，不要多余解释。
输入（共 {n} 条）：
{lines}
"""

NOTE_PROMPT = """把下面每条英文历史备注翻译成自然、简练的简体中文（可保留必要的人名、型号、缩写在括号里）。
输出 JSON 对象：{{"items":[{{"id":"0","zh":"..."}}, ...]}}，id 原样返回，数量与输入一致，不要遗漏。
要求：忠实原意、不扩写、不编造；长度尽量接近原文；专有名词用通行译名。
输入（共 {n} 条）：
{payload}
"""


def translate_list(strings: list[str], batch: int = 25) -> list[str]:
    out: list[str] = []
    for start in range(0, len(strings), batch):
        chunk = strings[start : start + batch]
        for _attempt in range(3):
            try:
                lines = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(chunk))
                text, _ = llm_client.chat(
                    LIST_PROMPT.format(n=len(chunk), lines=lines),
                    model=MODEL, system=SYS, temperature=0.2, max_tokens=8000, timeout=300,
                )
                data = llm_client.extract_json(text)
                items = data["items"] if isinstance(data, dict) else data
                if isinstance(items, list) and len(items) == len(chunk):
                    out.extend(str(x).strip() for x in items)
                    break
            except Exception as e:  # noqa: BLE001
                print("  ! 列表翻译重试:", str(e)[:120], flush=True)
        else:
            # 逐条兜底（保留英文）
            out.extend(chunk)
        print(f"  列表 {min(start + batch, len(strings))}/{len(strings)}", flush=True)
    return out


def translate_notes(items: list[tuple[str, str]], batch: int = 8, workers: int = 8,
                    target: dict | None = None, save_path: Path | None = None, meta_obj=None) -> dict[str, str]:
    """items: [(id, english)] -> {id: zh}；给了 target 就逐批写入并落盘，方便断点续跑。"""
    batches = [items[i : i + batch] for i in range(0, len(items), batch)]
    result: dict[str, str] = {}

    def run(chunk):
        payload = json.dumps([{"id": k, "en": v} for k, v in chunk], ensure_ascii=False)
        for attempt in range(3):
            try:
                text, _ = llm_client.chat(
                    NOTE_PROMPT.format(n=len(chunk), payload=payload),
                    model=MODEL, system=SYS, temperature=0.2, max_tokens=10000, timeout=420,
                )
                data = llm_client.extract_json(text)
                got = {}
                for it in (data.get("items") if isinstance(data, dict) else data):
                    k = str(it.get("id"))
                    zh = str(it.get("zh") or "").strip()
                    if k and zh:
                        got[k] = zh
                if len(got) >= max(1, len(chunk) - 1):
                    return got
            except Exception as e:  # noqa: BLE001
                print("  ! 备注批次重试:", str(e)[:120], flush=True)
            time.sleep(1)
        # 兜底：逐条再试
        got = {}
        for k, v in chunk:
            try:
                text, _ = llm_client.chat(
                    NOTE_PROMPT.format(n=1, payload=json.dumps([{"id": k, "en": v}], ensure_ascii=False)),
                    model=MODEL, system=SYS, temperature=0.2, max_tokens=4000, timeout=300,
                )
                data = llm_client.extract_json(text)
                arr = data.get("items") if isinstance(data, dict) else data
                if arr and str(arr[0].get("id")) == str(k) and arr[0].get("zh"):
                    got[k] = str(arr[0]["zh"]).strip()
            except Exception:
                pass
        return got

    done = 0
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(run, b) for b in batches]
        for fut in cf.as_completed(futs):
            got = fut.result()
            with _lock:
                result.update(got)
                if target is not None:
                    target.update(got)
                if save_path is not None and meta_obj is not None:
                    save(save_path, meta_obj)
                done += 1
                if done % 5 == 0 or done == len(batches):
                    print(f"  备注批次 {done}/{len(batches)}，本轮已译 {len(result)}/{len(items)}", flush=True)
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="countries,recognition,subfields,naturalOrigin,notes,dateNotes,linkNotes")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--batch", type=int, default=8)
    args = ap.parse_args()
    stages = [s.strip() for s in args.only.split(",") if s.strip()]

    slim = load(RAW / "slim.json", {})
    details = load(RAW / "details.json", {})
    meta = load(OUT, {})
    nodes = slim.get("nodes", [])
    dnodes = details.get("nodes", {})

    if "countries" in stages:
        keys = sorted({k for n in nodes for k in (n.get("countryHistorical"), n.get("countryModern")) if k})
        todo = [k for k in keys if k not in meta.get("countries", {})]
        if todo:
            zh = translate_list(todo)
            meta.setdefault("countries", {}).update(dict(zip(todo, zh)))
            save(OUT, meta)
        print("countries:", len(meta.get("countries", {})), flush=True)

    if "recognition" in stages:
        keys = sorted({r["name"] for n in nodes for r in (n.get("recognition") or [])})
        todo = [k for k in keys if k not in meta.get("recognition", {})]
        if todo:
            zh = translate_list(todo)
            meta.setdefault("recognition", {}).update(dict(zip(todo, zh)))
            save(OUT, meta)
        print("recognition:", len(meta.get("recognition", {})), flush=True)

    if "subfields" in stages:
        keys = sorted({x for n in nodes for x in (n.get("subfields") or [])})
        todo = [k for k in keys if k not in meta.get("subfields", {})]
        if todo:
            zh = translate_list(todo)
            meta.setdefault("subfields", {}).update(dict(zip(todo, zh)))
            save(OUT, meta)
        print("subfields:", len(meta.get("subfields", {})), flush=True)

    if "naturalOrigin" in stages:
        keys = sorted({v["naturalOrigin"] for v in dnodes.values() if v.get("naturalOrigin")})
        todo = [k for k in keys if k not in meta.get("naturalOrigin", {})]
        if todo:
            zh = translate_list(todo)
            meta.setdefault("naturalOrigin", {}).update(dict(zip(todo, zh)))
            save(OUT, meta)
        print("naturalOrigin:", len(meta.get("naturalOrigin", {})), flush=True)

    if "notes" in stages:
        cur = meta.setdefault("notes", {})
        items = [(i, v["details"]) for i, v in dnodes.items() if v.get("details") and i not in cur]
        if items:
            translate_notes(items, batch=args.batch, workers=args.workers, target=cur, save_path=OUT, meta_obj=meta)
        print("notes:", len(meta.get("notes", {})), flush=True)

    if "dateNotes" in stages:
        cur = meta.setdefault("dateNotes", {})
        items = [(i, v["dateDetails"]) for i, v in dnodes.items() if v.get("dateDetails") and i not in cur]
        print(f"dateNotes 待译 {len(items)}", flush=True)
        if items:
            translate_notes(items, batch=args.batch, workers=args.workers, target=cur, save_path=OUT, meta_obj=meta)
        print("dateNotes:", len(meta.get("dateNotes", {})), flush=True)

    if "linkNotes" in stages:
        cur = meta.setdefault("linkNotes", {})
        items = [(k, v["details"]) for k, v in details.get("links", {}).items() if v.get("details") and k not in cur]
        print(f"linkNotes 待译 {len(items)}", flush=True)
        if items:
            translate_notes(items, batch=args.batch, workers=args.workers, target=cur, save_path=OUT, meta_obj=meta)
        print("linkNotes:", len(meta.get("linkNotes", {})), flush=True)


if __name__ == "__main__":
    main()
