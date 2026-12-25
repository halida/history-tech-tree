/* =========================================
   历史科技树 · 少年探索手账
   数据来自 historicaltechtree.com（2655 项科技 / 4922 条关联）
   ========================================= */
(function () {
  'use strict';

  const DATA = window.TECH_DATA;
  const META = DATA.meta;
  const TECHS = DATA.techs;
  const TOTAL = TECHS.length;
  const NODE_W = META.nodeW, NODE_H = META.nodeH;
  const WORLD_W = META.worldW, WORLD_H = META.worldH;

  const ERAS = DATA.eras;
  const ERA_BY_ID = Object.fromEntries(ERAS.map(e => [e.id, e]));
  const CATS = Object.fromEntries(DATA.categories.map(c => [c.id, c]));
  const LINK_TYPES = DATA.linkTypes;
  const DEP_FLAG = LINK_TYPES.map(t => !!t.dep);
  const DEP_TYPE_IDXS = DATA.depTypeIndices;
  const TYPE_GLYPH = {
    'Prerequisite': '🔗', 'Component': '🧩', 'Improvement': '⬆️', 'Inspiration': '✨',
    'Byproduct': '♻️', 'Induced demand': '📈', 'Response': '↩️', 'Obsolescence': '🪦',
    'Speculative': '❓', 'Concurrent development': '⏩', 'Independently invented': '🌍',
    'Alternate design': '🔀'
  };

  const BY_ID = new Map();
  TECHS.forEach(t => BY_ID.set(t.id, t));

  // 关系图（下标）
  const INCOMING = TECHS.map(() => []);
  const OUTGOING = TECHS.map(() => []);
  const DEP_IN = TECHS.map(() => []);
  const DEP_OUT = TECHS.map(() => []);
  const LINKS = DATA.links.map(([s, t, c], i) => {
    const l = { s, t, c, i };
    INCOMING[t].push(l);
    OUTGOING[s].push(l);
    if (DEP_FLAG[c]) { DEP_IN[t].push(s); DEP_OUT[s].push(t); }
    return l;
  });
  const DEP_LINKS = LINKS.filter(l => DEP_FLAG[l.c]);
  const LINK_NOTES_RAW = DATA.linkNotesRaw || {};

  const INITIAL_IDS = META.initialUnlocked.map(i => TECHS[i].id);
  const ALL_IDS = new Set(TECHS.map(t => t.id));
  const STORAGE_KEY = 'kids_history_tech_tree_v1';

  // 搜索文本（只算一次）
  TECHS.forEach(t => {
    t._search = [
      t.name, t.nameEn, t.subtitle, t.subtitleZh, t.yearLabel, t.yearShort,
      (t.fields || []).join(' '), (t.inventors || []).join(' '), (t.orgs || []).join(' '),
      (CATS[t.category] || {}).name || ''
    ].join(' ').toLowerCase();
  });

  /* =========================================
     状态
     ========================================= */
  let savedUnlocked = new Set(INITIAL_IDS);
  let isParentPreview = false;
  let selectedNodeId = null;
  let currentView = 'tree';
  let tlFilter = 'all';
  let tlAvailOnly = false;
  let tlQuery = '';
  let focusedAvailId = null;
  let currentSheetTech = null;
  let sheetMode = null;       // 'detail' | 'quiz' | 'nearby'
  let quizTimer = null;
  let searchTimer = null;
  let verifyQuestion = null;
  let verifyAttempts = 0;
  let verifyTurn = 0;

  let cam = { x: 0, y: 0, scale: 0.72 };
  let dragState = { active: false, startX: 0, startY: 0, moved: false };
  let pinchState = { active: false, startDist: 0, startScale: 1 };

  const nodeEls = new Array(TECHS.length);
  const edgeEls = new Array(DEP_LINKS.length);
  let activeEraPill = null;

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
      return `
        <div class="node-top">
          <div class="node-icon" style="background:${cat.color}1F;color:${cat.color}">${esc(tech.icon)}</div>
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
    TECHS.forEach(tech => {
      const el = document.createElement('div');
      el.className = 'tech-node';
      el.dataset.id = tech.id;
      el.style.left = tech.x + 'px';
      el.style.top = tech.y + 'px';
      el._state = null;
      el._missing = null;
      el.addEventListener('click', e => {
        e.stopPropagation();
        if (dragState.moved) return;
        handleTechClick(tech);
      });
      layer.appendChild(el);
      nodeEls[tech.idx] = el;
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

  function applySelectionClasses(active) {
    const selTech = selectedNodeId ? BY_ID.get(selectedNodeId) : null;
    const selIdx = selTech ? selTech.idx : -1;
    const { anc, desc } = selTech ? getLineage(selectedNodeId) : { anc: new Set(), desc: new Set() };
    // 2655 项的大图里，「石器」这类元老有上千个后代：只高亮直接邻居，避免整屏变色
    if (selTech && anc.size + desc.size > 60) {
      anc.clear();
      desc.clear();
      DEP_IN[selIdx].forEach(p => anc.add(p));
      DEP_OUT[selIdx].forEach(n => desc.add(n));
    }
    const hasSel = !!selTech;

    TECHS.forEach(tech => {
      const el = nodeEls[tech.idx];
      if (!el) return;
      let cls = 'tech-node';
      if (el._state === 'locked') cls += ' locked';
      else if (el._state === 'available') cls += ' available' + (focusedAvailId === tech.id ? ' focus-pulse' : '');
      if (hasSel) {
        if (tech.idx === selIdx) cls += ' selected';
        else if (anc.has(tech.idx)) cls += ' hl-anc';
        else if (desc.has(tech.idx)) cls += ' hl-desc';
        else cls += ' dimmed';
      }
      el.className = cls;
    });

    DEP_LINKS.forEach((l, i) => {
      const p = edgeEls[i];
      if (!p) return;
      let cls = 'edge-path';
      if (p._unlocked) cls += ' unlocked';
      if (hasSel) {
        const isAnc = (l.t === selIdx || anc.has(l.t)) && anc.has(l.s);
        const isDesc = (l.s === selIdx || desc.has(l.s)) && desc.has(l.t);
        if (isAnc) cls += ' hl-anc';
        else if (isDesc) cls += ' hl-desc';
        else cls += ' dimmed';
      }
      p.setAttribute('class', cls);
    });
  }

  function updateTreeAvailability() {
    const active = getActiveUnlocked();
    updateProgress();
    // 连线“两端都已解锁”状态
    DEP_LINKS.forEach((l, i) => {
      const p = edgeEls[i];
      if (p) p._unlocked = active.has(TECHS[l.s].id) && active.has(TECHS[l.t].id);
    });
    TECHS.forEach(tech => {
      const el = nodeEls[tech.idx];
      if (!el) return;
      const state = stateOf(tech, active);
      const miss = state === 'locked' ? missingDeps(tech, active) : 0;
      if (el._state !== state || el._missing !== miss) {
        el.innerHTML = nodeInnerHtml(tech, state, active);
        el._state = state;
        el._missing = miss;
        if (state === 'unlocked') {
          el.style.borderColor = ERA_BY_ID[tech.era].color;
        } else if (state === 'available') {
          el.style.borderColor = '';
        } else {
          el.style.borderColor = '';
        }
      }
      el.title = state === 'unlocked' ? `${tech.name}（${tech.yearLabel}）` : '';
      // 已聚焦的可探索项若已解锁，清除聚焦
      if (focusedAvailId === tech.id && state !== 'available') focusedAvailId = null;
    });
    applySelectionClasses(active);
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
    noteEl.textContent = filtering
      ? `找到 ${formatOne(filtered.length)} 项科技（共 ${formatOne(TOTAL)} 项）`
      : `共 ${formatOne(TOTAL)} 项科技 · 按时间从远到近排列 · 橙色卡片可以答题解锁`;

    const html = [];
    for (let i = 0; i < filtered.length; i++) {
      const t = filtered[i];
      if (i > 0) {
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
        titleHtml = `${esc(t.icon)} ${esc(t.name)}`;
        descHtml = esc(t.impact);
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
          <button class="tl-nearby-btn" data-nearby="${t.id}">相近年份</button>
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

  function relChipHtml(other, active, typeCode, soft) {
    const st = stateOf(other, active);
    const label = st === 'unlocked'
      ? `${other.icon} ${other.name}`
      : (st === 'available' ? '❓ 未知发明（可探索）' : '🔒 ???');
    const glyph = TYPE_GLYPH[LINK_TYPES[typeCode].id] || '🔗';
    const prefix = soft ? `${glyph} ${esc(LINK_TYPES[typeCode].name)}：` : `${glyph} `;
    return `<button class="rel-chip${soft ? ' soft' : ''}" onclick="handleTechClick(byId('${other.id}'))">${prefix}${esc(label)}</button>`;
  }

  // 底部抽屉：已解锁科技详情
  function openDetailSheet(tech) {
    stopSpeech();
    clearTimeout(quizTimer);
    sheetMode = 'detail';
    currentSheetTech = tech;
    const era = ERA_BY_ID[tech.era];
    const cat = catOf(tech);
    const active = getActiveUnlocked();

    document.getElementById('sh-icon').textContent = tech.icon;
    document.getElementById('sh-icon').style.background = era.bg;
    document.getElementById('sh-title').textContent = tech.name;
    document.getElementById('sh-sub').textContent = `${tech.yearLabel} · ${era.name} · ${cat.name}`;

    const depInLinks = INCOMING[tech.idx].filter(l => DEP_FLAG[l.c]);
    const depOutLinks = OUTGOING[tech.idx].filter(l => DEP_FLAG[l.c]);
    const softLinks = INCOMING[tech.idx].filter(l => !DEP_FLAG[l.c])
      .concat(OUTGOING[tech.idx].filter(l => !DEP_FLAG[l.c]));

    let preHtml;
    if (depInLinks.length === 0) {
      preHtml = '<span class="muted-note">人类文明的最初起点 🌟</span>';
    } else {
      preHtml = depInLinks.map(l => relChipHtml(TECHS[l.s], active, l.c, false)).join('');
    }
    let nextHtml;
    if (depOutLinks.length === 0) {
      nextHtml = '<span class="muted-note">通向未来的无限可能 🚀</span>';
    } else {
      nextHtml = depOutLinks.map(l => relChipHtml(TECHS[l.t], active, l.c, false)).join('');
    }
    let otherHtml = '';
    if (softLinks.length) {
      // 去重（同一对节点可能有多种关系，全部保留关系类型）
      otherHtml = `
        <div class="rel-label">其他关联：</div>
        <div class="rel-row">${softLinks.map(l => {
          const otherIdx = l.t === tech.idx ? l.s : l.t;
          return relChipHtml(TECHS[otherIdx], active, l.c, true);
        }).join('')}</div>`;
    }

    // 探索档案
    const facts = [];
    facts.push(['年代', tech.yearLabel]);
    facts.push(['类型', tech.typeZh]);
    facts.push(['领域', (tech.fields || []).join('、') + (tech.subfields && tech.subfields.length ? `（${tech.subfields.join('、')}）` : '')]);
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
    const wikiHtml = tech.wiki ? `<a class="wiki-link" href="${esc(tech.wiki)}" target="_blank" rel="noopener">🌐 去维基百科看更多（英文）→</a>` : '';

    // 原始英文资料（折叠展示，保证网站上的备注信息不丢）
    const rawBlocks = [];
    if (tech.rawDate) rawBlocks.push(`<div class="raw-block"><b>dateDetails</b>${esc(tech.rawDate)}</div>`);
    if (tech.rawDetail) rawBlocks.push(`<div class="raw-block"><b>details</b>${esc(tech.rawDetail)}</div>`);
    const relNotes = [];
    INCOMING[tech.idx].concat(OUTGOING[tech.idx]).forEach(l => {
      const note = LINK_NOTES_RAW[`${l.s}|${l.t}|${l.c}`];
      if (note) {
        const a = TECHS[l.s], b = TECHS[l.t];
        relNotes.push(`<div class="raw-block"><b>${esc(a.nameEn)} → ${esc(b.nameEn)}（${esc(LINK_TYPES[l.c].name)}）</b>${esc(note)}</div>`);
      }
    });
    const rawDetails = (rawBlocks.length || relNotes.length)
      ? `<details class="raw-details"><summary>📚 原始资料（英文，来自科技树网站）</summary>${rawBlocks.join('')}${relNotes.join('')}</details>`
      : '';

    document.getElementById('sh-body').innerHTML = `
      <button class="speech-btn" id="btn-speech" onclick="toggleSpeech()">🔊 朗读这段科技故事</button>
      <img class="detail-img" src="${esc(tech.img)}" alt="${esc(tech.name)}" loading="lazy" onerror="this.style.display='none'">
      <div class="story-box def-box"><h4>💡 一句话看懂</h4><p>${esc(tech.def)}</p></div>
      <div class="story-box"><h4>😫 以前多麻烦</h4><p>${esc(tech.trouble)}</p></div>
      <div class="story-box"><h4>💡 灵光一现</h4><p>${esc(tech.spark)}</p></div>
      <div class="story-box">
        <h4>🌍 改变了什么</h4>
        <p>${esc(tech.impact)}</p>
        <div class="rel-label">前置科技：</div>
        <div class="rel-row">${preHtml}</div>
        <div class="rel-label">催生了什么：</div>
        <div class="rel-row">${nextHtml}</div>
        ${otherHtml}
      </div>
      <div class="story-box">
        <h4>🗂️ 探索档案</h4>
        ${archiveHtml}
        ${notes.join('')}
        ${wikiHtml}
        ${rawDetails}
      </div>
      <button class="rel-chip wide" onclick="openNearbySheet('${tech.id}')">
        ⏳ 查看「${esc(tech.yearShort)}」前后相近年份的科技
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

    document.getElementById('sh-icon').textContent = '❓';
    document.getElementById('sh-icon').style.background = '#FFF0CC';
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
      if (!savedUnlocked.has(techId)) {
        savedUnlocked.add(techId);
        saveProgress();
      }
      focusedAvailId = null;
      selectedNodeId = techId;
      playUnlockSound();
      launchConfetti();
      updateTreeAvailability();
      if (currentView === 'timeline') renderTimeline();

      clearTimeout(quizTimer);
      quizTimer = setTimeout(() => {
        if (sheetMode === 'quiz' && currentSheetTech && currentSheetTech.id === techId) {
          openDetailSheet(tech);
        }
      }, 900);
    } else {
      btn.classList.add('wrong');
      hintEl.style.color = '#C94A4A';
      const cat = catOf(tech);
      hintEl.textContent = `💡 小提示：它属于「${cat.name}」领域，出现在${tech.yearLabel}左右。`;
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

    document.getElementById('sh-icon').textContent = '⏳';
    document.getElementById('sh-icon').style.background = '#EAF0FA';
    document.getElementById('sh-title').textContent = '相近年份科技对照';
    document.getElementById('sh-sub').textContent = `围绕 ${target.yearShort} 的人类发明`;

    const era = ERA_BY_ID[target.era];
    const itemsHtml = nearby.map(t => {
      const st = stateOf(t, active);
      const name = st === 'unlocked' ? `${t.icon} ${t.name}` : (st === 'available' ? '❓ 未知发明（可探索）' : '🔒 ???');
      const diff = t.year - target.year;
      const plainGap = formatGap(0, diff).replace('间隔约 ', '').replace('间隔 ', '').replace('⚡ ', '');
      const diffLabel = diff === 0 ? '当前节点' : (diff > 0 ? `晚 ${plainGap}` : `早 ${plainGap}`);
      return `
        <div class="nearby-item ${t.id === target.id ? 'current' : ''}" onclick="handleTechClick(byId('${t.id}'))">
          <div>
            <div style="font-size:14px; font-weight:800;">${esc(name)}</div>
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

  function speechText(t) {
    return `${t.name}，${t.yearLabel}。${t.def} 以前多麻烦：${t.trouble} 灵光一现：${t.spark} 改变了什么：${t.impact}`;
  }

  function toggleSpeech() {
    if (!('speechSynthesis' in window)) {
      showToast('当前浏览器不支持语音朗读');
      return;
    }
    if (isSpeaking) { stopSpeech(); return; }
    if (!currentSheetTech) return;
    const utter = new SpeechSynthesisUtterance(speechText(currentSheetTech));
    utter.lang = 'zh-CN';
    utter.rate = 0.96;
    utter.onend = stopSpeech;
    utter.onerror = stopSpeech;
    isSpeaking = true;
    const btn = document.getElementById('btn-speech');
    if (btn) { btn.classList.add('speaking'); btn.textContent = '⏹️ 停止朗读'; }
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utter);
  }

  function stopSpeech() {
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    isSpeaking = false;
    const btn = document.getElementById('btn-speech');
    if (btn) { btn.classList.remove('speaking'); btn.textContent = '🔊 朗读这段科技故事'; }
  }

  function switchView(view) {
    currentView = view;
    document.getElementById('tab-tree').classList.toggle('active', view === 'tree');
    document.getElementById('tab-timeline').classList.toggle('active', view === 'timeline');
    document.getElementById('tree-view').style.display = view === 'tree' ? 'block' : 'none';
    document.getElementById('timeline-view').style.display = view === 'timeline' ? 'flex' : 'none';
    if (view === 'timeline') renderTimeline();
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
    if (currentView === 'timeline') renderTimeline();
    resetCamera();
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
      `translate(${cam.x}px, ${cam.y}px) scale(${cam.scale})`;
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
    else cam.x = vw / 2 - 700 * cam.scale;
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
        pinchState.active = true;
        pinchState.startDist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        pinchState.startScale = cam.scale;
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
        const dist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        const ratio = dist / (pinchState.startDist || 1);
        cam.scale = Math.min(1.5, Math.max(0.34, pinchState.startScale * ratio));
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
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => {
        const osc = ctx.createOscillator(), g = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.value = f;
        g.gain.setValueAtTime(0.11, ctx.currentTime + i * 0.08);
        g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.08 + 0.28);
        osc.connect(g); g.connect(ctx.destination);
        osc.start(ctx.currentTime + i * 0.08);
        osc.stop(ctx.currentTime + i * 0.08 + 0.3);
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
    const names = META.initialUnlocked.map(i => TECHS[i].name).join('、');
    document.getElementById('reset-desc').textContent =
      `将清空已解锁的科技记录，回到远古起点（${names}）。`;
    document.getElementById('preview-banner').textContent =
      `👀 家长预览模式：已临时透视全部 ${TOTAL} 项科技，点击右上角 👀 恢复孩子进度`;
  }

  function boot() {
    loadProgress();
    initTexts();
    initCanvasSize();
    initEraJump();
    initTimelineFilters();
    initTimelineDelegation();
    initGestures();
    renderEraZones();
    buildEdges();
    buildNodes();
    updateTreeAvailability();
    resetCamera();
    window.addEventListener('resize', () => {
      if (currentView === 'tree') applyCamera();
    });
  }

  // 暴露给 HTML 内联事件
  Object.assign(window, {
    switchView, onParentPreviewClick, openParentVerify, closeParentVerify, submitParentVerify,
    openResetModal, closeResetModal, confirmReset,
    zoomBy, focusNextAvailable, closeSheet, toggleSpeech, handleTechClick, byId,
    onSearchInput, toggleAvailOnly, setTimelineFilter, openNearbySheet, submitQuiz,
    jumpToEra
  });

  window.addEventListener('load', boot);
})();
