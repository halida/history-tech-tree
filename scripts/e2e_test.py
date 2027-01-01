#!/usr/bin/env python3
"""用 chromedriver + WebDriver HTTP 协议做三棵科技树的冒烟测试与截图。

用法：python3 scripts/e2e_test.py [--shots /tmp/opencode/htt/shots] [--port 8765]
需要先构建好 app/data*.js，并确保系统有 chromium 与 chromedriver。
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"


class WD:
    def __init__(self, port: int = 9515):
        self.base = f"http://127.0.0.1:{port}"
        self.sid = None

    def _req(self, method: str, path: str, data=None, timeout=120):
        body = None if data is None else json.dumps(data).encode()
        req = urllib.request.Request(self.base + path, data=body, method=method,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())

    def start(self):
        for _ in range(30):
            try:
                self._req("GET", "/status", timeout=2)
                return
            except Exception:
                time.sleep(0.3)
        raise RuntimeError("chromedriver 没有启动")

    def new_session(self, width: int, height: int, mobile: bool = False):
        caps = {
            "capabilities": {
                "alwaysMatch": {
                    "browserName": "chrome",
                    "goog:chromeOptions": {
                        "binary": "/usr/bin/chromium",
                        "args": [
                            "--headless=new", "--no-sandbox", "--disable-gpu",
                            "--disable-dev-shm-usage", "--hide-scrollbars",
                            "--force-device-scale-factor=1",
                            f"--window-size={width},{height}",
                        ],
                    },
                }
            }
        }
        res = self._req("POST", "/session", caps)
        self.sid = res["value"]["sessionId"]
        self.set_window(width, height)
        self.timeouts(90, 40)
        if mobile:
            self._req("POST", f"/session/{self.sid}/chromium/send_command", {
                "cmd": "Emulation.setDeviceMetricsOverride",
                "params": {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": True},
            })

    def set_window(self, w, h):
        self._req("POST", f"/session/{self.sid}/window/rect", {"width": w, "height": h, "x": 0, "y": 0})

    def timeouts(self, page=60, script=30):
        self._req("POST", f"/session/{self.sid}/timeouts",
                  {"pageLoad": page * 1000, "script": script * 1000, "implicit": 0})

    def get(self, url):
        self._req("POST", f"/session/{self.sid}/url", {"url": url})

    def exec(self, script: str, *args):
        res = self._req("POST", f"/session/{self.sid}/execute/sync",
                        {"script": script, "args": list(args)})
        return res.get("value")

    def exec_async(self, script: str, *args):
        res = self._req("POST", f"/session/{self.sid}/execute/async",
                        {"script": script, "args": list(args)})
        return res.get("value")

    def shot(self, path: Path):
        res = self._req("GET", f"/session/{self.sid}/screenshot")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(res["value"]))
        return path

    def quit(self):
        if self.sid:
            try:
                self._req("DELETE", f"/session/{self.sid}")
            except Exception:
                pass
            self.sid = None


WAIT_LOAD = r"""
const done = arguments[arguments.length - 1];
const t0 = Date.now();
(function check() {
  const p = document.getElementById('progress-text');
  const nodes = document.querySelectorAll('.tech-node').length;
  if (p && p.textContent.includes('/') && nodes > 0) return done({ms: Date.now() - t0, nodes, progress: p.textContent});
  if (Date.now() - t0 > 30000) return done({error: 'timeout'});
  setTimeout(check, 50);
})();
"""

COUNTS_JS = r"""
function getCurrentTree() {
  const map = { core: window.TECH_DATA_CORE, civ2: window.TECH_DATA_CIV2, full: window.TECH_DATA };
  const defs = { core: 'TECH_DATA_CORE', civ2: 'TECH_DATA_CIV2', full: 'TECH_DATA' };
  // 从 .tree-tab.active 找当前树
  const activeTab = document.querySelector('.tree-tab.active');
  const id = activeTab ? activeTab.dataset.tree : 'core';
  const data = map[id];
  return { id, data };
}
return (function () {
  const cur = getCurrentTree();
  const xs = new Set(); const rows = {};
  document.querySelectorAll('.tech-node').forEach(el => {
    xs.add(el.style.left);
    (rows[el.style.top] = rows[el.style.top] || new Set()).add(el.style.left);
  });
  return {
    tree: cur.id,
    title: document.title,
    progress: document.getElementById('progress-text').textContent,
    nodes: document.querySelectorAll('.tech-node').length,
    edges: document.querySelectorAll('#edges-svg path').length,
    unlocked: document.querySelectorAll('.tech-node:not(.locked):not(.available)').length,
    available: document.querySelectorAll('.tech-node.available').length,
    locked: document.querySelectorAll('.tech-node.locked').length,
    world: (() => { const w = document.getElementById('canvas-world'); return [w.style.width, w.style.height]; })(),
    colStats: { cols: xs.size, maxPerRow: Math.max(...Object.values(rows).map(s => s.size)) },
    bodyScroll: [document.body.scrollWidth, document.body.clientWidth],
    tabs: [...document.querySelectorAll('.tree-tab')].map(b => b.textContent.trim() + (b.classList.contains('active') ? '*' : '')),
    dataTotal: cur.data.meta.total,
    eras: cur.data.eras.length,
  };
})();
"""

ICON_OK_JS = r"""
const img = document.querySelector('.node-icon-img');
if (!img) return {exists: false};
if (!img.complete) return {exists: true, complete: false, w: 0};
return {exists: true, complete: true, w: img.naturalWidth, h: img.naturalHeight, src: img.getAttribute('src')};
"""

SOLVE_VERIFY_SETUP = r"""
window.__solveVerify = function () {
  const q = document.getElementById('verify-question').textContent;
  const unit = document.getElementById('verify-unit').textContent;
  let m = q.match(/原价 (\d+) 元，先打(.+?)折，折后满 300 元再减 (\d+) 元/);
  if (m) {
    const map = { '七': 70, '七五': 75, '八': 80, '八五': 85, '九': 90 };
    const pct = map[m[2]];
    if (!pct) return { error: '未知折扣', q: q, unit: unit };
    return { kind: 'discount', q: q, unit: unit, ans: Number(m[1]) * pct / 100 - Number(m[3]) };
  }
  m = q.match(/先降价 (\d+)%/);
  if (m) {
    const p = Number(m[1]);
    return { kind: 'rate', q: q, unit: unit, ans: p * 100 / (100 - p) };
  }
  m = q.match(/先涨价 (\d+)%/);
  if (m) {
    const p = Number(m[1]);
    return { kind: 'rate', q: q, unit: unit, ans: p * 100 / (100 + p) };
  }
  return { error: '无法解析题目', q: q, unit: unit };
};
return 1;
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default="/tmp/opencode/htt/shots")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    shots = Path(args.shots)
    shots.mkdir(parents=True, exist_ok=True)
    url = f"http://127.0.0.1:{args.port}/"

    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(args.port), "--bind", "127.0.0.1", "--directory", str(APP)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    driver = subprocess.Popen(["chromedriver", "--port=9515", "--silent"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wd = WD()
    results = []

    def check(name, cond, detail=""):
        results.append((name, bool(cond), detail))
        print(("PASS " if cond else "FAIL ") + name + (f" | {detail}" if detail else ""), flush=True)

    def switch_tree(tree_id):
        wd.exec(f"document.querySelector('.tree-tab[data-tree=\"{tree_id}\"]').click(); return 1;")
        res = wd.exec_async(r"""
          const done = arguments[arguments.length - 1];
          const target = arguments[0];
          const t0 = Date.now();
          (function check() {
            const tab = document.querySelector('.tree-tab.active');
            const nodes = document.querySelectorAll('.tech-node').length;
            const gmap = { core: 'TECH_DATA_CORE', civ2: 'TECH_DATA_CIV2', full: 'TECH_DATA' };
            if (tab && tab.dataset.tree === target && window[gmap[target]] && nodes > 0) {
              return done({ ok: true, ms: Date.now() - t0, nodes });
            }
            if (Date.now() - t0 > 30000) return done({ ok: false, error: 'switch timeout', target });
            setTimeout(check, 50);
          })();
        """, tree_id)
        if not res or not res.get("ok"):
            raise RuntimeError(f"switch_tree({tree_id}) failed: {res}")
        time.sleep(0.25 if tree_id != "full" else 0.45)

    def counts():
        return wd.exec(COUNTS_JS)

    def get_available_info(tree_id):
        """点击一个可探索节点并返回该科技信息（在页面内查对应全局数据）。"""
        return wd.exec(r"""
          const gmap = { core: 'TECH_DATA_CORE', civ2: 'TECH_DATA_CIV2', full: 'TECH_DATA' };
          const data = window[gmap[arguments[0]]];
          const el = document.querySelector('.tech-node.available');
          if (!el) return {error: 'no available node'};
          const t = data.techs.find(x => x.id === el.dataset.id);
          el.click();
          return { id: t.id, name: t.name, answer: t.quiz.answer, clue: t.quiz.clue,
                   options: t.quiz.options.map(i => data.techs[i].name) };
        """, tree_id)

    def answer_quiz_once(tree_id, wrong=False, right=False):
        info = get_available_info(tree_id)
        time.sleep(0.35)
        if wrong:
            wd.exec("document.getElementById('qopt-' + ((arguments[0] + 1) % 4)).click(); return 1;", info["answer"])
        if right:
            wd.exec("document.getElementById('qopt-' + arguments[0]).click(); return 1;", info["answer"])
        return info

    def submit_answer(val):
        wd.exec("""
          const i = document.getElementById('verify-answer');
          i.value = String(arguments[0]);
          document.querySelector('#verify-form button[type=submit]').click();
          return 1;
        """, val)
        time.sleep(0.18)

    try:
        wd.start()
        time.sleep(0.5)

        # ================= 桌面端 =================
        wd.new_session(1440, 900)
        wd.get(url)
        load = wd.exec_async(WAIT_LOAD)
        print("load:", load, flush=True)
        check("页面加载完成（默认核心100）", isinstance(load, dict) and load.get("nodes") == 100, str(load))
        lazy_init = wd.exec("return {core: !!window.TECH_DATA_CORE, civ2: !!window.TECH_DATA_CIV2, full: !!window.TECH_DATA, ver: window.__ASSET_VER__ || null};")
        check("首屏按需加载：未加载 window.TECH_DATA / TECH_DATA_CIV2", lazy_init["core"] and not lazy_init["civ2"] and not lazy_init["full"] and isinstance(lazy_init["ver"], dict), str(lazy_init))
        c = counts()
        print("core counts:", c, flush=True)
        check("默认选中核心100，进度 3/100", c["tree"] == "core" and c["progress"] == "3/100" and c["title"] == "历史科技树 · 核心100", str({k: c[k] for k in ("tree", "progress", "title")}))
        check("核心100：100 节点 / 161 连线", c["nodes"] == 100 and c["edges"] == 161, f"{c['nodes']}/{c['edges']}")
        check("核心100：初始解锁 3、可探索 5、世界 564×4118", c["unlocked"] == 3 and c["available"] == 5 and c["world"] == ["564px", "4118px"], str({k: c[k] for k in ("unlocked", "available", "world")}))
        check("三个科技树切换标签：核心100 / 文明2 / 完整版", len(c["tabs"]) == 3 and "核心100*" in "".join(c["tabs"]) and "文明2" in "".join(c["tabs"]) and "完整版" in "".join(c["tabs"]), str(c["tabs"]))
        check("每行最多 3 个节点（核心100）", c["colStats"]["cols"] == 3 and c["colStats"]["maxPerRow"] <= 3, str(c["colStats"]))
        check("桌面端无横向溢出", c["bodyScroll"][0] <= c["bodyScroll"][1], str(c["bodyScroll"]))
        wd.shot(shots / "desktop_01_core.png")

        # 核心100：🎯 + 猜题 + 详情 + 相邻
        wd.exec("document.querySelector('.target-btn').click(); return 1;")
        time.sleep(0.35)
        check("核心100：🎯 聚焦可探索项", wd.exec("return document.querySelectorAll('.tech-node.focus-pulse').length;") == 1)
        core_quiz = answer_quiz_once("core", wrong=False, right=False)
        time.sleep(0.3)
        check("核心100：点击可探索项弹出猜谜", wd.exec("return {open: document.getElementById('bottom-sheet').classList.contains('open'), title: document.getElementById('sh-title').textContent, opts: document.querySelectorAll('.quiz-opt-btn').length};")["title"] == "未知发明挑战")
        check("核心100：谜面不含答案名", core_quiz["name"] not in core_quiz["clue"] and len(core_quiz["options"]) == 4, f"{core_quiz['name']} / {core_quiz['options']}")
        wd.exec("document.getElementById('qopt-' + arguments[0]).click(); return 1;", (core_quiz["answer"] + 1) % 4)
        time.sleep(0.18)
        hint = wd.exec("return document.getElementById('quiz-hint').textContent;")
        check("核心100：答错给出领域/年代提示", "小提示" in hint and "领域" in hint, hint)
        wd.exec("document.getElementById('qopt-' + arguments[0]).click(); return 1;", core_quiz["answer"])
        time.sleep(1.25)
        cd = wd.exec("""
          return {
            progress: document.getElementById('progress-text').textContent,
            title: document.getElementById('sh-title').textContent,
            boxes: [...document.querySelectorAll('#sh-body .story-box h4')].map(h => h.textContent),
            img: !!document.querySelector('.detail-img'),
            archive: document.querySelectorAll('.archive-item').length,
            coreStore: localStorage.getItem('kids_history_tech_tree_core_v1'),
          };
        """)
        check("核心100：答对解锁 → 4/100 并进入详情", cd["progress"] == "4/100" and cd["title"] == core_quiz["name"], str({k: cd[k] for k in ("progress", "title")}))
        check("核心100：详情四段故事 + 图片 + 档案", all(any(x in b for b in cd["boxes"]) for x in ["一句话看懂", "以前多麻烦", "灵光一现", "改变了什么"]) and cd["img"] and cd["archive"] >= 4, str(cd["boxes"]))
        check("核心100：进度写入独立 localStorage", bool(cd["coreStore"]) and "unlocked" in cd["coreStore"], str(cd["coreStore"])[:50])
        wd.shot(shots / "desktop_02_core_detail.png")

        # 图片 Lightbox 开关与 Escape 快捷键
        lb_open = wd.exec("const img = document.querySelector('.detail-img'); if (!img) return {noImg: true}; img.click(); return {show: document.getElementById('img-lightbox').classList.contains('show'), src: document.getElementById('lightbox-img').getAttribute('src')};")
        check("详情图片点击打开 Lightbox", bool(lb_open.get("show")) and bool(lb_open.get("src")), str(lb_open))
        wd.exec("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'})); return 1;")
        time.sleep(0.12)
        lb_after_esc = wd.exec("return {lb: document.getElementById('img-lightbox').classList.contains('show'), sheet: document.getElementById('bottom-sheet').classList.contains('open')};")
        check("Esc 优先关闭 Lightbox（不误关抽屉）", (not lb_after_esc["lb"]) and lb_after_esc["sheet"], str(lb_after_esc))

        # 朗读逻辑（模拟语音引擎，校验 iOS 关键行为：空闲不 cancel、首句同步 speak、分句读完恢复、可中途停止）
        speech_setup = wd.exec(r"""
          try {
            window.__scalls = [];
            window.SpeechSynthesisUtterance = class { constructor(t){ this.text = t; } };
            const synth = window.speechSynthesis;
            synth.cancel = () => { window.__scalls.push('cancel'); };
            synth.speak = (u) => {
              window.__scalls.push('speak:' + u.text.slice(0, 14));
              setTimeout(() => { if (u.onstart) u.onstart(); setTimeout(() => { if (u.onend) u.onend(); }, 55); }, 15);
            };
            synth.resume = () => { window.__scalls.push('resume'); };
            synth.getVoices = () => [];
            return 'ok';
          } catch (e) { return 'err:' + e.message; }
        """)
        check("朗读：可注入语音引擎模拟", speech_setup == "ok", str(speech_setup))
        sp1 = wd.exec("const b=document.getElementById('btn-speech'); b.click(); return {calls:window.__scalls.slice(), text:b.querySelector('.speech-label').textContent};")
        check("朗读：首句同步 speak 且空闲时不先 cancel", len(sp1["calls"]) == 1 and sp1["calls"][0].startswith("speak:") and sp1["text"] == "⏹️ 停止朗读", str(sp1))
        time.sleep(0.8)
        sp2 = wd.exec("return {calls:window.__scalls.slice(), text:document.getElementById('btn-speech').querySelector('.speech-label').textContent};")
        check("朗读：拆成短句依次读完并自动恢复按钮", len(sp2["calls"]) >= 3 and all(x.startswith("speak:") for x in sp2["calls"]) and "cancel" not in sp2["calls"] and sp2["text"] == "🔊 朗读这段科技故事", str(sp2)[:140])
        wd.exec("document.getElementById('btn-speech').click(); return 1;")
        time.sleep(0.04)
        sp3 = wd.exec("document.getElementById('btn-speech').click(); return {calls:window.__scalls.slice(), text:document.getElementById('btn-speech').querySelector('.speech-label').textContent};")
        check("朗读：朗读中再点会 cancel 并停止", sp3["calls"].count("cancel") == 1 and sp3["text"] == "🔊 朗读这段科技故事", str(sp3)[:120])

        # iOS Chrome 无 navigator.audioSession 时，点击朗读需同步播放静音 <audio> 切到 playback 通道（绕过静音拨片）
        ios_unlock = wd.exec(r"""
          const out = {};
          try {
            if (navigator.audioSession) { try { delete navigator.audioSession; } catch (e) {} }
            Object.defineProperty(navigator, 'audioSession', { value: undefined, configurable: true });
            Object.defineProperty(navigator, 'platform', { value: 'iPhone', configurable: true });
            window.__unlockPlays = 0;
            HTMLMediaElement.prototype.play = function () { window.__unlockPlays++; return Promise.resolve(); };
            window.__scalls = [];
            const b = document.getElementById('btn-speech');
            b.click();
            const audio = document.querySelector('audio[data-speech-unlock]');
            out.plays = window.__unlockPlays;
            out.hasAudio = !!audio;
            out.loop = !!(audio && audio.loop);
            out.src = !!(audio && audio.src.indexOf('data:audio/wav') === 0);
            out.speaks = window.__scalls.filter(x => x.indexOf('speak:') === 0).length;
            out.text = b.textContent;
          } catch (e) { out.err = String(e); }
          return out;
        """)
        check("朗读：iOS Chrome 静音开关下同步播放静音音频切 playback 并继续朗读", ios_unlock.get("plays", 0) >= 1 and ios_unlock.get("hasAudio") and ios_unlock.get("loop") and ios_unlock.get("src") and ios_unlock.get("speaks", 0) >= 1, str(ios_unlock))
        wd.exec("document.getElementById('btn-speech').click(); return 1;")
        time.sleep(0.05)
        wd.exec("Object.defineProperty(navigator, 'platform', { value: 'Linux x86_64', configurable: true }); return 1;")

        wd.exec("document.querySelector('#sh-body .rel-chip.wide:not(.locate-btn)').click(); return 1;")
        time.sleep(0.35)
        near = wd.exec("return {title: document.getElementById('sh-title').textContent, items: document.querySelectorAll('.nearby-item').length, current: document.querySelectorAll('.nearby-item.current').length};")
        check("核心100：相近年份对照 5 项", near["items"] == 5 and near["current"] == 1 and near["title"] == "相近年份科技对照", str(near))
        wd.exec("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'})); return 1;")
        time.sleep(0.2)
        check("Esc 关闭底部抽屉", not wd.exec("return document.getElementById('bottom-sheet').classList.contains('open');"))

        # 核心100：时间轴
        wd.exec("document.getElementById('tab-timeline').click(); return 1;")
        time.sleep(0.5)
        tl = wd.exec("""
          return {
            cards: document.querySelectorAll('.tl-card').length,
            gaps: document.querySelectorAll('.tl-gap').length,
            pills: [...document.querySelectorAll('#tl-filters .filter-pill')].map(b => b.textContent),
            note: document.getElementById('tl-result-note').textContent,
          };
        """)
        check("核心100：时间轴 100 项 / 8 个筛选", tl["cards"] == 100 and len(tl["pills"]) == 8, f"cards={tl['cards']} pills={len(tl['pills'])}")
        wd.exec("""
          const s = document.getElementById('tl-search');
          s.value = '望远镜'; s.dispatchEvent(new Event('input', {bubbles: true})); return 1;
        """)
        time.sleep(0.45)
        sr = wd.exec("return {cards: document.querySelectorAll('.tl-card').length, note: document.getElementById('tl-result-note').textContent};")
        check("核心100：时间轴搜索“望远镜”有结果", 1 <= sr["cards"] <= 5, str(sr))
        wd.exec("const s=document.getElementById('tl-search'); s.value=''; s.dispatchEvent(new Event('input', {bubbles:true})); return 1;")
        time.sleep(0.35)
        wd.exec("document.getElementById('tl-avail-toggle').click(); return 1;")
        time.sleep(0.35)
        av = wd.exec("return {cards: document.querySelectorAll('.tl-card').length, avail: document.querySelectorAll('.tl-card.tl-avail').length};")
        check("核心100：只看可探索筛选生效", av["cards"] == av["avail"] and av["cards"] > 0, str(av))
        wd.exec("document.getElementById('tl-avail-toggle').click(); document.querySelector('#tl-filters [data-filter=digital]').click(); return 1;")
        time.sleep(0.35)
        eraf = wd.exec("return document.querySelectorAll('.tl-card').length;")
        check("核心100：信息时代筛选 18 项", eraf == 18, str(eraf))
        wd.exec("document.querySelector('#tl-filters [data-filter=all]').click(); return 1;")
        time.sleep(0.2)

        # 时间轴 → 详情 → 「在科技树中查看」联动定位
        wd.exec("document.querySelector('.tl-card:not(.tl-locked):not(.tl-avail)').click(); return 1;")
        time.sleep(0.3)
        wd.exec("const btn = document.querySelector('#sh-body .locate-btn'); if (btn) btn.click(); return 1;")
        time.sleep(0.3)
        loc_state = wd.exec("return {treeVisible: document.getElementById('tree-view').style.display !== 'none', sheetOpen: document.getElementById('bottom-sheet').classList.contains('open'), hasSel: document.getElementById('canvas-world').classList.contains('has-selection'), selCount: document.querySelectorAll('.tech-node.selected').length};")
        check("详情「在科技树中查看」联动切回并高亮", loc_state["treeVisible"] and not loc_state["sheetOpen"] and loc_state["hasSel"] and loc_state["selCount"] == 1, str(loc_state))
        wd.exec("document.getElementById('tab-timeline').click(); return 1;")
        time.sleep(0.25)

        # ================= 文明2 =================
        switch_tree("civ2")
        check("切到文明2后按需加载 TECH_DATA_CIV2", wd.exec("return !!window.TECH_DATA_CIV2;"))
        cc = counts()
        print("civ2 counts:", cc, flush=True)
        check("切换到文明2：89 节点 / 158 连线 / 进度 3/89", cc["tree"] == "civ2" and cc["nodes"] == 89 and cc["edges"] == 158 and cc["progress"] == "3/89", str({k: cc[k] for k in ("tree", "nodes", "edges", "progress")}))
        check("文明2：4 个时代、世界 564×3496、初始可探索 8", cc["eras"] == 4 and cc["world"] == ["564px", "3496px"] and cc["available"] == 8, str({k: cc[k] for k in ("eras", "world", "available")}))
        ctl = wd.exec("return {cards: document.querySelectorAll('.tl-card').length, gaps: document.querySelectorAll('.tl-gap').length, pills: document.querySelectorAll('#tl-filters .filter-pill').length, note: document.getElementById('tl-result-note').textContent};")
        check("文明2：保留时间轴视图：89 项 / 5 筛选 / 0 间隔", ctl["cards"] == 89 and ctl["pills"] == 5 and ctl["gaps"] == 0 and "层级" in ctl["note"], str(ctl))
        wd.exec("document.querySelector('#tl-filters [data-filter=modern]').click(); return 1;")
        time.sleep(0.35)
        modern_n = wd.exec("return document.querySelectorAll('.tl-card').length;")
        check("文明2：现代时代筛选 28 项", modern_n == 28, str(modern_n))
        wd.exec("document.querySelector('#tl-filters [data-filter=all]').click(); return 1;")
        time.sleep(0.25)
        wd.exec("document.getElementById('tab-tree').click(); return 1;")
        time.sleep(0.5)
        civ_tree = counts()
        check("文明2：切回科技树（3 列布局）", civ_tree["colStats"]["cols"] == 3 and civ_tree["colStats"]["maxPerRow"] <= 3, str(civ_tree["colStats"]))
        ic = wd.exec(ICON_OK_JS)
        check("文明2：卡片缩图已替换为原版 Civilopedia 插图缩图", ic.get("exists") and ic.get("w", 0) > 0 and "civ2/thumbs/" in ic.get("src", "") and ic.get("src", "").endswith(".webp"), str(ic))
        wd.shot(shots / "desktop_03_civ2.png")
        # 文明2 猜题
        civ_quiz = answer_quiz_once("civ2", wrong=True, right=False)
        time.sleep(0.3)
        cv_open = wd.exec("return {title: document.getElementById('sh-title').textContent, opts: document.querySelectorAll('.quiz-opt-btn').length, clue: document.querySelector('.quiz-clue-box').textContent};")
        check("文明2：可探索项弹出猜谜（4 选项）", cv_open["title"] == "未知发明挑战" and cv_open["opts"] == 4, str(cv_open)[:150])
        check("文明2：谜面不含答案名", civ_quiz["name"] not in cv_open["clue"], civ_quiz["clue"][:60])
        hint2 = wd.exec("return document.getElementById('quiz-hint').textContent;")
        check("文明2：答错提示包含领域与时代", "领域" in hint2 and "时代" in hint2, hint2)
        wd.exec("document.getElementById('qopt-' + arguments[0]).click(); return 1;", civ_quiz["answer"])
        time.sleep(1.25)
        cvd = wd.exec("""
          const art = document.querySelector('img.detail-img.civ2-art');
          return {
            progress: document.getElementById('progress-text').textContent,
            title: document.getElementById('sh-title').textContent,
            boxes: [...document.querySelectorAll('#sh-body .story-box h4')].map(h => h.textContent),
            art: art ? { src: art.getAttribute('src'), complete: art.complete, w: art.naturalWidth } : null,
            raw: !!document.querySelector('#sh-body .raw-details'),
            rawSummary: (document.querySelector('#sh-body .raw-details summary') || {}).textContent || '',
            rawEn: (() => { const b = [...document.querySelectorAll('#sh-body .raw-block')].find(x => x.textContent.includes('Civilopedia')); return b ? b.textContent.slice(0, 80) : ''; })(),
            catIcon: !!document.querySelector('.archive-cat-icon img'),
            archiveText: (document.querySelector('#sh-body .archive-grid') || {}).innerText || '',
            store: localStorage.getItem('kids_history_tech_tree_civ2_v1'),
          };
        """)
        check("文明2：答对解锁 → 4/89 并进入详情", cvd["progress"] == "4/89" and cvd["title"] == civ_quiz["name"], str({k: cvd[k] for k in ("progress", "title")}))
        check("文明2：详情为历史小传/在文明2里 + 原版 Civilopedia 插图", any("历史小传" in b for b in cvd["boxes"]) and any("在文明2里" in b for b in cvd["boxes"]) and cvd["art"] and cvd["art"]["w"] == 244 and cvd["art"]["src"].endswith(".webp") and "civilopedia" in cvd["art"]["src"], str(cvd["art"]))
        check("文明2：原始英文 Civilopedia 原文与分类图标已接入", cvd["raw"] and "文明百科" in cvd["rawSummary"] and "Civilopedia" in cvd["rawEn"] and cvd["catIcon"], str({k: cvd[k] for k in ("rawSummary", "rawEn", "catIcon")}))
        check("文明2：档案为文明2科技并保存独立进度", "文明2科技" in cvd["archiveText"] and bool(cvd["store"]), cvd["archiveText"][:80])
        wd.shot(shots / "desktop_04_civ2_detail.png")
        wd.exec("document.querySelector('#sh-body .rel-chip.wide:not(.locate-btn)').click(); return 1;")
        time.sleep(0.35)
        cnear = wd.exec("return {title: document.getElementById('sh-title').textContent, sub: document.getElementById('sh-sub').textContent, items: document.querySelectorAll('.nearby-item').length, labels: [...document.querySelectorAll('.nearby-item span')].map(s=>s.textContent)};")
        check("文明2：相邻科技对照（层级/时代标签）", cnear["title"] == "相邻科技对照" and cnear["items"] == 5 and any(("层" in x or "时代" in x or "当前节点" in x) for x in cnear["labels"]), str(cnear))
        wd.exec("closeSheet(); return 1;")
        time.sleep(0.2)

        # 文明2：未解锁科技的「相邻科技」不剧透科技名
        civ_locked_info = wd.exec(r"""
          const el = document.querySelector('.tech-node.locked');
          const id = el.dataset.id;
          const tech = window.TECH_DATA_CIV2.techs.find(t => t.id === id);
          openNearbySheet(id);
          return { id, name: tech.name, sub: document.getElementById('sh-sub').textContent };
        """)
        check("文明2：未解锁「相邻科技」副标题不剧透名称", civ_locked_info["name"] not in civ_locked_info["sub"], str(civ_locked_info))
        wd.exec("closeSheet(); return 1;")
        time.sleep(0.2)

        # ================= 完整版 =================
        switch_tree("full")
        check("切到完整版后按需加载 TECH_DATA", wd.exec("return !!window.TECH_DATA;"))
        fc = counts()
        print("full counts:", fc, flush=True)
        check("切换到完整版：2655 节点 / 4418 连线 / 进度 3/2655", fc["tree"] == "full" and fc["nodes"] == 2655 and fc["edges"] == 4418 and fc["progress"] == "3/2655", str({k: fc[k] for k in ("tree", "nodes", "edges", "progress")}))
        check("完整版：世界 564×89318、3 列、初始可探索 381", fc["world"] == ["564px", "89318px"] and fc["colStats"]["maxPerRow"] <= 3 and fc["available"] == 381, str({k: fc[k] for k in ("world", "colStats", "available")}))
        wd.shot(shots / "desktop_05_full.png")
        # 完整版：猜题解锁
        full_quiz = answer_quiz_once("full", wrong=True, right=False)
        time.sleep(0.3)
        fh = wd.exec("return document.getElementById('quiz-hint').textContent;")
        check("完整版：答错提示领域/年代", "领域" in fh and "年" in fh, fh)
        wd.exec("document.getElementById('qopt-' + arguments[0]).click(); return 1;", full_quiz["answer"])
        time.sleep(1.25)
        fd = wd.exec("""
          return {
            progress: document.getElementById('progress-text').textContent,
            title: document.getElementById('sh-title').textContent,
            boxes: [...document.querySelectorAll('#sh-body .story-box h4')].map(h => h.textContent),
            img: !!document.querySelector('.detail-img'),
            raw: !!document.querySelector('#sh-body .raw-details'),
            archive: document.querySelectorAll('.archive-item').length,
            store: localStorage.getItem('kids_history_tech_tree_v1'),
            selected: document.querySelectorAll('.tech-node.selected').length,
          };
        """)
        check("完整版：答对解锁 → 4/2655 并进入详情", fd["progress"] == "4/2655" and fd["title"] == full_quiz["name"], str({k: fd[k] for k in ("progress", "title")}))
        check("完整版：四段故事 + 图片 + 档案 + 原始资料", all(any(x in b for b in fd["boxes"]) for x in ["一句话看懂", "以前多麻烦", "灵光一现", "改变了什么"]) and fd["img"] and fd["raw"] and fd["archive"] >= 4 and fd["selected"] == 1, str(fd["boxes"]))
        check("完整版：进度写入原有 localStorage key", bool(fd["store"]) and "unlocked" in fd["store"], str(fd["store"])[:50])
        wd.shot(shots / "desktop_06_full_detail.png")
        wd.exec("closeSheet(); return 1;")
        time.sleep(0.2)

        # 完整版时间轴
        wd.exec("document.getElementById('tab-timeline').click(); return 1;")
        time.sleep(0.6)
        ftl = wd.exec("return {cards: document.querySelectorAll('.tl-card').length, gaps: document.querySelectorAll('.tl-gap').length, pills: document.querySelectorAll('#tl-filters .filter-pill').length, note: document.getElementById('tl-result-note').textContent};")
        check("完整版：时间轴 2655 项 / 8 筛选 / 有间隔", ftl["cards"] == 2655 and ftl["pills"] == 8 and ftl["gaps"] > 200 and "时间" in ftl["note"], str(ftl))
        wd.exec("""
          const s = document.getElementById('tl-search');
          s.value = '望远镜'; s.dispatchEvent(new Event('input', {bubbles: true})); return 1;
        """)
        time.sleep(0.45)
        fsr = wd.exec("return document.querySelectorAll('.tl-card').length;")
        check("完整版：时间轴搜索“望远镜”", 1 <= fsr <= 30, str(fsr))
        wd.exec("const s=document.getElementById('tl-search'); s.value=''; s.dispatchEvent(new Event('input', {bubbles:true})); return 1;")
        time.sleep(0.35)
        wd.exec("document.getElementById('tl-avail-toggle').click(); return 1;")
        time.sleep(0.35)
        fav = wd.exec("return {cards: document.querySelectorAll('.tl-card').length, avail: document.querySelectorAll('.tl-card.tl-avail').length};")
        check("完整版：只看可探索筛选生效", fav["cards"] == fav["avail"] and fav["cards"] > 100, str(fav))
        wd.exec("document.getElementById('tl-avail-toggle').click(); document.querySelector('#tl-filters [data-filter=digital]').click(); return 1;")
        time.sleep(0.35)
        fdig = wd.exec("return document.querySelectorAll('.tl-card').length;")
        check("完整版：信息时代筛选 305 项", fdig == 305, str(fdig))
        wd.exec("document.querySelector('#tl-filters [data-filter=all]').click(); return 1;")
        time.sleep(0.25)

        # 家长验证（在时间轴视图进行，和之前一致）
        wd.exec(SOLVE_VERIFY_SETUP)
        wd.exec("document.getElementById('btn-eye').click(); return 1;")
        time.sleep(0.3)
        vopen = wd.exec("return {open: document.getElementById('parent-verify-modal').classList.contains('show'), preview: document.getElementById('preview-banner').classList.contains('show'), title: document.getElementById('verify-title').textContent, progress: document.getElementById('progress-text').textContent};")
        check("点 👀 先弹家长验证，不直接进入预览", vopen["open"] and not vopen["preview"] and vopen["title"] == "家长验证" and vopen["progress"] == "4/2655", str(vopen))
        vq = wd.exec("return window.__solveVerify();")
        check("验证题为可解的整数题", not vq.get("error") and float(vq["ans"]).is_integer(), f"{vq['q']} => {vq.get('ans')}{vq.get('unit')}")
        check("题型/单位正确", (vq.get("kind") == "discount" and vq.get("unit") == "元") or (vq.get("kind") == "rate" and vq.get("unit") == "%"), str(vq))
        wd.shot(shots / "desktop_07_verify.png")
        submit_answer(vq["ans"] + 1)
        wrong_state = wd.exec("return {err: document.getElementById('verify-error').textContent, open: document.getElementById('parent-verify-modal').classList.contains('show'), preview: document.getElementById('preview-banner').classList.contains('show'), progress: document.getElementById('progress-text').textContent};")
        check("答错提示答案不对且不进入预览", "答案不对" in wrong_state["err"] and wrong_state["open"] and not wrong_state["preview"] and wrong_state["progress"] == "4/2655", str(wrong_state))
        first_q = vq["q"]
        for _ in range(2):
            cur = wd.exec("return window.__solveVerify();")
            submit_answer(cur["ans"] + 1)
        after3 = wd.exec("return {err: document.getElementById('verify-error').textContent, q: document.getElementById('verify-question').textContent, open: document.getElementById('parent-verify-modal').classList.contains('show'), input: document.getElementById('verify-answer').value};")
        check("连续答错 3 次自动换题", "已换一题" in after3["err"] and after3["q"] != first_q and after3["open"] and after3["input"] == "", str(after3)[:200])
        vq2 = wd.exec("return window.__solveVerify();")
        check("换题后仍是可解整数题", not vq2.get("error") and float(vq2["ans"]).is_integer(), f"{vq2['q']} => {vq2.get('ans')}{vq2.get('unit')}")
        submit_answer(vq2["ans"])
        time.sleep(0.45)
        prev = wd.exec("""
          return {
            progress: document.getElementById('progress-text').textContent,
            banner: document.getElementById('preview-banner').classList.contains('show'),
            available: document.querySelectorAll('.tech-node.available').length,
            locked: document.querySelectorAll('.tech-node.locked').length,
            tlAvail: document.querySelectorAll('.tl-card.tl-avail').length,
            verifyOpen: document.getElementById('parent-verify-modal').classList.contains('show'),
            eye: document.getElementById('btn-eye').classList.contains('active-eye'),
          };
        """)
        check("答对后进入家长预览：进度 2655/2655 且无锁定", prev["progress"] == "2655/2655" and prev["available"] == 0 and prev["locked"] == 0 and prev["banner"] and not prev["verifyOpen"] and prev["eye"], str(prev))
        wd.exec("document.getElementById('tab-tree').click(); return 1;")
        time.sleep(0.5)
        wd.shot(shots / "desktop_08_preview.png")
        wd.exec("document.getElementById('btn-eye').click(); return 1;")
        time.sleep(0.4)
        off = wd.exec("return {progress: document.getElementById('progress-text').textContent, banner: document.getElementById('preview-banner').classList.contains('show'), verifyOpen: document.getElementById('parent-verify-modal').classList.contains('show'), eye: document.getElementById('btn-eye').classList.contains('active-eye'), locked: document.querySelectorAll('.tech-node.locked').length};")
        check("退出家长预览无需验证并恢复孩子进度", off["progress"] == "4/2655" and not off["banner"] and not off["verifyOpen"] and not off["eye"] and off["locked"] > 2000, str(off))
        wd.exec("document.getElementById('btn-eye').click(); return 1;")
        time.sleep(0.25)
        again = wd.exec("""
          const info = window.__solveVerify();
          info.open = document.getElementById('parent-verify-modal').classList.contains('show');
          info.preview = document.getElementById('preview-banner').classList.contains('show');
          return info;
        """)
        check("再次进入家长预览需重新答题（题型轮换）", not again.get("error") and again["open"] and not again["preview"] and again["q"] != vq2["q"] and again["kind"] != vq2["kind"], f"{again.get('kind')} {again.get('q')}")
        wd.exec("closeParentVerify(); return 1;")
        time.sleep(0.15)
        cancelled = wd.exec("return {open: document.getElementById('parent-verify-modal').classList.contains('show'), preview: document.getElementById('preview-banner').classList.contains('show')};")
        check("取消家长验证不进入预览", not cancelled["open"] and not cancelled["preview"], str(cancelled))

        # 缩放 / 时代跳转 / 重置弹窗
        before = wd.exec("return document.getElementById('canvas-world').style.transform;")
        wd.exec("zoomBy(0.16); return 1;")
        time.sleep(0.2)
        afterz = wd.exec("return document.getElementById('canvas-world').style.transform;")
        check("缩放按钮生效", before != afterz, f"{before} -> {afterz}")
        wd.exec("jumpToEra('digital'); return 1;")
        time.sleep(0.3)
        jump = wd.exec("return {cam: document.getElementById('canvas-world').style.transform, active: (document.querySelector('.era-pill.active') || {}).dataset ? document.querySelector('.era-pill.active').dataset.era : ''};")
        check("时代快捷跳转生效", jump["cam"] != afterz and jump["active"] == "digital", str(jump))
        wd.exec("openResetModal(); return 1;")
        time.sleep(0.2)
        modal = wd.exec("return {show: document.getElementById('reset-modal').classList.contains('show'), desc: document.getElementById('reset-desc').textContent};")
        check("重置弹窗显示且包含当前树起点说明", modal["show"] and "完整版" in modal["desc"] and "打制石器" in modal["desc"], str(modal))
        wd.shot(shots / "desktop_09_reset.png")
        wd.exec("closeResetModal(); openResetModal(); confirmReset(); return 1;")
        time.sleep(0.4)
        rst = wd.exec("return {progress: document.getElementById('progress-text').textContent, stored: localStorage.getItem('kids_history_tech_tree_v1'), available: document.querySelectorAll('.tech-node.available').length, locked: document.querySelectorAll('.tech-node.locked').length};")
        check("确定重置仅重置完整版回到 3/2655", rst["progress"] == "3/2655" and rst["available"] == 381 and rst["locked"] == 2271 and '"unlocked":["' in rst["stored"], str(rst)[:160])

        # 三棵树进度互不干扰
        switch_tree("core")
        c_after = counts()
        check("切回核心100：进度仍为 4/100（重置完整版不影响）", c_after["tree"] == "core" and c_after["progress"] == "4/100", str({k: c_after[k] for k in ("tree", "progress")}))
        switch_tree("civ2")
        v_after = counts()
        check("切回文明2：进度仍为 4/89", v_after["tree"] == "civ2" and v_after["progress"] == "4/89", str({k: v_after[k] for k in ("tree", "progress")}))
        # 刷新后记住所选科技树
        wd.get(url)
        load2 = wd.exec_async(WAIT_LOAD)
        time.sleep(0.3)
        after_reload = counts()
        check("刷新后记住上次所选科技树（文明2 4/89）", isinstance(load2, dict) and after_reload["tree"] == "civ2" and after_reload["progress"] == "4/89", str({k: after_reload[k] for k in ("tree", "progress")}))
        wd.quit()

        # ================= 手机端 =================
        wd.new_session(390, 844, mobile=True)
        wd.get(url)
        loadm = wd.exec_async(WAIT_LOAD)
        print("mobile load:", loadm, flush=True)
        check("手机端加载完成（新会话默认核心100）", isinstance(loadm, dict) and loadm.get("nodes") == 100, str(loadm))
        m = wd.exec("""
          return {
            overflow: [document.documentElement.scrollWidth, window.innerWidth],
            nav: document.querySelector('.top-nav').getBoundingClientRect().width,
            progress: document.getElementById('progress-text').textContent,
            cam: document.getElementById('canvas-world').style.transform,
            worldFit: (() => {
              const r = document.getElementById('canvas-world').getBoundingClientRect();
              const xs = new Set([...document.querySelectorAll('.tech-node')].map(el => el.style.left));
              return { left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width), vw: window.innerWidth, cols: xs.size };
            })(),
            tabsFit: (() => { const ts = [...document.querySelectorAll('.tree-tab')]; const rs = ts.map(t => t.getBoundingClientRect()); return { count: ts.length, left: Math.round(rs[0].left), right: Math.round(rs[rs.length - 1].right), vw: window.innerWidth }; })(),
          };
        """)
        print("mobile:", m, flush=True)
        check("手机端无横向溢出", m["overflow"][0] <= m["overflow"][1] + 1, str(m["overflow"]))
        check("手机端 3 个科技树标签完整可见", m["tabsFit"]["count"] == 3 and m["tabsFit"]["left"] >= 0 and m["tabsFit"]["right"] <= m["tabsFit"]["vw"] + 1, str(m["tabsFit"]))
        check("手机端核心100：一屏完整放下 3 列", m["worldFit"]["cols"] == 3 and m["worldFit"]["left"] >= 0 and m["worldFit"]["right"] <= m["worldFit"]["vw"] + 1, str(m["worldFit"]))
        wd.shot(shots / "mobile_01_core.png")

        wd.exec("document.getElementById('tab-timeline').click(); return 1;")
        time.sleep(0.45)
        mtl = wd.exec("return {cards: document.querySelectorAll('.tl-card').length, overflow: [document.documentElement.scrollWidth, window.innerWidth]};")
        check("手机端核心100时间轴 100 项无溢出", mtl["cards"] == 100 and mtl["overflow"][0] <= mtl["overflow"][1] + 1, str(mtl))
        wd.shot(shots / "mobile_02_core_timeline.png")
        wd.exec("document.getElementById('tab-tree').click(); return 1;")
        time.sleep(0.35)

        # 手机端核心100猜题
        mquiz = answer_quiz_once("core", wrong=False, right=False)
        time.sleep(0.3)
        wd.shot(shots / "mobile_03_quiz.png")
        wd.exec("Object.defineProperty(navigator, 'platform', { value: 'iPhone', configurable: true }); return 1;")
        wd.exec("document.getElementById('qopt-' + arguments[0]).click(); return 1;", mquiz["answer"])
        time.sleep(1.25)
        mdet = wd.exec("const h = document.querySelector('.speech-hint'); return {title: document.getElementById('sh-title').textContent, progress: document.getElementById('progress-text').textContent, hint: h ? h.textContent : '', hintInBtn: !!(h && h.closest('#btn-speech'))};")
        check("手机端核心100：答对进入详情", mdet["title"] == mquiz["name"] and mdet["progress"] == "4/100", str(mdet))
        check("iPhone 详情朗读按钮内显示「请取消静音」小字", mdet["hint"] == "请取消静音" and mdet["hintInBtn"], str(mdet))
        wd.exec("Object.defineProperty(navigator, 'platform', { value: 'Linux x86_64', configurable: true }); return 1;")
        wd.shot(shots / "mobile_04_core_detail.png")
        wd.exec("closeSheet(); return 1;")
        time.sleep(0.2)

        # 手机端切到文明2
        switch_tree("civ2")
        mc = wd.exec("return {progress: document.getElementById('progress-text').textContent, nodes: document.querySelectorAll('.tech-node').length, overflow: [document.documentElement.scrollWidth, window.innerWidth], icon: (() => { const i = document.querySelector('.node-icon-img'); return i ? {w: i.naturalWidth, complete: i.complete} : null; })()};")
        check("手机端文明2：89 节点 / 3/89 / 图标加载", mc["nodes"] == 89 and mc["progress"] == "3/89" and mc["icon"] and mc["icon"]["w"] > 0 and mc["overflow"][0] <= mc["overflow"][1] + 1, str(mc))
        wd.shot(shots / "mobile_05_civ2.png")
        wd.exec("const el=document.querySelector('.tech-node:not(.locked):not(.available)'); el.click(); return 1;")
        time.sleep(0.45)
        mcd = wd.exec("""
          const art = document.querySelector('img.detail-img.civ2-art');
          return {
            title: document.getElementById('sh-title').textContent,
            art: art ? { complete: art.complete, w: art.naturalWidth } : null,
            raw: !!document.querySelector('.raw-details'),
            catIcon: !!document.querySelector('.archive-cat-icon img'),
            boxes: [...document.querySelectorAll('#sh-body .story-box h4')].map(h => h.textContent),
          };
        """)
        check("手机端文明2：详情含原版 Civilopedia 插图与历史小传", mcd["art"] and mcd["art"]["w"] > 0 and mcd["raw"] and mcd["catIcon"] and any("历史小传" in b for b in mcd["boxes"]), str(mcd))
        wd.shot(shots / "mobile_06_civ2_detail.png")
        wd.exec("closeSheet(); return 1;")
        time.sleep(0.2)

        # 手机端切到完整版
        switch_tree("full")
        mf = wd.exec("return {progress: document.getElementById('progress-text').textContent, nodes: document.querySelectorAll('.tech-node').length, overflow: [document.documentElement.scrollWidth, window.innerWidth]};")
        check("手机端完整版：2655 节点 / 3/2655 / 无溢出", mf["nodes"] == 2655 and mf["progress"] == "3/2655" and mf["overflow"][0] <= mf["overflow"][1] + 1, str(mf))
        wd.shot(shots / "mobile_07_full.png")

        # 手机端家长验证弹窗适配
        wd.exec("document.getElementById('btn-eye').click(); return 1;")
        time.sleep(0.3)
        vm = wd.exec("const r=document.getElementById('verify-card').getBoundingClientRect(); return {open: document.getElementById('parent-verify-modal').classList.contains('show'), left: Math.round(r.left), right: Math.round(r.right), vw: window.innerWidth};")
        check("手机端家长验证弹窗完整显示", vm["open"] and vm["left"] >= 0 and vm["right"] <= vm["vw"], str(vm))
        wd.shot(shots / "mobile_08_verify.png")
        wd.exec("closeParentVerify(); return 1;")
        wd.quit()

    finally:
        driver.terminate()
        server.terminate()
        try:
            driver.wait(3); server.wait(3)
        except Exception:
            pass

    failed = [r for r in results if not r[1]]
    print(f"\n==== {len(results) - len(failed)}/{len(results)} 项通过 ====")
    if failed:
        for name, _, detail in failed:
            print("FAIL:", name, detail)
        sys.exit(1)


if __name__ == "__main__":
    main()
