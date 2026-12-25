#!/usr/bin/env python3
"""下载 historicaltechtree.com 的全部科技数据与图片。

用法：
    python3 scripts/fetch_data.py            # 已有文件跳过
    python3 scripts/fetch_data.py --force    # 重新下载 JSON

数据来源：
    https://www.historicaltechtree.com/api/inventions/slim
    https://www.historicaltechtree.com/api/inventions/details
    https://images.historicaltechtree.com/tech-images/*.webp
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
IMG = ROOT / "app" / "img"
BASE = "https://www.historicaltechtree.com"
IMG_BASE = "https://images.historicaltechtree.com"
UA = "Mozilla/5.0 (X11; Linux x86_64) HistoricalTechTree-Kids/1.0"


def download(url: str, dest: Path, timeout: int = 60) -> int:
    """下载到临时文件再改名，避免写坏旧文件。"""
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    tmp.write_bytes(data)
    tmp.replace(dest)
    return len(data)


def fetch_json(name: str, force: bool) -> list:
    dest = RAW / name
    if dest.exists() and not force:
        print(f"跳过已有 {dest.relative_to(ROOT)}")
    else:
        for attempt in range(3):
            try:
                n = download(f"{BASE}/api/inventions/{name.removesuffix('.json')}", dest, timeout=120)
                print(f"下载 {name}: {n:,} 字节")
                break
            except Exception as e:  # noqa: BLE001
                print(f"重试 {name} ({attempt + 1}/3): {e}", file=sys.stderr)
                time.sleep(2)
        else:
            raise SystemExit(f"下载 {name} 失败")
    return json.loads(dest.read_text())["nodes"]


def fetch_one_image(item: dict) -> tuple[str, int]:
    local = item["localImage"]  # /tech-images/xxx.webp
    fname = Path(local).name
    dest = IMG / fname
    if dest.exists() and dest.stat().st_size > 0:
        return fname, 0
    url = f"{IMG_BASE}{local}"
    for attempt in range(3):
        try:
            return fname, download(url, dest, timeout=45)
        except Exception:  # noqa: BLE001
            time.sleep(1 + attempt)
    raise RuntimeError(f"图片下载失败: {url}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="强制重新下载 JSON 数据")
    ap.add_argument("--skip-images", action="store_true")
    args = ap.parse_args()

    RAW.mkdir(parents=True, exist_ok=True)
    IMG.mkdir(parents=True, exist_ok=True)

    nodes = fetch_json("slim.json", args.force)
    fetch_json("details.json", args.force)
    print(f"科技节点: {len(nodes)}")

    if args.skip_images:
        return
    total = 0
    done = 0
    with cf.ThreadPoolExecutor(max_workers=16) as ex:
        for fname, size in ex.map(fetch_one_image, nodes):
            total += size
            done += 1
            if done % 250 == 0:
                print(f"图片 {done}/{len(nodes)}，新下载 {total / 1e6:.1f} MB")
    print(f"图片下载完成: {done} 张，新下载 {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
