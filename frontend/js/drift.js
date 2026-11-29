/* ---------- Before/after AI view (only when drift.json was embedded). Opens on March 2025 vs today.
   Same node positions in every snapshot. Every figure comes from drift.json / judge.json; nothing is typed in. */
let dcy = null; const DS = { i: -1, base: -1 };

function sv(tag, attrs, txt) { const e = document.createElementNS(SVGNS, tag); for (const k in attrs || {}) e.setAttribute(k, attrs[k]); if (txt != null) e.textContent = String(txt); return e; }
const ekey = (a, b) => a + '\u0000' + b;
const BA_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
function baDate(iso) { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || '')); return m ? { y: +m[1], m: +m[2] - 1, d: +m[3] } : null; }
function baDay(iso) { const x = baDate(iso); return x ? `${x.d} ${BA_MONTHS[x.m]} ${x.y}` : String(iso || ''); }          // 1 March 2025
function baMon(iso) { const x = baDate(iso); return x ? `${BA_MONTHS[x.m].slice(0, 3)} '${String(x.y).slice(2)}` : String(iso || ''); }   // Mar '25
const baMark = () => String((D.drift && D.drift.ai_marker) || '2025-03-01');
function baPair() {   // A = latest snapshot on or before the marker (March 2025), B = today (HEAD)
  const S = D.drift.snapshots, mk = baMark(); let a = 0;
  S.forEach((s, k) => { if (String(s.date) <= mk) a = k; });
  return { a, b: S.length - 1 };
}
const baN = { loc: s => s.loc, n_files: s => s.n_files, modules: s => Object.keys(s.modules || {}).length, edges: s => (s.edges || []).length, cycles: s => (s.cycles || []).length };
function baFig(metric, s, txt) { return el('td', 'tnum', txt != null ? txt : fmt(baN[metric](s)), { 'data-metric': metric, 'data-snapshot': s.date }); }

function snapDiff(i, base) {
  const R = D.drift, s = R.snapshots[i], b = base != null && base >= 0 && base !== i ? base : i - 1, p = b >= 0 ? R.snapshots[b] : null;
  const ch = p && (R.changes || []).find(c => c.to === s.date && c.from === p.date);
  const mods = new Set(Object.keys(s.modules || {})), pm = new Set(p ? Object.keys(p.modules || {}) : []);
  const E = new Map((s.edges || []).map(e => [ekey(e[0], e[1]), e[2] || 1])), PE = new Map(((p && p.edges) || []).map(e => [ekey(e[0], e[1]), e[2] || 1]));
  const d = { newMods: new Set(), goneMods: new Set(), newEdges: new Set(), goneEdges: new Set(), cycMods: new Set(), ch, p };
  if (p) {
    (ch && ch.new_modules ? ch.new_modules : [...mods].filter(m => !pm.has(m))).forEach(m => d.newMods.add(m));
    (ch && ch.removed_modules ? ch.removed_modules : [...pm].filter(m => !mods.has(m))).forEach(m => d.goneMods.add(m));
    (ch && ch.new_edges ? ch.new_edges.map(e => ekey(e[0], e[1])) : [...E.keys()].filter(k => !PE.has(k))).forEach(k => d.newEdges.add(k));
    (ch && ch.removed_edges ? ch.removed_edges.map(e => ekey(e[0], e[1])) : [...PE.keys()].filter(k => !E.has(k))).forEach(k => d.goneEdges.add(k));
    ((ch && ch.new_cycles) || []).forEach(c => c.forEach(m => d.cycMods.add(m)));
  }
  d.E = E; d.PE = PE; d.mods = mods; return d;
}

/* ---------- the comparison (B9): March 2025 vs today, both dates in text, every figure [data-metric][data-snapshot] */
function baCompare(R, P) {
  const A = R.snapshots[P.a], B = R.snapshots[P.b];
  const sec = el('section', 'ba-cmp', null, { 'aria-label': 'March 2025 compared with today', 'data-compare-from': A.date, 'data-compare-to': B.date });
  const vb = baVerdict(sec);
  const when = el('p', 'ba-when', `${baDay(A.date)} → today, ${baDay(B.date)}`, { title: `Commits ${String(A.sha || '').slice(0, 7)} → ${String(B.sha || '').slice(0, 7)}` });
  sec.append(when);
  const ch = (R.changes || []).find(c => c.from === A.date && c.to === B.date) || {};
  const tw = baTable(A, B, ch, vb.ru);
  if (!tw.judgeRows && vb.facts.length) { const ul = el('ul', 'ba-facts'); vb.facts.forEach(f => ul.append(el('li', null, f))); sec.append(ul); }
  sec.append(tw);
  return sec;
}
const baMonY = iso => { const x = baDate(iso); return x ? `${BA_MONTHS[x.m].slice(0, 3)} ${x.y}` : String(iso || ''); };   // Mar 2025

/* ---------- AI-generated risk, compact (judge.json ai_risk): state, monthly AI-marked vs all commits, the counts that
   decide whether outcomes can be compared, caveats; the full panel (ai_risk.js) one click away */
function baRisk(host) {
  const air = (D.judge || {}).ai_risk; if (!air || air.status === 'skipped') return;
  const s = el('section', 'ba-risk', null, { 'aria-label': 'AI-generated risk' });
  s.append(el('h2', null, 'AI-generated risk'));
  host.append(s);
  if (air.status !== 'ok' && air.status !== 'too_little_signal') { s.append(el('p', 'ba-note', 'Not computed for this run.', air.error ? { title: String(air.error).slice(0, 200) } : {})); return; }
  const ok = air.status === 'ok', C = air.counts || {}, T = air.thresholds || {};
  const st = el('span', 'ba-state' + (ok ? ' is-ok' : '')); st.append(el('i'), document.createTextNode(ok ? 'Enough signal to compare' : 'Too little signal to compare')); s.append(st);
  const lg = el('div', 'ba-leg'); [['k-ai', 'AI-marked'], ['k-all', 'all commits per month']].forEach(([c, t]) => { const x = el('span'); x.append(el('i', c), document.createTextNode(t)); lg.append(x); }); s.append(lg);
  try { s.append(baRiskChart(air)); } catch (e) { /* chart is optional; the counts below carry the facts */ }
  const kv = el('div', 'ba-kv'), row = (k, v) => { const d = el('div'); d.append(el('span', null, k)); const b = el('span'); v.forEach(x => b.append(typeof x === 'string' ? document.createTextNode(x) : x)); d.append(b); kv.append(d); };
  const since = baMonY(baMark());
  if (C.ai_marked_after_a != null) row(`AI-marked since ${since}`, [el('b', null, fmt(C.ai_marked_after_a)), ` of ${fmt(C.commits_after_a)}` + (C.commits_after_a ? ` (${(100 * C.ai_marked_after_a / C.commits_after_a).toFixed(1)}%)` : '')]);
  const tf = air.top_findings || []; if (tf.length) row('Fix-first files AI touched', [el('b', null, fmt(tf.filter(f => f.ai_touched).length)), ` of ${fmt(tf.length)}`]);
  if (ok) (air.outcomes || []).slice(0, 3).forEach(o => row(String(o.label || o.metric).replace(/\s*\([^)]*\)/g, '').replace(/ since A\b/, ` since ${since}`), [el('b', null, o.lift != null ? `${Number(o.lift).toFixed(2)}×` : '–'), o.ci95 ? ` (95%: ${Number(o.ci95[0]).toFixed(2)}–${Number(o.ci95[1]).toFixed(2)})` : '']));
  else row('Needed to compare', [`≥ ${fmt(T.min_ai_commits)} AI commits (have ${fmt(C.ai_marked_after_a)}), ≥ ${fmt(T.min_ai_touched_files)} files (have ${fmt(C.ai_touched_files_usable)})`]);
  s.append(kv);
  const cav = el('p', 'ba-cav', 'Lower bound. ', { title: 'Unmarked AI use is invisible here. Signal, not proof.' });
  const full = el('div', 'ba-risk-full', null, { id: 'ba-risk-full', hidden: '' });
  const n = (air.caveats || []).length, lab = n ? `All ${n} caveats →` : 'Full panel →';
  const b = el('button', 'link', lab, { type: 'button', 'aria-expanded': 'false', 'aria-controls': 'ba-risk-full' });
  b.onclick = () => { if (!full.childNodes.length && typeof renderAiRisk === 'function') renderAiRisk(full, air); const o = full.hidden; full.hidden = !o; b.setAttribute('aria-expanded', String(o)); b.textContent = o ? 'Hide the full panel' : lab; };
  cav.append(b); s.append(cav); host.append(full);   // the full panel is a full-width row under table + risk, not a 600px column
}
function baRiskChart(air) {
  const M = (air.monthly || []).filter(m => m && m.month).slice().sort((x, y) => String(x.month).localeCompare(String(y.month)));
  if (!M.length) throw new Error('no months');
  const W = 560, H = 128, T = 30, B = 18, bw = W / M.length, mx = Math.max(1, ...M.map(m => +m.commits || 0)), hh = v => (H - T - B) * (+v || 0) / mx;
  const svg = sv('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: 'ba-risk-svg', role: 'img', 'aria-label': `Commits per month, ${M[0].month} to ${M[M.length - 1].month}, AI-marked part in indigo` });
  M.forEach((m, i) => {
    const x = i * bw + 1.5, w = Math.max(1, bw - 3), g = sv('g');
    g.append(sv('rect', { x: x.toFixed(1), y: (H - B - hh(m.commits)).toFixed(1), width: w.toFixed(1), height: hh(m.commits).toFixed(1), class: 'b-all' }));
    if (+m.ai) g.append(sv('rect', { x: x.toFixed(1), y: (H - B - hh(m.ai)).toFixed(1), width: w.toFixed(1), height: Math.max(1, hh(m.ai)).toFixed(1), class: 'b-ai' }));
    g.append(sv('title', null, `${m.month}: ${fmt(m.ai || 0)} AI-marked of ${fmt(m.commits || 0)} commits`));
    svg.append(g);
  });
  const step = Math.max(1, Math.ceil(M.length / 8));
  M.forEach((m, i) => { if ((M.length - 1 - i) % step) return; svg.append(sv('text', { x: (i * bw + bw / 2).toFixed(1), y: H - 4, class: 'tk', 'text-anchor': 'middle' }, `${m.month.slice(2, 4)}·${m.month.slice(5, 7)}`)); });
  const at = d => { const k = M.findIndex(m => m.month === String(d || '').slice(0, 7)); return k < 0 ? null : k * bw + bw / 2; };
  let lastX = -1e9, row = 0;
  (air.instruction_files || []).slice().sort((p, q) => String(p.date).localeCompare(String(q.date))).forEach(f => {
    const x = at(f.date); if (x == null) return;
    const name = String(f.path || '').split('/').pop(), right = x < W - 90;
    row = x - lastX < 110 ? (row + 1) % 2 : 0; lastX = x;
    svg.append(sv('line', { x1: x.toFixed(1), x2: x.toFixed(1), y1: 4 + row * 13, y2: H - B, class: 'mk' }));
    const t = sv('text', { x: (x + (right ? 4 : -4)).toFixed(1), y: 13 + row * 13, class: 'mkt', 'text-anchor': right ? 'start' : 'end' }, name);
    t.append(sv('title', null, `${f.path} added ${f.date}`)); svg.append(t);
  });
  return svg;
}

const baPct = (a, b) => (a ? `${b >= a ? '+' : ''}${Math.round(1000 * (b - a) / a) / 10}%` : '');
const baInd = (s, k) => ((s && s.indicators) || {})[k];
const baDir = (a, b, up, down, same) => (a == null || b == null ? '' : b > a ? up : b < a ? down : same || 'same');
function baTable(A, B, ch, ru) {   // m3's before / after / reading table; the five drift.json figures carry [data-metric][data-snapshot]
  const t = el('table', 'ba-tab'), hr = el('tr');
  ['Measure', baMonY(A.date), 'Today', 'Change'].forEach(x => hr.append(el('th', null, x, { scope: 'col' })));
  t.append(el('thead')); t.tHead.append(hr);
  const tb = el('tbody'); t.append(tb);
  const row = (label, a, b, reading, title) => { const tr = el('tr', null, null, title ? { title } : {}); tr.append(el('th', null, label, { scope: 'row' }), a, b, el('td', 'ba-read', reading || '')); tb.append(tr); return tr; };
  const num = (v, digits) => el('td', 'tnum', v == null ? '–' : digits != null ? Number(v).toFixed(digits) : fmt(v));
  const pct = v => el('td', 'tnum', v == null ? '–' : `${Math.round(v * 1000) / 10}%`);
  const n = k => (ch[k] || []).length, J = D.judge || {}, bars = J.bars || {};
  let jr = 0, lastJ = null;   // the verdict's own measures first (judge.json), then the drift.json measures
  if (ru) { lastJ = row(`Imports breaking the ${fmt(ru.rules)} ArchUnit module rules`, num(ru.a), num(ru.b), baPct(ru.a, ru.b), `Plus ${fmt(ru.allowed)} now allowed (on the rules' own ignore lists). The red map lines also count layer rule breaks.`); jr++; }
  const tg = bars.tangle_share; if (tg && tg.size_a != null && tg.size_b != null) { lastJ = row('Largest service-level tangle (modules)', num(tg.size_a), num(tg.size_b), baPct(tg.size_a, tg.size_b)); jr++; }
  const sd = bars.self_admitted_debt; if (sd && sd.loc_a && sd.loc_b) { const a = 1000 * sd.a / sd.loc_a, b = 1000 * sd.b / sd.loc_b; lastJ = row('Self-admitted debt per kLOC', num(a, 3), num(b, 3), baPct(a, b), 'TODO/FIXME/HACK-style comments per 1,000 lines'); jr++; }
  if (lastJ) lastJ.classList.add('is-sep');
  row('Lines of code', baFig('loc', A), baFig('loc', B), baPct(A.loc, B.loc));
  row('Files', baFig('n_files', A), baFig('n_files', B), baPct(A.n_files, B.n_files));
  row('Modules', baFig('modules', A), baFig('modules', B), `${n('new_modules')} new, ${n('removed_modules')} removed`, 'Same HEAD module mapping in both snapshots (drift.py)');
  row('Module dependencies', baFig('edges', A), baFig('edges', B), `${n('new_edges')} new, ${n('removed_edges')} removed`, 'Module pairs with at least one import line');
  const la = baInd(A, 'cross_module_edges_per_module'), lb = baInd(B, 'cross_module_edges_per_module');
  if (la != null && lb != null) row('Dependencies per module', num(la, 1), num(lb, 1), baDir(la, lb, 'more coupled', 'less coupled'));
  row('Import cycles', baFig('cycles', A), baFig('cycles', B), `${n('new_cycles')} new, ${n('grown_cycles')} grown, ${n('resolved_cycles')} resolved`, 'All imports, tests included');
  const ca = baInd(A, 'loc_in_cycles_share'), cb = baInd(B, 'loc_in_cycles_share');
  if (ca != null && cb != null) row('Lines in import cycles', pct(ca), pct(cb), baDir(ca, cb, 'up', 'down'));
  const cl = bars.change_locality;
  if (cl && cl.before_a && cl.a_to_b) row('Modules touched per commit', num(cl.before_a.mean, 2), num(cl.a_to_b.mean, 2),
    { more: 'more modules per commit', fewer: 'fewer modules per commit', same: 'about the same' }[cl.change] || 'unknown', `Mean over the commits before March 2025, then March 2025 → today${cl.note ? `; ${cl.note}` : ''}`);
  const ma = baInd(A, 'commit_lines_median'), mb = baInd(B, 'commit_lines_median');
  if (ma != null && mb != null) row('Median commit, lines', num(ma), num(mb), baDir(ma, mb, 'bigger commits', 'smaller commits'), 'In the 6 months before each date');
  const ga = baInd(A, 'large_commit_share'), gb = baInd(B, 'large_commit_share');
  if (ga != null && gb != null) row('Commits of 500+ lines', pct(ga), pct(gb), baDir(ga, gb, 'harder to review', 'easier to review'), 'Share of commits in the 6 months before each date');
  const aa = baInd(A, 'ai_trailer_commits'), ab = baInd(B, 'ai_trailer_commits');
  if (aa != null && ab != null) row('AI co-author commits', num(aa), num(ab), 'lower bound', 'Commit messages naming an AI tool in the 6 months before each date; most AI-assisted commits carry no such line');
  const box = el('div', 'ba-tabwrap'); box.append(t); box.judgeRows = jr;
  return box;
}
function baHotspots(sec, B, ch) {   // never the raw churn x complexity product: both parts, ranked by it (drift.py order)
  const hs = (ch.emerging_hotspots || []).slice(0, 5); if (!hs.length) return;
  const top = new Map((B.top_hotspots || []).map(h => [h.file, h]));
  const ul = el('ul', 'mini ba-hot');
  hs.forEach(h => {
    const x = top.get(h.file) || {}, li = el('li');
    const name = h.file.split('/').pop() + (h.function ? ' · ' + String(h.function).split('::').pop() : '');
    li.append(el('span', 'f', name, { title: `${h.file}${h.line ? ':' + h.line : ''} (most complex function starts here)` }),
      el('span', 'tnum', x.churn != null ? `${fmt(x.churn)} lines changed · complexity ${fmt(x.ccn)}` : ''));
    ul.append(li);
  });
  sec.append(el('h2', null, 'New hotspots since March 2025', { title: 'Files that entered the top 10 of change × complexity: lines added and deleted in the 6 months before today, and the summed complexity (CCN) of the file.' }), ul);
}
function baDsm(sec) {   // the module dependency matrix stays one click away (delta_dsm.js); drawn at its own size
  const c = (D.judge || {}).change; if (!c || !c.dsm || typeof renderDeltaDsm !== 'function') return;
  const slot = el('div', 'ba-dsm', null, { id: 'ba-dsm', hidden: '' });
  const b = el('button', 'btn', 'Show dependency matrix', { type: 'button', 'aria-expanded': 'false', 'aria-controls': 'ba-dsm' });
  b.onclick = () => { if (!slot.childNodes.length) renderDeltaDsm(slot, c); const o = slot.hidden; slot.hidden = !o; b.setAttribute('aria-expanded', String(o)); b.textContent = o ? 'Hide dependency matrix' : 'Show dependency matrix'; };
  sec.append(b, slot);
}

/* ---------- R3: two network plots, <from date> vs Now. Static SVG at its own pixel size (text 12 px on screen), the
   Overview map's station positions (D.metro.stations), D.snap_edges[date] = [[domA, domB, imports]] per snapshot. */
const BN = { a: null, b: null, share: null };
function bnShare(m) {   // module -> [[domain, share of the module's lines today]] (a module can be split over domains)
  if (!BN.share) {
    BN.share = {};
    for (const d of Object.keys(DOM)) for (const mm of DOM[d].modules || []) (BN.share[mm] = BN.share[mm] || []).push([d, ((DOM[d].mod_loc || {})[mm]) || 1]);
    for (const k in BN.share) { const t = BN.share[k].reduce((s, x) => s + x[1], 0); BN.share[k] = BN.share[k].map(([d, w]) => [d, w / t]); }
    for (const k in DOMOF) if (!BN.share[k]) BN.share[k] = [[DOMOF[k], 1]];
  }
  return BN.share[m] || [];
}
function bnDates() {   // snapshot dates with domain-level import counts, oldest first
  const se = D.snap_edges || {}, tl = ((D.timeline || {}).snapshots || []).map(s => s.date), dr = ((D.drift || {}).snapshots || []).map(s => s.date);
  return [...new Set([...tl, ...dr, ...Object.keys(se)])].filter(d => Array.isArray(se[d])).sort();
}
function bnSnap(date, last) {   // {loc: {dom: lines}, has: Set, edges: Map(pairKey -> imports), total}
  const ds = (D.drift && D.drift.snapshots || []).find(s => s.date === date), ts = ((D.timeline || {}).snapshots || []).find(s => s.date === date);
  const loc = {}, edges = new Map();
  if (ds && !last) for (const [m, v] of Object.entries(ds.modules || {})) bnShare(m).forEach(([d, w]) => { loc[d] = (loc[d] || 0) + (v.loc || 0) * w; });
  else if (last) for (const d of Object.keys(DOM)) loc[d] = DOM[d].loc || 0;   // no drift snapshot: sizes unknown, circles stay small
  const list = (D.snap_edges || {})[date] || (last ? (D.dom && D.dom.edges) || [] : []);
  for (const [a, b, n] of list) { if (a === b || !DOM[a] || !DOM[b]) continue; const k = a < b ? a + '|' + b : b + '|' + a; edges.set(k, (edges.get(k) || 0) + (+n || 0)); }
  const has = new Set(ts && Array.isArray(ts.modules) && !last ? ts.modules.filter(d => DOM[d]) : Object.keys(loc).filter(d => loc[d] > 0));
  return { date, loc, has, edges, total: (ds && ds.loc) || (ts && ts.loc) || null };
}
function bnDomOfFile(p) { let best = null; for (const d of Object.keys(DOM)) for (const r of Object.values(DOM[d].roots || {})) if (r && p.startsWith(r + '/') && (!best || r.length > best[1])) best = [d, r.length]; return best && best[0]; }
function bnBreaks() {   // today's rule breaks per domain pair: D.dom.edge_files when there, else the rule_violation findings
  const out = new Map(), add = (a, b, n) => { if (!n || !a || !b || a === b || !DOM[a] || !DOM[b]) return; const k = a < b ? a + '|' + b : b + '|' + a; out.set(k, (out.get(k) || 0) + n); };
  const ef = (D.dom && D.dom.edge_files) || null;
  if (ef) { for (const [k, v] of Object.entries(ef)) { const [a, b] = k.split('|'); add(a, b, ((v && v.rule_breaks) || []).length); } return out; }
  for (const f of F) {
    if (f.kind !== 'rule_violation' || (f.rule_status || (f.facts || {}).rule_status || 'violation') !== 'violation') continue;
    for (const v of ((f.facts || {}).violations || [])) add((v.file && bnDomOfFile(v.file)) || f.dom, v.target_file && bnDomOfFile(v.target_file), 1);
  }
  return out;
}
function bnRulesSince() { const roa = (((D.judge || {}).decisions || {}).rules_on_a) || {}, ds = (roa.rows || []).map(r => r.date).filter(Boolean).sort(); return ds[0] || ((roa.manifest || {}).guard_added || {}).date || null; }
/* the red dashed lines (Overview map + Now network) come from the rule_violation findings (D.dom.edge_files[*].rule_breaks):
   mostly the Spring layer convention (web -> service -> repository), plus breaks of the repo's own declared (ArchUnit)
   module rules. The Before/after table counts the declared rules only (judge rules_on_a). One name for both legends. */
function rbSources() {
  const n = { layer: 0, declared: 0 };
  for (const v of Object.values((D.dom && D.dom.edge_files) || {})) for (const r of (v && v.rule_breaks) || []) n[/^declared/.test(String(r[2])) ? 'declared' : 'layer']++;
  return n;
}
function rbName() { const n = rbSources(); return n.layer && n.declared ? 'Layer + module rule breaks' : n.declared ? 'Module rule breaks' : 'Layer rule breaks'; }
function rbTip() {
  const n = rbSources(), p = [];
  if (n.layer) p.push(`${plural(n.layer, 'import line')} into a higher layer (web → service → repository)`);
  if (n.declared) p.push(`${plural(n.declared, 'import line')} against the repo's own ArchUnit module rules`);
  return `${p.join('; ')}. The Before/after table counts ArchUnit module rules only.`;
}
let BNCTX = null;
function bnTextW(t) { if (!BNCTX) { BNCTX = document.createElement('canvas').getContext('2d'); BNCTX.font = `12px ${getComputedStyle(document.body).fontFamily}`; } return BNCTX.measureText(t).width; }
const bnName = d => (typeof MapApi !== 'undefined' && MapApi.name ? MapApi.name(d) : d);
const bnLabel = (date, last) => last ? `Now (${baMon(date)})` : (() => { const x = baDate(date); return x ? `${BA_MONTHS[x.m]} ${x.y}` : date; })();
function baNet(box) {
  const sec = el('section', 'ba-net', null, { id: 'ba-net', 'aria-label': 'Module network at two dates' });
  const dates = bnDates(), last = dates[dates.length - 1], S0 = (D.drift || {}).snapshots || [];
  const now = last || (S0.length ? S0[S0.length - 1].date : '');
  let a = null; dates.forEach(d => { if (d <= baMark()) a = d; }); if (!a && dates.length > 1) a = dates[0];
  BN.a = a; BN.b = now;
  const hd = el('div', 'ba-net-h'), pair = el('div', 'ba-net-pair'), cap = el('p', 'ba-net-cap', '', { 'aria-live': 'polite' });
  hd.append(el('h2', null, 'What changed in the module network'));
  sec.append(hd, pair, cap);
  const mkSide = (key, lab) => {
    const p = el('div', 'ba-net-side'), top = el('div', 'ba-net-top');
    if (dates.length > 1) {
      const s = el('select', null, null, { id: 'ba-net-' + key, 'aria-label': lab });
      dates.forEach(d => { const o = el('option', null, bnLabel(d, d === last), { value: d }); if (d === BN[key]) o.selected = true; s.append(o); });
      s.onchange = () => { BN[key] = s.value; bnDraw(pair, cap); };
      top.append(s);
    } else top.append(el('b', null, bnLabel(now, true)));
    top.append(el('span', 'ba-net-sum')); p.append(top, el('div', 'ba-net-svg')); return p;
  };
  if (a) pair.append(mkSide('a', 'Left date'));
  pair.append(mkSide('b', 'Right date'));
  const lg = el('ul', 'ba-net-lg'), item = (cls, t, tip) => { const li = el('li', null, null, tip ? { title: tip } : {}); li.append(el('i', 'k ' + cls), el('span', null, t)); lg.append(li); };
  item('k-dot', 'size = lines', 'Circle area = lines of code at that date'); item('k-line', 'width = imports', 'Same scale on both sides');
  if (a) { item('k-new', 'new link'); item('k-grow', 'grew 2×+'); item('k-gone', 'removed'); }
  const rb = bnBreaks(), since = bnRulesSince();
  if (rb.size) item('k-rb', rbName(), `${rbTip()} Drawn on Now only${since ? ` (the ArchUnit rules exist since ${baDay(since)})` : ''}.`);
  sec.append(lg);
  if (!a) sec.append(el('p', 'ba-net-note', 'No per-snapshot import counts: only today\'s network.'));
  BN.rb = rb; BN.last = now;
  box.append(sec);
  requestAnimationFrame(() => bnDraw(pair, cap));
  let rw = 0; addEventListener('resize', () => { clearTimeout(rw); rw = setTimeout(() => { if (sec.offsetWidth) bnDraw(pair, cap); }, 150); });
}
function bnDraw(pair, cap) {
  const ST = (D.metro || {}).stations || {}, ids = Object.keys(DOM).filter(d => ST[d]);
  const sides = [...pair.children], keys = sides.length === 2 ? ['a', 'b'] : ['b'];
  const snaps = keys.map(k => bnSnap(BN[k], BN[k] === BN.last));
  const A = snaps.length === 2 ? snaps[0] : null, B = snaps[snaps.length - 1];
  const maxLoc = Math.max(1, ...snaps.flatMap(s => ids.map(d => s.loc[d] || 0))), maxW = Math.max(1, ...snaps.flatMap(s => [...s.edges.values()]));
  const xs = ids.map(d => ST[d].x), ys = ids.map(d => ST[d].y), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const W = Math.max(220, Math.floor(sides[0].clientWidth)), H = Math.round(Math.max(220, Math.min(Math.max(240, Math.min(440, innerHeight * 0.5)), W * (y1 - y0 + 60) / Math.max(1, x1 - x0 + 120))));
  const k = Math.min((W - 120) / Math.max(1, x1 - x0), (H - 60) / Math.max(1, y1 - y0)), kx = Math.min((W - 120) / Math.max(1, x1 - x0), k * 1.6);   // a tall layout may widen up to 1.6x
  const P = d => [W / 2 + (ST[d].x - (x0 + x1) / 2) * kx, H / 2 - 4 + (ST[d].y - (y0 + y1) / 2) * k];
  const rMax = Math.max(7, Math.min(14, k * 15)), R = v => 3 + (rMax - 3) * Math.sqrt(Math.max(0, v) / maxLoc), LW = n => 0.8 + 6.2 * Math.sqrt(n / maxW);
  const union = new Map(); snaps.forEach(s => s.edges.forEach((n, e) => union.set(e, Math.max(union.get(e) || 0, n))));
  const top = new Set([...union].sort((p, q) => q[1] - p[1]).slice(0, 45).map(x => x[0]));
  snaps.forEach((s, i) => {   // left: the network as it was (grey); right: the network now, its changes highlighted
    const right = i === snaps.length - 1 && !!A, isNow = s.date === BN.last, svg = sv('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `Module network on ${baDay(s.date)}` });
    const gE = sv('g', { class: 'ba-edges' }), gN = sv('g'), gL = sv('g', { class: 'ba-labs' }); svg.append(gE, gN, gL);
    const line = (e, cls, w) => { const [a, b] = e.split('|'), p = P(a), q = P(b); gE.append(sv('line', { x1: p[0].toFixed(1), y1: p[1].toFixed(1), x2: q[0].toFixed(1), y2: q[1].toFixed(1), class: cls, 'stroke-width': w.toFixed(1), 'data-e': e })); };
    const kinds = [];
    for (const e of top) {   // diff: new (indigo), gone (red dashed), grew >= 2x (indigo tint), unchanged (grey); drawn grey first, changes on top
      const n = s.edges.get(e) || 0, m = A ? A.edges.get(e) || 0 : n;
      if (!n && !m) continue;
      if (A && !right) { if (m) kinds.push(['e', e, m]); continue; }
      kinds.push([!A ? 'e' : n && !m ? 'e-new' : m && !n ? 'e-gone' : n >= 2 * m ? 'e-grow' : 'e', e, Math.max(n, m)]);
    }
    const rank = { e: 0, 'e-grow': 1, 'e-gone': 2, 'e-new': 3 };
    kinds.sort((p, q) => rank[p[0]] - rank[q[0]]).forEach(([c, e, n]) => line(e, c, LW(n)));
    if ((right || !A) && isNow) BN.rb.forEach((n, e) => line(e, 'e-rb', 1.6));
    const order = ids.slice().sort((p, q) => (s.loc[q] || 0) - (s.loc[p] || 0)), circ = {}, boxes = [];
    order.forEach(d => {   // stations first: labels avoid every other station's body
      const [x, y] = P(d), here = s.has.has(d), isNew = right && here && !A.has.has(d), gone = right && !here && A.has.has(d), r = here ? R(s.loc[d] || 0) : gone ? R(A.loc[d] || 0) : 5;
      const g = sv('g', { class: 'ba-st' + (here ? '' : gone ? ' gone' : ' absent') + (isNew ? ' new' : ''), 'data-d': d });
      g.append(sv('circle', { cx: x.toFixed(1), cy: y.toFixed(1), r: r.toFixed(1) }), sv('title', null, `${bnName(d)}: ${here ? fmt(Math.round(s.loc[d] || 0)) + ' lines' : 'not there yet'} on ${baDay(s.date)}`));
      gN.append(g); circ[d] = { x, y, r, isNew, g };
    });
    const hit = (b, own) => boxes.some(q => b[0] < q[2] && q[0] < b[2] && b[1] < q[3] && q[1] < b[3]) ||
      order.some(o => o !== own && circ[o].x + circ[o].r > b[0] && circ[o].x - circ[o].r < b[2] && circ[o].y + circ[o].r > b[1] && circ[o].y - circ[o].r < b[3]);
    order.forEach(d => {
      const { x, y, r, isNew, g } = circ[d], full = bnName(d), name = full.length > 24 ? full.slice(0, 23) + '…' : full;
      const w = bnTextW(name + (isNew ? ' new' : '')) + 2;
      const c = [[x - w / 2, y + r + 2], [x - w / 2, y - r - 16], [x + r + 3, y - 7], [x - r - 3 - w, y - 7], [x + r * 0.7 + 1, y + r * 0.7], [x - r * 0.7 - 1 - w, y + r * 0.7], [x + r * 0.7 + 1, y - r * 0.7 - 14], [x - r * 0.7 - 1 - w, y - r * 0.7 - 14]]
        .map(([lx, ly]) => [lx, ly, lx + w, ly + 14]).find(b => b[0] >= 1 && b[2] <= W - 1 && b[1] >= 1 && b[3] <= H - 1 && !hit(b, d));
      if (!c) { g.classList.add('nolab'); return; }
      boxes.push(c);
      const tx = sv('text', { x: ((c[0] + c[2]) / 2).toFixed(1), y: (c[1] + 11).toFixed(1), 'text-anchor': 'middle', class: 'ba-lab', 'data-d': d }, name);
      if (isNew) tx.append(sv('tspan', { class: 'ba-newtag', dx: 4 }, 'new'));
      gL.append(tx);
    });
    const side = sides[i], slot = side.querySelector('.ba-net-svg'); slot.replaceChildren(svg);
    const sum = side.querySelector('.ba-net-sum'); sum.textContent = `${s.total != null ? fmtK(s.total) + ' lines · ' : ''}${fmt(s.has.size)} modules · ${fmt(s.edges.size)} links`; sum.title = `${baDay(s.date)}: ${sum.textContent}; links = module pairs with at least one import`;
  });
  if (A) { const ne = [...B.edges.keys()].filter(e => !A.edges.has(e)).length, ge = [...A.edges.keys()].filter(e => !B.edges.has(e)).length;
    const nm = [...B.has].filter(d => !A.has.has(d)).length, gm = [...A.has].filter(d => !B.has.has(d)).length;
    let sm = pair.parentElement.querySelector('.ba-net-diff'); if (!sm) { sm = el('p', 'ba-net-diff tnum'); pair.before(sm); }
    sm.replaceChildren(el('b', null, `+${fmt(ne)} new links, −${fmt(ge)} removed, ${fmt(nm)} new modules, ${fmt(gm)} removed`), document.createTextNode(` · ${baMon(A.date)} → ${baMon(B.date)} · busiest 45 links drawn`)); }
  const hov = d => { pair.querySelectorAll('[data-d]').forEach(n => n.classList.toggle('is-hov', n.dataset.d === d)); pair.classList.toggle('has-hov', !!d);
    cap.textContent = d ? `${bnName(d)}: ${snaps.map(s => `${s.has.has(d) ? fmt(Math.round(s.loc[d] || 0)) + ' lines' : 'not there yet'} (${baMon(s.date)})`).join(' → ')}` : ''; };
  pair.onmouseover = e => { const g = e.target.closest('[data-d]'); hov(g ? g.dataset.d : null); };
  pair.onmouseleave = () => hov(null);
}

function baBonus(box) {   // issues per 1,000 lines at the AI marker vs now (timeline.json, like-for-like count): size-fair
  const T = D.timeline || {}, S = (T.snapshots || []).filter(x => x && x.loc), mk = String(T.marker || baMark());
  const A = S.find(x => String(x.date) >= mk), Z = S[S.length - 1]; if (!A || !Z || A === Z) return;
  const zf = Z.findings_like_for_like != null ? Z.findings_like_for_like : Z.findings;
  const a = 1000 * (A.findings || 0) / A.loc, z = 1000 * zf / Z.loc, ch = a ? (z - a) / a : 0, flat = Math.abs(ch) < 0.05;
  const sec = el('section', 'ba-bonus', null, { 'aria-label': 'Bonus: better or worse since AI' });
  const h = el('p', 'ba-bonus-a'), J = D.judge || {}, rate = String(J.verdict_rating || '');
  const word = { better: 'Better', worse: 'Worse', mixed: 'Mixed' }[rate] || (flat ? 'About the same' : ch > 0 ? 'Worse' : 'Better');
  h.append(el('span', 'ba-bonus-q', 'Better or worse since AI?'), el('b', null, word),   // one verdict: the judge's (same as the Overview)
    document.createTextNode(` · issues per 1,000 lines ${a.toFixed(2)} → ${z.toFixed(2)} (${ch >= 0 ? '+' : ''}${Math.round(ch * 100)}%)${rate && flat && rate !== 'mixed' ? '; per line it is flat, the verdict rests on the facts below' : ''}`));
  if (rate) h.dataset.rating = rate;
  sec.append(h); box.append(sec);
}

/* The LLM judgment on the bonus question (judge.json drift_judgment, repojudge drift-judge): validated text with
   superscript fact refs, up to 4 fact cards (key figure, one-line label, better/worse tone), file:line chips that open
   the code below. Hidden unless status is ok (unvalidated text is never shown). */
const DJ_TONE = { better: 'better', worse: 'worse', neutral: 'no clear change', context: 'context' };
function baJudgment(box) {
  const J = (D.judge || {}).drift_judgment;
  if (!J || J.status !== 'ok' || !J.text) return;
  const facts = {}; (J.facts || []).forEach(f => { facts[f.id] = f; });
  const order = []; String(J.text).replace(/\[(F\d+(?:\s*,\s*F\d+)*)\]/g, (_, ids) => { ids.split(',').forEach(i => { i = i.trim(); if (!order.includes(i)) order.push(i); }); return ''; });
  (J.cites || []).forEach(i => { if (!order.includes(i)) order.push(i); });
  const num = id => order.indexOf(id) + 1;
  const sec = el('section', 'dj', null, { 'aria-label': 'LLM judgment on the facts' });
  const placeOf = {}; (J.where || []).forEach(w => { placeOf[w.fact] = w; });
  const isHot = f => /^Emerging hotspot/.test(f.text || '');
  const cards = order.map(i => facts[i]).filter(f => f && f.big && !isHot(f)).slice(0, 4);
  const lit = id => sec.querySelectorAll(`[data-f="${id}"]`).forEach(n => n.classList.add('is-lit'));
  const unlit = () => sec.querySelectorAll('.is-lit').forEach(n => n.classList.remove('is-lit'));
  const p = el('p', 'dj-text'); let i = 0; const re = /\s*\[(F\d+(?:\s*,\s*F\d+)*)\]/g; let m;
  while ((m = re.exec(J.text))) {
    p.append(document.createTextNode(J.text.slice(i, m.index)));
    m[1].split(',').map(s => s.trim()).forEach(id => {
      const f = facts[id] || {}, r = el('sup', 'dj-ref', String(num(id)), { 'data-f': id, tabindex: '0', title: f.text || id });
      r.onmouseenter = r.onfocus = () => lit(id); r.onmouseleave = r.onblur = unlit; p.append(r);
    });
    i = m.index + m[0].length;
  }
  p.append(document.createTextNode(J.text.slice(i)));
  const row = el('div', 'dj-cards');
  cards.forEach(f => {
    const c = el('div', `dj-card is-${f.tone || 'neutral'}`, null, { 'data-f': f.id, title: f.text });
    const top = el('div', 'dj-card-top'); top.append(el('span', 'dj-n', String(num(f.id))), el('span', 'dj-tone', DJ_TONE[f.tone] || DJ_TONE.neutral));
    c.append(top, el('b', 'dj-big', f.big), el('span', 'dj-lb', f.label || ''));
    c.onmouseenter = () => lit(f.id); c.onmouseleave = unlit; row.append(c);
  });
  const code = el('div', 'dj-code');
  const where = el('div', 'dj-where');
  (J.where || []).forEach(w => {
    const b = el('button', 'ln-chip', `${base(w.file)}:${w.line}`, { type: 'button', 'data-key': `${w.file}:${w.line}:${w.line}`, 'aria-pressed': 'false', 'data-f': w.fact, title: `${w.file} line ${w.line} · ${(facts[w.fact] || {}).text || ''}` });
    b.onclick = () => { if (typeof Code === 'object' && Code && typeof Code.show === 'function') { Code.cur = null; Code.show(w.file, w.line, w.line, null, code); } };
    b.onmouseenter = () => lit(w.fact); b.onmouseleave = unlit; where.append(b);
  });
  const lab = el('p', 'dj-lab', `LLM judgment on ${order.length} facts · ${J.model || 'LLM'}`, { title: `Every number in the text was checked against the facts it cites; every file is from the analysis. Cached by packet hash ${J.hash || ''}.` });
  sec.append(lab, p);
  if (cards.length) sec.append(row);
  if ((J.where || []).length) { const wl = el('div', 'dj-wl'); wl.append(el('span', 'dj-wk', 'Where'), where); sec.append(wl, code); }
  baCaveats(sec, J, order, facts);
  box.append(sec);
}

/* 'What this does not prove': 3 caveats as grey chips, cited ones first (packet caveat facts = judge.json
   ai_risk.caveats verbatim) plus the validator's own limit; '+N more' opens the AI-risk full panel */
const djShort = t => String(t).replace(/^Caveat:\s*/, '').split(/[:;(]| — /)[0].trim().replace(/[.,]$/, '');
function baCaveats(sec, J, order, facts) {
  const air = (D.judge || {}).ai_risk || {}, all = air.caveats || [];
  const ids = (J.caveats || []).filter(i => facts[i]).sort((a, b) => (order.includes(b) - order.includes(a)));
  const items = ids.map(i => ({ text: facts[i].text.replace(/^Caveat:\s*/, ''), id: order.includes(i) ? i : null }))
    .concat((J.limits || []).map(t => ({ text: t, id: null })));
  const shown = items.slice(0, 3); if (!shown.length) return;
  const more = all.length + (J.limits || []).length - shown.length;
  const line = el('div', 'dj-cav'); line.append(el('span', 'dj-wk', 'What this does not prove'));
  const chips = el('div', 'dj-cav-chips');
  shown.forEach(c => {
    const s = el('span', 'dj-cav-chip', djShort(c.text), { title: c.text, tabindex: '0' });
    if (c.id) { s.dataset.f = c.id; s.prepend(el('span', 'dj-n', String(order.indexOf(c.id) + 1))); }
    chips.append(s);
  });
  if (more > 0 && all.length) {
    const b = el('button', 'link dj-cav-more', `+${more} more`, { type: 'button', title: 'All caveats in the AI-risk panel' });
    b.onclick = () => {
      const d = document.querySelector('#view-drift .ba-all'); if (d) d.open = true;
      const full = $('ba-risk-full'), t = document.querySelector('[aria-controls="ba-risk-full"]');
      if (full && full.hidden && t) t.click();
      (full || d || sec).scrollIntoView({ block: 'start', behavior: 'smooth' });
    };
    chips.append(b);
  }
  line.append(chips); sec.append(line);
}

/* everything below the hero (measures table, AI risk, timeline, change lists, intervals) in one closed <details>;
   built open so widths are measured, closed at the end of openDrift */
function baAll(box) {
  const d = el('details', 'ba-all', null, { open: '' });
  d.append(el('summary', 'ba-all-s', 'All measurements'));
  d.addEventListener('toggle', () => { if (d.open && dcy) dcy.resize(); });
  box.append(d); return d;
}

function openDrift() {
  const R = D.drift, box = $('view-drift');
  if (box.dataset.ready) { if (dcy) dcy.resize(); return; }
  box.dataset.ready = '1';
  const P = baPair();
  const left = el('div', 'ba', null, { id: 'ba' });
  left.append(baCompare(R, P));
  baRisk(left);
  baBonus(box);     // the bonus question, answered in one line
  baJudgment(box);  // the LLM judgment on the facts, the hero
  baNet(box);       // then the network, then and now
  const all = baAll(box);
  all.append(left);
  const tl = el('section', 'timeline', null, { 'aria-label': 'Snapshot timeline' });
  const TI = R.snapshots.map(baIssues), byIss = TI.every(Boolean);   // bars = issues when every snapshot has a count, else lines of code
  const hd = el('div', 'tl-h'); hd.append(el('span', null, byIss ? `Issues in ${R.snapshots.length} snapshots · number = issues found` : `Lines of code in ${R.snapshots.length} snapshots`,
    { title: (byIss ? 'Bar height and number = issues found at that date, architecture below, design above; issues per 1,000 lines in each tooltip. ' : '') + 'Click a snapshot to compare it with the one before.' }));
  tl.append(hd, baIssKey(TI, byIss)); all.append(tl);
  baTimeline(tl, R, byIss ? TI : null);
  // the compared pair's changes as readable lists; the module graph (labels only when zoomed in to >= 12 px) on request
  const draw = el('section', 'drawing is-lists', null, { 'aria-label': 'Changes between the two snapshots' });
  const tools = el('div', 'draw-tools'); tools.append(el('div', 'legend', null, { id: 'dtitle' }));
  const ctl = el('div', 'draw-ctl'); const lab = el('label', 'ctl range', 'Min. imports ');
  const r = el('input', null, null, { type: 'range', min: 1, max: 200, value: 1, id: 'dwmin' }); const o = el('output', null, '1');
  lab.append(r, o); ctl.append(lab); ctl.hidden = true;
  const glg = el('div', 'dleg');
  [['g-new', 'new'], ['g-cyc', 'in a new cycle'], ['g-gone', 'removed']].forEach(([c, t]) => { const s = el('span'); s.append(el('i', 'sw ' + c), el('span', null, t)); glg.append(s); });
  ctl.prepend(glg);
  const show = el('button', 'btn d-show', 'Show module graph', { type: 'button', 'aria-expanded': 'false', 'aria-controls': 'dcy' });
  tools.append(ctl, show); draw.append(tools);
  draw.append(el('div', 'ba-snap d-side', null, { id: 'dside', 'aria-live': 'polite' }));
  const gbox = el('div', null, null, { id: 'dcy' }); gbox.hidden = true; draw.append(gbox);
  show.onclick = () => {
    const on = gbox.hidden; gbox.hidden = !on; $('dside').hidden = on; ctl.hidden = !on; draw.classList.toggle('is-lists', !on);
    show.textContent = on ? 'Show the changes as lists' : 'Show module graph'; show.setAttribute('aria-expanded', String(on));
    if (on && !dcy) baGraph(R, r, o); else if (dcy) dcy.resize();
  };
  const more = el('div', 'ba-more');
  const P2 = R.snapshots[P.b], ch2 = (R.changes || []).find(c => c.from === R.snapshots[P.a].date && c.to === P2.date) || {};
  baIntervals(more, R); baHotspots(more, P2, ch2); baBorn(more, R); baDsm(more);
  const low = el('div', 'ba-low'); low.append(draw, more); all.append(low);
  selectSnap(P.b, P.a);
  if (D.judge && D.judge.drift_judgment && D.judge.drift_judgment.status === 'ok') all.open = false;   // the judgment leads; numbers on request
}
function baGraph(R, r, o) {   // built on first "Show module graph"
  const L0 = R.layout || { positions: {}, layer: {}, labels: {} };
  const L = Object.assign({}, L0, { positions: fitAspect(L0.positions || {}, $('dcy')) });
  const els = [];
  for (const m of Object.keys(L.positions)) {
    const p = L.positions[m], lay = L.layer[m] || 'tooling';
    els.push({ data: { id: m, label: L.labels[m] || m, color: (LAYER[lay] || { color: '#8a8f98' }).color }, position: { x: p[0], y: p[1] } });
  }
  const allE = new Map();
  R.snapshots.forEach(s => (s.edges || []).forEach(e => { const k = ekey(e[0], e[1]); allE.set(k, Math.max(allE.get(k) || 0, e[2] || 1)); }));
  for (const [k, w] of allE) { const [a, b] = k.split('\u0000'); if (L.positions[a] && L.positions[b]) els.push({ data: { id: 'e:' + k, source: a, target: b, w } }); }
  // labels render at >= 12 px or not at all (N3: hide below the floor, never shrink); zoom in to read them
  dcy = cytoscape({ container: $('dcy'), elements: els, layout: { name: 'preset', fit: true, padding: 30 }, autoungrabify: true, minZoom: 0.08, maxZoom: 3,
    style: [
      { selector: 'node', style: { width: 18, height: 18, 'background-color': e => tint(e.data('color'), 0.3), 'border-width': 1.5, 'border-color': 'data(color)', label: 'data(label)', 'font-size': 12, color: '#0a0a0b', 'text-valign': 'bottom', 'text-margin-y': 3, 'min-zoomed-font-size': 12, 'text-background-color': '#fff', 'text-background-opacity': 0.8, 'text-background-padding': 1 } },
      { selector: 'edge', style: { width: e => 0.6 + Math.log2(1 + e.data('w')) * 0.4, 'line-color': '#d4d4d8', 'target-arrow-shape': 'triangle', 'target-arrow-color': '#d4d4d8', 'arrow-scale': 0.55, 'curve-style': 'bezier', opacity: 0.4 } },
      { selector: '.absent', style: { display: 'none' } },
      { selector: 'node.new', style: { 'background-color': '#eef0ff', 'border-color': '#4338ca', 'border-width': 2.5 } },
      { selector: 'node.gone', style: { 'background-color': '#fafafa', 'border-color': '#a1a1aa', 'border-style': 'dashed', opacity: 0.7 } },
      { selector: 'node.ncyc', style: { 'border-color': '#0a0a0b', 'border-width': 3 } },
      { selector: 'edge.new', style: { 'line-color': '#4338ca', 'target-arrow-color': '#4338ca', opacity: 0.9, width: 2 } },
      { selector: 'edge.gone', style: { 'line-color': '#a1a1aa', 'target-arrow-color': '#a1a1aa', 'line-style': 'dashed', opacity: 0.6 } },
      { selector: '.weak', style: { display: 'none' } },
    ] });
  dcy.on('mouseover', 'node', e => { $('dtitle').dataset.base = $('dtitle').textContent; $('dtitle').textContent = e.target.data('label') + ' · ' + e.target.id(); });
  dcy.on('mouseout', 'node', () => { if ($('dtitle').dataset.base != null) $('dtitle').textContent = $('dtitle').dataset.base; });
  const ws = [...allE.values()].sort((a, b) => b - a); const def = ws.length > 80 ? ws[79] : 1;
  r.max = String(Math.max(2, Math.min(ws[0] || 2, 500))); r.value = String(Math.min(def, +r.max)); o.textContent = r.value;
  r.oninput = () => { o.textContent = r.value; selectSnap(DS.i, DS.base); };
  selectSnap(DS.i, DS.base);
}

/* ---------- the snapshot strip: bars = issues per snapshot (D.timeline.snapshots[].findings / .by_kind), stacked
   architecture (lower) / design (upper) / other (top), the issue count above each bar (it matches the bar height; the
   density per 1,000 lines is in the tooltip and the headline, since the code itself grew); without those counts the bars fall back to lines of code and a note says so. */
// architecture = between modules/files (judge level="architecture"); design = inside a file or function
const BA_ARCH = new Set(['cycle', 'quick_win', 'hub_file', 'hidden_coupling', 'rule_violation', 'rule_divergence', 'crossing', 'modularity_violation', 'unstable_interface', 'package_cycle', 'spreading_module']);
const BA_DESIGN = new Set(['complex_function', 'large_file', 'god_class', 'promiscuous_controller', 'fat_repository', 'meddling_service', 'hotspot_file']);
const baLevel = k => (BA_ARCH.has(k) ? 'a' : BA_DESIGN.has(k) || /^brain_/.test(k) ? 'd' : 'o');
function baIssues(s) {   // {n, a, d, o, odd: [unknown kinds], loc, per} for a drift snapshot, or null when the count is missing
  const t = ((D.timeline || {}).snapshots || []).find(x => x.date === s.date);
  if (!t || typeof t.findings !== 'number' || !isFinite(t.findings)) return null;
  const c = { a: 0, d: 0, o: 0, odd: [] };
  for (const [k, n] of Object.entries(t.by_kind || {})) { const l = baLevel(k); c[l] += +n || 0; if (l === 'o' && +n) c.odd.push(k); }
  const sum = c.a + c.d + c.o; if (t.findings > sum) { c.o += t.findings - sum; c.odd.push('not split by kind'); }
  const n = Math.max(t.findings, sum), loc = t.loc || s.loc || 0;
  return Object.assign(c, { n, loc, per: loc ? 1000 * n / loc : null });
}
const baPer = v => (v == null ? '–' : v >= 10 ? String(Math.round(v)) : v >= 1 ? v.toFixed(1) : v.toFixed(2));
function baIssKey(TI, byIss) {   // the bar key under the strip header: colour + stack position + name, never colour alone
  const k = el('div', 'tl-k');
  if (!byIss) { k.append(el('span', 'tl-note', 'No issue counts per snapshot: bars show lines of code.')); return k; }
  const odd = [...new Set(TI.flatMap(x => x.odd))], add = (cls, t, title) => { const s = el('span', null, null, title ? { title } : {}); s.append(el('i', 'sw ' + cls), el('span', null, t)); k.append(s); };
  add('tl-a', 'architecture', 'Lower part: cycles, hubs, coupling, rule breaks'); add('tl-d', 'design', 'Upper part: complex functions, large files, hotspots');
  if (TI.some(x => x.o)) add('tl-o', 'other', `Top part: ${odd.join(', ')} (in neither list the judge uses)`);
  return k;
}
function baTimeline(tl, R, TI) {   // drawn at the container's own pixel size: text is 12 px on screen, not stretched
  const W = Math.max(480, Math.round(tl.clientWidth - 36)), H = 128, Y = 94, HB = 52;
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'group', 'aria-label': 'Snapshots' });
  const ts = R.snapshots.map(s => Date.parse(s.date)), mk = Date.parse(baMark());
  const lo = Math.min(...ts, mk) - 864e5 * 20, hi = Math.max(...ts, mk) + 864e5 * 20;
  const X = t => 36 + (W - 72) * (t - lo) / (hi - lo || 1);
  const max = Math.max(1, ...R.snapshots.map((s, i) => (TI ? TI[i].n : s.loc) || 0));
  const mtxt = baDay(baMark()), boxes = [[X(mk) + 6, 2, X(mk) + 8 + bnTextW(mtxt), 16]];
  svg.append(sv('line', { x1: 16, x2: W - 16, y1: Y, y2: Y, stroke: '#e2e2e6', 'stroke-width': 1 }));
  svg.append(sv('line', { x1: X(mk), x2: X(mk), y1: 4, y2: Y + 10, stroke: '#a1a1aa', 'stroke-width': 1, 'stroke-dasharray': '2 2' }));
  svg.append(sv('text', { x: X(mk) + 6, y: 13, 'font-size': 12, fill: '#52525b' }, mtxt));
  const nums = [];
  R.snapshots.forEach((s, i) => {
    const q = TI && TI[i], x = X(ts[i]), h = HB * ((q ? q.n : s.loc) || 0) / max;
    const say = q ? `${fmt(q.n)} issues: ${fmt(q.a)} architecture, ${fmt(q.d)} design${q.o ? `, ${fmt(q.o)} other` : ''}; ${baPer(q.per)} per 1,000 lines (${fmt(q.loc)} lines)` : `${fmt(s.loc)} lines`;
    const g = sv('g', { class: 'snap', tabindex: 0, role: 'button', 'aria-label': `Snapshot ${s.date}: ${say}` });
    g.append(sv('title', null, `${baDay(s.date)}: ${say}`));
    if (q) {   // architecture at the bottom, design above, other on top; 1 px surface gap between parts
      let y = Y - 2;
      [['a', 'tl-a'], ['d', 'tl-d'], ['o', 'tl-o']].forEach(([key, cls]) => { const hh = q.n ? h * q[key] / q.n : 0; if (hh <= 0) return; g.append(sv('rect', { x: x - 7, y: (y - hh).toFixed(1), width: 14, height: hh.toFixed(1), class: cls })); y -= hh + 1; });
      nums.push([x, Y - 2 - h - (q.a && q.d ? 1 : 0), fmt(q.n), g]);
    } else g.append(sv('rect', { x: x - 7, y: Y - 2 - h, width: 14, height: h, rx: 2, fill: ts[i] >= mk ? '#4338ca' : '#e4e4e7' }));
    g.append(sv('circle', { cx: x, cy: Y, r: 4.5, fill: '#fff', stroke: '#a1a1aa', 'stroke-width': 1.25 }));
    if (i === R.snapshots.length - 1 || X(ts[i + 1]) - x > 54) g.append(sv('text', { x, y: Y + 24, 'font-size': 12, 'text-anchor': 'middle', fill: '#6b6b73' }, baMon(s.date)));
    g.onclick = () => selectSnap(i); g.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); selectSnap(i); } };
    svg.append(g);
  });
  nums.reverse().forEach(([x, top, t, g]) => {   // newest first; a number that would touch another moves up one line, else stays in the tooltip
    const w = bnTextW(t) + 4;
    const b = [top - 4, top - 18].map(y => [x - w / 2, y - 11, x + w / 2, y + 2]).find(b => b[1] >= 0 && !boxes.some(o => b[0] < o[2] && o[0] < b[2] && b[1] < o[3] && o[1] < b[3]));
    if (!b) return; boxes.push(b);
    g.append(sv('text', { x, y: b[3] - 2, 'font-size': 12, 'text-anchor': 'middle', class: 'tl-per' }, t));
  });
  tl.append(svg);
}

let BA_TAIL = null;
function baModName(m, R) {   // layout label 'java:account' -> 'account'; keeps '(java)' when another module has the same name
  const L = (R.layout || {}).labels || {}, full = String(L[m] || m);
  if (!BA_TAIL) { BA_TAIL = {}; const all = new Set(Object.keys(L)); R.snapshots.forEach(s => Object.keys(s.modules || {}).forEach(x => all.add(x)));
    all.forEach(x => { const t = baTail(String(L[x] || x)); BA_TAIL[t] = (BA_TAIL[t] || 0) + 1; }); }
  const t = baTail(full), pre = full.includes(':') ? full.split(':')[0] : '';
  return BA_TAIL[t] > 1 && pre ? `${t} (${pre})` : t;
}
function baTail(full) { const t = (full.includes(':') ? full.split(':').slice(1).join(':') : full).replace(/^removed:/, ''); return t === '(root)' ? 'root' : t.split('/').pop() || t; }
function selectSnap(i, base) {
  const R = D.drift, s = R.snapshots[i]; if (!s) return; DS.i = i;
  const d = snapDiff(i, base), wmin = +$('dwmin').value, pi = d.p ? R.snapshots.indexOf(d.p) : -1; DS.base = pi;
  document.querySelectorAll('.snap circle').forEach((c, k) => { c.setAttribute('fill', k === i ? '#0a0a0b' : k === pi ? '#4338ca' : '#fff'); c.setAttribute('stroke', k === i ? '#0a0a0b' : k === pi ? '#4338ca' : '#a1a1aa'); });
  if (dcy) dcy.batch(() => {
    dcy.elements().removeClass('new gone ncyc absent weak');
    dcy.nodes().forEach(n => { const m = n.id(); if (d.newMods.has(m)) n.addClass('new'); else if (d.goneMods.has(m)) n.addClass('gone'); else if (!d.mods.has(m)) n.addClass('absent'); if (d.cycMods.has(m)) n.addClass('ncyc'); });
    dcy.edges().forEach(e => { const k = ekey(e.data('source'), e.data('target')), w = d.E.get(k) || 0;
      if (!d.E.has(k) && !d.goneEdges.has(k)) { e.addClass('absent'); return; }
      if (d.goneEdges.has(k)) { e.addClass('gone'); if (e.data('w') < wmin) e.addClass('weak'); return; }
      if (w < wmin) { e.addClass('weak'); return; }
      if (d.newEdges.has(k)) e.addClass('new'); });
  });
  document.querySelectorAll('#view-drift .ba-iv li').forEach(li => { if (d.p && li.dataset.iv === d.p.date + '>' + s.date) li.setAttribute('aria-current', 'true'); else li.removeAttribute('aria-current'); });
  const tt = $('dtitle'); delete tt.dataset.base;
  tt.textContent = `${baMon(s.date)}${d.p ? ' vs ' + baMon(d.p.date) : ''} · ${fmt(s.loc)} lines · ${d.mods.size} modules`;
  const side = $('dside'); side.replaceChildren();
  side.append(el('h2', null, d.p ? `Changes ${baMon(d.p.date)} → ${baMon(s.date)}` : `Snapshot ${baMon(s.date)}`));
  if (!d.p) { side.append(el('p', null, 'First snapshot: nothing to compare yet.')); return; }
  const pills = el('div', 'd-sub');
  [['g', plural(d.newMods.size, 'new module')], ['o', plural(d.newEdges.size, 'new dependency', 'new dependencies')], ['r', plural(d.ch && d.ch.new_cycles ? d.ch.new_cycles.length : 0, 'new cycle')], ['x', plural(d.goneMods.size, 'removed module')], ['x', plural(d.goneEdges.size, 'removed dependency', 'removed dependencies')]].forEach(([c, t]) => pills.append(el('span', 'pill ' + c, t)));
  side.append(pills);
  const lst = (title, items, fn, n = 5) => {   // the first n, the rest one click away
    if (!items.length) return; const ul = el('ul', 'mini');
    items.forEach((x, k) => { const li = el('li'); fn(li, x); if (k >= n) li.hidden = true; ul.append(li); });
    if (items.length > n) { const li = el('li', 'mini-more'), b = el('button', 'link', `+${fmt(items.length - n)} more`, { type: 'button', 'aria-expanded': 'false' });
      b.onclick = () => { const o = b.getAttribute('aria-expanded') !== 'true'; [...ul.children].forEach((c, k) => { if (k >= n && c !== li) c.hidden = !o; }); b.setAttribute('aria-expanded', String(o)); b.textContent = o ? 'Show fewer' : `+${fmt(items.length - n)} more`; };
      li.append(b); ul.append(li); }
    side.append(el('h3', null, title), ul);
  };
  const lab = m => baModName(m, R);
  const pairs = [...d.newEdges].map(k => k.split('\u0000')).sort((p, q) => (d.E.get(ekey(q[0], q[1])) || 0) - (d.E.get(ekey(p[0], p[1])) || 0));   // heaviest first
  const noise = m => /(^|[:/])\.[\w-]/.test(String(m)) || String(m) === '(root)' || /\(tool\)$/.test(String(lab(m)));   // .github, .claude, .devcontainer: tooling, not architecture
  lst('New modules', [...d.newMods].filter(m => !noise(m)), (li, m) => li.append(el('span', null, lab(m), { title: (((R.layout || {}).labels || {})[m] || m) })));
  lst('New dependencies', pairs, (li, [a, b]) => li.append(el('span', null, `${lab(a)} → ${lab(b)}`, { title: `${((R.layout || {}).labels || {})[a] || a} → ${((R.layout || {}).labels || {})[b] || b}` }), el('span', 'tnum', plural(d.E.get(ekey(a, b)) || 0, 'import'))));
  lst('New cycles', ((d.ch && d.ch.new_cycles) || []).filter(c => !c.some(noise)), (li, c) => li.append(el('span', null, c.map(lab).join(' ⇄ '))));
}

/* ---------- ONE verdict for March 2025 -> today: the judge's A/B verdict (judge.json), the same one the Overview shows */
function baRules() {   // today's rules applied to March 2025 (judge.json decisions.rules_on_a), as the Overview's hero fact
  if (typeof shRules === 'function') { try { return shRules(); } catch (e) { /* fall through to our own reading */ } }
  const roa = (((D.judge || {}).decisions || {}).rules_on_a) || {};
  if (!(roa.rows || []).length || (!roa.violations_a && !roa.violations_b)) return null;
  return { a: +roa.violations_a || 0, b: +roa.violations_b || 0, allowed: roa.rows.reduce((n, r) => n + (+r.frozen_b || 0), 0), rules: roa.rules || roa.rows.length };
}
function baVerdict(sec) {   // the verdict is the h1; returns the rules reading and the verdict facts for the table
  const j = D.judge || null;
  const said = j && typeof j.verdict === 'string' ? j.verdict.trim() : '';
  if (!said) { sec.append(el('h1', 'ba-verdict none', 'Before vs after March 2025'), el('p', 'ba-dek', 'No judge run, so no verdict: below are the measurements.')); return { ru: null, facts: [] }; }
  const v = el('h1', 'ba-verdict', said);
  if (j.verdict_rating) v.dataset.rating = j.verdict_rating;
  v.title = 'The judge\'s before/after verdict (judge.json), weighing every measure from March 2025 to today; the Overview shows the same one.';
  sec.append(v);
  return { ru: baRules(), facts: (j.verdict_facts || []).slice() };
}

/* ---------- per interval (B9): every drift.json change, phrased as a fact about import cycles in that interval, its
   reason one click away. These describe cycles only, so they never stand against the verdict above. */
function baCycMods(s) { const m = new Set(); (s && s.cycles || []).forEach(c => c.forEach(x => m.add(x))); return m.size; }
function baShare(s) { const v = s && s.indicators && s.indicators.loc_in_cycles_share; return v == null ? null : Math.round(v * 1000) / 10; }
function baKindText(c, A, B) {
  const n = (c.new_cycles || []).length, g = (c.grown_cycles || []).length, r = (c.resolved_cycles || []).length;
  const mods = `${fmt(baCycMods(A))} → ${fmt(baCycMods(B))} modules in cycles`;
  if (c.verdict === 'decay') return n || g ? `Decay: cycles grew, ${mods}${n ? ` (${n} new)` : ''}` : `Decay: more code in cycles, ${baShare(A)}% → ${baShare(B)}% of lines`;
  if (c.verdict === 'mixed') {   // drift.py: tangle up (new/grown cycles, or share up) and down (resolved, or share down)
    const sa = baShare(A), sb = baShare(B), share = `lines in cycles ${sa}% → ${sb}%`;
    const up = n + g ? `${n + g} cycle${n + g === 1 ? '' : 's'} new or grown` : share, down = r ? `${r} resolved` : share;
    return `Mixed: ${up}, but ${down}`;
  }
  if (c.verdict === 'growth') {
    const dm = Object.keys(B.modules || {}).length - Object.keys(A.modules || {}).length, dl = A.loc ? Math.round(1000 * (B.loc - A.loc) / A.loc) / 10 : 0;
    return `Growth: ${dm >= 0 ? '+' : ''}${dm} modules, lines ${dl >= 0 ? '+' : ''}${dl}%, no cycle grew`;
  }
  return `${c.verdict}: ${c.verdict_why || ''}`;
}
function baIntervals(box, R) {
  const chs = R.changes || []; if (!chs.length) return;
  const at = d => R.snapshots.findIndex(x => x.date === d);
  const ul = el('ul', 'ba-iv');
  chs.forEach((c, q) => {
    const k = at(c.to), f = at(c.from), A = R.snapshots[f], B = R.snapshots[k];
    const li = el('li', c.kind === 'ai_marker_vs_latest' ? 'is-span' : null, null, { 'data-iv': c.from + '>' + c.to });
    const when = el('button', 'ba-iv-when', `${baMon(c.from)} → ${k === R.snapshots.length - 1 ? 'today' : baMon(c.to)}${c.kind === 'ai_marker_vs_latest' ? ' (whole span)' : ''}`, { type: 'button', title: `Show ${c.from} → ${c.to} in the drawing` });
    when.onclick = () => selectSnap(k, f);
    const kind = el('span', 'verdict v-' + c.verdict, baKindText(c, A || {}, B || {}), { 'data-drift-kind': c.verdict, 'data-from': c.from, 'data-to': c.to });
    const why = el('p', 'ba-iv-why', `Rule (drift.py): ${c.verdict_why || ''}. In this interval: ${c.summary || ''}; ${baCycMods(A)} → ${baCycMods(B)} modules and ${baShare(A)}% → ${baShare(B)}% of lines in cycles.`, { id: 'ba-why-' + q, hidden: '' });
    const wb = el('button', 'link ba-why', 'why', { type: 'button', 'aria-expanded': 'false', 'aria-controls': 'ba-why-' + q });
    wb.onclick = () => { const o = why.hidden; why.hidden = !o; wb.setAttribute('aria-expanded', String(o)); };
    li.append(when, kind, wb, why); ul.append(li);
  });
  box.append(el('h2', null, 'Import cycles per interval', { title: 'Cycle changes only (the verdict above weighs every measure). Decay = more or bigger import cycles, or more code inside them; growth = bigger without more tangle; mixed = both.' }), ul);
}
function baBorn(box, R) {   // same HEAD module mapping in every snapshot: a module missing earlier is "born after <date>"
  const born = R.snapshots.filter(x => (x.born || []).length); if (!born.length) return;
  const ul = el('ul', 'mini');
  born.forEach(x => { const li = el('li'); li.append(el('span', null, `${x.born.length} of today's modules born after ${x.date}`, { title: x.born.join('\n') }), el('span', 'tnum', `${(x.removed || []).length} removed since`)); ul.append(li); });
  box.append(el('h2', null, 'Module births'), ul);
}

// AI-generated risk (judge.json ai_risk): one plain sentence; the bonus chart + tables (judge/ai_risk.js) one click away
