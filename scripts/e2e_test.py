#!/usr/bin/env python3
"""用 chromedriver + WebDriver HTTP 协议做冒烟测试与截图。

用法：python3 scripts/e2e_test.py [--shots /tmp/opencode/htt/shots] [--port 8765]
需要先构建好 app/data.js，并确保系统有 chromium 与 chromedriver。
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
            self.exec("return navigator.userAgent")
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


WAIT_LOAD = """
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default="/tmp/opencode/htt/shots")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    shots = Path(args.shots)
    shots.mkdir(parents=True, exist_ok=True)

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

    try:
        wd.start()
        time.sleep(0.5)

        # ---------------- 桌面端 ----------------
        wd.new_session(1440, 900)
        wd.get(f"http://127.0.0.1:{args.port}/")
        load = wd.exec_async(WAIT_LOAD)
        print("load:", load, flush=True)
        check("页面加载完成", isinstance(load, dict) and load.get("nodes") == 2655, str(load))
        check("初始进度 3/2655", load.get("progress") == "3/2655", str(load.get("progress")))
        counts = wd.exec("""
          return {
            nodes: document.querySelectorAll('.tech-node').length,
            edges: document.querySelectorAll('#edges-svg path').length,
            unlocked: document.querySelectorAll('.tech-node:not(.locked):not(.available)').length,
            available: document.querySelectorAll('.tech-node.available').length,
            locked: document.querySelectorAll('.tech-node.locked').length,
            timelineCardsAfterSwitch: null,
            world: (() => { const w = document.getElementById('canvas-world'); return [w.style.width, w.style.height]; })(),
            colStats: (() => {
              const xs = new Set(); const rows = {};
              document.querySelectorAll('.tech-node').forEach(el => {
                xs.add(el.style.left);
                (rows[el.style.top] = rows[el.style.top] || new Set()).add(el.style.left);
              });
              return { cols: xs.size, maxPerRow: Math.max(...Object.values(rows).map(s => s.size)) };
            })(),
            bodyScroll: [document.body.scrollWidth, document.body.clientWidth],
          };
        """)
        print("counts:", counts, flush=True)
        check("渲染 2655 个节点", counts["nodes"] == 2655)
        check("渲染依赖连线", counts["edges"] > 4000, str(counts["edges"]))
        check("每行最多 3 个节点（共 3 列）", counts["colStats"]["cols"] == 3 and counts["colStats"]["maxPerRow"] <= 3, str(counts["colStats"]))
        check("初始解锁 3 项", counts["unlocked"] == 3, str(counts["unlocked"]))
        check("初始可探索 > 100", counts["available"] > 100, str(counts["available"]))
        check("无横向页面溢出", counts["bodyScroll"][0] <= counts["bodyScroll"][1], str(counts["bodyScroll"]))
        wd.shot(shots / "desktop_01_tree.png")

        # 点击 🎯 聚焦下一项可探索
        wd.exec("document.querySelector('.target-btn').click(); return 1;")
        time.sleep(0.4)
        focus = wd.exec("return {pulse: document.querySelectorAll('.tech-node.focus-pulse').length};")
        check("🎯 聚焦可探索项", focus["pulse"] == 1, str(focus))
        wd.shot(shots / "desktop_02_focus.png")

        # 打开第一项可探索科技的猜谜
        avail = wd.exec("""
          const el = document.querySelector('.tech-node.available');
          const t = window.TECH_DATA.techs.find(x => x.id === el.dataset.id);
          el.click();
          return {id: t.id, name: t.name, answer: t.quiz.answer, clue: t.quiz.clue};
        """)
        time.sleep(0.5)
        sheet = wd.exec("""
          return {
            open: document.getElementById('bottom-sheet').classList.contains('open'),
            title: document.getElementById('sh-title').textContent,
            opts: [...document.querySelectorAll('.quiz-opt-btn')].map(b => b.textContent.trim()),
            clue: (document.querySelector('.quiz-clue-box') || {}).textContent || '',
          };
        """)
        check("点击可探索项弹出猜谜", sheet["open"] and sheet["title"] == "未知发明挑战", str(sheet)[:180])
        check("猜谜 4 个选项", len(sheet["opts"]) == 4, str(sheet["opts"]))
        check("猜谜线索不含答案名", avail["name"] not in sheet["clue"], sheet["clue"][:60])
        wd.shot(shots / "desktop_03_quiz.png")

        # 点错一次 -> 出现提示
        wrong = (avail["answer"] + 1) % 4
        wd.exec(f"document.getElementById('qopt-{wrong}').click(); return 1;")
        time.sleep(0.2)
        hint = wd.exec("return document.getElementById('quiz-hint').textContent;")
        check("答错出现小提示", "小提示" in hint, hint)

        # 点正确答案 -> 解锁，900ms 后进入详情
        wd.exec(f"document.getElementById('qopt-{avail['answer']}').click(); return 1;")
        time.sleep(1.3)
        after = wd.exec("""
          return {
            progress: document.getElementById('progress-text').textContent,
            title: document.getElementById('sh-title').textContent,
            sub: document.getElementById('sh-sub').textContent,
            boxes: [...document.querySelectorAll('#sh-body .story-box h4')].map(h => h.textContent),
            hasSpeech: !!document.getElementById('btn-speech'),
            hasImg: !!document.querySelector('.detail-img'),
            archive: document.querySelectorAll('.archive-item').length,
            stored: localStorage.getItem('kids_history_tech_tree_v1'),
            selected: document.querySelectorAll('.tech-node.selected').length,
            anc: document.querySelectorAll('.tech-node.hl-anc').length,
            desc: document.querySelectorAll('.tech-node.hl-desc').length,
            sheetScroll: document.getElementById('sh-body').scrollHeight,
          };
        """)
        check("答对后进度 +1", after["progress"] == "4/2655", after["progress"])
        check("答对后进入详情抽屉", after["title"] == avail["name"], after["title"])
        check("详情包含故事卡片", any("一句话看懂" in b for b in after["boxes"]) and after["hasSpeech"], str(after["boxes"]))
        check("详情有图片与档案", after["hasImg"] and after["archive"] >= 4, f"archive={after['archive']}")
        check("进度已写入 localStorage", bool(after["stored"]) and "unlocked" in after["stored"], str(after["stored"])[:60])
        check("因果链高亮/选中", after["selected"] == 1, f"sel={after['selected']} anc={after['anc']} desc={after['desc']}")
        raw = wd.exec("return {raw: document.querySelectorAll('#sh-body .raw-details').length, summary: (document.querySelector('#sh-body .raw-details summary') || {}).textContent || ''};")
        check("详情有可展开的英文原始资料", raw["raw"] == 1 and "原始资料" in raw["summary"], str(raw))
        wd.shot(shots / "desktop_04_detail.png")

        # 相近年份
        wd.exec("document.querySelector('#sh-body .rel-chip.wide').click(); return 1;")
        time.sleep(0.4)
        near = wd.exec("""
          return {
            title: document.getElementById('sh-title').textContent,
            items: document.querySelectorAll('.nearby-item').length,
            current: document.querySelectorAll('.nearby-item.current').length,
          };
        """)
        check("相近年份对照 5 项", near["items"] == 5 and near["current"] == 1, str(near))
        wd.shot(shots / "desktop_05_nearby.png")
        wd.exec("closeSheet(); return 1;")
        time.sleep(0.3)

        # 时间轴
        wd.exec("document.getElementById('tab-timeline').click(); return 1;")
        time.sleep(0.6)
        tl = wd.exec("""
          return {
            cards: document.querySelectorAll('.tl-card').length,
            gaps: document.querySelectorAll('.tl-gap').length,
            avail: document.querySelectorAll('.tl-card.tl-avail').length,
            locked: document.querySelectorAll('.tl-card.tl-locked').length,
            pills: [...document.querySelectorAll('#tl-filters .filter-pill')].map(b => b.textContent),
            note: document.getElementById('tl-result-note').textContent,
          };
        """)
        print("timeline:", {k: (v if k != 'pills' else len(v)) for k, v in tl.items()}, flush=True)
        check("时间轴渲染全部 2655 项", tl["cards"] == 2655, str(tl["cards"]))
        check("时间轴筛选包含全部 7 个时代", len(tl["pills"]) == 8, str(tl["pills"]))
        wd.shot(shots / "desktop_06_timeline.png")

        # 搜索 + 只看可探索
        wd.exec("""
          const s = document.getElementById('tl-search');
          s.value = '望远镜';
          s.dispatchEvent(new Event('input', {bubbles: true}));
          return 1;
        """)
        time.sleep(0.6)
        search = wd.exec("""
          return {
            cards: document.querySelectorAll('.tl-card').length,
            note: document.getElementById('tl-result-note').textContent,
            first: (document.querySelector('.tl-card .tl-title') || {}).textContent || '',
          };
        """)
        check("时间轴搜索“望远镜”有结果", search["cards"] > 0 and search["cards"] < 50, str(search))
        wd.exec("""
          const s = document.getElementById('tl-search');
          s.value = '';
          s.dispatchEvent(new Event('input', {bubbles: true}));
          return 1;
        """)
        time.sleep(0.4)
        wd.exec("document.getElementById('tl-avail-toggle').click(); return 1;")
        time.sleep(0.4)
        av = wd.exec("return {cards: document.querySelectorAll('.tl-card').length, avail: document.querySelectorAll('.tl-card.tl-avail').length};")
        check("只看可探索筛选生效", av["cards"] == av["avail"] and av["cards"] > 100, str(av))
        wd.shot(shots / "desktop_07_timeline_avail.png")
        wd.exec("document.getElementById('tl-avail-toggle').click(); return 1;")
        time.sleep(0.2)

        # 时代筛选
        wd.exec("document.querySelector('#tl-filters [data-filter=digital]').click(); return 1;")
        time.sleep(0.4)
        dig = wd.exec("return {cards: document.querySelectorAll('.tl-card').length};")
        check("信息时代筛选数量正确", dig["cards"] == 305, str(dig))
        # 点击某张可探索卡片 -> 猜谜
        wd.exec("document.querySelector('#tl-filters [data-filter=all]').click(); return 1;")
        time.sleep(0.3)

        # 家长预览：必须先答对一道成人计算题
        wd.exec("""
          window.__solveVerify = function () {
            const q = document.getElementById('verify-question').textContent;
            const unit = document.getElementById('verify-unit').textContent;
            let m = q.match(/原价 (\\d+) 元，先打(.+?)折，折后满 300 元再减 (\\d+) 元/);
            if (m) {
              const map = { '七': 70, '七五': 75, '八': 80, '八五': 85, '九': 90 };
              const pct = map[m[2]];
              if (!pct) return { error: '未知折扣', q: q, unit: unit };
              return { kind: 'discount', q: q, unit: unit, ans: Number(m[1]) * pct / 100 - Number(m[3]) };
            }
            m = q.match(/先降价 (\\d+)%/);
            if (m) {
              const p = Number(m[1]);
              return { kind: 'rate', q: q, unit: unit, ans: p * 100 / (100 - p) };
            }
            m = q.match(/先涨价 (\\d+)%/);
            if (m) {
              const p = Number(m[1]);
              return { kind: 'rate', q: q, unit: unit, ans: p * 100 / (100 + p) };
            }
            return { error: '无法解析题目', q: q, unit: unit };
          };
          return 1;
        """)

        wd.exec("document.getElementById('btn-eye').click(); return 1;")
        time.sleep(0.3)
        vopen = wd.exec("""
          return {
            open: document.getElementById('parent-verify-modal').classList.contains('show'),
            preview: document.getElementById('preview-banner').classList.contains('show'),
            title: document.getElementById('verify-title').textContent,
            progress: document.getElementById('progress-text').textContent,
          };
        """)
        check("点 👀 先弹家长验证，不直接进入预览", vopen["open"] and not vopen["preview"] and vopen["title"] == "家长验证" and vopen["progress"] == "4/2655", str(vopen))
        vq = wd.exec("return window.__solveVerify();")
        check("验证题为可解的整数题", not vq.get("error") and float(vq["ans"]).is_integer(), f"{vq['q']} => {vq.get('ans')}{vq.get('unit')}")
        check("题型/单位正确（折后满减=元 或 涨跌回本=%）",
              (vq.get("kind") == "discount" and vq.get("unit") == "元") or (vq.get("kind") == "rate" and vq.get("unit") == "%"), str(vq))
        wd.shot(shots / "desktop_10_verify.png")

        def submit_answer(val):
            wd.exec("""
              const i = document.getElementById('verify-answer');
              i.value = String(arguments[0]);
              document.querySelector('#verify-form button[type=submit]').click();
              return 1;
            """, val)
            time.sleep(0.18)

        # 答错：提示 + 不进入预览
        submit_answer(vq["ans"] + 1)
        wrong_state = wd.exec("""
          return {
            err: document.getElementById('verify-error').textContent,
            open: document.getElementById('parent-verify-modal').classList.contains('show'),
            preview: document.getElementById('preview-banner').classList.contains('show'),
            progress: document.getElementById('progress-text').textContent,
          };
        """)
        check("答错提示答案不对且不进入预览", "答案不对" in wrong_state["err"] and wrong_state["open"] and not wrong_state["preview"] and wrong_state["progress"] == "4/2655", str(wrong_state))

        # 连续答错 3 次自动换题（第 2、3 次）
        first_q = vq["q"]
        for _ in range(2):
            cur = wd.exec("return window.__solveVerify();")
            submit_answer(cur["ans"] + 1)
        after3 = wd.exec("""
          return {
            err: document.getElementById('verify-error').textContent,
            q: document.getElementById('verify-question').textContent,
            open: document.getElementById('parent-verify-modal').classList.contains('show'),
            input: document.getElementById('verify-answer').value,
          };
        """)
        check("连续答错 3 次自动换题", "已换一题" in after3["err"] and after3["q"] != first_q and after3["open"] and after3["input"] == "", str(after3)[:220])

        # 新题答对 → 进入家长预览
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
        time.sleep(0.4)
        wd.shot(shots / "desktop_08_preview.png")

        # 退出预览不需要验证
        wd.exec("document.getElementById('btn-eye').click(); return 1;")
        time.sleep(0.4)
        off = wd.exec("""
          return {
            progress: document.getElementById('progress-text').textContent,
            banner: document.getElementById('preview-banner').classList.contains('show'),
            verifyOpen: document.getElementById('parent-verify-modal').classList.contains('show'),
            eye: document.getElementById('btn-eye').classList.contains('active-eye'),
            locked: document.querySelectorAll('.tech-node.locked').length,
          };
        """)
        check("退出家长预览无需验证并恢复孩子进度", off["progress"] == "4/2655" and not off["banner"] and not off["verifyOpen"] and not off["eye"] and off["locked"] > 2000, str(off))

        # 再次进入仍需重新答题；取消不进入预览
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

        # 重置弹窗
        wd.exec("openResetModal(); return 1;")
        time.sleep(0.2)
        modal = wd.exec("return {show: document.getElementById('reset-modal').classList.contains('show'), desc: document.getElementById('reset-desc').textContent};")
        check("重置弹窗显示且包含起点说明", modal["show"] and "打制" in modal["desc"], str(modal))
        wd.shot(shots / "desktop_09_reset.png")
        wd.exec("closeResetModal(); return 1;")

        # 缩放按钮
        before = wd.exec("return document.getElementById('canvas-world').style.transform;")
        wd.exec("zoomBy(0.16); return 1;")
        time.sleep(0.2)
        afterz = wd.exec("return document.getElementById('canvas-world').style.transform;")
        check("缩放按钮生效", before != afterz, f"{before} -> {afterz}")

        # 时代跳转（信息与智能时代）
        wd.exec("jumpToEra('digital'); return 1;")
        time.sleep(0.3)
        jump = wd.exec("""
          return {
            cam: document.getElementById('canvas-world').style.transform,
            active: (document.querySelector('.era-pill.active') || {}).dataset ? document.querySelector('.era-pill.active').dataset.era : '',
          };
        """)
        check("时代快捷跳转生效", jump["cam"] != afterz and jump["active"] == "digital", str(jump))

        # 确定重置：进度回到 3/2655
        wd.exec("openResetModal(); confirmReset(); return 1;")
        time.sleep(0.4)
        rst = wd.exec("""
          return {
            progress: document.getElementById('progress-text').textContent,
            stored: localStorage.getItem('kids_history_tech_tree_v1'),
            available: document.querySelectorAll('.tech-node.available').length,
            locked: document.querySelectorAll('.tech-node.locked').length,
          };
        """)
        check("确定重置回到 3/2655", rst["progress"] == "3/2655" and '"unlocked":["' in rst["stored"], str(rst)[:160])
        check("重置后可探索项恢复", rst["available"] == 381 and rst["locked"] == 2271, f"avail={rst['available']} locked={rst['locked']}")

        wd.quit()

        # ---------------- 手机端 ----------------
        wd.new_session(390, 844, mobile=True)
        wd.get(f"http://127.0.0.1:{args.port}/")
        loadm = wd.exec_async(WAIT_LOAD)
        print("mobile load:", loadm, flush=True)
        check("手机端加载完成", isinstance(loadm, dict) and loadm.get("nodes") == 2655, str(loadm))
        m = wd.exec("""
          return {
            overflow: [document.documentElement.scrollWidth, window.innerWidth],
            nav: document.querySelector('.top-nav').getBoundingClientRect().width,
            progress: document.getElementById('progress-text').textContent,
            cam: document.getElementById('canvas-world').style.transform,
            eraPills: document.querySelectorAll('.era-pill').length,
            worldFit: (() => {
              const r = document.getElementById('canvas-world').getBoundingClientRect();
              const xs = new Set([...document.querySelectorAll('.tech-node')].map(el => el.style.left));
              return { left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width), vw: window.innerWidth, cols: xs.size };
            })(),
          };
        """)
        print("mobile:", m, flush=True)
        check("手机端无横向溢出", m["overflow"][0] <= m["overflow"][1] + 1, str(m["overflow"]))
        check("手机端科技树完整放下 3 列", m["worldFit"]["cols"] == 3 and m["worldFit"]["left"] >= 0 and m["worldFit"]["right"] <= m["worldFit"]["vw"] + 1, str(m["worldFit"]))
        wd.shot(shots / "mobile_01_tree.png")

        # 手机时间点击可探索卡片 -> 猜谜
        wd.exec("document.getElementById('tab-timeline').click(); return 1;")
        time.sleep(0.7)
        wd.shot(shots / "mobile_02_timeline.png")
        quiz = wd.exec("""
          const card = document.querySelector('.tl-card.tl-avail');
          const t = window.TECH_DATA.techs.find(x => x.id === card.dataset.id);
          card.click();
          return {id: t.id, name: t.name, answer: t.quiz.answer};
        """)
        time.sleep(0.5)
        q = wd.exec("return {open: document.getElementById('bottom-sheet').classList.contains('open'), title: document.getElementById('sh-title').textContent, opts: document.querySelectorAll('.quiz-opt-btn').length};")
        check("手机端可打开猜谜", q["open"] and q["opts"] == 4, str(q))
        wd.shot(shots / "mobile_03_quiz.png")
        wd.exec(f"document.getElementById('qopt-{quiz['answer']}').click(); return 1;")
        time.sleep(1.3)
        det = wd.exec("return {title: document.getElementById('sh-title').textContent, progress: document.getElementById('progress-text').textContent};")
        check("手机端答对进入详情", det["title"] == quiz["name"] and det["progress"] == "4/2655", str(det))
        wd.shot(shots / "mobile_04_detail.png")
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
