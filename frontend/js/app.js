'use strict';
/* repojudge report. Repo-derived strings only via textContent (el()); hrefs only via safeHref(). */
const $ = id => document.getElementById(id);
function el(tag, cls, txt, attrs) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (txt != null) e.textContent = String(txt);
  if (attrs) for (const k in attrs) e.setAttribute(k, attrs[k]);
  return e;
}
const fmt = n => (n == null ? '–' : Number(n).toLocaleString('en-US'));
const fmtK = n => n == null ? '–' : n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + 'M' : n >= 1e4 ? Math.round(n / 1e3) + 'k' : n >= 1e3 ? (n / 1e3).toFixed(1) + 'k' : String(n);
const plural = (n, w, ws) => `${fmt(n)} ${n === 1 ? w : (ws || w + 's')}`;
const KIND1 = { rule_violation: 'rule violation', quick_win: 'quick win', cycle: 'cycle', hub_file: 'hub file', complex_function: 'complex function',
  hotspot_file: 'hotspot', hidden_coupling: 'hidden coupling', large_file: 'large file' };
const LAYER = {}; (D.layers || []).forEach(l => { LAYER[l.id] = l; });
const SIDE = { web: 'webapp', backend: 'server', shared: 'shared', mobile: 'mobile', test: 'test', tooling: 'tooling' };
const MODS = D.modules || {};
const DOM = (D.dom && D.dom.domains) || {};
const DOMOF = (D.dom && D.dom.domain_of) || {};
const layerOf = m => (MODS[m] ? MODS[m].layer : 'tooling');
const base = p => String(p || '').split('/').pop();
/* human name of a module: "exam · webapp" (folder name + side) */
function nice(m) { if (!m) return '–'; if (m === '(root)') return 'repo root'; const L = layerOf(m); return `${base(m)} · ${SIDE[L] || L}`; }
const F = D.findings || [];
const FBYID = new Map(F.map((f, i) => [f.id, i]));
const S = { view: 'overview', kinds: new Set(), layers: new Set(), q: '', ids: null, idsLabel: '', domain: null, sel: -1, open: {}, dim: null };

function safeHref(u) { return typeof u === 'string' && /^https:\/\/github\.com\//.test(u) ? u : null; }
function permalink(e) {
  if (!D.base) return null;
  const p = String(e.file).split('/').map(encodeURIComponent).join('/');
  return safeHref(`${D.base}/${p}#L${parseInt(e.start, 10)}-L${parseInt(e.end, 10)}`);
}
function tint(hex, a) { const n = parseInt(hex.slice(1), 16); const r = n >> 16, g = (n >> 8) & 255, b = n & 255; const m = c => Math.round(c + (255 - c) * (1 - a)); return `rgb(${m(r)},${m(g)},${m(b)})`; }

/* ---------- icons: authored 16px SVG, one stroke weight */
const SVGNS = 'http://www.w3.org/2000/svg';
const ICON = {
  cycle: ['M12.6 5.4A5 5 0 0 0 3.2 7', 'M3.4 10.6A5 5 0 0 0 12.8 9', 'M12.9 2.6v2.9H10', 'M3.1 13.4v-2.9H6'],
  quick_win: ['M5.6 5.2 13.5 12.6', 'M5.6 10.8 13.5 3.4', 'C4 4 1.7', 'C4 12 1.7'],
  complex_function: ['M4.5 2.5v11', 'M4.5 5.5c0 2.5 7 1.5 7 4.5v3.5', 'C11.5 3.5 1.3'],
  hotspot_file: ['M1.5 8.5h2.8l2-5.5 3.2 10 2-4.5h3'],
  hub_file: ['C8 8 2.1', 'M8 1.8v4', 'M8 10.1v4.1', 'M1.8 8h4', 'M10.1 8h4.1'],
  large_file: ['M4 1.75h5.25l3 3v9.5H4z', 'M9 1.75V5h3.25', 'M6 8.25h4', 'M6 10.75h4'],
  hidden_coupling: ['M6.6 9.4 9.4 6.6', 'M7.2 4.6l1.1-1.1a2.6 2.6 0 0 1 3.7 3.7l-1.1 1.1', 'M8.8 11.4l-1.1 1.1a2.6 2.6 0 0 1-3.7-3.7l1.1-1.1'],
  rule_violation: ['M8 1.6l5.2 2v4.1c0 3.3-2.3 5.4-5.2 6.8-2.9-1.4-5.2-3.5-5.2-6.8V3.6z', 'M8 5.2v3.6', 'M8 10.9v.1'],
  info: ['C8 8 6.2', 'M8 7.4v3.8', 'M8 5v.1'],
  arrow: ['M3 8h10', 'M9 4l4 4-4 4'],
  ext: ['M9.5 2.5h4v4', 'M13.5 2.5 7.5 8.5', 'M12 9.5v4H2.5V4h4'],
  map: ['M1.8 3.8l4-1.6 4.4 1.6 4-1.6v10l-4 1.6-4.4-1.6-4 1.6z', 'M5.8 2.2v10', 'M10.2 3.8v10'],
  chev: ['M6 4l4 4-4 4'],
  copy: ['M5.5 5.5h7.75v7.75H5.5z', 'M10.5 5.5V2.75H2.75v7.75H5.5'],
};
function icon(name, cls) {
  const s = document.createElementNS(SVGNS, 'svg');
  s.setAttribute('viewBox', '0 0 16 16'); s.setAttribute('class', 'ic' + (cls ? ' ' + cls : '')); s.setAttribute('aria-hidden', 'true');
  for (const d of ICON[name] || ICON.info) {
    let p;
    if (d[0] === 'C') { const [x, y, r] = d.slice(1).trim().split(' ').map(Number); p = document.createElementNS(SVGNS, 'circle'); p.setAttribute('cx', x); p.setAttribute('cy', y); p.setAttribute('r', r); }
    else { p = document.createElementNS(SVGNS, 'path'); p.setAttribute('d', d); }
    s.append(p);
  }
  return s;
}

/* ---------- action model: every finding -> verb + target + effort + impact + why + steps (presentation only) */
const ruleStatus = f => f.rule_status || (f.facts || {}).rule_status || null;
const ruleSource = f => f.rule_source || (f.facts || {}).rule_source || null;
function effortOf(n, s, m) { return n == null ? null : n <= s ? 'S' : n <= m ? 'M' : 'L'; }
function evFor(f, re) { return (f.evidence || []).find(e => re.test(e.why || '')) || null; }
function cycleMods(f) { return ((D.cycles || []).find(c => c.id === f.id) || {}).modules || f.modules || []; }
function act(f) {
  const x = f.facts || {}; const t = String(f.title || '');
  const r = { verb: 'Review', target: t, effort: null, effortWhy: '', impact: '', why: '', steps: [] };
  const commits = x.commits != null ? x.commits : x.file_commits;
  if (f.kind === 'cycle' && !x.part_of_cycle && (x.cuts || []).length) {
    const c0 = x.cuts[0], n = cycleMods(f).length;
    Object.assign(r, { verb: 'Cut', target: `${nice(c0.src)} → ${nice(c0.dst)}`, effort: 'S', effortWhy: `${plural(c0.imports, 'import')} to remove first; ${fmt(x.cut_imports)} in ${fmt(x.cuts.length)} cuts make it fully acyclic`,
      impact: `first step out of a ${n}-module cycle`,
      why: `${n} modules import each other in a loop (${fmt(x.n_import_edges)} imports), so none of them can be changed, tested or released alone. The cheapest first cut is ${plural(c0.imports, 'import')}.` });
    r.steps = x.cuts.slice(0, 3).map((c, k) => ({ text: `Remove ${plural(c.imports, 'import')} from ${nice(c.src)} to ${nice(c.dst)}`, ev: evFor(f, new RegExp('cut #' + (k + 1) + '\\b')) || (k === 0 ? f.evidence[0] : null) }));
    r.steps.push({ text: `Keep going: ${fmt(x.cuts.length)} cuts (${plural(x.cut_imports, 'import')}) make the whole group acyclic${x.top_offender ? `; most come from ${nice(x.top_offender.module)} (${fmt(x.top_offender.cut_imports)})` : ''}` });
  } else if (f.kind === 'cycle') {
    const c0 = (x.cuts || [])[0] || {}; const ms = cycleMods(f);
    Object.assign(r, { verb: 'Cut', target: `${nice(c0.src)} → ${nice(c0.dst)}`, effort: effortOf(c0.imports, 5, 50), effortWhy: `${plural(c0.imports, 'import')} to change`,
      impact: `breaks the ${ms.map(base).join(' ⇄ ')} loop`,
      why: `${ms.map(nice).join(' and ')} import each other: ${fmt(x.n_import_edges)} imports in total, only ${plural(c0.imports, 'import')} in the weak direction. Removing those makes the dependency one-way.` });
    r.steps = [{ text: `Remove the ${plural(c0.imports, 'import')} from ${nice(c0.src)} to ${nice(c0.dst)}`, ev: f.evidence[0] },
      { text: 'Move the imported type down into the module both can depend on, or invert the call with an interface' }];
  } else if (f.kind === 'quick_win') {
    const freed = x.modules_freed || 0;
    Object.assign(r, { verb: 'Move', target: `${plural(x.effort_imports, 'import')} out of ${nice(x.module)}`, effort: effortOf(x.effort_imports, 5, 50), effortWhy: `${plural(x.effort_imports, 'import')} to change`,
      impact: `frees ${plural(freed, 'module')} from the cycle (${x.tangle_before} → ${x.tangle_after})`,
      why: `${nice(x.module)} pulls itself into the big cycle through only ${plural(x.effort_imports, 'import')}. Changing them takes ${plural(freed, 'module')} out of the tangle (${x.tangle_before} → ${x.tangle_after} modules).` });
    r.steps = (x.edges || []).slice(0, 4).map(e => ({ text: `Stop ${nice(e.src)} importing ${nice(e.dst)} (${plural(e.imports, 'import')})`, ev: evFor(f, new RegExp('[/>]' + base(e.dst).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ' \\(')) }));
    r.steps.push({ text: 'Move the shared type into this module or a lower one, then re-run repojudge to confirm the cycle shrank' });
  } else if (f.kind === 'complex_function') {
    const m = /Complex function (.+?)(?: in .+?)? \(/.exec(t); const fn = m ? m[1] : 'this function';
    const fl = base((f.evidence[0] || {}).file || '');
    Object.assign(r, { verb: 'Split', target: fl ? `${fn.split('::').pop()} in ${fl}` : fn, effort: effortOf(x.nloc, 80, 250), effortWhy: `${fmt(x.nloc)} lines of code`,
      impact: `${fmt(x.ccn)} decision paths (cyclomatic complexity; we flag above 15)`,
      why: `${fn} has a cyclomatic complexity of ${x.ccn}: ${x.ccn} independent paths in ${fmt(x.nloc)} lines, so full branch testing needs about ${x.ccn} test cases. It changed in ${plural(commits, 'commit')} in the window.` });
    r.steps = [{ text: `Extract each top-level branch of ${fn} into a named function`, ev: f.evidence[0] }, { text: 'Cover the extracted paths with tests before moving more logic' }, { text: 'Target: every function at CCN 15 or below' }];
  } else if (f.kind === 'hotspot_file') {
    const file = base((f.evidence[0] || {}).file);
    Object.assign(r, { verb: 'Refactor', target: file, effort: effortOf(x.decisions, 100, 250), effortWhy: `${fmt(x.decisions)} decision points in the file`,
      impact: `${plural(x.commits, 'commit')} by ${plural(x.authors, 'author')}`,
      why: `${file} changed in ${plural(x.commits, 'commit')} by ${plural(x.authors, 'person', 'people')} in the window and holds ${fmt(x.decisions)} decision points. Complex code that is edited constantly is where change costs most.` });
    r.steps = [{ text: 'Write characterization tests for its current behaviour', ev: null }, { text: 'Start with its most complex function', ev: f.evidence[0] }, { text: 'Split the file by responsibility so parallel edits stop colliding' }];
  } else if (f.kind === 'hub_file') {
    const file = base((f.evidence[0] || {}).file);
    Object.assign(r, { verb: 'Stabilise', target: file, effort: 'M', effortWhy: 'API change with many callers',
      impact: `${fmt(x.fan_in_prod)} files in ${plural(x.dependent_modules, 'module')} depend on it`,
      why: `${fmt(x.fan_in_prod)} production files in ${plural(x.dependent_modules, 'module')} import ${file}, yet it changed in ${plural(x.commits, 'commit')}. Each change can ripple to all of them.` });
    r.steps = [{ text: 'Freeze its public surface (interface or DTO) that dependents use', ev: f.evidence[0] }, { text: 'Move frequently changing logic into a separate class' }, { text: `Cut its own ${plural(x.fan_out, 'import')} where possible` }];
  } else if (f.kind === 'large_file') {
    const file = base((f.evidence[0] || {}).file);
    Object.assign(r, { verb: 'Split', target: file, effort: effortOf(x.loc, 1500, 3000), effortWhy: `${fmt(x.loc)} lines`,
      impact: `${fmt(x.loc)} lines, ${plural(x.n_functions, 'function')}`,
      why: `${file} has ${fmt(x.loc)} lines (we flag above 1,000) and ${plural(x.n_functions, 'function')}. Large files collect unrelated changes and merge conflicts.` });
    r.steps = [{ text: 'Group its functions by responsibility', ev: f.evidence[0] }, { text: 'Move each group into its own file' }];
  } else if (f.kind === 'hidden_coupling') {
    const a = base((f.evidence[0] || {}).file), b = base((f.evidence[1] || {}).file);
    Object.assign(r, { verb: 'Make explicit', target: `${a} ↔ ${b}`, effort: 'S', effortWhy: 'two files',
      impact: `changed together ${x.co_commits}× (${Math.round((x.confidence || 0) * 100)}%)`,
      why: `${a} and ${b} changed in the same commits ${x.co_commits} times (${Math.round((x.confidence || 0) * 100)}% of the time) but neither imports the other: an unwritten contract that breaks silently.` });
    r.steps = [{ text: 'Generate one from the other (e.g. from an OpenAPI schema)', ev: f.evidence[0] }, { text: 'Or add a test that fails when they diverge', ev: f.evidence[1] }];
  } else if (f.kind === 'rule_violation') {
    const rule = f.rule || x.rule || x.rule_text || '';
    const st = ruleStatus(f), src = ruleSource(f);
    Object.assign(r, { verb: st === 'violation' || !st ? 'Fix' : 'Review', target: t, effort: effortOf(x.imports || x.n_imports, 5, 50), effortWhy: x.imports ? plural(x.imports, 'import') : '',
      impact: st === 'sanctioned' ? 'allowed by the repo\'s rules' : st === 'frozen' ? 'known and frozen' : 'breaks the repo\'s own rule',
      why: `${src === 'declared' ? 'The repository declares' : 'The repository\'s own convention implies'} this rule${rule ? ': ' + (typeof rule === 'string' ? rule : JSON.stringify(rule)) : ''}. This code ${st === 'sanctioned' ? 'is an explicitly allowed exception.' : st === 'frozen' ? 'breaks it, but the break is frozen (tolerated, should not grow).' : 'breaks it.'}` });
    r.steps = [{ text: 'Remove or move the offending dependency', ev: f.evidence[0] }];
  } else {
    r.why = f.rank_reason || f.rank_reason_derived || '';
    r.steps = f.evidence[0] ? [{ text: 'Inspect the cited lines', ev: f.evidence[0] }] : [];
  }
  r.commits = commits;
  return r;
}
const ACT = new Map(); const actOf = i => { if (!ACT.has(i)) ACT.set(i, act(F[i])); return ACT.get(i); };
function domainOfF(f) { return f.dom !== undefined ? f.dom : (DOMOF[f.home] || null); }

/* ---------- Fix first: the 3 best-ranked issues of distinct kinds */
function fixFirst(n = 3) {
  const out = [], kinds = new Set();
  const rv = F.findIndex(f => f.kind === 'rule_violation' && (ruleStatus(f) || 'violation') === 'violation');
  if (rv >= 0) { out.push(rv); kinds.add('rule_violation'); }
  for (let i = 0; i < F.length && out.length < n; i++) {
    const f = F[i]; if (kinds.has(f.kind) || (f.role && f.role !== 'prod')) continue;
    kinds.add(f.kind); out.push(i);
  }
  return out;
}
// order comes from report.py fix_first() (same list as report.md); the JS rule is only a fallback for old payloads
const FIX = D.fix_first ? D.fix_first.map(id => FBYID.get(id)).filter(i => i != null) : fixFirst();
/* ---------- Fix first rows: judge top 5, each row ≤ 2 lines.
   Line 1: file name + effort. Line 2: a plain why with numbers + T·S·H (witnesses: Team rule, Science, History).
   No smell names, PR numbers or full paths here: those live in the evidence card. The whole row is the trace button (first button in the li). */
const NFIND = (((D.metrics || {}).findings_count) || {}).findings ?? F.length;   // the one findings count (results.json metrics)
const JCARD = new Map((((D.judge || {}).findings) || []).map(c => [c.id, c]));   // judge card per finding id (same ids as results.json)
const jcardOf = f => (f && JCARD.get(f.id)) || null;
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monYear = (s, long) => { const m = /^(\d{4})-(\d{2})/.exec(String(s || '')); if (!m) return ''; const n = MON[+m[2] - 1]; return long ? `${['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][+m[2] - 1]} ${m[1]}` : `${n} ${m[1]}`; };
const SINCE_A = monYear(((D.judge || {}).a || {}).spec || ((D.judge || {}).a || {}).date);
const lastSeg = s => String(s || '').split('/').pop();
/* measured facts per detector, in plain words: [row phrase (short) or null, fact lines for the evidence card] */
const DET_FACTS = {
  promiscuous_controller: x => [`${fmt(x.routes)} routes, ${fmt(x.services)} service types`, [`${fmt(x.routes)} routes in one controller`,
    x.ctor_params != null ? `${fmt(x.services)} service types used; the constructor takes ${plural(x.ctor_params, 'parameter')}, ${fmt(x.ctor_services)} of them services`
      : `${fmt(x.services)} service types imported`]],
  brain_controller: x => [`complexity ${fmt(x.wmc)}, limit ${fmt(Math.round(x.bar))}`, [`complexity ${fmt(x.wmc)} (WMC), repo limit ${fmt(Math.round(x.bar))}`, `${fmt(x.repositories)} repositories injected`]],
  god_class: x => [`${fmt(x.methods)} methods, ${fmt(x.loc)} lines`, [`${fmt(x.methods)} methods, ${fmt(x.loc)} lines, complexity ${fmt(x.wmc)}`, `depends on ${fmt(x.fan_out)} other classes`]],
  modularity_violation: x => [`changes with ${lastSeg((x.modules || [])[1])} ${fmt(x.co_changes)}×, no import`, [`changed with ${(x.modules || [])[1] || 'another module'} ${fmt(x.co_changes)}×, no import`]],
  crossing: x => [`${fmt(x.fan_in)} importers, imports ${fmt(x.fan_out)}`, [`imported by ${fmt(x.fan_in)} files, imports ${fmt(x.fan_out)}`, `co-changes with ${fmt(x.co_in)} importers, ${fmt(x.co_out)} imports`]],
  unstable_interface: x => [x.fan_in != null ? `${fmt(x.co_changing_dependents)} of ${fmt(x.fan_in)} dependents change with it` : `${fmt(x.co_changing_dependents)} dependents change with it`,
    [x.fan_in != null ? `${fmt(x.co_changing_dependents)} of its ${fmt(x.fan_in)} dependents co-change` : `${fmt(x.co_changing_dependents)} dependents co-change with it`]],
  rule_divergence: x => [`${fmt(x.import_lines)} imports not declared in ${lastSeg(x.manifest)}`, [`${fmt(x.import_lines)} imports in ${plural(x.importers, 'file')} not declared in ${lastSeg(x.manifest) || 'the manifest'}`]],
};
function detFacts(f) {
  const x = f.facts || {};
  const nested = Object.keys(x).some(k => DET_FACTS[k] && x[k] && typeof x[k] === 'object' && !Array.isArray(x[k]));
  const parts = nested ? Object.keys(x).filter(k => DET_FACTS[k]).map(k => [k, x[k]]) : (DET_FACTS[f.kind] ? [[f.kind, x]] : []);
  const card = jcardOf(f); const order = (card && card.detectors) || [];
  parts.sort((a, b) => (order.indexOf(a[0]) + 1 || 99) - (order.indexOf(b[0]) + 1 || 99));
  return parts.map(([k, v]) => { try { return DET_FACTS[k](v); } catch (_) { return null; } }).filter(Boolean);
}
/* history witness "7 changes since A (top quarter starts at 3); …" -> [7, "top quarter starts at 3"] */
function histChanges(card) {   // per-file churn of the card's own file (history.file_changes); the top-quarter bar only when the number is that file's
  const h = card && card.witnesses && card.witnesses.history; if (!h) return null;
  if (typeof h.file_changes === 'number') return h.file_changes > 0 ? [h.file_changes, h.changes === h.file_changes ? bar(h.why) : ''] : null;
  const m = /^(\d+) changes since A(?: \(([^)]*)\))?/.exec(h.why || '');
  return m && !h.peak_file ? [+m[1], m[2] || ''] : null;
}
const bar = why => ((/\((top quarter starts at \d+)\)/.exec(why || '') || [])[1] || '');
const WIT = [['team', 'T', 'Team: breaks the repo’s own rule'], ['science', 'S', 'Science: a published design rule'], ['history', 'H', 'History: measurable change cost']];
function witMark(card) {   // contract: .fx-w > i.on | i.off, one letter each
  const w = (card && card.witnesses) || {};
  const s = el('span', 'fx-w', null, { role: 'img', 'aria-label': `Witnesses: ${WIT.map(([k, , t]) => `${t.split(':')[0]} ${w[k] ? 'yes' : 'no'}`).join(', ')}` });
  WIT.forEach(([k, L, t]) => s.append(el('i', w[k] ? 'on' : 'off', L, { title: `${t}${w[k] ? '' : ' (no)'}` })));
  return s;
}
function rowWhy(f, a) {
  const d = detFacts(f), h = histChanges(jcardOf(f));
  const bits = [];
  if (d.length) bits.push(d[0][0]);
  if (h) bits.push(`${plural(h[0], 'change')}${SINCE_A ? ' since ' + SINCE_A : ''}`);
  if (!bits.length) bits.push(a.impact || keyNums(f).map(([v, k]) => `${v} ${k}`).slice(0, 2).join(', '));
  return bits.filter(Boolean).join(' · ');
}
/* rows into ol#fix: li[data-fid] > button.fx-go (FIRST control) > .fx-n, .fx-l1 (.fx-file, .fx-eff), .fx-l2 (.fx-why, .fx-w).
   The header line (#fix-sub, #all-issues) is the shell's. */
/* Fix first = the judge top N (D.fix_n, `judge --top N`, default 5): the strip shows the first FIX_ROWS rows; for N > FIX_ROWS
   a last row "+M more" (li.fx-more, no data-fid) opens the Findings list kept to the Fix-first entries. */
const FIX_ROWS = 5;
function renderFix() {
  const ol = $('fix'); if (!ol) return; ol.replaceChildren();
  FIX.slice(0, FIX_ROWS).forEach((i, k) => {
    const f = F[i], a = actOf(i), card = jcardOf(f), e0 = f.evidence[0] || {};
    const li = el('li', null, null, { 'data-fid': f.id });
    if (Fix.sel === f.id) li.setAttribute('aria-current', 'true');
    const file = base(e0.file) || a.target;
    const ef = f.effort || a.effort, ew = f.effort_why || a.effortWhy;
    const why = rowWhy(f, a);
    const b = el('button', 'fx-go', null, { type: 'button', title: `${file}${ef ? ` · effort ${ef}${ew ? ' (' + ew + ')' : ''}` : ''}\n${why}`, 'aria-label': `Fix first ${k + 1}: ${file}${ef ? ', effort ' + ef : ''}. ${why}. Show its evidence and code` });
    const l1 = el('span', 'fx-l1'); l1.append(el('span', 'fx-file', file));
    if (ef) l1.append(el('span', 'fx-eff', `effort ${ef}`, { title: `Effort ${ef}: ${ew} (our estimate from the measured facts, not measured time)` }));
    const l2 = el('span', 'fx-l2'); l2.append(el('span', 'fx-why', why)); if (card) l2.append(witMark(card));
    b.append(el('span', 'fx-n', k + 1, { 'aria-hidden': 'true' }), l1, l2);
    b.onclick = () => Fix.select(f.id);
    b.onmouseenter = () => { if (typeof hiliteDomain === 'function') hiliteDomain(domainOfF(f)); };
    b.onmouseleave = () => { if (typeof hiliteDomain === 'function') hiliteDomain(typeof PIN !== 'undefined' ? PIN : null); };
    li.append(b); ol.append(li);
  });
  const more = FIX.length - FIX_ROWS;
  if (more > 0) {
    const li = el('li', 'fx-more'), b = el('button', 'link', `+${more} more`, { type: 'button', title: `Fix first has ${FIX.length} entries (the judge's top ${FIX.length}); show all of them in Findings` });
    b.onclick = fixOpenAll; li.append(b); ol.append(li);
  }
}

/* "+M more": the Findings tab kept to the Fix-first entries (in Fix-first order: they lead the list). Findings has no such
   filter of its own, so its passes/active/clear/setMode are wrapped once; Clear filters or a mode switch ends it. */
function fixOpenAll() {
  const FL = typeof Findings === 'object' && Findings ? Findings : null;
  if (typeof go === 'function') go('issues'); else if (typeof setView === 'function') setView('issues');
  if (!FL || typeof FL.passes !== 'function') return;
  if (!FL.ffWrapped) {
    const ff = new Set(FIX), ps = FL.passes, ac = FL.active, cl = FL.clear, sm = FL.setMode;
    FL.passes = function (k) { return (!this.ffOnly || this.mode !== 'all' || ff.has(k)) && ps.call(this, k); };
    FL.active = function () { return (!!this.ffOnly && this.mode === 'all') || ac.call(this); };
    FL.clear = function () { this.ffOnly = false; return cl.apply(this, arguments); };
    FL.setMode = function (m) { this.ffOnly = false; return sm.apply(this, arguments); };
    FL.ffWrapped = true;
  }
  if (typeof FL.init === 'function') FL.init();
  FL.setMode('all'); FL.ffOnly = true; FL.sig = '';
  if (typeof FL.chips === 'function') FL.chips();
  FL.render();
}

/* Fix.select(fid): the trace click (shared API). Rows stay where they are; the selected one is marked. */
const Fix = {
  sel: null,
  select(fid) {
    const i = FBYID.get(fid); if (i == null) return;
    if (typeof FC === 'object' && FC && FC.click) return;   // a station-plan file click opens the file card (detail.js), not a trace
    Fix.sel = fid;
    document.querySelectorAll('#fix li[data-fid]').forEach(li => { if (li.dataset.fid === fid) li.setAttribute('aria-current', 'true'); else li.removeAttribute('aria-current'); });
    if (S.view !== 'overview') setView('overview');
    const traced = typeof Motion === 'object' && Motion && typeof Motion.trace === 'function';   // Motion.trace lights the map itself
    if (!traced) { if (typeof Map.light === 'function') Map.light(fid); else Fix.pin(F[i]); }   // map focus mode, else the wave-1 domain pin
    showEvidence(i);   // detail.js: evidence card + evidence[0] code, synchronously (code in view on the first frame)
    if (traced) Motion.trace(fid);
  },
  pin(f) {   // fallback until metro.js lands: highlight d:<dom> on L1 (graph.js helpers)
    if (typeof ensureDomainMap !== 'function') return;
    ensureDomainMap(); if (typeof DM !== 'undefined' && DM.d && typeof renderDomainTop === 'function') renderDomainTop();
    const d = domainOfF(f); if (typeof PIN !== 'undefined') PIN = d && DOM[d] ? d : null;
    if (typeof hiliteDomain === 'function') hiliteDomain(d && DOM[d] ? d : null);
  },
};

/* ---------- back to the landing (R3): "×" / "Back to overview" on a card, Esc on a card, the Overview tab (click or 1).
   Restores the page as it opened: #insp empty (the hero facts show), the map at the L1 network fitted with no focus mode,
   no Fix-first row marked, no hash. The map is called defensively (metro.js may change): Map.up / clear / fit if present. */
function goHome() {
  if (typeof FC === 'object' && FC) FC.click = false;
  const was = Fix.sel, act0 = document.activeElement, insp = $('insp');
  const lost = !act0 || act0 === document.body || (insp && insp.contains(act0));
  try { if (typeof Motion === 'object' && Motion && typeof Motion.stop === 'function') Motion.stop(); } catch (e) { /* motion is optional */ }
  Fix.sel = null;
  document.querySelectorAll('#fix li[data-fid][aria-current]').forEach(li => li.removeAttribute('aria-current'));
  if (typeof Findings === 'object' && Findings && Findings.sel) { Findings.sel = null; if (typeof Findings.mark === 'function') try { Findings.mark(); } catch (e) { /* list not drawn */ } }
  if (S.view !== 'overview' && typeof setView === 'function') setView('overview');
  const M = typeof Map === 'function' ? Map : null, lvl = () => (M && typeof M.level === 'function' ? M.level() : null);
  try {   // going up restores the network's own first viewport; at the network already, fit it
    const atTop = !lvl() || /^(top|network)$/.test(lvl());
    for (let k = 0; k < 3 && M && typeof M.up === 'function' && !/^(top|network)$/.test(lvl() || 'top'); k++) M.up();
    if (lvl() && !/^(top|network)$/.test(lvl()) && typeof renderDomainTop === 'function') renderDomainTop();
    if (M && typeof M.clear === 'function') M.clear();
    // the landing's own camera when the map box is the size it had then (again once the layout settled), else a fresh fit
    const cam = () => { const cy = homeCy(); if (!cy || !HOME.vp || cy.width() !== HOME.w || cy.height() !== HOME.h || Fix.sel || !/^(top|network)$/.test(lvl() || 'top')) return false;
      cy.viewport(HOME.vp); return true; };
    if (!cam() && atTop && M && typeof M.fit === 'function') M.fit();
    const g = ++HOME.gen; setTimeout(() => { if (HOME.gen === g && !(insp && insp.children.length)) cam(); }, 180);
  } catch (e) { if (typeof console !== 'undefined') console.warn('map home:', e && e.message); }
  if (typeof hiliteDomain === 'function') try { hiliteDomain(null); } catch (e) { /* map not drawn */ }
  if (insp) { insp.replaceChildren(); insp.scrollTop = 0; }   // after the map: going up may put a parked card back
  if (typeof Code === 'object' && Code) Code.cur = null;
  setHash('');
  if (lost) requestAnimationFrame(() => {   // after the map's own returnFocus (one frame)
    const b = (was && document.querySelector(`#fix li[data-fid="${CSS.escape(was)}"] button`)) || $('tab-overview');
    if (b) b.focus({ preventScroll: true });
  });
}
Fix.home = goHome;
const HOME = { vp: null, w: 0, h: 0, gen: 0 };
const homeCy = () => { try { return typeof dm !== 'undefined' && dm && typeof dm.viewport === 'function' ? dm : null; } catch (e) { return null; } };
function homeSnap() {   // the landing camera, taken at the first pointer or key input (the layout has settled by then)
  HOME.gen++; const cy = homeCy(); if (HOME.vp || !cy || !cy.width() || window.__ready !== true) return;
  const M = typeof Map === 'function' && typeof Map.level === 'function' ? Map.level() : 'top'; if (!/^(top|network)$/.test(M) || location.hash) return;
  HOME.vp = { zoom: cy.zoom(), pan: Object.assign({}, cy.pan()) }; HOME.w = cy.width(); HOME.h = cy.height();
}
['pointerdown', 'keydown', 'wheel'].forEach(t => document.addEventListener(t, homeSnap, { capture: true, passive: true }));
document.addEventListener('click', e => { if (e.target.closest && e.target.closest('#tab-overview')) goHome(); });
document.addEventListener('keydown', e => {
  if (e.key !== '1' || e.metaKey || e.ctrlKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
  goHome();
});

/* ---------- popover (fixed, escapes overflow) */
let popFor = null;
function togglePop(anchor, build) {
  const p = $('pop');
  if (popFor === anchor) { closePop(); return; }
  closePop(); popFor = anchor; anchor.setAttribute('aria-expanded', 'true');
  p.replaceChildren(build()); p.hidden = false;
  const r = anchor.getBoundingClientRect(); const w = Math.min(420, window.innerWidth - 24);
  p.style.width = w + 'px';
  p.style.left = Math.max(12, Math.min(window.innerWidth - w - 12, r.left - 12)) + 'px';
  const h = p.offsetHeight; const below = r.bottom + 8;
  p.style.top = (below + h < window.innerHeight - 8 ? below : Math.max(8, r.top - h - 8)) + 'px';
}
function closePop() { const p = $('pop'); p.hidden = true; if (popFor) popFor.setAttribute('aria-expanded', 'false'); popFor = null; }
document.addEventListener('click', e => { if (popFor && !$('pop').contains(e.target)) closePop(); });

/* views, routing, keyboard and boot live in shell.js; setHash stays here (used by graph.js, detail.js, structure.js, shell.js) */
function setHash(h) { history.replaceState(null, '', h ? '#' + h : location.pathname + location.search); }
