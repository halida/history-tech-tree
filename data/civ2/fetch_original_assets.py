#!/usr/bin/env python3
"""
fetch_original_assets.py
========================
Zero-dependency Python 3 script to download:
  1. All 89 original Civilization II Civilopedia PNG illustrations
  2. All 20 original Civ2 Era x Category icons
  3. Full original English Civilopedia (DESCRIBE.TXT) descriptions
directly from Civilization Wiki (MediaWiki API: civilization.fandom.com/api.php),
and merge them into civ2_techs_with_wiki.json for local development.

Usage:
  python3 fetch_original_assets.py
  python3 fetch_original_assets.py --workers 6 --skip-existing
  HTTPS_PROXY=http://127.0.0.1:7890 python3 fetch_original_assets.py
"""

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

API_ENDPOINT = "https://civilization.fandom.com/api.php"
USER_AGENT = "Civ2TechTreeLocalDevTool/2.0 (Educational/Personal Dev)"


def wiki_file_for_asset(file_title: str) -> str:
    """The pack used 'Industrial ...' but wiki files are named 'Industrial Revolution ...'."""
    return re.sub(
        r"^File:Industrial (Academic|Applied|Economic|Military|Social) advance",
        r"File:Industrial Revolution \1 advance",
        file_title,
    )


def api_get(params: dict, timeout: int = 20) -> dict:
    params = {**params, "format": "json"}
    url = API_ENDPOINT + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_file(url: str, dest: Path, skip_existing: bool = True, retries: int = 3) -> tuple[bool, str]:
    if skip_existing and dest.exists() and dest.stat().st_size > 0:
        return True, "skipped"
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = resp.read()
            # Fandom often returns WebP bytes even for .png URLs; convert to real PNG if ImageMagick exists.
            if dest.suffix.lower() == ".png" and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
                tool = shutil.which("magick") or shutil.which("convert")
                if tool:
                    raw_tmp = dest.with_suffix(".webp.tmp")
                    raw_tmp.write_bytes(data)
                    cmd = [tool, str(raw_tmp), f"PNG32:{dest}"] if Path(tool).name == "magick" else [tool, str(raw_tmp), f"PNG32:{dest}"]
                    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    raw_tmp.unlink(missing_ok=True)
                else:
                    dest.write_bytes(data)
            else:
                dest.write_bytes(data)
            return True, f"downloaded ({len(data)} bytes)"
        except Exception as e:
            if attempt == retries:
                return False, str(e)
            time.sleep(0.8 * attempt)
    return False, "unknown error"


def make_thumbnails(base_dir: Path, size: str = "128x96>") -> int:
    """Generate small WebP thumbnails from original Civilopedia PNGs for tree cards."""
    tool = shutil.which("magick") or shutil.which("convert")
    if not tool:
        print("      [WARN] ImageMagick not found, skip thumbnails")
        return 0
    src_dir = base_dir / "images" / "civilopedia"
    dst_dir = base_dir / "thumbs"
    dst_dir.mkdir(parents=True, exist_ok=True)
    made = 0
    for src in sorted(src_dir.glob("*.png")):
        out = dst_dir / f"{src.stem}.webp"
        if out.exists() and out.stat().st_size > 0:
            continue
        cmd = [tool, str(src), "-resize", size, "-strip", "-quality", "82", str(out)]
        if Path(tool).name == "convert":
            cmd = [tool, str(src), "-resize", size, "-strip", "-quality", "82", str(out)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        made += 1
    return made


def resolve_image_urls(file_titles: list[str]) -> dict[str, str]:
    """Batch resolve File:... titles to direct CDN image URLs via MediaWiki imageinfo API."""
    resolved = {}
    batch_size = 25
    for i in range(0, len(file_titles), batch_size):
        batch = file_titles[i : i + batch_size]
        data = api_get({
            "action": "query",
            "titles": "|".join(batch),
            "prop": "imageinfo",
            "iiprop": "url",
        })
        pages = data.get("query", {}).get("pages", {})
        # Build normalization map
        norm = {n["to"]: n["from"] for n in data.get("query", {}).get("normalized", [])}
        for page in pages.values():
            title = page.get("title", "")
            ii = page.get("imageinfo")
            if ii and ii[0].get("url"):
                resolved[title] = ii[0]["url"]
                if title in norm:
                    resolved[norm[title]] = ii[0]["url"]
    return resolved


def _clean_wikitext(text: str) -> str:
    """Remove common wiki markup from Civilopedia plain text."""
    text = re.sub(r"\[\[File:[^\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", text)
    text = re.sub(r"'''?", "", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"^[=*\-# ]+", "", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def fetch_wiki_extracts(page_titles: list[str]) -> dict[str, str]:
    """Batch fetch Civilopedia entry wikitext (Fandom has no TextExtracts prop)."""
    extracts = {}
    batch_size = 15
    for i in range(0, len(page_titles), batch_size):
        batch = page_titles[i : i + batch_size]
        try:
            data = api_get({
                "action": "query",
                "titles": "|".join(batch),
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "redirects": "1",
            })
        except Exception as exc:  # noqa: BLE001
            print(f"      [WARN] wiki text batch failed: {exc}")
            continue
        query = data.get("query", {})
        redirects = {r["from"]: r["to"] for r in query.get("redirects", [])}
        normalized = {n["from"]: n["to"] for n in query.get("normalized", [])}
        by_title = {}
        for page in query.get("pages", {}).values():
            if "missing" in page:
                continue
            revs = page.get("revisions") or []
            if not revs:
                continue
            slot = revs[0].get("slots", {}).get("main", {})
            content = slot.get("*") or slot.get("content") or ""
            if not content:
                continue
            m = re.search(r"==\s*Civilopedia entry\s*==\s*(.*?)(?=\n==[^=]|\Z)", content, re.S | re.I)
            text = _clean_wikitext(m.group(1) if m else content)
            if text:
                by_title[page.get("title", "")] = text
        for page_title in batch:
            target = redirects.get(page_title, normalized.get(page_title, page_title))
            txt = by_title.get(target) or by_title.get(redirects.get(target, "")) or ""
            if txt:
                extracts[page_title] = txt
    return extracts


def main():
    parser = argparse.ArgumentParser(description="Download original Civ2 tech images & Civilopedia text from Civilization Wiki.")
    parser.add_argument("--input", default="civ2_techs.json", help="Input JSON path (default: civ2_techs.json)")
    parser.add_argument("--output", default="civ2_techs_with_wiki.json", help="Merged output JSON path")
    parser.add_argument("--workers", type=int, default=6, help="Concurrent download threads (default: 6)")
    parser.add_argument("--skip-existing", action="store_true", default=True, help="Skip already downloaded files")
    parser.add_argument("--no-text", action="store_true", help="Skip fetching English Civilopedia text")
    args = parser.parse_args()

    base_dir = Path(args.input).resolve().parent
    dataset = json.loads(Path(args.input).read_text(encoding="utf-8"))
    techs = dataset["technologies"]

    print(f"[1/4] Loaded {len(techs)} technologies from {args.input}")

    # Collect unique File titles
    civ_img_files = [t["assets"]["wiki_image_file"] for t in techs]
    cat_icon_files = sorted({wiki_file_for_asset(t["assets"]["wiki_icon_file"]) for t in techs})

    print(f"[2/4] Resolving {len(civ_img_files)} Civilopedia images + {len(cat_icon_files)} category icons via MediaWiki API...")
    url_map = resolve_image_urls(civ_img_files + cat_icon_files)
    print(f"      Resolved {len(url_map)} image URLs.")

    # Prepare download tasks
    tasks = []
    for t in techs:
        img_title = t["assets"]["wiki_image_file"]
        if img_title in url_map:
            t["assets"]["wiki_image_url"] = url_map[img_title]
            tasks.append((url_map[img_title], base_dir / t["assets"]["civilopedia_image_local"], t["id"]))
        icon_title = wiki_file_for_asset(t["assets"]["wiki_icon_file"])
        if icon_title in url_map:
            t["assets"]["wiki_icon_url"] = url_map[icon_title]
            tasks.append((url_map[icon_title], base_dir / t["assets"]["category_icon_local"], f"icon:{t['epoch']}_{t['category']}"))

    # Deduplicate by destination path
    unique_tasks = {}
    for url, dest, label in tasks:
        unique_tasks[str(dest)] = (url, dest, label)

    print(f"[3/4] Downloading {len(unique_tasks)} image files using {args.workers} threads...")
    ok_count = 0
    fail_list = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        future_map = {
            pool.submit(download_file, url, dest, args.skip_existing): (label, dest)
            for url, dest, label in unique_tasks.values()
        }
        for fut in concurrent.futures.as_completed(future_map):
            label, dest = future_map[fut]
            ok, msg = fut.result()
            if ok:
                ok_count += 1
            else:
                fail_list.append((label, msg))
    print(f"      Done: {ok_count}/{len(unique_tasks)} succeeded, {len(fail_list)} failed.")
    if fail_list:
        for label, msg in fail_list[:10]:
            print(f"      [FAIL] {label}: {msg}")
    made_thumbs = make_thumbnails(base_dir)
    print(f"      Thumbnails: {made_thumbs} new files in thumbs/ (128x96 WebP)")

    if not args.no_text:
        print("[4/4] Fetching English Civilopedia text from Civilization Wiki...")
        page_titles = [t["assets"]["wiki_page"] for t in techs]
        extracts = fetch_wiki_extracts(page_titles)
        matched = 0
        for t in techs:
            txt = extracts.get(t["assets"]["wiki_page"], "")
            if txt:
                t["civilopedia_en"] = txt
                matched += 1
        print(f"      Merged Civilopedia text for {matched}/{len(techs)} technologies.")

    Path(args.output).write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nALL DONE! Enriched dataset saved to: {args.output}")


if __name__ == "__main__":
    main()
