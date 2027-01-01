/* =========================================
   历史科技树 · 少年探索手账
   数据来自 historicaltechtree.com（2655 项科技 / 4922 条关联）
   ========================================= */
(function () {
  'use strict';

  const TREE_DEFS = [
    { id: 'core', label: '核心100', emoji: '🌱', title: '历史科技树 · 核心100',
      desc: '从完整版精选 100 个核心科技', global: 'TECH_DATA_CORE', file: 'data-core.js', storageKey: 'kids_history_tech_tree_core_v1' },
    { id: 'civ2', label: '文明2', emoji: '🏛️', title: '文明2 · 科技树',
      desc: '《文明2》89 项经典科技', global: 'TECH_DATA_CIV2', file: 'data-civ2.js', storageKey: 'kids_history_tech_tree_civ2_v1' },
    { id: 'full', label: '完整版', emoji: '📚', title: '历史科技树 · 完整版',
      desc: '2655 项完整科技史', global: 'TECH_DATA', file: 'data.js', storageKey: 'kids_history_tech_tree_v1' },
  ];
  const SELECTED_TREE_KEY = 'kids_history_tech_tree_selected_v2';
  const TYPE_GLYPH = {
    'Prerequisite': '🔗', 'Component': '🧩', 'Improvement': '⬆️', 'Inspiration': '✨',
    'Byproduct': '♻️', 'Induced demand': '📈', 'Response': '↩️', 'Obsolescence': '🪦',
    'Speculative': '❓', 'Concurrent development': '⏩', 'Independently invented': '🌍',
    'Alternate design': '🔀'
  };

  // 当前选中的科技树数据（切换树时整体替换）
  let currentTreeId = 'core';
  let DATA, META, TECHS, TOTAL, NODE_W, NODE_H, WORLD_W, WORLD_H;
  let ERAS, ERA_BY_ID, CATS, LINK_TYPES, DEP_FLAG, DEP_TYPE_IDXS;
  let BY_ID, INCOMING, OUTGOING, DEP_IN, DEP_OUT, LINKS, DEP_LINKS, LINK_NOTES_RAW;
  let INITIAL_IDS, ALL_IDS, STORAGE_KEY;
  let nodeEls = [], edgeEls = [];
  let edgesByNode = [];
  let highlightedNodes = new Set();
  let highlightedEdges = new Set();
  let switchSeq = 0;
  const dataLoadPromises = new Map();

  function ensureTreeData(treeId) {
    const def = TREE_DEFS.find(d => d.id === treeId);
    if (!def) return Promise.reject(new Error(`未知科技树：${treeId}`));
    if (window[def.global]) return Promise.resolve();
    if (dataLoadPromises.has(def.id)) return dataLoadPromises.get(def.id);

    const verMap = window.__ASSET_VER__ || {};
    const ver = verMap[def.file];
    const src = ver ? `${def.file}?v=${encodeURIComponent(ver)}` : def.file;
    const p = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = src;
      s.async = true;
      s.onload = () => {
        if (window[def.global]) resolve();
        else reject(new Error(`数据脚本已加载但缺少 ${def.global}`));
      };
      s.onerror = () => {
        dataLoadPromises.delete(def.id);
        reject(new Error(`加载 ${def.file} 失败`));
      };
      document.head.appendChild(s);
    });
    dataLoadPromises.set(def.id, p);
    return p;
  }

  function loadTreeData(treeId) {
    const def = TREE_DEFS.find(d => d.id === treeId) || TREE_DEFS[0];
    const raw = window[def.global];
    if (!raw) throw new Error(`缺少科技树数据：${def.global}`);
    DATA = raw;
    META = DATA.meta;
    TECHS = DATA.techs;
    TOTAL = TECHS.length;
    NODE_W = META.nodeW; NODE_H = META.nodeH;
    WORLD_W = META.worldW; WORLD_H = META.worldH;
    ERAS = DATA.eras;
    ERA_BY_ID = Object.fromEntries(ERAS.map(e => [e.id, e]));
    CATS = Object.fromEntries(DATA.categories.map(c => [c.id, c]));
    LINK_TYPES = DATA.linkTypes;
    DEP_FLAG = LINK_TYPES.map(t => !!t.dep);
    DEP_TYPE_IDXS = DATA.depTypeIndices;
    BY_ID = new Map();
    TECHS.forEach(t => BY_ID.set(t.id, t));

    INCOMING = TECHS.map(() => []);
    OUTGOING = TECHS.map(() => []);
    DEP_IN = TECHS.map(() => []);
    DEP_OUT = TECHS.map(() => []);
    LINKS = DATA.links.map(([s, t, c], i) => {
      const l = { s, t, c, i };
      INCOMING[t].push(l);
      OUTGOING[s].push(l);
      if (DEP_FLAG[c]) { DEP_IN[t].push(s); DEP_OUT[s].push(t); }
      return l;
    });
    DEP_LINKS = LINKS.filter(l => DEP_FLAG[l.c]);
    edgesByNode = TECHS.map(() => []);
    DEP_LINKS.forEach((l, i) => {
      edgesByNode[l.s].push(i);
      edgesByNode[l.t].push(i);
    });
    LINK_NOTES_RAW = DATA.linkNotesRaw || {};
    INITIAL_IDS = META.initialUnlocked.map(i => TECHS[i].id);
    ALL_IDS = new Set(TECHS.map(t => t.id));
    STORAGE_KEY = def.storageKey;
    nodeEls = new Array(TECHS.length);
    edgeEls = new Array(DEP_LINKS.length);
    highlightedNodes = new Set();
    highlightedEdges = new Set();
    activeEraPill = null;

    // 搜索文本（每棵树只算一次）
    TECHS.forEach(t => {
      t._search = [
        t.name || '', t.nameEn || '', t.subtitle || '', t.subtitleZh || '', t.yearLabel || '', t.yearShort || '',
        (t.fields || []).join(' '), (t.inventors || []).join(' '), (t.orgs || []).join(' '),
        (t.unlockLines || []).join(' '), (CATS[t.category] || {}).name || ''
      ].join(' ').toLowerCase();
    });
  }

  function initTreeSwitcher() {
    const box = document.getElementById('tree-switcher');
    box.innerHTML = TREE_DEFS.map(d =>
      `<button class="tree-tab" role="tab" data-tree="${d.id}" title="${esc(d.desc)}" onclick="switchTree('${d.id}')">` +
      `<span class="tree-emoji">${d.emoji}</span>${esc(d.label)}</button>`
    ).join('');
  }

  function updateTreeSwitcher() {
    document.querySelectorAll('.tree-tab').forEach(btn => {
      const active = btn.dataset.tree === currentTreeId;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
  }

  async function switchTree(treeId, force) {
    const def = TREE_DEFS.find(d => d.id === treeId);
    if (!def) return;
    if (!force && treeId === currentTreeId) return;

    const seq = ++switchSeq;
    const needLoad = !window[def.global];
    if (needLoad) showToast(`⏳ 正在加载「${def.label}」数据…`);

    try {
      await ensureTreeData(def.id);
    } catch (e) {
      if (seq === switchSeq) showToast(`❌ 「${def.label}」数据加载失败，请刷新重试`);
      return;
    }
    if (seq !== switchSeq) return;

    // 关闭旧树的弹窗/抽屉状态
    stopSpeech();
    clearTimeout(quizTimer);
    clearTimeout(searchTimer);
    closeParentVerify();
    closeImgLightbox();
    document.getElementById('sheet-backdrop').classList.remove('show');
    document.getElementById('bottom-sheet').classList.remove('open');
    document.getElementById('reset-modal').classList.remove('show');
    sheetMode = null;
    currentSheetTech = null;
    selectedNodeId = null;
    focusedAvailId = null;
    isParentPreview = false;
    document.getElementById('btn-eye').classList.remove('active-eye');
    document.getElementById('preview-banner').classList.remove('show');

    currentTreeId = def.id;
    try { localStorage.setItem(SELECTED_TREE_KEY, def.id); } catch (e) { /* 忽略 */ }
    loadTreeData(def.id);
    loadProgress();
    updateTreeSwitcher();
    document.title = def.title;

    tlFilter = 'all';
    tlAvailOnly = false;
    tlQuery = '';
    const search = document.getElementById('tl-search');
    if (search) {
      search.value = '';
      search.placeholder = META.hasRealYears === false
        ? '🔍 搜索科技名称、类别、层级…'
        : '🔍 搜索科技名称、年份、发明家…';
    }
    document.getElementById('tl-avail-toggle').classList.remove('active');

    initTexts();
    initCanvasSize();
    initEraJump();
    initTimelineFilters();
    renderEraZones();
    buildEdges();
    buildNodes();
    updateTreeAvailability();
    if (currentView === 'timeline') {
      renderTimeline();
      needCameraReset = true;
    } else {
      resetCamera();
      needCameraReset = false;
    }
  }

  /* =========================================
     状态
     ========================================= */
  let savedUnlocked = new Set();
  let isParentPreview = false;
  let needCameraReset = false;
  let selectedNodeId = null;
  let currentView = 'tree';
  let tlFilter = 'all';
  let tlAvailOnly = false;
  let tlQuery = '';
  let focusedAvailId = null;
  let lastFocusedAvailEl = null;
  let currentSheetTech = null;
  let sheetMode = null;       // 'detail' | 'quiz' | 'nearby'
  let quizTimer = null;
  let searchTimer = null;
  let verifyQuestion = null;
  let verifyAttempts = 0;
  let verifyTurn = 0;
  let activeEraPill = null;

  let cam = { x: 0, y: 0, scale: 0.72 };
  let dragState = { active: false, startX: 0, startY: 0, moved: false };
  let pinchState = { active: false, startDist: 0, startScale: 1, lastMidX: 0, lastMidY: 0 };
  let unlockAudioCtx = null;
  let milestoneTimer = null;

  /* =========================================
     工具函数
     ========================================= */
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function byId(id) { return BY_ID.get(id); }

  function getActiveUnlocked() {
    return isParentPreview ? ALL_IDS : savedUnlocked;
  }

  function loadProgress() {
    savedUnlocked = new Set(INITIAL_IDS);
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      const arr = Array.isArray(parsed) ? parsed : (parsed && Array.isArray(parsed.unlocked) ? parsed.unlocked : null);
      if (!arr) return;
      const next = new Set(INITIAL_IDS);
      arr.forEach(id => { if (BY_ID.has(id)) next.add(id); });
      savedUnlocked = next;
    } catch (e) { /* 忽略损坏的本地进度 */ }
  }

  function saveProgress() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ v: 1, unlocked: [...savedUnlocked] }));
    } catch (e) { /* 空间不足时忽略 */ }
  }

  function stateOf(tech, unlocked) {
    if (unlocked.has(tech.id)) return 'unlocked';
    const deps = DEP_IN[tech.idx];
    for (let i = 0; i < deps.length; i++) {
      if (!unlocked.has(TECHS[deps[i]].id)) return 'locked';
    }
    return 'available';
  }

  function isAvailable(tech, unlocked) {
    return stateOf(tech, unlocked) === 'available';
  }

  function missingDeps(tech, unlocked) {
    let n = 0;
    DEP_IN[tech.idx].forEach(p => { if (!unlocked.has(TECHS[p].id)) n++; });
    return n;
  }

  function catOf(tech) { return CATS[tech.category] || { name: '', color: '#706559', emoji: '✨' }; }

  function iconNameHtml(tech) {
    if (tech.iconImg) {
      return `<img class="inline-icon" src="${esc(tech.iconImg)}" alt="">${esc(tech.name)}`;
    }
    return `${esc(tech.icon)} ${esc(tech.name)}`;
  }

  function formatGap(y1, y2) {
    const diff = Math.abs(y2 - y1);
    if (diff >= 1000000) return `间隔约 ${(diff / 10000).toFixed(0)} 万年`;
    if (diff >= 10000) return `间隔约 ${(diff / 10000).toFixed(1)} 万年`;
    if (diff >= 1000) return `间隔约 ${diff.toLocaleString()} 年`;
    if (diff <= 30) return `⚡ 仅隔 ${diff} 年`;
    return `间隔 ${diff} 年`;
  }

  function formatOne(x) { return Number(x).toLocaleString('en-US'); }

  /* =========================================
     渲染：进度、时代分区、科技树
     ========================================= */
  function updateProgress() {
    const unlocked = getActiveUnlocked();
    const el = document.getElementById('progress-text');
    el.textContent = `${unlocked.size}/${TOTAL}`;
    const pill = document.getElementById('progress-pill');
    if (pill) pill.title = `已解锁 ${unlocked.size} / ${TOTAL} 项科技（${(unlocked.size / TOTAL * 100).toFixed(1)}%）`;
  }

  function renderEraZones() {
    const layer = document.getElementById('era-zones-layer');
    layer.innerHTML = '';
    ERAS.forEach(era => {
      const z = document.createElement('div');
      z.className = 'era-zone';
      z.style.top = era.y + 'px';
      z.style.height = era.h + 'px';
      z.style.background = era.bg + '70';
      z.innerHTML = `<div class="era-zone-label" style="color:${era.color}">${esc(era.name)}<span class="era-zone-range">${esc(era.range)} · ${era.count} 项</span></div>`;
      layer.appendChild(z);
    });
  }

  function initCanvasSize() {
    const world = document.getElementById('canvas-world');
    world.style.width = WORLD_W + 'px';
    world.style.height = WORLD_H + 'px';
    const svg = document.getElementById('edges-svg');
    svg.setAttribute('width', WORLD_W);
    svg.setAttribute('height', WORLD_H);
    svg.setAttribute('viewBox', `0 0 ${WORLD_W} ${WORLD_H}`);
  }

  function edgePath(l) {
    const a = TECHS[l.s], b = TECHS[l.t];
    const ax = a.x + NODE_W / 2, bx = b.x + NODE_W / 2;
    const ayMid = a.y + NODE_H / 2, byMid = b.y + NODE_H / 2;
    if (Math.abs(b.y - a.y) < 10) {
      // 同年/同一行：从侧面连
      if (b.x >= a.x) {
        const x1 = a.x + NODE_W, x2 = b.x, midX = (x1 + x2) / 2;
        return `M ${x1} ${ayMid} C ${midX} ${ayMid}, ${midX} ${byMid}, ${x2} ${byMid}`;
      }
      const x1 = a.x, x2 = b.x + NODE_W, midX = (x1 + x2) / 2;
      return `M ${x1} ${ayMid} C ${midX} ${ayMid}, ${midX} ${byMid}, ${x2} ${byMid}`;
    }
    if (b.y > a.y) {
      const y1 = a.y + NODE_H, y2 = b.y, midY = (y1 + y2) / 2;
      return `M ${ax} ${y1} C ${ax} ${midY}, ${bx} ${midY}, ${bx} ${y2}`;
    }
    const y1 = a.y, y2 = b.y + NODE_H, midY = (y1 + y2) / 2;
    return `M ${ax} ${y1} C ${ax} ${midY}, ${bx} ${midY}, ${bx} ${y2}`;
  }

  function buildEdges() {
    const svg = document.getElementById('edges-svg');
    svg.innerHTML = '';
    DEP_LINKS.forEach((l, i) => {
      const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      p.setAttribute('d', edgePath(l));
      p.setAttribute('class', 'edge-path');
      svg.appendChild(p);
      edgeEls[i] = p;
      p._unlocked = false;
    });
  }

  function nodeInnerHtml(tech, state, active) {
    const cat = catOf(tech);
    const era = ERA_BY_ID[tech.era];
    if (state === 'unlocked') {
      const iconHtml = tech.iconImg
        ? `<img class="node-icon-img" src="${esc(tech.iconImg)}" alt="">`
        : esc(tech.icon);
      return `
        <div class="node-top">
          <div class="node-icon${tech.iconImg ? ' has-img' : ''}" style="${tech.iconImg ? '' : `background:${cat.color}1F;color:${cat.color}`}">${iconHtml}</div>
          <div class="node-meta">
            <div class="node-name">${esc(tech.name)}</div>
            <div class="node-sub">${esc(tech.yearShort)}</div>
          </div>
        </div>`;
    }
    if (state === 'available') {
      const deps = DEP_IN[tech.idx].map(p => TECHS[p].name);
      let clue;
      if (deps.length === 0) clue = `一场从零开始的「${cat.name}」探索`;
      else if (deps.length <= 2) clue = `由「${deps.join(' + ')}」引发`;
      else clue = `由「${deps.slice(0, 2).join(' + ')}」等 ${deps.length} 项引发`;
      return `
        <span class="avail-badge">✨ 可探索</span>
        <div class="node-top">
          <div class="node-icon" style="background:#FFF0CC;color:#B57210">❓</div>
          <div class="node-meta">
            <div class="node-name">未知发明</div>
            <div class="node-sub">${esc(era.name)}</div>
          </div>
        </div>
        <div class="node-clue">${esc(clue)}</div>`;
    }
    const miss = missingDeps(tech, active);
    return `
      <div class="node-top">
        <div class="node-icon" style="background:#EAE3D2;color:#8C8070">🔒</div>
        <div class="node-meta">
          <div class="node-name">???</div>
          <div class="node-sub">还差 ${miss} 项前置</div>
        </div>
      </div>`;
  }

  function buildNodes() {
    const layer = document.getElementById('nodes-layer');
    layer.innerHTML = '';
    const frag = document.createDocumentFragment();
    TECHS.forEach(tech => {
      const el = document.createElement('div');
      el.className = 'tech-node';
      el.dataset.id = tech.id;
      el.style.left = tech.x + 'px';
      el.style.top = tech.y + 'px';
      el._state = null;
      el._missing = null;
      frag.appendChild(el);
      nodeEls[tech.idx] = el;
    });
    layer.appendChild(frag);
  }

  function initNodesDelegation() {
    document.getElementById('nodes-layer').addEventListener('click', e => {
      const el = e.target.closest('.tech-node');
      if (!el) return;
      e.stopPropagation();
      if (dragState.moved) return;
      handleTechClick(BY_ID.get(el.dataset.id));
    });
  }

  function getLineage(id) {
    const anc = new Set(), desc = new Set();
    if (!id) return { anc, desc };
    const t0 = BY_ID.get(id);
    if (!t0) return { anc, desc };
    const walkAnc = curr => {
      DEP_IN[curr].forEach(p => { if (!anc.has(p)) { anc.add(p); walkAnc(p); } });
    };
    const walkDesc = curr => {
      DEP_OUT[curr].forEach(n => { if (!desc.has(n)) { desc.add(n); walkDesc(n); } });
    };
    walkAnc(t0.idx);
    walkDesc(t0.idx);
    return { anc, desc };
  }

  function applySelectionClasses() {
    const world = document.getElementById('canvas-world');
    // 清理上一次高亮的节点与边（O(1) 级别，只触碰几十个元素）
    highlightedNodes.forEach(idx => {
      const el = nodeEls[idx];
      if (el) el.classList.remove('selected', 'hl-anc', 'hl-desc');
    });
    highlightedNodes.clear();

    highlightedEdges.forEach(edgeIdx => {
      const p = edgeEls[edgeIdx];
      if (p) p.classList.remove('hl-anc', 'hl-desc');
    });
    highlightedEdges.clear();

    const selTech = selectedNodeId ? BY_ID.get(selectedNodeId) : null;
    if (!selTech) {
      if (world) world.classList.remove('has-selection');
      return;
    }

    const selIdx = selTech.idx;
    const { anc, desc } = getLineage(selectedNodeId);
    // 2655 项的大图里，「石器」这类元老有上千个后代：只高亮直接邻居，避免整屏变色
    if (anc.size + desc.size > 60) {
      anc.clear();
      desc.clear();
      DEP_IN[selIdx].forEach(p => anc.add(p));
      DEP_OUT[selIdx].forEach(n => desc.add(n));
    }

    if (world) world.classList.add('has-selection');
    const selEl = nodeEls[selIdx];
    if (selEl) {
      selEl.classList.add('selected');
      highlightedNodes.add(selIdx);
    }
    anc.forEach(idx => {
      const el = nodeEls[idx];
      if (el) { el.classList.add('hl-anc'); highlightedNodes.add(idx); }
    });
    desc.forEach(idx => {
      const el = nodeEls[idx];
      if (el) { el.classList.add('hl-desc'); highlightedNodes.add(idx); }
    });

    const candidateEdges = new Set();
    const collectEdges = idx => {
      const list = edgesByNode[idx];
      if (!list) return;
      for (let i = 0; i < list.length; i++) candidateEdges.add(list[i]);
    };
    collectEdges(selIdx);
    anc.forEach(collectEdges);
    desc.forEach(collectEdges);

    candidateEdges.forEach(edgeIdx => {
      const l = DEP_LINKS[edgeIdx];
      const p = edgeEls[edgeIdx];
      if (!l || !p) return;
      const isAnc = (l.t === selIdx || anc.has(l.t)) && anc.has(l.s);
      const isDesc = (l.s === selIdx || desc.has(l.s)) && desc.has(l.t);
      if (isAnc) {
        p.classList.add('hl-anc');
        highlightedEdges.add(edgeIdx);
      } else if (isDesc) {
        p.classList.add('hl-desc');
        highlightedEdges.add(edgeIdx);
      }
    });
  }

  function syncFocusPulse() {
    if (lastFocusedAvailEl) {
      lastFocusedAvailEl.classList.remove('focus-pulse');
      lastFocusedAvailEl = null;
    }
    if (!focusedAvailId) return;
    const t = BY_ID.get(focusedAvailId);
    const el = t ? nodeEls[t.idx] : null;
    if (el && el._state === 'available') {
      el.classList.add('focus-pulse');
      lastFocusedAvailEl = el;
    }
  }

  function syncNodeElement(tech, active) {
    const el = nodeEls[tech.idx];
    if (!el) return null;
    const state = stateOf(tech, active);
    const miss = state === 'locked' ? missingDeps(tech, active) : 0;
    if (el._state !== state || el._missing !== miss) {
      el.innerHTML = nodeInnerHtml(tech, state, active);
      el._state = state;
      el._missing = miss;
      el.style.borderColor = state === 'unlocked' ? ERA_BY_ID[tech.era].color : '';
      el.classList.toggle('locked', state === 'locked');
      el.classList.toggle('available', state === 'available');
    }
    const shouldPulse = state === 'available' && focusedAvailId === tech.id;
    el.classList.toggle('focus-pulse', shouldPulse);
    if (shouldPulse) lastFocusedAvailEl = el;
    el.title = state === 'unlocked' ? `${tech.name}（${tech.yearLabel}）` : '';
    if (focusedAvailId === tech.id && state !== 'available') {
      focusedAvailId = null;
      if (lastFocusedAvailEl === el) lastFocusedAvailEl = null;
    }
    return state;
  }

  function updateTreeAvailabilityFor(techIdx) {
    const active = getActiveUnlocked();
    updateProgress();
    const touchedNodes = new Set([techIdx]);
    (DEP_OUT[techIdx] || []).forEach(n => touchedNodes.add(n));
    touchedNodes.forEach(idx => {
      if (TECHS[idx]) syncNodeElement(TECHS[idx], active);
    });
    const touchedEdges = edgesByNode[techIdx] || [];
    for (let i = 0; i < touchedEdges.length; i++) {
      const edgeIdx = touchedEdges[i];
      const l = DEP_LINKS[edgeIdx];
      const p = edgeEls[edgeIdx];
      if (!l || !p) continue;
      const unlocked = active.has(TECHS[l.s].id) && active.has(TECHS[l.t].id);
      if (p._unlocked !== unlocked) {
        p._unlocked = unlocked;
        p.classList.toggle('unlocked', unlocked);
      }
    }
    applySelectionClasses();
  }

  function updateTreeAvailability() {
    const active = getActiveUnlocked();
    updateProgress();
    DEP_LINKS.forEach((l, i) => {
      const p = edgeEls[i];
      if (!p) return;
      const unlocked = active.has(TECHS[l.s].id) && active.has(TECHS[l.t].id);
      p._unlocked = unlocked;
      p.classList.toggle('unlocked', unlocked);
    });
    TECHS.forEach(tech => syncNodeElement(tech, active));
    applySelectionClasses();
  }

  /* =========================================
     时间轴视图
     ========================================= */
  function initTimelineFilters() {
    const box = document.getElementById('tl-filters');
    let html = `<button class="filter-pill active" data-filter="all" onclick="setTimelineFilter('all')">全部 (${TOTAL})</button>`;
    ERAS.forEach(era => {
      html += `<button class="filter-pill" data-filter="${era.id}" onclick="setTimelineFilter('${era.id}')">${esc(era.short)} (${era.count})</button>`;
    });
    box.innerHTML = html;
  }

  function setTimelineFilter(filter) {
    tlFilter = filter;
    document.querySelectorAll('#tl-filters .filter-pill').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.filter === filter);
    });
    renderTimeline();
  }

  function toggleAvailOnly() {
    tlAvailOnly = !tlAvailOnly;
    const btn = document.getElementById('tl-avail-toggle');
    btn.classList.toggle('active', tlAvailOnly);
    renderTimeline();
  }

  function onSearchInput() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      tlQuery = document.getElementById('tl-search').value.trim().toLowerCase();
      renderTimeline();
    }, 180);
  }

  function chipLabel(tech, active) {
    if (active.has(tech.id)) return `${tech.icon} ${tech.name}`;
    if (isAvailable(tech, active)) return '❓ 未知发明（可探索）';
    return '🔒 ???';
  }

  function renderTimeline() {
    const listEl = document.getElementById('tl-list');
    const noteEl = document.getElementById('tl-result-note');
    const active = getActiveUnlocked();
    const tokens = tlQuery ? tlQuery.split(/\s+/).filter(Boolean) : [];

    const filtered = [];
    for (let i = 0; i < TECHS.length; i++) {
      const t = TECHS[i];
      if (tlFilter !== 'all' && t.era !== tlFilter) continue;
      if (tlAvailOnly && stateOf(t, active) !== 'available') continue;
      if (tokens.length && !tokens.every(tok => t._search.includes(tok))) continue;
      filtered.push(t);
    }

    if (filtered.length === 0) {
      noteEl.textContent = '没有找到匹配的科技';
      listEl.innerHTML = `<div class="tl-empty">🔍 没有找到匹配的科技<br>换个关键词，或点上面的「全部」看看。</div>`;
      return;
    }
    const filtering = tlFilter !== 'all' || tlAvailOnly || tokens.length > 0;
    const orderHint = META.hasRealYears === false ? '按科技层级从低到高排列' : '按时间从远到近排列';
    noteEl.textContent = filtering
      ? `找到 ${formatOne(filtered.length)} 项科技（共 ${formatOne(TOTAL)} 项）`
      : `共 ${formatOne(TOTAL)} 项科技 · ${orderHint} · 橙色卡片可以答题解锁`;

    const html = [];
    for (let i = 0; i < filtered.length; i++) {
      const t = filtered[i];
      if (i > 0 && META.timelineGaps !== false) {
        const prev = filtered[i - 1];
        const diff = t.year - prev.year;
        if (diff >= 10) {
          const gapText = formatGap(prev.year, t.year);
          html.push(`<div class="tl-gap"><span class="tl-gap-tag ${diff <= 30 ? 'fast' : ''}">${esc(gapText)}</span></div>`);
        }
      }
      const era = ERA_BY_ID[t.era];
      const st = stateOf(t, active);
      const cardCls = st === 'unlocked' ? '' : (st === 'available' ? 'tl-avail' : 'tl-locked');
      let titleHtml, descHtml;
      if (st === 'unlocked') {
        titleHtml = iconNameHtml(t);
        descHtml = esc(t.impact || t.def || '');
      } else if (st === 'available') {
        titleHtml = `❓ 未知发明 <span style="font-size:11px; color:#B57210;">(点击答题解锁)</span>`;
        const deps = DEP_IN[t.idx].map(p => TECHS[p].name);
        descHtml = deps.length ? `由「${esc(deps.slice(0, 3).join(' + '))}${deps.length > 3 ? ' 等' : ''}」引发` : `一场从零开始的「${esc(catOf(t).name)}」探索`;
      } else {
        titleHtml = '🔒 ???';
        descHtml = '需先在科技树解锁前置科技';
      }
      html.push(`
        <div class="tl-card ${cardCls}" data-id="${t.id}">
          <div class="tl-year-col">
            <div class="tl-year-text">${esc(t.yearShort)}</div>
            <span class="tl-era-dot" style="background:${era.bg}; color:${era.color}">${esc(era.short)}</span>
          </div>
          <div class="tl-body">
            <div class="tl-title">${titleHtml}</div>
            <div class="tl-desc">${descHtml}</div>
          </div>
          <button class="tl-nearby-btn" data-nearby="${t.id}">${META.hasRealYears === false ? '相邻科技' : '相近年份'}</button>
        </div>`);
    }
    listEl.innerHTML = html.join('');
    const scroll = document.getElementById('tl-scroll');
    if (scroll) scroll.scrollTop = 0;
  }

  function initTimelineDelegation() {
    document.getElementById('tl-list').addEventListener('click', e => {
      const nb = e.target.closest('.tl-nearby-btn');
      if (nb) { e.stopPropagation(); openNearbySheet(nb.dataset.nearby); return; }
      const card = e.target.closest('.tl-card');
      if (card) handleTechClick(BY_ID.get(card.dataset.id));
    });
  }

  /* =========================================
     交互：点击节点、猜谜解锁、相近年份
     ========================================= */
  function handleTechClick(tech) {
    if (!tech) return;
    const active = getActiveUnlocked();
    const st = stateOf(tech, active);
    if (st === 'unlocked') {
      selectedNodeId = tech.id;
      applySelectionClasses(active);
      openDetailSheet(tech);
    } else if (st === 'available') {
      openQuizSheet(tech);
    } else {
      showToast(`🔒 迷雾笼罩！还需先解锁 ${missingDeps(tech, active)} 项前置科技`);
    }
  }

  function relChipHtml(other, active, typeCode, soft, isNewAvail) {
    const st = stateOf(other, active);
    const label = st === 'unlocked'
      ? iconNameHtml(other)
      : (st === 'available' ? '❓ 未知发明（可探索）' : '🔒 ???');
    const glyph = TYPE_GLYPH[LINK_TYPES[typeCode].id] || '🔗';
    const prefix = soft ? `${glyph} ${esc(LINK_TYPES[typeCode].name)}：` : `${glyph} `;
    const newBadge = isNewAvail && st === 'available' ? '<span class="new-tag">✨ 新解锁</span>' : '';
    return `<button class="rel-chip${soft ? ' soft' : ''}${newBadge ? ' newly-available' : ''}" onclick="handleTechClick(byId('${other.id}'))">${prefix}${label}${newBadge}</button>`;
  }

  function setSheetEmoji(icon, bg) {
    const el = document.getElementById('sh-icon');
    el.classList.remove('has-img');
    el.textContent = icon;
    el.style.background = bg;
  }

  function setSheetTechIcon(tech, bg) {
    const el = document.getElementById('sh-icon');
    if (tech.iconImg) {
      el.classList.add('has-img');
      el.innerHTML = `<img class="sheet-icon-img" src="${esc(tech.iconImg)}" alt="">`;
      el.style.background = 'transparent';
    } else {
      el.classList.remove('has-img');
      el.textContent = tech.icon;
      el.style.background = bg;
    }
  }

  // 底部抽屉：已解锁科技详情
  function openDetailSheet(tech, newlyAvailIds) {
    stopSpeech();
    clearTimeout(quizTimer);
    sheetMode = 'detail';
    currentSheetTech = tech;
    const era = ERA_BY_ID[tech.era];
    const cat = catOf(tech);
    const active = getActiveUnlocked();
    const newSet = newlyAvailIds instanceof Set ? newlyAvailIds : null;

    setSheetTechIcon(tech, era.bg);
    document.getElementById('sh-title').textContent = tech.name;
    const subParts = [tech.yearLabel];
    if (!tech.yearLabel.includes(era.name)) subParts.push(era.name);
    if (cat.name) subParts.push(cat.name);
    document.getElementById('sh-sub').textContent = subParts.join(' · ');

    const depInLinks = INCOMING[tech.idx].filter(l => DEP_FLAG[l.c]);
    const depOutLinks = OUTGOING[tech.idx].filter(l => DEP_FLAG[l.c]);
    const softLinks = INCOMING[tech.idx].filter(l => !DEP_FLAG[l.c])
      .concat(OUTGOING[tech.idx].filter(l => !DEP_FLAG[l.c]));

    let preHtml;
    if (depInLinks.length === 0) {
      preHtml = '<span class="muted-note">人类文明的最初起点 🌟</span>';
    } else {
      preHtml = depInLinks.map(l => relChipHtml(TECHS[l.s], active, l.c, false, false)).join('');
    }
    let nextHtml;
    if (depOutLinks.length === 0) {
      nextHtml = '<span class="muted-note">通向未来的无限可能 🚀</span>';
    } else {
      nextHtml = depOutLinks.map(l => {
        const child = TECHS[l.t];
        return relChipHtml(child, active, l.c, false, !!(newSet && newSet.has(child.id)));
      }).join('');
    }
    let otherHtml = '';
    if (softLinks.length) {
      // 去重（同一对节点可能有多种关系，全部保留关系类型）
      otherHtml = `
        <div class="rel-label">其他关联：</div>
        <div class="rel-row">${softLinks.map(l => {
          const otherIdx = l.t === tech.idx ? l.s : l.t;
          return relChipHtml(TECHS[otherIdx], active, l.c, true, false);
        }).join('')}</div>`;
    }

    // 探索档案
    const facts = [];
    facts.push(['年代', tech.yearLabel || '']);
    if (tech.typeZh) facts.push(['类型', tech.typeZh]);
    const fieldStr = (tech.fields || []).join('、') + (tech.subfields && tech.subfields.length ? `（${tech.subfields.join('、')}）` : '');
    if (fieldStr) facts.push(['领域', fieldStr]);
    if (tech.nameEn) {
      facts.push(['英文名', tech.nameEn + (tech.subtitle ? ` · ${tech.subtitle}` : '') + (tech.subtitleZh && tech.subtitleZh !== tech.subtitle ? `（${tech.subtitleZh}）` : '')]);
    }
    if (tech.location) facts.push(['地点', tech.location]);
    if (tech.inventors && tech.inventors.length) facts.push(['发明人 / 发现者', tech.inventors.join('、')]);
    if (tech.orgs && tech.orgs.length) facts.push(['机构', tech.orgs.join('、')]);
    if (tech.recognition && tech.recognition.length) {
      facts.push(['荣誉', tech.recognition.map(r => r.year ? `${r.name}（${r.year}）` : r.name).join('；')]);
    }
    if (tech.naturalOrigin) facts.push(['自然来源', tech.naturalOrigin]);

    const archiveHtml = `<div class="archive-grid">${facts.map(([k, v], i) => {
      const full = String(v).length > 22 || i === 0 ? ' full' : '';
      return `<div class="archive-item${full}"><span class="k">${esc(k)}</span><span class="v">${esc(v)}</span></div>`;
    }).join('')}</div>`;

    const notes = [];
    if (tech.dateNote) notes.push(`<div class="archive-note"><b>📅 年代小注</b>${esc(tech.dateNote)}</div>`);
    if (tech.detailNote) notes.push(`<div class="archive-note"><b>📝 补充说明</b>${esc(tech.detailNote)}</div>`);
    const wikiHtml = tech.wiki
      ? `<a class="wiki-link" href="${esc(tech.wiki)}" target="_blank" rel="noopener">${esc(tech.wikiLabel || '🌐 去维基百科看更多（英文）→')}</a>`
      : '';

    // 原始英文资料（折叠展示，保证网站/文明百科上的备注信息不丢）
    const isCiv2 = META.treeId === 'civ2';
    const rawBlocks = [];
    if (tech.rawDate) rawBlocks.push(`<div class="raw-block"><b>dateDetails</b>${esc(tech.rawDate)}</div>`);
    if (tech.rawDetail) rawBlocks.push(`<div class="raw-block"><b>${isCiv2 ? 'Civilopedia（英文原文）' : 'details'}</b>${esc(tech.rawDetail)}</div>`);
    const relNotes = [];
    INCOMING[tech.idx].concat(OUTGOING[tech.idx]).forEach(l => {
      const note = LINK_NOTES_RAW[`${l.s}|${l.t}|${l.c}`];
      if (note) {
        const a = TECHS[l.s], b = TECHS[l.t];
        relNotes.push(`<div class="raw-block"><b>${esc(a.nameEn)} → ${esc(b.nameEn)}（${esc(LINK_TYPES[l.c].name)}）</b>${esc(note)}</div>`);
      }
    });
    const rawDetails = (rawBlocks.length || relNotes.length)
      ? `<details class="raw-details"><summary>${isCiv2 ? '📚 原始资料（英文，来自文明百科）' : '📚 原始资料（英文，来自科技树网站）'}</summary>${rawBlocks.join('')}${relNotes.join('')}</details>`
      : '';
    const catIconHtml = tech.categoryIconImg
      ? `<div class="archive-cat-icon"><img src="${esc(tech.categoryIconImg)}" alt=""><span>文明2 原版分类图标</span></div>`
      : '';

    const heroHtml = tech.img
      ? `<img class="detail-img${isCiv2 ? ' civ2-art' : ''}" src="${esc(tech.img)}" alt="${esc(tech.name)}" loading="lazy" onclick="openImgLightbox(this.getAttribute('src'), this.getAttribute('alt'))" onerror="this.style.display='none'">`
      : (tech.iconImg ? `<div class="detail-icon-hero"><img src="${esc(tech.iconImg)}" alt="${esc(tech.name)}"></div>` : '');
    const storyBoxes = [];
    storyBoxes.push(`<div class="story-box def-box"><h4>💡 一句话看懂</h4><p>${esc(tech.def)}</p></div>`);
    if (tech.trouble) storyBoxes.push(`<div class="story-box"><h4>😫 以前多麻烦</h4><p>${esc(tech.trouble)}</p></div>`);
    if (tech.spark) storyBoxes.push(`<div class="story-box"><h4>${esc(tech.sparkTitle || '💡 灵光一现')}</h4><p>${esc(tech.spark)}</p></div>`);
    const impactPara = tech.impact ? `<p>${esc(tech.impact)}</p>` : '';
    storyBoxes.push(`
      <div class="story-box">
        <h4>${esc(tech.impactTitle || '🌍 改变了什么')}</h4>
        ${impactPara}
        <div class="rel-label">前置科技：</div>
        <div class="rel-row">${preHtml}</div>
        <div class="rel-label">催生了什么：</div>
        <div class="rel-row">${nextHtml}</div>
        ${otherHtml}
      </div>`);
    const unlockHtml = (tech.unlockLines && tech.unlockLines.length)
      ? `<div class="story-box"><h4>🎁 在文明2里解锁</h4>${tech.unlockLines.map(l => `<div class="unlock-line">${esc(l)}</div>`).join('')}</div>`
      : '';
    const nearbyLabel = META.hasRealYears === false
      ? '⏳ 查看与它相邻的科技'
      : `⏳ 查看「${esc(tech.yearShort)}」前后相近年份的科技`;

    const speechHintHtml = isIOSDevice() ? '<span class="speech-hint">请取消静音</span>' : '';
    document.getElementById('sh-body').innerHTML = `
      <button class="speech-btn" id="btn-speech" onclick="toggleSpeech()">
        <span class="speech-label">🔊 朗读这段科技故事</span>${speechHintHtml}
      </button>
      ${heroHtml}
      ${storyBoxes.join('')}
      ${unlockHtml}
      <div class="story-box">
        <h4>🗂️ 探索档案</h4>
        ${archiveHtml}
        ${catIconHtml}
        ${notes.join('')}
        ${wikiHtml}
        ${rawDetails}
      </div>
      <button class="rel-chip wide locate-btn" onclick="locateTechInTree('${tech.id}')">
        🌳 在科技树中查看
      </button>
      <button class="rel-chip wide" onclick="openNearbySheet('${tech.id}')">
        ${nearbyLabel}
      </button>
    `;
    openSheet();
    const body = document.getElementById('sh-body');
    if (body) body.scrollTop = 0;
  }

  // 底部抽屉：猜谜解锁
  function openQuizSheet(tech) {
    stopSpeech();
    clearTimeout(quizTimer);
    sheetMode = 'quiz';
    currentSheetTech = tech;
    const era = ERA_BY_ID[tech.era];
    const deps = DEP_IN[tech.idx].map(p => TECHS[p].name);
    const preNames = deps.length ? `由「${deps.slice(0, 2).join(' + ')}${deps.length > 2 ? ' 等' : ''}」引发` : '一场从零开始的探索';

    setSheetEmoji('❓', '#FFF0CC');
    document.getElementById('sh-title').textContent = '未知发明挑战';
    document.getElementById('sh-sub').textContent = `${era.name} · ${preNames}`;

    const optsHtml = tech.quiz.options.map((idx, i) => {
      const t = TECHS[idx];
      return `<button class="quiz-opt-btn" id="qopt-${i}" onclick="submitQuiz('${tech.id}', ${i})">${['A', 'B', 'C', 'D'][i]}. ${esc(t.name)}</button>`;
    }).join('');

    document.getElementById('sh-body').innerHTML = `
      <div class="quiz-clue-box">📜 <strong>历史线索：</strong><br>${esc(tech.quiz.clue)}</div>
      <div class="quiz-opts">${optsHtml}</div>
      <div class="quiz-hint" id="quiz-hint"></div>
    `;
    openSheet();
    const body = document.getElementById('sh-body');
    if (body) body.scrollTop = 0;
  }

  function submitQuiz(techId, idx) {
    const tech = BY_ID.get(techId);
    if (!tech || sheetMode !== 'quiz' || !currentSheetTech || currentSheetTech.id !== techId) return;
    const btn = document.getElementById('qopt-' + idx);
    const hintEl = document.getElementById('quiz-hint');
    if (!btn || !hintEl) return;

    if (idx === tech.quiz.answer) {
      btn.classList.add('correct');
      document.querySelectorAll('.quiz-opt-btn').forEach(b => { b.disabled = true; });
      hintEl.style.color = '#2A8553';
      hintEl.textContent = `🎉 猜对啦！这项伟大发明正是「${tech.icon} ${tech.name}」！`;

      // 记录解锁前子科技的锁定状态，用于标出「✨ 新解锁」
      const prevAvail = new Set();
      (DEP_OUT[tech.idx] || []).forEach(ci => {
        if (stateOf(TECHS[ci], savedUnlocked) === 'available') prevAvail.add(TECHS[ci].id);
      });

      const wasUnlocked = savedUnlocked.has(techId);
      if (!wasUnlocked) {
        savedUnlocked.add(techId);
        saveProgress();
      }
      const newlyAvailIds = new Set();
      (DEP_OUT[tech.idx] || []).forEach(ci => {
        const child = TECHS[ci];
        if (!prevAvail.has(child.id) && stateOf(child, savedUnlocked) === 'available') {
          newlyAvailIds.add(child.id);
        }
      });

      focusedAvailId = null;
      selectedNodeId = techId;
      playUnlockSound();
      launchConfetti();
      updateTreeAvailabilityFor(tech.idx);
      if (currentView === 'timeline') renderTimeline();

      // 阶段成就感（非家长预览）
      if (!wasUnlocked && !isParentPreview) {
        if (savedUnlocked.size === TOTAL) {
          const def = TREE_DEFS.find(d => d.id === currentTreeId) || TREE_DEFS[0];
          showMilestone(`🏆 太了不起了！你已解锁「${def.label}」全部 ${TOTAL} 项科技！`);
        } else {
          const era = ERA_BY_ID[tech.era];
          const eraAllUnlocked = TECHS.every(t => t.era !== tech.era || savedUnlocked.has(t.id));
          if (era && eraAllUnlocked) {
            showMilestone(`🏅 时代成就达成！「${era.name}」全部 ${era.count} 项科技已解锁！`);
          }
        }
      }

      clearTimeout(quizTimer);
      quizTimer = setTimeout(() => {
        if (sheetMode === 'quiz' && currentSheetTech && currentSheetTech.id === techId) {
          openDetailSheet(tech, newlyAvailIds);
        }
      }, 900);
    } else {
      btn.classList.add('wrong');
      hintEl.style.color = '#C94A4A';
      const cat = catOf(tech);
      hintEl.textContent = `💡 小提示：${tech.quizHint || `它属于「${cat.name}」领域，出现在${tech.yearLabel}左右。`}`;
      setTimeout(() => btn.classList.remove('wrong'), 380);
    }
  }

  function openNearbySheet(techId) {
    stopSpeech();
    clearTimeout(quizTimer);
    const target = BY_ID.get(techId);
    if (!target) return;
    sheetMode = 'nearby';
    currentSheetTech = target;
    const active = getActiveUnlocked();
    const targetUnlocked = active.has(target.id);

    // 找年份最接近的 5 项（含自身）
    const nearest = [];
    for (let i = 0; i < TECHS.length; i++) {
      const t = TECHS[i];
      if (t.id === target.id) continue;
      const d = Math.abs(t.year - target.year);
      if (nearest.length < 4) { nearest.push([d, i]); nearest.sort((a, b) => a[0] - b[0] || a[1] - b[1]); }
      else if (d < nearest[nearest.length - 1][0]) { nearest[nearest.length - 1] = [d, i]; nearest.sort((a, b) => a[0] - b[0] || a[1] - b[1]); }
    }
    const nearby = [target, ...nearest.map(([, i]) => TECHS[i])].sort((a, b) => a.year - b.year || a.idx - b.idx);

    setSheetEmoji('⏳', '#EAF0FA');
    const noYears = META.hasRealYears === false;
    document.getElementById('sh-title').textContent = noYears ? '相邻科技对照' : '相近年份科技对照';
    document.getElementById('sh-sub').textContent = noYears
      ? `围绕「${targetUnlocked ? target.name : target.yearLabel}」的相邻科技`
      : `围绕 ${target.yearShort} 的人类发明`;

    const era = ERA_BY_ID[target.era];
    const eraIdx = id => ERAS.findIndex(e => e.id === id);
    const itemsHtml = nearby.map(t => {
      const st = stateOf(t, active);
      const nameHtml = st === 'unlocked'
        ? iconNameHtml(t)
        : (st === 'available' ? '❓ 未知发明（可探索）' : '🔒 ???');
      const diff = t.year - target.year;
      let diffLabel;
      if (diff === 0) {
        diffLabel = '当前节点';
      } else if (noYears && typeof t.tier === 'number' && typeof target.tier === 'number') {
        const de = eraIdx(t.era) - eraIdx(target.era);
        if (de !== 0) diffLabel = de > 0 ? `晚 ${de} 个时代` : `早 ${-de} 个时代`;
        else {
          const dt = t.tier - target.tier;
          diffLabel = dt === 0 ? '同层' : (dt > 0 ? `晚 ${dt} 层` : `早 ${-dt} 层`);
        }
      } else {
        const plainGap = formatGap(0, diff).replace('间隔约 ', '').replace('间隔 ', '').replace('⚡ ', '');
        diffLabel = diff > 0 ? `晚 ${plainGap}` : `早 ${plainGap}`;
      }
      return `
        <div class="nearby-item ${t.id === target.id ? 'current' : ''}" onclick="handleTechClick(byId('${t.id}'))">
          <div>
            <div style="font-size:14px; font-weight:800;">${nameHtml}</div>
            <div style="font-size:11.5px; color:var(--text-muted); margin-top:2px;">${esc(t.yearLabel)}</div>
          </div>
          <span style="font-size:11px; font-weight:800; color:var(--text-muted); background:#fff; padding:3px 8px; border-radius:99px; border:1px solid var(--border-soft); white-space:nowrap;">${esc(diffLabel)}</span>
        </div>`;
    }).join('');

    document.getElementById('sh-body').innerHTML = `
      <div class="story-box" style="background:#FFF9EB; border-color:#F0D290;">
        <h4>🌍 它诞生的时代</h4>
        <p>${esc(era.name)}（${esc(era.range)}）：${esc(era.desc)}</p>
        <p style="margin-top:6px;">${targetUnlocked ? esc(target.def) : '解锁该科技后，就能看到它的详细介绍啦！'}</p>
      </div>
      <div style="display:flex; flex-direction:column; gap:9px;">${itemsHtml}</div>
    `;
    openSheet();
  }

  function locateTechInTree(techId) {
    const tech = BY_ID.get(techId);
    if (!tech) return;
    closeSheet();
    if (currentView !== 'tree') switchView('tree');
    selectedNodeId = tech.id;
    focusedAvailId = null;
    centerCameraOn(tech.x + NODE_W / 2, tech.y + NODE_H / 2, 0.9);
    applySelectionClasses();
  }

  function openImgLightbox(src, caption) {
    if (!src) return;
    const box = document.getElementById('img-lightbox');
    const img = document.getElementById('lightbox-img');
    const cap = document.getElementById('lightbox-caption');
    if (!box || !img) return;
    img.src = src;
    img.alt = caption || '';
    if (cap) cap.textContent = caption || '';
    box.classList.add('show');
  }

  function closeImgLightbox() {
    const box = document.getElementById('img-lightbox');
    if (!box) return;
    box.classList.remove('show');
  }

  function onLightboxBackdropClick(e) {
    if (e.target && e.target.id === 'img-lightbox') closeImgLightbox();
  }

  function showMilestone(msg) {
    const el = document.getElementById('milestone-banner');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(milestoneTimer);
    milestoneTimer = setTimeout(() => el.classList.remove('show'), 4200);
  }

  function openSheet() {
    document.getElementById('sheet-backdrop').classList.add('show');
    document.getElementById('bottom-sheet').classList.add('open');
  }

  function closeSheet() {
    stopSpeech();
    clearTimeout(quizTimer);
    document.getElementById('sheet-backdrop').classList.remove('show');
    document.getElementById('bottom-sheet').classList.remove('open');
    sheetMode = null;
    currentSheetTech = null;
    if (selectedNodeId) {
      selectedNodeId = null;
      applySelectionClasses(getActiveUnlocked());
    }
  }

  /* =========================================
     语音朗读、视图切换、家长预览、重置
     ========================================= */
  let isSpeaking = false;
  let speechToken = 0;
  let speechChunks = [];
  let speechIndex = 0;
  let speechTimer = null;
  let cachedVoices = [];
  const liveUtterances = new Set();
  let speechUnlockEl = null;
  let speechAudioCtx = null;
  // 100ms 静音 WAV（8kHz 8-bit mono）：用 <audio> 把 iOS WKWebView 的音频会话切到 playback 通道
  const SILENT_WAV_DATA_URI = 'data:audio/wav;base64,UklGRkQDAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YSADAACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA==';

  function isIOSDevice() {
    try {
      const p = navigator.platform || '';
      if (/iP(hone|ad|od)/.test(p)) return true;
      return p === 'MacIntel' && navigator.maxTouchPoints > 1;
    } catch (e) { return false; }
  }

  // 静音拨片根因：iOS 上 speechSynthesis 走 ambient 通道，静音开关会把它静音；
  // Safari 有 navigator.audioSession 可以切 playback，但 iOS Chrome/WKWebView 没有该 API。
  // 在点击手势里同步播放一段静音 <audio> + 唤醒 AudioContext，把页面音频会话切到 playback 通道。
  function unlockIOSAudio() {
    try {
      if (navigator.audioSession && 'type' in navigator.audioSession) navigator.audioSession.type = 'playback';
    } catch (e) { /* 忽略 */ }
    if (!isIOSDevice()) return;
    try {
      if (!speechUnlockEl) {
        const el = document.createElement('audio');
        el.setAttribute('data-speech-unlock', '1');
        el.setAttribute('aria-hidden', 'true');
        el.setAttribute('playsinline', '');
        el.setAttribute('webkit-playsinline', '');
        el.preload = 'auto';
        el.loop = true;
        el.volume = 0.01; // 样本本身是静音，保留非零音量避免被当成 muted 走 ambient
        el.src = SILENT_WAV_DATA_URI;
        el.style.display = 'none';
        document.body.appendChild(el);
        speechUnlockEl = el;
      }
      const p = speechUnlockEl.play();
      if (p && typeof p.catch === 'function') p.catch(() => {});
    } catch (e) { /* 忽略 */ }
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) {
        if (!speechAudioCtx || speechAudioCtx.state === 'closed') speechAudioCtx = new AC();
        if (speechAudioCtx.state === 'suspended') {
          const p = speechAudioCtx.resume();
          if (p && typeof p.catch === 'function') p.catch(() => {});
        }
      }
    } catch (e) { /* 忽略 */ }
  }

  function pauseSpeechUnlock() {
    try {
      if (speechUnlockEl && !speechUnlockEl.paused) speechUnlockEl.pause();
    } catch (e) { /* 忽略 */ }
  }

  function speechText(t) {
    let text = `${t.name}，${t.yearLabel}。${t.def} `;
    if (t.trouble) text += `以前多麻烦：${t.trouble} `;
    if (t.spark) {
      const title = (t.sparkTitle || '灵光一现').replace(/^[^\u4e00-\u9fa5A-Za-z0-9]+/, '').trim();
      text += `${title}：${t.spark} `;
    }
    if (t.impact) {
      const title = (t.impactTitle || '改变了什么').replace(/^[^\u4e00-\u9fa5A-Za-z0-9]+/, '').trim();
      text += `${title}：${t.impact}`;
    }
    return text.trim();
  }

  // iOS Safari/Firefox 对长句朗读容易中途静音：拆成不超过 60 字的短句逐条朗读
  function splitSpeechText(text) {
    const sentences = String(text || '').match(/[^。！？!?；;\n]+[。！？!?；;]?/g) || [];
    const chunks = [];
    let cur = '';
    for (const raw of sentences) {
      const s = raw.trim();
      if (!s) continue;
      if ((cur + s).length <= 60) {
        cur += s;
      } else {
        if (cur) chunks.push(cur);
        if (s.length <= 60) {
          cur = s;
        } else {
          for (let i = 0; i < s.length; i += 50) chunks.push(s.slice(i, i + 50));
          cur = '';
        }
      }
    }
    if (cur) chunks.push(cur);
    return chunks.filter(Boolean);
  }

  function refreshSpeechVoices() {
    try {
      const list = window.speechSynthesis && window.speechSynthesis.getVoices
        ? window.speechSynthesis.getVoices() : [];
      if (list && list.length) cachedVoices = Array.from(list);
    } catch (e) { /* 忽略 */ }
  }

  // 只同步读取已缓存/已有的声音，绝不 await 或等 voiceschanged——否则会错过用户点击手势
  function pickChineseVoice() {
    try {
      if (!cachedVoices.length) refreshSpeechVoices();
      const voices = cachedVoices;
      if (!voices || !voices.length) return null;
      const norm = v => String(v.lang || '').toLowerCase().replace('_', '-');
      const zhCN = voices.find(v => /^zh-(cn|hans)/.test(norm(v)));
      const zh = voices.find(v => /^zh/.test(norm(v)) || /chinese|中文|普通话|普通話/i.test(v.name || ''));
      return zhCN || zh || null;
    } catch (e) { return null; }
  }

  function updateSpeechButton(speaking) {
    const btn = document.getElementById('btn-speech');
    if (!btn) return;
    btn.classList.toggle('speaking', !!speaking);
    const label = btn.querySelector('.speech-label');
    const text = speaking ? '⏹️ 停止朗读' : '🔊 朗读这段科技故事';
    if (label) label.textContent = text;
    else btn.textContent = text;
  }

  function toggleSpeech() {
    const synth = window.speechSynthesis;
    if (!synth || typeof window.SpeechSynthesisUtterance !== 'function') {
      showToast('当前浏览器不支持语音朗读');
      return;
    }
    if (isSpeaking) { stopSpeech(); return; }
    if (!currentSheetTech) return;

    // iOS 静音开关可能让 WebSpeech 静音：同步把手势内的音频会话切到 playback
    unlockIOSAudio();

    refreshSpeechVoices();
    // 页面切后台后 iOS 可能把引擎留在 paused，先同步恢复
    if (synth.paused) { try { synth.resume(); } catch (e) { /* 忽略 */ } }
    // 关键：空闲时不要 cancel（iOS WebKit 会因此让紧接着的 speak 静音）
    if (synth.speaking || synth.pending) { try { synth.cancel(); } catch (e) { /* 忽略 */ } }

    speechChunks = splitSpeechText(speechText(currentSheetTech));
    if (!speechChunks.length) return;
    speechIndex = 0;
    const token = ++speechToken;
    isSpeaking = true;
    updateSpeechButton(true);
    // 第一句必须在用户点击的同步调用栈里 speak()，不能放进 await / setTimeout
    speakSpeechChunk(token);
  }

  function speakSpeechChunk(token) {
    const synth = window.speechSynthesis;
    if (token !== speechToken || !isSpeaking) return;
    if (speechIndex >= speechChunks.length) { finishSpeech(token); return; }
    const chunk = speechChunks[speechIndex];
    let utter;
    try {
      utter = new window.SpeechSynthesisUtterance(chunk);
    } catch (e) {
      finishSpeech(token, true);
      return;
    }
    utter.lang = 'zh-CN';
    utter.rate = 0.95;
    utter.pitch = 1;
    utter.volume = 1;
    const voice = pickChineseVoice();
    if (voice) {
      try { utter.voice = voice; if (voice.lang) utter.lang = voice.lang; } catch (e) { /* 忽略 */ }
    }
    let started = false;
    const advance = (ok) => {
      if (token !== speechToken) return;
      clearTimeout(speechTimer);
      liveUtterances.delete(utter);
      if (!ok) { finishSpeech(token, true); return; }
      speechIndex++;
      speakSpeechChunk(token);
    };
    utter.onstart = () => {
      if (token !== speechToken) return;
      started = true;
      clearTimeout(speechTimer);
    };
    utter.onend = () => advance(true);
    utter.onerror = (ev) => {
      if (token !== speechToken) return;
      advance(false);
    };
    liveUtterances.add(utter);
    clearTimeout(speechTimer);
    // 看门狗：3 秒内没有 onstart 说明系统语音没真正开始，恢复按钮并给排查提示
    speechTimer = setTimeout(() => {
      if (token !== speechToken || started) return;
      stopSpeech();
      showToast('未能开始朗读：请检查手机静音键/音量，并确认系统已启用中文语音');
    }, 3000);
    try { synth.speak(utter); } catch (e) { advance(false); }
  }

  function finishSpeech(token, failed) {
    if (token !== speechToken) return;
    speechToken++;
    clearTimeout(speechTimer);
    isSpeaking = false;
    speechChunks = [];
    speechIndex = 0;
    liveUtterances.clear();
    pauseSpeechUnlock();
    updateSpeechButton(false);
    if (failed) showToast('朗读出错，请稍后再试');
  }

  function stopSpeech() {
    clearTimeout(speechTimer);
    speechToken++;
    const wasActive = isSpeaking || liveUtterances.size > 0;
    isSpeaking = false;
    speechChunks = [];
    speechIndex = 0;
    liveUtterances.clear();
    pauseSpeechUnlock();
    const synth = window.speechSynthesis;
    // 关键：只在确实有朗读在进行时才 cancel；空闲时 cancel 会毒化 iOS 的下一次 speak
    if (synth && (wasActive || synth.speaking || synth.pending)) {
      try {
        synth.cancel();
        if (synth.paused) synth.resume();
      } catch (e) { /* 忽略 */ }
    }
    updateSpeechButton(false);
  }

  // 预先缓存一次声音列表（不阻塞点击）
  try {
    if (window.speechSynthesis) {
      refreshSpeechVoices();
      if (window.speechSynthesis.addEventListener) {
        window.speechSynthesis.addEventListener('voiceschanged', refreshSpeechVoices);
      }
    }
  } catch (e) { /* 忽略 */ }

  function switchView(view) {
    currentView = view;
    document.getElementById('tab-tree').classList.toggle('active', view === 'tree');
    document.getElementById('tab-timeline').classList.toggle('active', view === 'timeline');
    document.getElementById('tree-view').style.display = view === 'tree' ? 'block' : 'none';
    document.getElementById('timeline-view').style.display = view === 'timeline' ? 'flex' : 'none';
    if (view === 'timeline') renderTimeline();
    else if (needCameraReset) { needCameraReset = false; resetCamera(); }
    else { applyCamera(); }
  }

  /* =========================================
     家长验证：答对一道成人计算题后才能进入预览
     ========================================= */
  const VERIFY_PRICES = [500, 600, 700, 800, 900, 1000, 1200];
  const VERIFY_DISCOUNTS = [
    { zh: '七', pct: 70 }, { zh: '七五', pct: 75 }, { zh: '八', pct: 80 },
    { zh: '八五', pct: 85 }, { zh: '九', pct: 90 }
  ];
  const VERIFY_CUTS = [20, 30, 40, 50];
  const VERIFY_RATES = [
    { dir: '降价', pct: 20, ans: 25 }, { dir: '降价', pct: 50, ans: 100 },
    { dir: '涨价', pct: 25, ans: 20 }, { dir: '涨价', pct: 100, ans: 50 }
  ];

  function pickRandom(arr) {
    return arr[Math.floor(Math.random() * arr.length)];
  }

  function makeVerifyQuestion() {
    // 两种题型轮流出题（折后满减 / 涨跌回本）；答错 3 次换题时会切到另一类
    const useDiscount = verifyTurn % 2 === 0;
    verifyTurn++;
    if (useDiscount) {
      const price = pickRandom(VERIFY_PRICES);
      const d = pickRandom(VERIFY_DISCOUNTS);
      const cut = pickRandom(VERIFY_CUTS);
      const answer = price * d.pct / 100 - cut;
      return {
        kind: 'discount', unit: '元', answer,
        text: `一件商品原价 ${price} 元，先打${d.zh}折，折后满 300 元再减 ${cut} 元。实际要付多少元？`
      };
    }
    const r = pickRandom(VERIFY_RATES);
    if (r.dir === '降价') {
      return {
        kind: 'rate', unit: '%', answer: r.ans,
        text: `某件商品先降价 ${r.pct}%，现在要再涨价百分之多少才能回到原价？`
      };
    }
    return {
      kind: 'rate', unit: '%', answer: r.ans,
      text: `某件商品先涨价 ${r.pct}%，现在要降价百分之多少才能回到原价？`
    };
  }

  function showVerifyQuestion() {
    document.getElementById('verify-question').textContent = verifyQuestion.text;
    document.getElementById('verify-unit').textContent = verifyQuestion.unit;
  }

  function openParentVerify() {
    verifyAttempts = 0;
    verifyQuestion = makeVerifyQuestion();
    showVerifyQuestion();
    document.getElementById('verify-answer').value = '';
    document.getElementById('verify-error').textContent = '';
    document.getElementById('parent-verify-modal').classList.add('show');
    setTimeout(() => {
      const modal = document.getElementById('parent-verify-modal');
      const input = document.getElementById('verify-answer');
      if (modal && modal.classList.contains('show') && input) {
        try { input.focus(); } catch (e) { /* 忽略 */ }
      }
    }, 60);
  }

  function closeParentVerify() {
    document.getElementById('parent-verify-modal').classList.remove('show');
    verifyQuestion = null;
    verifyAttempts = 0;
    const input = document.getElementById('verify-answer');
    if (input) input.value = '';
    const errorEl = document.getElementById('verify-error');
    if (errorEl) errorEl.textContent = '';
  }

  function shakeVerifyCard() {
    const card = document.getElementById('verify-card');
    if (!card) return;
    card.classList.remove('shake');
    void card.offsetWidth; // 重置动画
    card.classList.add('shake');
    setTimeout(() => card.classList.remove('shake'), 380);
  }

  function submitParentVerify(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (!verifyQuestion) return;
    const input = document.getElementById('verify-answer');
    const errorEl = document.getElementById('verify-error');
    const raw = (input.value || '').trim();
    if (!raw) {
      errorEl.textContent = '请先填写答案';
      shakeVerifyCard();
      input.focus();
      return;
    }
    // 兼容全角数字、千分位、以及随手输入的“元”“%”符号
    const cleaned = raw
      .replace(/[０-９]/g, ch => String.fromCharCode(ch.charCodeAt(0) - 0xFEE0))
      .replace(/．/g, '.')
      .replace(/[,，\s元%％]/g, '');
    const num = Number(cleaned);
    if (!cleaned || !Number.isFinite(num)) {
      errorEl.textContent = '请填写数字答案';
      shakeVerifyCard();
      input.focus();
      return;
    }
    if (Math.abs(num - verifyQuestion.answer) < 1e-9) {
      closeParentVerify();
      setParentPreview(true);
      showToast('👀 验证通过，已进入家长预览');
      return;
    }
    verifyAttempts++;
    if (verifyAttempts >= 3) {
      verifyAttempts = 0;
      verifyQuestion = makeVerifyQuestion();
      showVerifyQuestion();
      errorEl.textContent = '答案不对，已换一题，再算一次';
    } else {
      errorEl.textContent = `答案不对，再算一次（还可试 ${3 - verifyAttempts} 次）`;
    }
    input.value = '';
    shakeVerifyCard();
    input.focus();
  }

  function setParentPreview(on) {
    isParentPreview = !!on;
    document.getElementById('btn-eye').classList.toggle('active-eye', isParentPreview);
    document.getElementById('preview-banner').classList.toggle('show', isParentPreview);
    focusedAvailId = null;
    updateTreeAvailability();
    if (currentView === 'timeline') renderTimeline();
  }

  function onParentPreviewClick() {
    if (isParentPreview) {
      // 退出预览不需要验证
      setParentPreview(false);
      return;
    }
    openParentVerify();
  }

  function openResetModal() { document.getElementById('reset-modal').classList.add('show'); }
  function closeResetModal() { document.getElementById('reset-modal').classList.remove('show'); }

  function confirmReset() {
    savedUnlocked = new Set(INITIAL_IDS);
    saveProgress();
    closeParentVerify();
    setParentPreview(false);
    closeResetModal();
    closeSheet();
    updateTreeAvailability();
    if (currentView === 'timeline') { renderTimeline(); needCameraReset = true; }
    else { resetCamera(); needCameraReset = false; }
    showToast('↺ 已重置，重新开启人类文明探索！');
  }

  /* =========================================
     相机：拖拽 + 捏合缩放 + 时代跳转 + 🎯
     ========================================= */
  function applyCamera() {
    const view = document.getElementById('tree-view');
    const vw = view.clientWidth, vh = view.clientHeight;
    const ww = WORLD_W * cam.scale, wh = WORLD_H * cam.scale;
    const pad = 12;
    if (ww <= vw) cam.x = (vw - ww) / 2;
    else cam.x = Math.min(pad, Math.max(vw - ww - pad, cam.x));
    if (wh <= vh) cam.y = (vh - wh) / 2;
    else cam.y = Math.min(44, Math.max(vh - wh - pad, cam.y));
    document.getElementById('canvas-world').style.transform =
      `translate3d(${cam.x}px, ${cam.y}px, 0) scale(${cam.scale})`;
    syncEraPill();
  }

  function syncEraPill() {
    const view = document.getElementById('tree-view');
    if (!view || currentView !== 'tree') return;
    const worldY = (view.clientHeight / 2 - cam.y) / cam.scale;
    let found = ERAS[0];
    for (const era of ERAS) {
      if (worldY >= era.y && worldY < era.y + era.h) { found = era; break; }
      if (worldY >= era.y) found = era;
    }
    if (activeEraPill !== found.id) {
      activeEraPill = found.id;
      document.querySelectorAll('.era-pill').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.era === found.id);
      });
    }
  }

  function zoomBy(delta) {
    const view = document.getElementById('tree-view');
    const cx = view.clientWidth / 2, cy = view.clientHeight / 2;
    const oldScale = cam.scale;
    const newScale = Math.min(1.5, Math.max(0.34, oldScale + delta));
    cam.x = cx - (cx - cam.x) * (newScale / oldScale);
    cam.y = cy - (cy - cam.y) * (newScale / oldScale);
    cam.scale = newScale;
    applyCamera();
  }

  function centerCameraOn(worldX, worldY, minScale) {
    const view = document.getElementById('tree-view');
    if (minScale && cam.scale < minScale) cam.scale = minScale;
    cam.x = view.clientWidth / 2 - worldX * cam.scale;
    cam.y = view.clientHeight / 2 - worldY * cam.scale;
    applyCamera();
  }

  function jumpToEra(eraId) {
    const era = ERA_BY_ID[eraId];
    if (!era) return;
    focusedAvailId = null;
    syncFocusPulse();
    // 手机上把科技树切到上方可见区
    centerCameraOn(WORLD_W / 2, era.y + 170);
    applySelectionClasses(getActiveUnlocked());
  }

  function initEraJump() {
    const box = document.getElementById('era-jump');
    box.innerHTML = ERAS.map(era =>
      `<button class="era-pill" data-era="${era.id}" onclick="jumpToEra('${era.id}')">${esc(era.name)}</button>`
    ).join('');
  }

  function focusNextAvailable() {
    const active = getActiveUnlocked();
    const candidates = [];
    for (let i = 0; i < TECHS.length; i++) {
      if (stateOf(TECHS[i], active) === 'available') candidates.push(TECHS[i]);
    }
    if (!candidates.length) {
      showToast(`🏆 太棒了！所有 ${TOTAL} 项科技已全部解锁！`);
      return;
    }
    let next = candidates[0];
    const curPos = candidates.findIndex(t => t.id === focusedAvailId);
    if (curPos >= 0) next = candidates[(curPos + 1) % candidates.length];
    focusedAvailId = next.id;
    if (currentView !== 'tree') switchView('tree');
    centerCameraOn(next.x + NODE_W / 2, next.y + NODE_H / 2, 0.7);
    syncFocusPulse();
    applySelectionClasses(active);
    showToast('🎯 已定位到下一项可探索的未知发明！');
  }

  function resetCamera() {
    const view = document.getElementById('tree-view');
    if (!view || !view.clientWidth) return;
    const vw = view.clientWidth;
    // 3 列布局只有 564px 宽：手机整屏放下；桌面适当放大，避免卡片太小
    cam.scale = vw < 500 ? 0.62 : (vw < 900 ? 0.92 : 1.1);
    if (vw < 600) cam.x = 10;
    else cam.x = vw / 2 - (WORLD_W / 2) * cam.scale;
    cam.y = 42;
    applyCamera();
  }

  function initGestures() {
    const view = document.getElementById('tree-view');

    view.addEventListener('mousedown', e => {
      if (e.target.closest('.fab-group, .era-jump')) return;
      if (e.button !== 0) return;
      dragState = { active: true, startX: e.clientX - cam.x, startY: e.clientY - cam.y, moved: false };
    });
    window.addEventListener('mousemove', e => {
      if (!dragState.active) return;
      const nx = e.clientX - dragState.startX;
      const ny = e.clientY - dragState.startY;
      if (Math.hypot(nx - cam.x, ny - cam.y) > 4) dragState.moved = true;
      cam.x = nx; cam.y = ny;
      applyCamera();
    });
    window.addEventListener('mouseup', () => { dragState.active = false; });
    // mouseup 后再过一拍才允许点击，避免拖拽结束时误触节点
    window.addEventListener('click', e => {
      if (dragState.moved && e.target.closest('.tech-node')) {
        e.stopPropagation();
        e.preventDefault();
        dragState.moved = false;
      }
    }, true);

    view.addEventListener('wheel', e => {
      e.preventDefault();
      zoomBy(e.deltaY < 0 ? 0.08 : -0.08);
    }, { passive: false });

    // 触摸：单指平移 + 双指捏合缩放
    view.addEventListener('touchstart', e => {
      if (e.target.closest('.fab-group, .era-jump')) return;
      if (e.touches.length === 1) {
        pinchState.active = false;
        dragState = {
          active: true,
          startX: e.touches[0].clientX - cam.x,
          startY: e.touches[0].clientY - cam.y,
          moved: false
        };
      } else if (e.touches.length === 2) {
        dragState.active = false;
        const rect = view.getBoundingClientRect();
        pinchState.active = true;
        pinchState.startDist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        pinchState.startScale = cam.scale;
        pinchState.lastMidX = (e.touches[0].clientX + e.touches[1].clientX) / 2 - rect.left;
        pinchState.lastMidY = (e.touches[0].clientY + e.touches[1].clientY) / 2 - rect.top;
      }
    }, { passive: true });

    view.addEventListener('touchmove', e => {
      if (e.touches.length === 1 && dragState.active) {
        const nx = e.touches[0].clientX - dragState.startX;
        const ny = e.touches[0].clientY - dragState.startY;
        if (Math.hypot(nx - cam.x, ny - cam.y) > 5) dragState.moved = true;
        cam.x = nx; cam.y = ny;
        applyCamera();
      } else if (e.touches.length === 2 && pinchState.active) {
        const rect = view.getBoundingClientRect();
        const dist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        const mx = (e.touches[0].clientX + e.touches[1].clientX) / 2 - rect.left;
        const my = (e.touches[0].clientY + e.touches[1].clientY) / 2 - rect.top;
        const oldScale = cam.scale;
        const ratio = dist / (pinchState.startDist || 1);
        const newScale = Math.min(1.5, Math.max(0.34, pinchState.startScale * ratio));
        cam.x = mx - (pinchState.lastMidX - cam.x) * (newScale / oldScale);
        cam.y = my - (pinchState.lastMidY - cam.y) * (newScale / oldScale);
        cam.scale = newScale;
        pinchState.lastMidX = mx;
        pinchState.lastMidY = my;
        applyCamera();
      }
    }, { passive: true });

    view.addEventListener('touchend', () => {
      dragState.active = false;
      pinchState.active = false;
    });
  }

  /* =========================================
     音效、粒子与 Toast
     ========================================= */
  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById('toast');
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2400);
  }

  function playUnlockSound() {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!unlockAudioCtx || unlockAudioCtx.state === 'closed') {
        unlockAudioCtx = new AC();
      }
      const ctx = unlockAudioCtx;
      if (ctx.state === 'suspended' && ctx.resume) ctx.resume().catch(() => {});
      const now = ctx.currentTime;
      [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => {
        const osc = ctx.createOscillator(), g = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.value = f;
        g.gain.setValueAtTime(0.11, now + i * 0.08);
        g.gain.exponentialRampToValueAtTime(0.001, now + i * 0.08 + 0.28);
        osc.connect(g); g.connect(ctx.destination);
        osc.start(now + i * 0.08);
        osc.stop(now + i * 0.08 + 0.3);
      });
    } catch (e) { /* 浏览器禁止自动播放时忽略 */ }
  }

  function launchConfetti() {
    const c = document.getElementById('confetti-canvas');
    const ctx = c.getContext('2d');
    c.width = window.innerWidth; c.height = window.innerHeight;
    const colors = ['#E59D2C', '#B84A39', '#3B5B92', '#1B8086', '#2A8553'];
    const parts = Array.from({ length: 55 }, () => ({
      x: c.width / 2, y: c.height * 0.55,
      vx: (Math.random() - 0.5) * 12, vy: (Math.random() - 0.85) * 13,
      s: Math.random() * 6 + 4, col: colors[Math.floor(Math.random() * colors.length)], life: 60
    }));
    let stopped = false;
    (function tick() {
      if (stopped) return;
      ctx.clearRect(0, 0, c.width, c.height);
      let alive = false;
      parts.forEach(p => {
        if (p.life > 0) {
          alive = true; p.x += p.vx; p.y += p.vy; p.vy += 0.35; p.life--;
          ctx.fillStyle = p.col; ctx.globalAlpha = p.life / 60;
          ctx.fillRect(p.x, p.y, p.s, p.s);
        }
      });
      if (alive) requestAnimationFrame(tick);
      else ctx.clearRect(0, 0, c.width, c.height);
    })();
    // 页面在后台时 rAF 会被节流：2.6 秒后无条件收尾清屏
    setTimeout(() => {
      stopped = true;
      ctx.clearRect(0, 0, c.width, c.height);
    }, 2600);
  }

  /* =========================================
     初始化
     ========================================= */
  function initTexts() {
    const def = TREE_DEFS.find(d => d.id === currentTreeId) || TREE_DEFS[0];
    const names = META.initialUnlocked.map(i => TECHS[i].name).join('、');
    document.getElementById('reset-desc').textContent =
      `将清空当前「${def.label}」科技树的解锁记录，回到起点（${names}）。`;
    document.getElementById('preview-banner').textContent =
      `👀 家长预览模式：已临时透视当前「${def.label}」全部 ${TOTAL} 项科技，点击右上角 👀 恢复孩子进度`;
  }

  function initKeyboardShortcuts() {
    window.addEventListener('keydown', e => {
      if (e.key === 'Escape') {
        const lb = document.getElementById('img-lightbox');
        if (lb && lb.classList.contains('show')) { closeImgLightbox(); return; }
        const vm = document.getElementById('parent-verify-modal');
        if (vm && vm.classList.contains('show')) { closeParentVerify(); return; }
        const rm = document.getElementById('reset-modal');
        if (rm && rm.classList.contains('show')) { closeResetModal(); return; }
        const sh = document.getElementById('bottom-sheet');
        if (sh && sh.classList.contains('open')) { closeSheet(); return; }
        return;
      }
      const tag = (document.activeElement && document.activeElement.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
      if (currentView !== 'tree') return;
      if (e.key === '+' || e.key === '=') {
        e.preventDefault();
        zoomBy(0.16);
      } else if (e.key === '-' || e.key === '_') {
        e.preventDefault();
        zoomBy(-0.16);
      }
    });
  }

  function boot() {
    initTreeSwitcher();
    initNodesDelegation();
    initTimelineDelegation();
    initGestures();
    initKeyboardShortcuts();
    let initialTree = 'core';
    try {
      const saved = localStorage.getItem(SELECTED_TREE_KEY);
      if (saved && TREE_DEFS.some(d => d.id === saved)) initialTree = saved;
    } catch (e) { /* 忽略 */ }
    switchTree(initialTree, true);
    window.addEventListener('resize', () => {
      if (currentView === 'tree') applyCamera();
    });
  }

  // 暴露给 HTML 内联事件
  Object.assign(window, {
    switchTree, switchView, onParentPreviewClick, openParentVerify, closeParentVerify, submitParentVerify,
    openResetModal, closeResetModal, confirmReset,
    zoomBy, focusNextAvailable, closeSheet, toggleSpeech, handleTechClick, byId,
    onSearchInput, toggleAvailOnly, setTimelineFilter, openNearbySheet, submitQuiz,
    jumpToEra, locateTechInTree, openImgLightbox, closeImgLightbox, onLightboxBackdropClick
  });

  window.addEventListener('load', boot);
})();
