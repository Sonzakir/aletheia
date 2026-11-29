'use strict';
/* findings.js. The Findings tab: every finding under ONE count
   (metrics.findings_count.findings), in rank order (Fix first, then results.json order), as a virtualised list (only the rows in
   view are in the DOM; n8n has ~3,400). Rows are 2 lines: title + verdict (FIX / DECISION NEEDED when the judge has a card);
   kind · file · module · effort + the T·S·H witnesses when present. A click on any finding = Fix.select(fid) (evidence card,
   code, map light). Classic script; top-level names start with FL / Findings. It takes over the list hooks the shell calls
   (renderChips, renderList, showIssueEmpty, stepIssue, openFinding): the later declaration wins, so detail.js's older versions
   are unused (drop them at integration). */
const FL_ROW_H = 56;   // px per row (2 lines), fixed so the list can be virtual
const FL_PAD = 6;      // rows drawn above and below the viewport
const FL_RM = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const FL_J = D.judge || {};
const FL_KIND1 = { promiscuous_controller: 'promiscuous controller', brain_controller: 'brain controller', god_class: 'god class', crossing: 'crossing',
  unstable_interface: 'unstable interface', modularity_violation: 'modularity violation', rule_divergence: 'undeclared dependency', layer_leak: 'layer leak',
  fat_repository: 'fat repository', brain_repository: 'brain repository', package_cycle: 'package cycle', meddling_service: 'meddling service', spreading_module: 'spreading module' };
const flKind = k => (typeof KIND1 === 'object' && KIND1[k]) || FL_KIND1[k] || String(k || '').replace(/_/g, ' ');
const FL_LVL = (() => {   // level per kind: the judge's own level where it has one, else by what the detector measures
  const m = {}; ((FL_J.findings || []).concat(FL_J.appeals || [])).forEach(c => { if (c && c.kind && c.level && !m[c.kind]) m[c.kind] = c.level; });
  ['cycle', 'quick_win', 'rule_violation', 'hub_file', 'hidden_coupling'].forEach(k => { m[k] = m[k] || 'architecture'; });
  ['complex_function', 'large_file', 'hotspot_file'].forEach(k => { m[k] = m[k] || 'design'; });
  return m;
})();
function flVerdict(v) {   // [class, label] for a judge verdict, or null
  if (!v) return null;
  if (/^FIX/.test(v)) return ['fix', 'FIX'];
  if (/deliberate/i.test(v)) return ['dec', 'DELIBERATE'];
  if (/^DECISION/.test(v)) return ['dec', 'DECISION NEEDED'];
  if (/SUPPRESS/.test(v)) return ['rej', 'REJECTED'];
  return ['dec', String(v)];
}
const flCard = f => (typeof jcardOf === 'function' ? jcardOf(f) : null);
const flDom = f => (typeof domainOfF === 'function' ? domainOfF(f) : f.dom) || '';
const flDomName = d => (d && typeof MapApi === 'object' && MapApi.name ? MapApi.name(d) : d) || '';   // the station's label, not its id
/* one row's facts, for a finding (F index) or a rejected candidate (index into judge.json appeals) */
function flInfo(k, rej) {
  if (rej) {
    const c = Findings.rej[k] || {}, e0 = (c.evidence || [])[0] || {};
    return { key: 'r' + k, title: c.title || c.id, kind: c.kind, level: c.level || FL_LVL[c.kind] || '', file: e0.file || (c.files || [])[0] || '',
      where: c.module || '', wit: c.witnesses || null, verdict: flVerdict('SUPPRESSED'), note: flReason(c), effort: null };
  }
  const f = F[k], card = flCard(f), e0 = (f.evidence || [])[0] || {};
  const a = typeof actOf === 'function' ? actOf(k) : { verb: '', target: f.title };
  const known = a.verb && a.verb !== 'Review';   // act() has plain words for this kind; else: the file, the kind label says the rest
  return { key: f.id, fid: f.id, verb: known ? a.verb : '', title: known ? a.target : (base(e0.file) || f.title), kind: f.kind,
    level: (card && card.level) || FL_LVL[f.kind] || '', file: e0.file || '', where: flDomName(flDom(f)) || f.home || '', wit: card ? card.witnesses || null : null,
    verdict: card ? flVerdict(card.verdict) : null, effort: f.effort || a.effort || null };
}
function flReason(c) {   // the gate that stopped a candidate, in its own words ("since A" = the March 2025 snapshot)
  const g = (c.gates || []).find(x => x && x.passed === false);
  let t = (g && g.note) || c.reason || '';
  if (g && t.length < 20) t = `${flGate(g.gate)} (${t})`;   // a bare "1 of 3" needs its check's name
  return typeof sinceA === 'function' ? sinceA(t) : t;
}
function flWit(w) {   // T·S·H marks (same contract as the Fix-first rows: .fx-w > i.on | i.off)
  if (typeof witMark === 'function') return witMark({ witnesses: w });
  const s = el('span', 'fx-w'); [['team', 'T'], ['science', 'S'], ['history', 'H']].forEach(([k, L]) => s.append(el('i', w[k] ? 'on' : 'off', L))); return s;
}
const flNW = w => (w ? ['team', 'science', 'history'].filter(k => w[k]).length : 0);

/* signal vs noise (no detector changes, a view over results.json):
   test code = a test / fixture / mock path (big test files are normal, not a quality problem);
   significant = not test code AND (Fix first, or >= 2 of 3 witnesses, or a structural kind, or one of the 5 worst of its size kind) */
const FL_TEST = /(^|\/)(tests?|spec|__tests__|__mocks__|fixtures?|mocks?|testdata|test-data)(\/|$)|(^|\/)src\/test\/|\.(spec|test)\.[jt]sx?$|Tests?\.(java|kt)$|(^|\/)test_[^/]+\.py$/i;
const FL_STRUCT = new Set(['rule_violation', 'cycle', 'crossing', 'unstable_interface', 'god_class', 'brain_controller', 'promiscuous_controller', 'quick_win']);
const FL_TOPN = 5;
const flFile = f => (f && (f.primary_file || ((f.evidence || [])[0] || {}).file)) || '';
const flIsTest = k => FL_TEST.test(flFile(F[k]));
const FL_SIG = (() => {
  const ff = new Set((D.fix_first || []).map(id => FBYID.get(id)).filter(i => i != null)), out = new Set(), byKind = {};
  F.forEach((f, k) => {
    if (flIsTest(k)) return;
    const card = flCard(f), w = card ? card.witnesses : null;
    if (ff.has(k) || flNW(w) >= 2 || FL_STRUCT.has(f.kind)) { out.add(k); return; }
    (byKind[f.kind] = byKind[f.kind] || []).push(k);
  });
  for (const ks of Object.values(byKind)) ks.sort((a, b) => (+F[b].score || 0) - (+F[a].score || 0) || a - b).slice(0, FL_TOPN).forEach(k => out.add(k));
  return out;
})();

const Findings = {
  mode: 'signal',            // 'signal' (default) | 'all' | 'test' | 'rejected'
  f: { kind: '', level: '', wit: '', gate: '' },
  rej: Array.isArray(FL_J.appeals) ? FL_J.appeals : [],
  rows: [], cur: -1, sel: null, sig: '', drawn: new Map(), raf: 0, inited: false, hay: {},
  /* rank order: Fix first (judge top 5, same order as the Overview), then the rest of results.json in its order */
  order() {
    if (this._order) return this._order;
    const ff = (D.fix_first || []).map(id => FBYID.get(id)).filter(i => i != null), seen = new Set(ff);
    this._order = ff.concat(F.map((_, i) => i).filter(i => !seen.has(i)));
    return this._order;
  },
  base() {
    if (this.mode === 'rejected') return this.rej.map((_, k) => k);
    if (this.mode === 'signal') return this.order().filter(k => FL_SIG.has(k));
    if (this.mode === 'test') return this.order().filter(flIsTest);
    return this.order();
  },
  hayOf(k, rej) {
    const H = this.hay[this.mode] || (this.hay[this.mode] = []);
    if (H[k] == null) { const x = flInfo(k, rej); H[k] = [x.verb, x.title, flKind(x.kind), x.file, x.where, x.note, rej ? '' : (F[k] || {}).title].join(' ').toLowerCase(); }
    return H[k];
  },
  passes(k) {
    const rej = this.mode === 'rejected', x = flInfo(k, rej), f = this.f;
    if (f.kind && x.kind !== f.kind) return false;
    if (f.level && x.level !== f.level) return false;
    if (f.wit) { const n = flNW(x.wit); if (f.wit === 'none' ? n > 0 : f.wit === '3' ? n < 3 : f.wit === '2' ? n < 2 : !(x.wit && x.wit[f.wit])) return false; }
    if (rej && f.gate && !((this.rej[k].gates || []).some(g => g && g.passed === false && g.gate === f.gate))) return false;
    if (!rej && S.domain && flDom(F[k]) !== S.domain) return false;
    if (S.q && !S.q.split(/\s+/).every(t => this.hayOf(k, rej).includes(t))) return false;
    return true;
  },
  active() { const f = this.f; return !!(f.kind || f.level || f.wit || f.gate || S.q || S.domain); },
  render() {
    this.init();
    const box = $('list'); if (!box) return;
    this.rows = this.base().filter(k => this.passes(k));
    const sig = [this.mode, this.f.kind, this.f.level, this.f.wit, this.f.gate, S.q, S.domain || ''].join('|');
    const changed = sig !== this.sig;
    if (changed) { this.sig = sig; this.cur = -1; box.scrollTop = 0; }
    this.note();
    box.replaceChildren(); this.drawn = new Map();
    if (!this.rows.length) {
      const e = el('div', 'fl-empty'); e.append(el('p', null, this.mode === 'rejected' && !this.rej.length ? 'No rejected candidates in this report.' : 'No finding matches.'));
      if (this.active()) { const b = el('button', 'link', 'Clear filters', { type: 'button' }); b.onclick = () => this.clear(); e.append(b); }
      box.append(e); return;
    }
    const sp = el('div', 'fl-space', null, { 'aria-hidden': 'true' }); sp.style.height = this.rows.length * FL_ROW_H + 'px';
    box.append(sp); box.setAttribute('aria-label', this.mode === 'rejected' ? 'Rejected candidates, with reasons' : 'Findings');
    this.draw(true);
    if (changed && !FL_RM && box.animate) box.animate([{ opacity: 0.35 }, { opacity: 1 }], { duration: 180, easing: 'cubic-bezier(.16,1,.3,1)' });
    if (this.mode !== 'rejected' && !this.rows.some(k => F[k].id === this.pv)) { this.pv = null; this.preview(this.rows[0]); }
  },
  draw(force) {
    const box = $('list'); if (!box || !this.rows.length) return;
    const top = box.scrollTop, h = box.clientHeight || window.innerHeight;
    const a = Math.max(0, Math.floor(top / FL_ROW_H) - FL_PAD), b = Math.min(this.rows.length, Math.ceil((top + h) / FL_ROW_H) + FL_PAD);
    for (const [p, r] of this.drawn) if (p < a || p >= b || force) { r.remove(); this.drawn.delete(p); }
    for (let p = a; p < b; p++) if (!this.drawn.has(p)) { const r = this.row(p); box.append(r); this.drawn.set(p, r); }
  },
  row(p) {
    const rej = this.mode === 'rejected', k = this.rows[p], x = flInfo(k, rej);
    const attrs = { role: 'option', id: 'fl-' + p, 'aria-selected': String(this.sel === x.key), 'aria-setsize': this.rows.length, 'aria-posinset': p + 1 };
    if (rej) attrs['data-rid'] = x.key; else attrs['data-fid'] = x.fid;
    const ffk = rej ? -1 : (D.fix_first || []).indexOf(x.fid);
    const r = el('div', 'fl-row' + (rej ? ' is-rej' : '') + (ffk >= 0 ? ' is-ff' : '') + (p === this.cur ? ' is-cur' : '') + (this.pv === x.fid ? ' is-pv' : ''), null, attrs);
    r.style.top = p * FL_ROW_H + 'px';
    // gutter: Fix-first rows carry their Overview number (1..5); nothing else gets a rank (no raw internal ranks, §9)
    r.append(el('span', 'fl-n tnum', ffk >= 0 ? String(ffk + 1) : '', ffk >= 0 ? { title: `Fix first #${ffk + 1}` } : { 'aria-hidden': 'true' }));
    const l1 = el('span', 'fl-l1'), t = el('span', 'fl-t');
    if (x.verb) t.append(el('b', null, x.verb + ' '));
    t.append(flMark(x.title)); l1.append(t);
    if (x.verdict && !rej) l1.append(el('span', 'fl-v is-' + x.verdict[0], x.verdict[1]));   // in the Rejected list every row is rejected: no badge
    const l2 = el('span', 'fl-l2');
    // line 2 adds only what the title does not already say (no repeated kind or file name)
    const tl = String(x.title || '').toLowerCase(), fb = base(x.file);
    const bits = [tl.includes(flKind(x.kind).toLowerCase()) ? '' : flKind(x.kind), fb && tl.includes(fb.toLowerCase()) ? '' : fb, x.where].filter(Boolean);
    const m = el('span', 'fl-m'); m.append(flMark(bits.join(' · '))); l2.append(m);
    if (x.note) l2.append(el('span', 'fl-why', x.note));
    if (x.wit) l2.append(flWit(x.wit));
    r.title = [x.file, x.note].filter(Boolean).join('\n');
    r.append(l1, l2, el('span', 'fl-eff', x.effort ? `effort ${x.effort}` : '', x.effort ? { title: `Effort ${x.effort}: our estimate of the size of the change (S, M, L)` } : {}));
    r.onclick = () => { this.cur = p; this.open(p); };
    if (!rej) r.onmouseenter = () => this.hover(k);
    return r;
  },
};
/* the search terms, marked in a row's text (text nodes + <mark>, never markup from the repo) */
function flMark(s) {
  const frag = document.createDocumentFragment(), q = (S.q || '').split(/\s+/).filter(t => t.length > 1);
  s = String(s || '');
  if (!q.length) { frag.append(document.createTextNode(s)); return frag; }
  const re = new RegExp('(' + q.map(t => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')', 'ig');
  s.split(re).forEach((part, i) => { if (part) frag.append(i % 2 ? el('mark', null, part) : document.createTextNode(part)); });
  return frag;
}
Object.assign(Findings, {
  init() {   // once: take over the search box, Clear filters and the list's scroll/keys from the shell (shFindingsInit)
    if (this.inited) return; this.inited = true;
    const box = $('list'), q = $('q');
    if (box) {
      box.addEventListener('scroll', () => { if (!this.raf) this.raf = requestAnimationFrame(() => { this.raf = 0; this.draw(); }); }, { passive: true });
      box.addEventListener('keydown', e => { if (e.key === 'Enter' && this.cur >= 0) { e.preventDefault(); e.stopPropagation(); this.open(this.cur); } });
    }
    let tq = null;
    if (q) q.oninput = e => { clearTimeout(tq); tq = setTimeout(() => { S.q = e.target.value.trim().toLowerCase(); this.render(); }, 120); };
    const fc = $('filter-clear'); if (fc) fc.onclick = () => this.clear();
    const head = document.querySelector('#view-issues .il-head'); if (head) head.hidden = true;   // the old column header; rows carry their own labels
  },
  clear() {
    this.f = { kind: '', level: '', wit: '', gate: '' }; S.q = ''; S.domain = null; S.ids = null;
    if (S.kinds) S.kinds.clear(); if (S.layers) S.layers.clear(); if ($('q')) $('q').value = '';
    this.chips(); this.render();
  },
  note() {   // the one count, then what the filters keep
    const n = $('filter-note'), t = $('filter-text'); if (!n || !t) return;
    const total = this.mode === 'all' ? ((((D.metrics || {}).findings_count) || {}).findings ?? F.length) : this.base().length;
    n.title = { rejected: 'Each candidate keeps the check that set it aside.', signal: 'No test code; Fix first, judge-backed, structural, or the 5 worst of each other kind.', test: 'Big test files are normal.' }[this.mode] || '';
    const parts = [`${fmt(this.rows.length)} of ${fmt(total)}`];
    if (S.domain) parts.push(`module ${flDomName(S.domain)}`);
    if (this.ffOnly && this.mode === 'all') parts.push('Fix first');
    t.textContent = parts.join(' · '); n.hidden = !this.active();   // the mode switch carries the counts; this says what the filters keep
    const fc = $('filter-clear'); if (fc) fc.hidden = !this.active();
  },
  /* a finding → Fix.select (evidence card + code + map light on the Overview); a rejected candidate → its reasons + code here */
  open(p) {
    const k = this.rows[p]; if (k == null) return;
    if (this.mode === 'rejected') { this.openRej(k); return; }
    const f = F[k]; this.sel = f.id; this.mark();
    if (typeof Fix === 'object' && Fix && typeof Fix.select === 'function') Fix.select(f.id);
    if (typeof setHash === 'function') setHash('f=' + encodeURIComponent(f.id));
  },
  mark() {
    const box = $('list'); if (!box) return;
    box.querySelectorAll('.fl-row').forEach(r => { const p = +r.id.slice(3); r.setAttribute('aria-selected', String((r.dataset.fid || r.dataset.rid) === this.sel)); r.classList.toggle('is-cur', p === this.cur); });
    if (this.cur >= 0) box.setAttribute('aria-activedescendant', 'fl-' + this.cur); else box.removeAttribute('aria-activedescendant');
  },
  step(d) {   // j / k: move the cursor (Enter opens it)
    if (!this.rows.length) return;
    this.cur = this.cur < 0 ? 0 : Math.max(0, Math.min(this.rows.length - 1, this.cur + d));
    const box = $('list'), y = this.cur * FL_ROW_H;
    if (box) { if (y < box.scrollTop) box.scrollTop = y; else if (y + FL_ROW_H > box.scrollTop + box.clientHeight) box.scrollTop = y + FL_ROW_H - box.clientHeight; this.draw(); }
    this.mark();
    if (this.mode !== 'rejected' && this.rows[this.cur] != null) this.preview(this.rows[this.cur]);
  },
});

/* ---------- preview (right panel): hover or j/k shows the finding's facts, verdict, witnesses and the judge's words;
   a click (or Enter) still opens the full trace on the Overview (map light + code, N11) */
Object.assign(Findings, {
  pv: null, pvT: 0,
  hover(k) { clearTimeout(this.pvT); this.pvT = setTimeout(() => this.preview(k), 90); },
  preview(k) {
    const f = F[k], det = $('detail'); if (!f || !det || this.pv === f.id) return;
    this.pv = f.id; det.replaceChildren(); det.scrollTop = 0;
    $('list').querySelectorAll('.fl-row').forEach(r => r.classList.toggle('is-pv', r.dataset.fid === f.id));
    const card = flCard(f), x = flInfo(k, false), e0 = (f.evidence || [])[0] || {};
    const ffk = (D.fix_first || []).indexOf(f.id);
    const meta = [ffk >= 0 ? `Fix first #${ffk + 1}` : null, flKind(f.kind), x.level, x.where].filter(Boolean).join(' · ');
    const box = el('div', 'fl-pv', null, { 'data-pv': f.id });
    box.append(el('div', 'p-meta', meta));
    const h = el('h2', null, x.verb ? `${x.verb} ${x.title}` : x.title, { title: e0.file || f.title }); box.append(h);
    const tags = el('p', 'fl-pv-tags');
    if (x.verdict) tags.append(el('span', 'fl-v is-' + x.verdict[0], x.verdict[1]));
    if (x.effort) tags.append(el('span', 'fl-pv-tag', `effort ${x.effort}`, { title: f.effort_why || 'Our estimate of the size of the change' }));
    if (card && card.witnesses) tags.append(flWit(card.witnesses));
    if (tags.childNodes.length) box.append(tags);
    let facts = [];
    try { facts = typeof detFacts === 'function' ? detFacts(f).flatMap(d => d[1] || []) : []; } catch (e) { facts = []; }
    if (!facts.length) facts = [...new Set((f.evidence || []).map(e => e.why).filter(Boolean))].map(t => clipT(t, 110));   // the evidence's own words, never the score formula
    if (facts.length) { box.append(el('h3', null, 'Facts')); const ul = el('ul', 'fl-pv-l'); facts.slice(0, 5).forEach(t => ul.append(el('li', null, t))); box.append(ul); }
    if (e0.file && typeof Code === 'object' && Code && typeof Code.show === 'function') {   // the cited lines, right here (read-only peek)
      const host = el('div', 'fl-pv-code'); box.append(el('h3', null, 'Code'), host);
      this.pvCode = () => { const was = Code.cur; Code.cur = null; try { Code.show(e0.file, e0.start, e0.end, null, host); } catch (e) { host.remove(); } Code.cur = was; };
    } else if (e0.file) box.append(el('p', 'fl-pv-file', `${e0.file}:${e0.start}${e0.end !== e0.start ? '–' + e0.end : ''}`));
    const jd = card && card.judgment;
    if (jd && jd.status === 'ok' && jd.judgment) {
      const h = el('h3', null, 'LLM judgment'); h.append(el('span', 'fl-pv-ok', ' · citations checked', { title: 'Every number and line it cites was checked against the evidence' }));
      box.append(h, el('p', 'fl-pv-j', clipT(jd.judgment, 260), { title: jd.judgment }));
    }
    if (card && card.witnesses && typeof witnessBox === 'function') { box.append(el('h3', null, 'Witnesses')); box.append(witnessBox(card)); }
    const foot = el('div', 'fl-pv-foot');
    const go = el('button', 'btn fl-pv-go', 'Open on the map', { type: 'button', title: 'Light its module on the map and show the code (Enter)' });
    go.onclick = () => { const p = this.rows.indexOf(k); if (p >= 0) this.cur = p; this.sel = f.id; this.mark(); if (typeof Fix === 'object' && Fix && Fix.select) Fix.select(f.id); if (typeof setHash === 'function') setHash('f=' + encodeURIComponent(f.id)); };
    foot.append(go, el('span', 'fl-pv-keys', null)); foot.lastChild.append(el('kbd', null, 'j'), el('kbd', null, 'k'), document.createTextNode(' move · '), el('kbd', null, 'Enter'), document.createTextNode(' open'));
    box.append(foot);
    det.append(box);
    if (this.pvCode) { this.pvCode(); this.pvCode = null; }
  },
});

/* ---------- the list hooks the shell calls (shell.js setView / keys / routeHash) */
function renderChips() { Findings.init(); Findings.chips(); }
function renderList() { Findings.render(); }
function stepIssue(d) { Findings.step(d); }
function showIssueEmpty() { Findings.empty(); }
function openFinding(i) {   // #f=<fid> deep links and older callers: the same trace as a row click
  const f = F[i]; if (!f) return;
  Findings.sel = f.id;
  if (typeof Fix === 'object' && Fix && typeof Fix.select === 'function') Fix.select(f.id);
}
const FL_GATE = { witnesses: 'Fewer than 2 of 3 witnesses', cost: 'No measurable change cost', contract: 'Allowed by a repo rule',
  'team prior': 'The team does not fix this kind', lineage: 'Not worse than in the earlier snapshot', counterfactual: 'Fixing it would untangle nothing', deliberate: 'A documented trade-off' };
const flGate = g => FL_GATE[g] || String(g || '').replace(/^./, c => c.toUpperCase());
function flSelect(id, label, opts, val, onchange) {   // a labelled standard <select>; opts = [[value, text, count]]
  const lab = el('label', 'fl-sel', null, { for: id }); lab.append(el('span', 'fl-sr', label));
  const s = el('select', null, null, { id });
  opts.forEach(([v, t, n]) => { const o = el('option', null, n == null ? t : `${t} (${fmt(n)})`, { value: v }); if (v === val) o.selected = true; s.append(o); });
  s.onchange = () => onchange(s.value); lab.append(s); return lab;
}
Object.assign(Findings, {
  chips() {   // standard controls: kind, level, witnesses (+ reason in the rejected list); the all / rejected switch
    const box = $('chips-kind'), mb = $('chips-layer'); if (!box || !mb) return;
    const tools = box.closest('.il-tools'); if (tools) tools.classList.toggle('is-rej', this.mode === 'rejected');
    const rej = this.mode === 'rejected', ks = this.base(), cnt = fn => { const c = {}; ks.forEach(k => { const v = fn(k); if (v) c[v] = (c[v] || 0) + 1; }); return c; };
    const info = k => flInfo(k, rej);
    const kc = cnt(k => info(k).kind), lc = cnt(k => info(k).level);
    const set = (key, v) => { this.f[key] = v; this.chips(); this.render(); };
    const kinds = Object.keys(kc).sort((a, b) => kc[b] - kc[a] || flKind(a).localeCompare(flKind(b)));
    box.replaceChildren(); box.setAttribute('aria-label', 'Filters'); box.classList.add('fl-ctl');
    box.append(flSelect('fl-kind', 'Kind', [['', 'All kinds', ks.length]].concat(kinds.map(k => [k, flKind(k), kc[k]])), this.f.kind, v => set('kind', v)));
    box.append(flSelect('fl-level', 'Level', [['', 'All levels']].concat(['architecture', 'design'].filter(l => lc[l]).map(l => [l, l === 'architecture' ? 'Architecture' : 'Design', lc[l]])), this.f.level, v => set('level', v)));
    const wn = n => ks.filter(k => flNW(info(k).wit) >= n).length, wk = w => ks.filter(k => { const x = info(k).wit; return x && x[w]; }).length;
    box.append(flSelect('fl-wit', 'Witnesses', [['', 'Any witnesses'], ['3', 'All 3: Team, Science, History', wn(3)], ['2', 'At least 2 of 3', wn(2)],
      ['team', 'Team rule', wk('team')], ['science', 'Science', wk('science')], ['history', 'History', wk('history')], ['none', 'Not judged or none', ks.length - wn(1)]], this.f.wit, v => set('wit', v)));
    if (rej) {
      const gc = {}; this.rej.forEach(c => (c.gates || []).forEach(g => { if (g && g.passed === false) gc[g.gate] = (gc[g.gate] || 0) + 1; }));
      box.append(flSelect('fl-gate', 'Reason', [['', 'Any reason']].concat(Object.keys(gc).sort((a, b) => gc[b] - gc[a]).map(g => [g, flGate(g), gc[g]])), this.f.gate, v => set('gate', v)));
    }
    mb.replaceChildren(); mb.setAttribute('aria-label', 'Show'); mb.classList.add('fl-mode');
    const nAll = (((D.metrics || {}).findings_count) || {}).findings ?? F.length;
    const tips = { signal: 'No test code: Fix first, judge-backed, structural, or the 5 worst of each other kind', all: 'Every finding in results.json',
      test: 'Big test files are normal, so they are kept apart', rejected: 'Candidates the judge set aside; each keeps the check that stopped it' };
    const mode = (m, t, n) => { const b = el('button', 'chip', null, { type: 'button', 'aria-pressed': String(this.mode === m), 'data-mode': m, title: tips[m] });
      b.append(el('span', null, t), el('span', 'n tnum', fmt(n))); b.onclick = () => this.setMode(m); return b; };
    mb.append(mode('signal', 'Significant', FL_SIG.size), mode('all', 'All', nAll));
    const nt = F.filter((_, k) => flIsTest(k)).length; if (nt) mb.append(mode('test', 'Test code', nt));
    if (this.rej.length) mb.append(mode('rejected', 'Rejected', this.rej.length));
    // the one authored motion here: the underline slides from the old mode to the new one
    const ink = el('i', 'fl-ink', null, { 'aria-hidden': 'true' }); mb.append(ink);
    const on = mb.querySelector('[aria-pressed="true"]');
    if (on) {
      const to = [on.offsetLeft, on.offsetWidth], from = this.inkAt || to;
      ink.style.transform = `translateX(${from[0]}px) scaleX(${from[1]})`;
      if (from !== to && !FL_RM) { void ink.offsetWidth; ink.classList.add('is-go'); }
      ink.style.transform = `translateX(${to[0]}px) scaleX(${to[1]})`;
      this.inkAt = to;
    }
  },
  setMode(m) {
    if (m === this.mode) return;
    this.mode = m; this.f = { kind: '', level: '', wit: '', gate: '' }; this.sel = null; this.cur = -1;
    this.chips(); this.render(); this.empty();
    if (typeof setHash === 'function') setHash(m === 'rejected' ? 'rejected' : 'issues');
  },
  /* public: open the Findings tab pre-filtered to the judge's rejected candidates (the landing's "N rejected, with reasons") */
  rejected() {
    if (typeof go === 'function') go('issues'); else if (typeof setView === 'function') setView('issues');
    this.init(); this.setMode('rejected');
  },
  empty() {
    const det = $('detail'); if (!det) return;
    if (this.mode !== 'rejected' && this.rows.length) { this.pv = null; this.preview(this.rows[0]); return; }   // never an empty half page
    det.replaceChildren();
    const b = el('div', 'panel-empty');
    if (this.mode === 'rejected') {
      const fu = FL_J.funnel || {};
      b.append(el('h2', null, 'Rejected, with reasons'),
        el('p', null, `${fmt(this.rej.length)} of ${fmt(fu.candidates)} candidates set aside. Pick one to see why.`));
      const gc = {}; this.rej.forEach(c => (c.gates || []).forEach(g => { if (g && g.passed === false) gc[g.gate] = (gc[g.gate] || 0) + 1; }));
      const ul = el('ul', 'fl-gates');
      const gmax = Math.max(1, ...Object.values(gc));
      Object.keys(gc).sort((a, b) => gc[b] - gc[a]).forEach(g => { const li = el('li'); li.style.setProperty('--w', (100 * gc[g] / gmax).toFixed(1) + '%'); const bt = el('button', 'link', flGate(g), { type: 'button' }); bt.onclick = () => { this.f.gate = g; this.chips(); this.render(); }; li.append(el('b', 'tnum', fmt(gc[g])), bt); ul.append(li); });
      b.append(ul);
    } else {
      b.append(el('h2', null, 'Pick a finding'), el('p', null, 'Its evidence and code open on the Overview.'));
      if (this.rej.length) { const bt = el('button', 'link', `${fmt(this.rej.length)} rejected, with reasons →`, { type: 'button' }); bt.onclick = () => this.setMode('rejected'); b.append(bt); }
    }
    det.append(b);
  },
  openRej(k) {   // a rejected candidate: the checks that stopped it, its witnesses, its first cited lines
    const c = this.rej[k]; if (!c) return;
    this.sel = 'r' + k; this.mark();
    const det = $('detail'); if (!det) return; det.replaceChildren(); det.scrollTop = 0;
    det.append(el('div', 'p-meta', `Rejected · ${flKind(c.kind)}${c.level ? ' · ' + c.level : ''}`));
    const h = el('h2', null, c.title || c.id, { tabindex: '-1' }); det.append(h);
    det.append(el('h3', null, 'Why it was set aside'));
    const ul = el('ul', 'fl-why-l');
    (c.gates || []).filter(g => g && g.passed === false).forEach(g => { const li = el('li'); li.append(el('b', null, flGate(g.gate) + ': '), document.createTextNode(typeof sinceA === 'function' ? sinceA(g.note || '') : g.note || '')); ul.append(li); });
    if (!ul.children.length && c.reason) ul.append(el('li', null, c.reason));
    det.append(ul);
    const w = c.witnesses || {};
    det.append(el('h3', null, 'Witnesses'));
    const wl = el('ul', 'fl-why-l');
    [['team', 'Team'], ['science', 'Science'], ['history', 'History']].forEach(([key, L]) => { const x = w[key]; const li = el('li', x ? null : 'muted'); li.append(el('b', null, L + ': '), document.createTextNode(x ? (typeof sinceA === 'function' ? sinceA(x.why || x.source || x.type || 'yes') : x.why || x.source || 'yes') : 'no')); wl.append(li); });
    det.append(wl);
    const ev = c.evidence || [], e0 = ev[0];
    if (e0) {
      det.append(el('h3', null, 'Code'));
      const locs = el('div', 'fl-locs'), host = el('div', 'fl-code');
      ev.slice(0, 6).forEach((e, j) => { const b = el('button', 'chip', `${base(e.file)}:${e.start}${e.end !== e.start ? '–' + e.end : ''}`, { type: 'button', title: [e.file, e.why].filter(Boolean).join('\n'), 'aria-pressed': String(j === 0) });
        b.onclick = () => { locs.querySelectorAll('.chip').forEach(x => x.setAttribute('aria-pressed', String(x === b))); if (typeof Code === 'object') Code.show(e.file, e.start, e.end, null, host); }; locs.append(b); });
      det.append(locs, host);
      if (typeof Code === 'object' && Code && typeof Code.show === 'function') { Code.cur = null; Code.show(e0.file, e0.start, e0.end, null, host); }
    }
    h.focus({ preventScroll: true });
  },
});
/* #rejected deep link (the landing's "N rejected, with reasons" can point here): runs after boot() and after the shell's routeHash */
const flLater = typeof queueMicrotask === 'function' ? queueMicrotask : typeof setTimeout === 'function' ? f => setTimeout(f, 0) : () => {};
flLater(() => {
  const hook = () => { if (location.hash === '#rejected') Findings.rejected(); };
  try { hook(); window.addEventListener('hashchange', hook); } catch (e) { if (typeof console !== 'undefined') console.warn('findings: #rejected', e); }
});
