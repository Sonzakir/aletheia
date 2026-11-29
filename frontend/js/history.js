'use strict';
/* history.js: Hist.band() renders #history (issues per snapshot), Hist.open()/close() the "Line changes" panel in #insp.
   Reads D.timeline only; without issue counts the band is shell.js's lines-of-code band, without weekly rows no panel.
   Plain SVG at pixel size (12 px text stays 12 px); added = TOKENS.line[0] above the axis, deleted = line[1] below. */
const Hist = (() => {
  const C = (typeof TOKENS === 'object' && TOKENS.color) || {}, L = (typeof TOKENS === 'object' && TOKENS.line) || [];
  // d4 Quiet precision: added = the one accent (indigo), deleted = neutral grey, March 2025 onwards = faint indigo wash
  const COL = { add: '#4338ca', del: '#c4c4cc', ink1: '#0a0a0b', wash: '#f5f6ff', surface: C.surface || '#fff' };
  const NS = 'http://www.w3.org/2000/svg';
  let prev = null, opener = null, ro = null;

  const tl = () => {
    const t = typeof D === 'object' && D ? D.timeline : null;
    return t && typeof t === 'object' ? t : null;
  };
  const snaps = T => (Array.isArray(T && T.snapshots) && T.snapshots.some(s => Number.isFinite(s.findings)) ? T.snapshots : null);
  const hasWeeks = T => Array.isArray(T && T.weekly) && T.weekly.length > 0;
  const day = iso => new Date(String(iso).slice(0, 10) + 'T12:00:00Z');
  const dLong = iso => { const d = day(iso); return isNaN(d) ? String(iso || '') : d.toLocaleString('en-US', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }); };
  const mon = iso => (typeof shMonth === 'function' ? shMonth(iso) : String(iso).slice(0, 7));
  const monLong = iso => (typeof shMonthLong === 'function' ? shMonthLong(iso) : String(iso).slice(0, 7));
  const sgn = (n, up) => (up ? '+' : '−') + fmt(Math.abs(n));
  const short = (s, n) => { s = String(s || ''); return s.length > n ? s.slice(0, n - 1).trimEnd() + '…' : s; };
  const sha7 = s => String(s || '').slice(0, 7);
  const ttl = c => String(c.title || '').replace(c.pr ? /\s*\(#\d*\)?/g : /$^/, '').trim();   // PR shown apart, once
  function sv(tag, attrs, parent, txt) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (txt != null) e.textContent = String(txt);
    if (parent) parent.append(e);
    return e;
  }
  const kinds = s => Object.entries(s.by_kind || {}).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1])
    .map(([k, n]) => `${fmt(n)} ${String(k).replace(/_/g, ' ')}`).join(', ');

  /* ---------- band (#history): issues per snapshot */
  function band() {
    const T = tl(), S0 = snaps(T);
    if (!S0) {   // graceful fallback: shell.js's lines-of-code band, plus why
      if (typeof shHistory === 'function') shHistory();
      const box = $('history');
      if (box && !box.hidden) box.append(el('p', 'hist-note', 'Lines of code: no issue counts per snapshot.'));
      return;
    }
    const box = $('history'); box.replaceChildren(); box.hidden = false; box.classList.add('is-issues');
    const mk = String(T.marker || '2025-03-01');
    const play = el('button', 'hist-play', null, { type: 'button', 'aria-label': 'Replay 2023 to today on the map', title: 'Replay 2023 → today' });
    play.append(el('span', 'tri', null, { 'aria-hidden': 'true' }), el('span', null, 'Replay'));
    const mo = typeof Motion !== 'undefined' ? Motion : null;
    if (mo && typeof mo.replay === 'function') play.onclick = () => { if (S.view !== 'overview') go('overview'); mo.replay(); };
    else { play.disabled = true; play.title = 'Replay needs the motion script'; }
    const ol = el('ol', 'hist-line', null, { 'aria-label': `${S0.length} snapshots, issues found in each` });
    const last = S0.length - 1, firstAfter = S0.findIndex(s => String(s.date) >= mk);
    S0.forEach((s, k) => {
      const li = el('li', [k >= firstAfter && firstAfter >= 0 ? 'is-after' : '', k === firstAfter ? 'is-mark' : '', k === last ? 'is-now' : ''].filter(Boolean).join(' ') || null);
      const ks = kinds(s);
      li.title = `${s.date}${s.sha ? ' (' + sha7(s.sha) + ')' : ''}: ${plural(s.findings || 0, 'issue')}${ks ? ' (' + ks + ')' : ''}, ${fmt(s.loc)} lines, ${fmt((s.modules || []).length)} modules`;
      li.append(el('span', 'hd', mon(s.date)), el('i', 'hdot', null, { 'aria-hidden': 'true' }), el('b', 'hn tnum', fmt(s.findings || 0)));
      ol.append(li);
    });
    const head = el('div', 'hist-h');
    const ht = el('span', 'hist-t', `Issues in ${S0.length} snapshots`);
    if (T.from && T.to) ht.title = `Commits ${dLong(T.from.date)} (${sha7(T.from.sha)}) → ${dLong(T.to.date)} (${sha7(T.to.sha)})`;
    head.append(ht, el('span', 'hist-mark', `from ${monLong(mk)}`, { title: `Snapshots from ${monLong(mk)} on are drawn in indigo` }));
    const acts = el('span', 'hist-acts');
    if (hasWeeks(T)) {
      const lc = el('button', 'link hist-lc', 'Line changes', { type: 'button', 'aria-haspopup': 'dialog', 'aria-controls': 'insp' });
      lc.onclick = () => open(lc); acts.append(lc);
    }
    const more = el('button', 'link', 'Before/after AI →', { type: 'button' }); more.onclick = () => go('drift');
    acts.append(more); head.append(acts);
    box.append(head, play, ol);
    // the size-fair answer to "better or worse since the marker": issues per 1,000 lines at the marker vs now (like-for-like count)
    const A0 = firstAfter >= 0 ? S0[firstAfter] : null, Z0 = S0[last];
    if (A0 && Z0 && A0 !== Z0 && A0.loc && Z0.loc) {
      const za = Z0.findings_like_for_like != null ? Z0.findings_like_for_like : Z0.findings;
      const a = 1000 * (A0.findings || 0) / A0.loc, z = 1000 * za / Z0.loc, ch = a ? (z - a) / a : 0;
      const word = Math.abs(ch) < 0.05 ? 'about the same' : ch > 0 ? `+${Math.round(ch * 100)}%` : `−${Math.round(-ch * 100)}%`;
      const p = el('p', 'hist-dens tnum', null);
      p.append(el('b', null, `${a.toFixed(2)} → ${z.toFixed(2)} issues per 1,000 lines`), document.createTextNode(` since ${mon(mk)} (${word})`));
      p.title = `Same detectors in every snapshot: ${fmt(A0.findings || 0)} issues in ${fmt(A0.loc)} lines (${A0.date}) vs ${fmt(za)} in ${fmt(Z0.loc)} lines (${Z0.date}). Per line, so growth ${Math.abs(ch) < 0.05 ? 'explains the rise' : ch > 0 ? 'does not explain it all' : 'outpaced the issues'}.`;
      box.append(p);
    }
  }

  /* ---------- panel (#insp): line changes between the two commits */
  function open(btn) {
    const T = tl(), insp = $('insp'); if (!hasWeeks(T) || !insp) return;
    opener = btn || opener;
    if (!insp.querySelector(':scope > .lc')) prev = [...insp.childNodes];
    const art = el('article', 'lc', null, { role: 'region', 'aria-labelledby': 'lc-h' });
    const top = el('div', 'lc-top');
    top.append(el('h2', null, 'Line changes' + (T.from && T.to ? `, ${dLong(T.from.date)} → ${dLong(T.to.date)}` : ''), { id: 'lc-h' }));
    const x = el('button', 'lc-x', '×', { type: 'button', 'aria-label': 'Close line changes', title: 'Close (Esc)' }); x.onclick = close;
    top.append(x);
    const n = T.commits_total != null ? T.commits_total : (T.weekly || []).reduce((a, w) => a + (w.commits || 0), 0);
    art.append(top, el('p', 'lc-sub', `${plural(n, 'commit')} to code files, per week`, { title: 'Bulk commits (moves, formatting) are counted and marked.' }));
    const lg = el('p', 'lc-legend');
    const key = (cls, txt) => { const s = el('span'); s.append(el('i', 'lc-k ' + cls, null, { 'aria-hidden': 'true' }), document.createTextNode(txt)); lg.append(s); };
    key('is-add', 'added'); key('is-del', 'deleted'); key('is-loc', 'lines of code'); key('is-mark', monLong(T.marker || '2025-03-01'));
    const fig = el('div', 'lc-fig');
    art.append(lg, fig);
    art.addEventListener('keydown', e => { if (e.key === 'Escape') { e.stopPropagation(); close(); } });
    insp.replaceChildren(art);
    if (typeof draw === 'function') {
      const paint = () => { if (fig.isConnected) draw(fig, T); };
      paint();
      if (ro) ro.disconnect();
      if (typeof ResizeObserver === 'function') { let w0 = fig.clientWidth, h0 = fig.clientHeight; ro = new ResizeObserver(() => { if (Math.abs(fig.clientWidth - w0) > 2 || Math.abs(fig.clientHeight - h0) > 2) { w0 = fig.clientWidth; h0 = fig.clientHeight; paint(); } }); ro.observe(fig); }
    }
    x.focus({ preventScroll: true });
  }
  function close() {
    const insp = $('insp'); if (!insp || !insp.querySelector(':scope > .lc')) return;
    if (ro) { ro.disconnect(); ro = null; }
    insp.replaceChildren(...(prev || [])); prev = null;
    if (opener && opener.isConnected) opener.focus({ preventScroll: true });
  }

  /* ---------- chart: two panels on one time axis (no dual axis): lines of code above, weekly added/deleted below */
  const nice = v => { const p = 10 ** Math.floor(Math.log10(Math.max(1, v))), f = v / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p; };
  const tk = (v, signed) => (v === 0 ? '0' : (signed ? (v > 0 ? '+' : '−') : '') + fmtK(Math.abs(v)));
  function weeks(T) {   // the contract's weekly rows, gaps filled with empty weeks, plus the running lines of code
    const by = new Map((T.weekly || []).map(w => [String(w.week).slice(0, 10), w]));
    const ks = [...by.keys()].sort(); if (!ks.length) return [];
    const out = []; let loc = +T.cum_start_loc || 0;
    for (let t = day(ks[0]).getTime(), end = day(ks[ks.length - 1]).getTime(); t <= end; t += 7 * 864e5) {
      const k = new Date(t).toISOString().slice(0, 10), w = by.get(k) || { week: k, added: 0, deleted: 0, commits: 0, top: [] };
      const a = +w.added || 0, d = +w.deleted || 0; loc += w.net != null ? +w.net : a - d;
      out.push({ k, t, a, d, n: +w.commits || 0, top: w.top || [], loc });
    }
    return out;
  }
  function draw(fig, T) {
    fig.replaceChildren();
    const W = Math.max(320, fig.clientWidth), H = Math.max(200, fig.clientHeight), ws = weeks(T);
    if (!ws.length) { fig.append(el('p', 'lc-none', 'No weekly line changes in this report.')); return; }
    const m = { l: 50, r: 14, t: 6 }, hT = Math.max(48, Math.round(H * 0.24)), gap = 18, xa = 20;
    const p1 = { y0: m.t + 14, y1: m.t + 14 + hT }, p2 = { y0: m.t + 14 + hT + gap + 14, y1: H - xa };
    const t0 = ws[0].t, t1 = ws[ws.length - 1].t + 7 * 864e5, X = t => m.l + (t - t0) / (t1 - t0) * (W - m.l - m.r);
    const step = X(t0 + 7 * 864e5) - X(t0), bw = Math.max(1, Math.min(24, step - Math.min(2, step * 0.3)));
    const svg = sv('svg', { width: W, height: H, class: 'lc-svg', role: 'group', 'aria-label': `Lines added and deleted per week, ${ws.length} weeks, and lines of code` }, null);
    const mk = day(T.marker || '2025-03-01').getTime(), xm = X(mk);
    if (mk > t0 && mk < t1) for (const p of [p1, p2]) sv('rect', { x: xm, y: p.y0, width: W - m.r - xm, height: p.y1 - p.y0, fill: COL.wash }, svg);
    // panel 1: lines of code (its own scale)
    let lo = Math.min(...ws.map(w => w.loc)), hi = Math.max(...ws.map(w => w.loc)); if (hi === lo) hi = lo + 1;
    const Y1 = v => p1.y1 - (v - lo) / (hi - lo) * (p1.y1 - p1.y0);
    sv('text', { x: m.l, y: p1.y0 - 4, class: 'lc-pt' }, svg, 'Lines of code (start + net change)');
    // rounded gridlines (2-4 nice steps inside the range), the range's ends as before
    { const g = nice((hi - lo) / 3), ts = []; for (let v = Math.ceil(lo / g) * g; v < hi; v += g) if (v > lo + g * 0.25 && v < hi - g * 0.25) ts.push(v);
      for (const v of [lo, ...ts, hi]) { sv('line', { x1: m.l, x2: W - m.r, y1: Y1(v), y2: Y1(v), class: 'lc-grid' }, svg); sv('text', { x: m.l - 6, y: Y1(v) + 4, class: 'lc-yt' }, svg, tk(v)); } }
    sv('path', { d: ws.map((w, i) => (i ? 'L' : 'M') + (X(w.t) + step / 2).toFixed(1) + ' ' + Y1(w.loc).toFixed(1)).join(''), class: 'lc-loc', stroke: COL.ink1 }, svg);
    const wl = ws[ws.length - 1]; sv('circle', { cx: X(wl.t) + step / 2, cy: Y1(wl.loc), r: 4, fill: COL.ink1, stroke: COL.surface, 'stroke-width': 2 }, svg);
    // the exact lines of code where it matters: at the start, at the marker, today (on a white halo, clear of the curve)
    { const at = t => ws.reduce((b, w) => (Math.abs(w.t - t) < Math.abs(b.t - t) ? w : b), ws[0]), pts = [[ws[0], 'start'], [wl, 'end']];
      if (mk > t0 && mk < t1) pts.splice(1, 0, [at(mk), 'mid']);
      for (const [w, k] of pts) {
        const x = X(w.t) + step / 2, y = Y1(w.loc), end = k === 'end';
        if (k !== 'end') sv('circle', { cx: x, cy: y, r: 3, fill: COL.surface, stroke: COL.ink1, 'stroke-width': 1.5 }, svg);
        const t = sv('text', { x: end ? x - 8 : x + (k === 'start' ? 2 : 6), y: end ? y + 4 : y - 7, class: 'lc-locv tnum', 'text-anchor': end ? 'end' : 'start' }, svg, `${fmt(w.loc)} lines`);
        sv('title', {}, t, `${dLong(w.k)}: ${fmt(w.loc)} lines of code`);
      } }
    // panel 2: weekly added (up) / deleted (down), one linear scale; an outlier week (> 2.5x the next) is clipped
    const cap = vs => { const [a, b = 0] = vs.sort((x, y) => y - x); return nice(Math.max(1, a > 2.5 * b ? b * 1.2 : a)); };
    const up = cap(ws.map(w => w.a)), dn = cap(ws.map(w => w.d));
    const Y2 = v => p2.y0 + (up - Math.max(-dn, Math.min(up, v))) / (up + dn) * (p2.y1 - p2.y0), y0 = Y2(0);
    sv('text', { x: m.l, y: p2.y0 - 4, class: 'lc-pt' }, svg, 'Lines changed per week');
    const st = nice(Math.max(up, dn) / 2);
    for (let v = -Math.floor(dn / st) * st; v <= up + 1e-9; v += st) { sv('line', { x1: m.l, x2: W - m.r, y1: Y2(v), y2: Y2(v), class: v ? 'lc-grid' : 'lc-axis' }, svg); sv('text', { x: m.l - 6, y: Y2(v) + 4, class: 'lc-yt' }, svg, tk(v, true)); }
    const bars = sv('g', { class: 'lc-bars' }, svg);
    ws.forEach((w, i) => {
      const b = sv('g', { class: 'lc-w', tabindex: i === ws.length - 1 ? 0 : -1, role: 'img', 'data-i': i, 'data-y1': Y1(w.loc).toFixed(1),
        'aria-label': `Week of ${dLong(w.k)}: ${sgn(w.a, 1)} added, ${sgn(w.d, 0)} deleted, ${plural(w.n, 'commit')}` }, bars);
      const x = X(w.t) + (step - bw) / 2;
      sv('rect', { x: X(w.t), y: p1.y0, width: step, height: p2.y1 - p1.y0, class: 'lc-hit' }, b);   // the whole column: the curve above answers too
      if (w.a) sv('rect', { x, y: Y2(w.a), width: bw, height: Math.max(1, y0 - Y2(w.a) - 1), fill: COL.add }, b);
      if (w.d) sv('rect', { x, y: y0 + 1, width: bw, height: Math.max(1, Y2(-w.d) - y0 - 1), fill: COL.del }, b);
      for (const y of [w.a > up && p2.y0 + 6, w.d > dn && p2.y1 - 6]) if (y) sv('line', { x1: x - 1, x2: x + bw + 1, y1: y + 2, y2: y - 2, class: 'lc-cut' }, b);
    });
    // x axis: years, and the March 2025 marker across both panels
    for (let y = new Date(t0).getUTCFullYear() + 1; Date.UTC(y, 0, 1) < t1; y++) {
      const x = X(Date.UTC(y, 0, 1)); sv('line', { x1: x, x2: x, y1: p2.y1, y2: p2.y1 + 4, class: 'lc-axis' }, svg); sv('text', { x, y: H - 4, class: 'lc-xt' }, svg, y);
    }
    if (mk > t0 && mk < t1) { sv('line', { x1: xm, x2: xm, y1: p1.y0 - 2, y2: p2.y1, class: 'lc-mk' }, svg); sv('text', { x: xm + 4, y: p2.y0 - 4, class: 'lc-mt' }, svg, monLong(T.marker || '2025-03-01')); }
    fig.append(svg);
    labels(svg, ws, X, Y2, step, W, m, p2);
    sv('circle', { r: 4, class: 'lc-dot', fill: COL.ink1, stroke: COL.surface, 'stroke-width': 2, visibility: 'hidden' }, svg);
    tips(fig, svg, ws, X, step, p1);
  }
  function labels(svg, ws, X, Y2, step, W, m, p2) {   // the 3 largest commits, each named at its week's bar
    const big = ws.flatMap((w, i) => w.top.map(c => ({ c, i, n: (+c.added || 0) + (+c.deleted || 0) }))).filter(x => x.n > 0)
      .sort((a, b) => b.n - a.n).slice(0, 3).sort((a, b) => a.i - b.i);
    const used = { up: [], dn: [] };
    for (const { c, i } of big) {
      const w = ws[i], ca = +c.added || 0, cd = +c.deleted || 0, upw = ca >= cd, side = upw ? 'up' : 'dn';
      const fig = upw ? `${sgn(ca, 1)} lines` : `${sgn(cd, 0)} lines`;
      const pr = c.pr ? ` · PR #${c.pr}` : (c.sha ? ' · ' + sha7(c.sha) : '');
      const cx = X(w.t) + step / 2, right = cx > (m.l + W - m.r) / 2;
      const t = sv('text', { x: cx + (right ? -6 : 6), class: 'lc-lab', 'text-anchor': right ? 'end' : 'start' }, svg, `${fig}${pr}${c.bulk ? ' (bulk)' : ''} ${short(ttl(c), 34)}`);
      const len = t.getComputedTextLength(); let a = right ? cx - 6 - len : cx + 6;
      a = Math.max(m.l + 2, Math.min(W - m.r - len, a)); t.setAttribute('x', a); t.setAttribute('text-anchor', 'start');
      const b = a + len;
      let row = 0; while (used[side].some(u => u.row === row && !(b < u.a - 8 || a > u.b + 8))) row++;
      used[side].push({ row, a, b });
      const y = upw ? p2.y0 + 12 + row * 16 : p2.y1 - 6 - row * 16; t.setAttribute('y', y);
      const ya = upw ? y + 3 : y - 12, yb = upw ? Y2(w.a) - 2 : Y2(-w.d) + 2;
      if (upw ? yb > ya + 4 : yb < ya - 4) sv('line', { x1: cx, x2: cx, y1: ya, y2: yb, class: 'lc-lead' }, svg);
      if (c.title) sv('title', {}, t, c.title);
    }
  }
  function tips(fig, svg, ws, X, step, p1) {   // hover a week or focus it (arrows move): its top 3 commits
    const tip = el('div', 'lc-tip', null, { role: 'status', 'aria-live': 'polite' }); tip.hidden = true; fig.append(tip);
    const nodes = [...svg.querySelectorAll('.lc-w')];
    const dot = svg.querySelector('.lc-dot');
    const show = (i, py) => {
      const w = ws[i]; if (!w) return;
      if (dot) { dot.setAttribute('cx', X(w.t) + step / 2); dot.setAttribute('cy', nodes[i].dataset.y1); dot.setAttribute('visibility', 'visible'); }
      nodes.forEach((n, k) => n.classList.toggle('is-on', k === i));
      tip.replaceChildren(el('b', null, `Week of ${dLong(w.k)} · ${plural(w.n, 'commit')}`),
        el('span', 'lc-tn lc-tl tnum', `${fmt(w.loc)} lines of code`),
        el('span', 'lc-tn tnum', `${sgn(w.a, 1)} added · ${sgn(w.d, 0)} deleted · net ${sgn(w.a - w.d, w.a >= w.d)}`));
      const ul = el('ul');
      for (const c of w.top.slice(0, 3)) {
        const li = el('li'); li.append(el('code', null, sha7(c.sha)), document.createTextNode(' ' + short(ttl(c), 60) + (c.pr ? ` (PR #${c.pr})` : '') + ' '),
          el('span', 'tnum', `${sgn(+c.added || 0, 1)} / ${sgn(+c.deleted || 0, 0)}`));
        if (c.bulk) li.append(el('span', 'lc-bulk', 'bulk'));
        ul.append(li);
      }
      if (ul.childNodes.length) tip.append(ul);
      tip.hidden = false;
      const x = X(w.t) + step / 2, tw = tip.offsetWidth, fw = fig.clientWidth;
      tip.style.left = Math.max(0, Math.min(fw - tw, x > fw / 2 ? x - tw - 12 : x + 12)) + 'px';
      // pointing at the curve: the card sits under it (never over the line you read); at the bars: at the top as before
      tip.style.top = p1 && py != null && py <= p1.y1 + 6 ? (p1.y1 + 12) + 'px' : '';
    };
    const hide = () => { if (!svg.contains(document.activeElement)) { tip.hidden = true; nodes.forEach(n => n.classList.remove('is-on')); if (dot) dot.setAttribute('visibility', 'hidden'); } };
    svg.addEventListener('pointermove', e => { const g = e.target.closest && e.target.closest('.lc-w'); if (g) show(+g.dataset.i, e.clientY - svg.getBoundingClientRect().top); });
    svg.addEventListener('pointerleave', hide);
    svg.addEventListener('focusin', e => { const g = e.target.closest && e.target.closest('.lc-w'); if (g) show(+g.dataset.i); });
    svg.addEventListener('focusout', () => setTimeout(hide, 0));
    svg.addEventListener('keydown', e => {
      const g = e.target.closest && e.target.closest('.lc-w'); if (!g) return;
      const i = +g.dataset.i, j = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: nodes.length - 1, PageUp: i - 4, PageDown: i + 4 }[e.key];
      if (j == null) return;
      e.preventDefault(); const k = Math.max(0, Math.min(nodes.length - 1, j));
      g.setAttribute('tabindex', -1); nodes[k].setAttribute('tabindex', 0); nodes[k].focus({ preventScroll: true });
    });
  }

  return { band, open, close };
})();
