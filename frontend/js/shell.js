'use strict';
/* shell.js. Public API: Shell.tab(id), Demo.next().
   Classic script, top-level names only, loaded last (render.py APP_FILES): its boot(), setView(), go(), routeHash(),
   keysHelp() and renderHow() replace the older ones in app.js (function declarations: the last one wins).
   Own names start with "sh" / "SH_"; other work packages are called defensively (typeof checks), never assumed:
   Map.* / ensureDomainMap, Motion.*, renderFix / Fix.select / Code.show, openDrift.
   Every repo-derived string goes through el()/textContent. Every figure comes from the payload, never typed in. */

const SH_VIEWS = ['overview', 'issues', 'drift', 'how'];          // the four tabs
const SH_GONE = { arch: 'overview', structure: 'overview', judge: 'overview' };   // removed tabs (D3) land on Overview
const SH_DEMO_STEPS = ['funnel', 'cost', 'rules', 'replay', 'trace'];            // demo beats 1..5
const SH_RM = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------- small helpers */
const shJ = () => D.judge || null;
const shM = () => D.metrics || {};
const shFn = name => { try { return typeof window[name] === 'function' ? window[name] : null; } catch (e) { return null; } };
function shCall(obj, fn, ...args) {   // obj: a top-level const of another file, passed by value (may be undefined)
  if (obj && typeof obj[fn] === 'function') { obj[fn](...args); return true; }
  return false;
}
const shMap = () => (typeof Map !== 'undefined' && Map && typeof Map.light === 'function' ? Map : null);
const shMotion = () => (typeof Motion !== 'undefined' ? Motion : null);
const shFix = () => (typeof Fix !== 'undefined' ? Fix : null);
const shPy = x => (Number.isInteger(x) ? x.toFixed(1) : String(x));      // 1 -> "1.0", as run.json records it
const shBase = p => String(p || '').split('/').pop();
function shUsd(v) {
  if (v == null || !isFinite(v)) return '–';
  if (v < 0.01) return '$' + v.toFixed(4);
  if (v < 1) return '$' + v.toFixed(3);
  return '$' + Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function shTimes(x) { return x >= 10 ? fmt(Math.round(x)) : String(Math.round(x * 10) / 10); }
function shMonth(iso) {
  const d = new Date(String(iso).slice(0, 10) + 'T12:00:00Z');
  if (isNaN(d)) return String(iso || '');
  return d.toLocaleString('en-US', { month: 'short', timeZone: 'UTC' }) + " '" + String(d.getUTCFullYear()).slice(2);
}
function shMonthLong(iso) {
  const d = new Date(String(iso).slice(0, 10) + 'T12:00:00Z');
  return isNaN(d) ? String(iso || '') : d.toLocaleString('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' });
}
function shFixFirst() {   // [{i, f, file}] in report.fix_first order (judge top 5, D2)
  return (D.fix_first || []).map(id => FBYID.get(id)).filter(i => i != null).map(i => ({ i, f: F[i], file: ((F[i].evidence || [])[0] || {}).file || '' }));
}
function shSafe(name, fn) { try { fn(); } catch (e) { console.error(`shell: ${name} failed: ${e && e.message}`); } }

/* ---------- facts the landing needs, each from one source */
// the real token figure (N1): cold analyze LLM tokens + cold judge LLM tokens (run.json); before the backend records a
// cold judge run, the judge's own ledger (judge.json llm_usage) stands in and the tooltip says so
function shTokens() {
  const C = (D.run || {}).cold || {}, a = C.llm_usage || {}, cj = C.judge && typeof C.judge === 'object' ? C.judge : null;
  const ju = (shJ() || {}).llm_usage || {};
  const an = (+a.prompt_tokens || 0) + (+a.completion_tokens || 0);
  if (cj) {
    const l = cj.llm || {};
    return { n: an + (+l.tokens_in || 0) + (+l.tokens_out || 0), usd: (+a.cost || 0) + (+l.usd || +l.cost || 0), model: l.model || ju.model || shM().llm_model,
      calls: l.calls, why: `cold run: analyze ${fmt(an)} + judge ${fmt((+l.tokens_in || 0) + (+l.tokens_out || 0))} tokens (run.json)`, on: true };
  }
  const jn = (+ju.tokens_in || 0) + (+ju.tokens_out || 0);
  const on = !!(ju.enabled || an || shM().llm_enabled);
  return { n: an + jn, usd: (+a.cost || 0) + (+ju.usd || 0), model: ju.model || shM().llm_model, calls: ju.calls, on,
    why: `analyze ${fmt(an)} tokens (run.json, cold) + judge ${fmt(+ju.tokens_in || 0)} in / ${fmt(+ju.tokens_out || 0)} out (judge.json ledger)` };
}
// cost receipt: same model on both sides; "measured" only when the measured model is priced for the
// whole repo too, else "planned" from llm_plan (one model present in both tables)
function shCost() {
  const j = shJ(); if (!j) return null;
  const whole = (j.whole_repo_cost || {}).usd || {}, plan = (j.llm_plan || {}).est_usd || {}, lu = j.llm_usage || {};
  if (lu.usd > 0 && isFinite(whole[lu.model])) return { label: 'measured', model: lu.model, ours: lu.usd, whole: whole[lu.model], x: whole[lu.model] / lu.usd, calls: lu.calls };
  const both = Object.keys(whole).filter(m => isFinite(plan[m]) && plan[m] > 0).sort();
  if (!both.length) return null;
  const m = both[0];
  return { label: 'planned', model: m, ours: plan[m], whole: whole[m], x: whole[m] / plan[m], calls: (j.llm_plan || {}).calls };
}
function shRules() {   // today's rules applied to March 2025 (judge.json decisions.rules_on_a); null when 0 -> 0 or none
  const roa = ((shJ() || {}).decisions || {}).rules_on_a || {};
  if (!(roa.rows || []).length || (!roa.violations_a && !roa.violations_b)) return null;
  return { a: +roa.violations_a || 0, b: +roa.violations_b || 0, allowed: roa.rows.reduce((n, r) => n + (+r.frozen_b || 0), 0), rules: roa.rules || roa.rows.length };
}
function shFunnel() {
  const j = shJ(); if (!j || !j.funnel) return null;
  const fu = j.funnel, top = (j.top || []).length;
  const merged = fu.merged != null ? fu.merged : Math.max(0, (fu.candidates || 0) - (fu.survived || 0) - (fu.suppressed || 0));
  return { candidates: fu.candidates || 0, rejected: fu.suppressed || 0, merged, survived: fu.survived || 0, top };
}
function shOwnUnresolved() {   // imports of the repo's own packages by name that the resolver left open (n8n)
  const M = shM(), u = M.unresolved_by_root || {}, name = String(D.repo || '').toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  if (!name) return null;
  const re = new RegExp('^@?' + name + '[-/]');
  const own = Object.entries(u).filter(([k]) => re.test(k.toLowerCase())).sort((a, b) => b[1] - a[1]);
  const n = own.reduce((s, [, v]) => s + v, 0);
  return n && n >= 0.1 * (M.imports_resolved_internal || Infinity) ? { n, roots: own.slice(0, 3).map(([k]) => k), more: own.length - 3 } : null;
}

/* ---------- header: repo · sha · facts · run-twice badge · real token figure · ? */
function shHeader() {
  const M = shM();
  $('repo').textContent = D.repo; document.title = `Aletheia · ${D.repo}`;
  $('sha').textContent = M.head ? M.head.slice(0, 7) : ''; $('sha').title = M.head ? `Analysed commit ${M.head}` : '';
  const facts = $('facts'); facts.replaceChildren();
  [[fmtK(M.loc), 'lines'], [fmt(M.n_modules), 'modules'], [fmt(M.n_files), 'files']].forEach(([v, k]) => {
    const s = el('span'); s.append(el('b', 'tnum', v), document.createTextNode(' ' + k)); facts.append(s); });
  const ir = M.internal_resolution_rate != null ? Math.round(M.internal_resolution_rate * 1000) / 10 + '%' : null;
  facts.title = `${fmt(M.n_commits)} commits in the ${(D.run || {}).window_months || 6}-month window${ir ? `; ${ir} of in-repo imports resolved` : ''}. Same commit, same report.`;
  const box = $('badges'); box.replaceChildren();
  const rb = (D.run || {}).robust;
  if (rb && rb.same_commit) {
    const j = rb.same_commit.top10_jaccard, ok = j === 1 && rb.same_commit.same_order, vs = rb['vs_HEAD~20'], ff = rb.fix_first;
    const tip = 'Run twice on the same commit in separate processes (different hash seeds, LLM off): the same top 10 in the same order.' +
      (ff && (ff.runs || []).length >= 2 ? ` Fix first: ${ff.runs.length} separate judge runs gave the same 5 in the same order.` : '') +
      (vs ? ` Against HEAD~20 (20 commits earlier): top-10 Jaccard ${shPy(vs.top10_jaccard)}.` : '');
    const b = el('span', 'robust ' + (ok ? 'ok' : 'bad'), ok ? 'Run twice: identical (Jaccard 1.0)' : `Run twice: top-10 Jaccard ${shPy(j)}`, { title: tip, tabindex: '0' });
    if (ok) b.insertAdjacentHTML('afterbegin', '<svg viewBox="0 0 12 12" width="11" height="11" aria-hidden="true"><path d="M2.5 6.3l2.4 2.4 4.6-5" stroke="currentColor" stroke-width="1.7" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>');
    box.append(b);
  }
  const t = shTokens();
  const tk = el('span', 'tokens' + (t.on ? '' : ' off'), null, { 'data-tokens': String(t.n), tabindex: '0',
    title: t.on ? `${t.why}${t.model ? '; model ' + t.model : ''}${t.calls != null ? `; ${fmt(t.calls)} calls` : ''}. The LLM only judges the top findings, never the whole repo.` : 'No LLM call was made for this report: every text is deterministic.' });
  tk.append(document.createTextNode(t.on ? 'LLM ' : 'LLM off · '), el('b', 'tnum', fmt(t.n)), document.createTextNode(' tokens' + (t.on && t.usd ? ' · ' + shUsd(t.usd) : '')));
  box.append(tk);
}

/* ---------- tabs */
function shTabs() {
  const n = (shM().findings_count || {}).findings ?? F.length;   // one findings count everywhere (docs/JUDGE.md)
  $('tab-issues-n').textContent = fmt(n);
  $('tab-drift').hidden = false;   // without drift.json the tab says what is missing (shNoDrift)
  for (const id of ['tab-arch', 'tab-structure', 'tab-judge']) { const b = $(id); if (b) b.hidden = true; }
  document.querySelectorAll('.tabs [role="tab"]').forEach(b => { b.onclick = () => go(b.dataset.view); });
  $('tabs-note').textContent = (shJ() || {}).llm_enabled === false && !shM().llm_enabled
    ? 'LLM off: every text in this report is deterministic.'
    : 'Facts first: stages 1–5 are deterministic; the LLM only judges the top 5.';
}

/* ---------- verdict (N1): one line naming the file to fix first */
function shVerdict() {
  const v = $('verdict'); const ff = shFixFirst()[0]; const j = shJ();
  v.replaceChildren();
  if (!ff) { v.append(document.createTextNode('No finding passed the checks for Fix first; the map and the Findings tab show what was measured.')); return; }
  const name = shBase(ff.file) || ff.f.title;
  v.append(document.createTextNode('Fix '), el('b', 'v-file', name, { title: ff.file }), document.createTextNode(' first.'));
  const said = j && typeof j.verdict === 'string' ? j.verdict.trim() : '';
  if (said) {
    const r = el('span', 'v-said'); r.append(document.createTextNode(' ' + said));
    if (j.verdict_rating) r.dataset.rating = j.verdict_rating;
    v.append(r);
  }
  v.title = `${name}: ${ff.f.title}`;
}

/* ---------- hero facts: funnel, same-model cost receipt, rules on March 2025; static by default */
function shHeroCell(step, title) {
  const c = el('div', 'hf', null, { 'data-step': step, role: 'group', 'aria-label': title });
  c.append(el('h3', 'hf-h', title));
  return c;
}
function shCount(v, cls) { const b = el('b', 'hf-n tnum' + (cls ? ' ' + cls : ''), fmt(v)); b.dataset.to = String(v); return b; }
function shHero() {
  const box = $('hero-facts'); box.replaceChildren();
  const fu = shFunnel();
  if (fu) {
    const c = shHeroCell('funnel', 'Less noise');
    const rows = el('ol', 'fun');
    const bar = n => { const i = el('i', 'fun-bar'); i.style.width = Math.max(2, 100 * n / Math.max(1, fu.candidates)) + '%'; return i; };
    const row = (n, txt, cls) => { const li = el('li', cls || null); li.append(shCount(n), el('span', 'fun-t', txt), bar(n)); rows.append(li); return li; };
    row(fu.candidates, 'candidates');
    const rej = row(fu.rejected, 'rejected, with reasons', 'is-minus');
    if (fu.merged) row(fu.merged, 'merged by file', 'is-minus').title = 'Several detectors on one file make one card';
    row(fu.survived, 'pass 2 of 3 witnesses').title = 'Passed the three-witness check: Team rule, Science, History (at least 2 of 3)';
    row(fu.top, 'fix first', 'is-top');
    rej.title = 'Every rejected candidate keeps its reason';
    // the row opens Findings on 'Rejected, with reasons' (findings.js; #rejected also works without it)
    const ra = el('a', 'fun-t fun-link', 'rejected, with reasons', { href: '#rejected' });
    ra.onclick = e => { const Fd = typeof Findings === 'object' ? Findings : null; if (Fd && typeof Fd.rejected === 'function') { e.preventDefault(); Fd.rejected(); } };
    rej.querySelector('.fun-t').replaceWith(ra);
    c.append(rows); box.append(c);
  }
  const cost = shCost();
  if (cost) {
    const c = shHeroCell('cost', 'Cost of the judgment');
    // "≈ N×" stays one text node (N10 reads own text per element); its label sits right after it
    const n = el('b', 'hf-n hf-x tnum', `≈ ${shTimes(cost.x)}×`); n.dataset.to = String(cost.x); n.dataset.pre = '≈ '; n.dataset.post = '×';
    const big = el('p', 'hf-big'); big.append(n, document.createTextNode(' '), el('span', 'hf-tag is-' + cost.label, cost.label));
    c.append(big, el('p', 'hf-t', `cheaper than pasting the whole repo into ${cost.model}: top 5 ≈ ${shUsd(cost.ours)}, whole repo ≈ ${shUsd(cost.whole)} (input only).`));
    const t = shTokens();
    if (cost.label === 'planned' && t.on && t.usd) c.append(el('p', 'hf-s', `Measured: ${shUsd(t.usd)} on ${t.model || 'another model'}, which the whole-repo price does not list.`));
    box.append(c);
  }
  const ru = shRules(), j = shJ();
  if (ru) {
    const c = shHeroCell('rules', 'March 2025 → today');
    const big = el('p', 'hf-big'); big.append(shCount(ru.a, 'hf-a'), document.createTextNode(' → '), shCount(ru.b, 'hf-b'));
    c.append(big, el('p', 'hf-t', `Today's ${fmt(ru.rules)} module rules applied to March 2025: ${fmt(ru.a)} → ${fmt(ru.b)} rule breaks, plus ${fmt(ru.allowed)} now allowed (on the rules' own ignore lists).`));
    box.append(c);
  } else if (j && (j.verdict_facts || []).length) {
    const c = shHeroCell('rules', 'March 2025 → today');
    c.append(el('p', 'hf-t', j.verdict_facts[0]));
    if (j.verdict_facts[1]) c.append(el('p', 'hf-s', j.verdict_facts[1]));
    box.append(c);
  }
  if (!box.childNodes.length) box.append(el('p', 'hf-none', 'No judge run for this report: the funnel, the cost receipt and the March 2025 comparison need judge.json.'));
  if (typeof Hist === 'object' && Hist && typeof Hist.band === 'function') Hist.band(); else shHistory();   // R3: history.js
}

/* ---------- d4 fact line under the overview: the hero facts (funnel, cost receipt, rules on March 2025) in one line */
function shFactline() {
  const box = $('factline'); if (!box) return; box.replaceChildren();
  const seg = (b, t, title) => { const s = el('span', 'fl', null, title ? { title } : null); s.append(el('b', 'tnum', b), document.createTextNode(' ' + t)); box.append(s); };
  const fu = shFunnel();
  if (fu) seg(`${fmt(fu.candidates)} → ${fmt(fu.top)}`, `candidates · ${fmt(fu.rejected)} rejected · ${fmt(fu.survived)} pass 2 of 3`,
    'Every rejected candidate keeps its reason (Findings → Rejected). Witnesses: Team rule, Science, History.');
  const cost = shCost();
  if (cost) seg(`≈ ${shTimes(cost.x)}×`, `cheaper than the whole repo (${cost.label}, ${cost.model} prices)`, `On ${cost.model}: top 5 ≈ ${shUsd(cost.ours)}, whole repo ≈ ${shUsd(cost.whole)} (input only).`);
  const ru = shRules();
  if (ru) seg(`${fmt(ru.a)} → ${fmt(ru.b)}`, `module-rule breaks since Mar 2025 (fewer = better) · ${fmt(ru.allowed)} now allowed`, `Today's ${fmt(ru.rules)} module rules applied to March 2025; ${fmt(ru.allowed)} are on the rules' own ignore lists.`);
  const a = el('button', 'fl-how', 'How we got here', { type: 'button' });
  a.insertAdjacentHTML('beforeend', ' <svg viewBox="0 0 12 12" width="11" height="11" aria-hidden="true"><path d="M2 6h7.5M6.5 3l3 3-3 3" stroke="currentColor" stroke-width="1.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>');
  a.onclick = () => go('how');
  box.append(a);
}

/* ---------- history band (m1, <= 90 px): real history only, lines of code and modules per snapshot */
function shHistory() {
  const box = $('history'); box.replaceChildren();
  const R = D.drift; const S0 = (R && R.snapshots) || [];
  if (!S0.length) { box.hidden = true; return; }
  box.hidden = false;
  const mk = String(R.ai_marker || '2025-03-01');
  const play = el('button', 'hist-play', null, { type: 'button', 'aria-label': 'Replay 2023 to today on the map', title: 'Replay 2023 → today' });
  play.append(el('span', 'tri', null, { 'aria-hidden': 'true' }), el('span', null, 'Replay'));
  const mo = shMotion();
  if (mo && typeof mo.replay === 'function') play.onclick = () => { if (S.view !== 'overview') go('overview'); mo.replay(); };
  else { play.disabled = true; play.title = 'Replay needs the motion script'; }
  const ol = el('ol', 'hist-line', null, { 'aria-label': `${S0.length} snapshots, lines of code and modules` });
  const last = S0.length - 1, firstAfter = S0.findIndex(s => String(s.date) >= mk);
  S0.forEach((s, k) => {
    const li = el('li', [k >= firstAfter && firstAfter >= 0 ? 'is-after' : '', k === firstAfter ? 'is-mark' : '', k === last ? 'is-now' : ''].filter(Boolean).join(' ') || null);
    li.title = `${s.date}: ${fmt(s.loc)} lines, ${fmt(Object.keys(s.modules || {}).length)} modules, ${fmt((s.edges || []).length)} module links, ${fmt((s.cycles || []).length)} import cycles`;
    li.append(el('span', 'hd', shMonth(s.date)), el('i', 'hdot', null, { 'aria-hidden': 'true' }), el('b', 'hn tnum', fmtK(s.loc)));
    ol.append(li);
  });
  const head = el('div', 'hist-h');
  head.append(el('span', 'hist-t', `How it grew: lines of code in ${S0.length} snapshots`), el('span', 'hist-mark', `from ${shMonthLong(mk)}`));
  const more = el('button', 'link', 'Before/after AI →', { type: 'button' }); more.onclick = () => go('drift');
  head.append(more);
  box.append(head, play, ol);
}

/* ---------- Fix-first header (rows: app.js) */
function shFixHead() {
  const sub = $('fix-sub');
  sub.textContent = shJ() ? 'T · S · H = the team\'s own rule · published design science · change history' : 'Best-ranked findings first';
  sub.title = shJ() ? "The judge's top 5, in its rank order (How it works). Each finding needs at least 2 of its 3 witnesses: T = it breaks the team's own rules, S = it meets a published design rule, H = history shows it costs changes." : '';
  const all = $('all-issues'); const n = (shM().findings_count || {}).findings ?? F.length;
  all.textContent = `All ${fmt(n)} findings →`; all.onclick = () => go('issues');
}
function shMapNote() {   // §14 state: imports of the repo's own packages unresolved (n8n): the map says so
  const o = shOwnUnresolved(); const body = $('dlegend'); if (!o || !body) return;
  let p = $('map-note');
  if (!p) { p = el('p', 'map-note', null, { id: 'map-note', role: 'note' }); body.after(p); }
  p.textContent = `Imports of ${D.repo}'s own packages by name (${o.roots.join(', ')}${o.more > 0 ? ` +${o.more}` : ''}) are not resolved yet: ${fmt(o.n)} import lines are missing from the lines between stations.`;
}

/* ---------- How it works (B7, B3 rank rule): 7 stage cards mirroring the jury's pipeline slide */
function shPath(p) {   // a source path that may break after its slashes (the text stays one contiguous path)
  const c = el('code', 'src'); String(p).split('/').forEach((x, k, all) => { c.append(document.createTextNode(x + (k < all.length - 1 ? '/' : ''))); if (k < all.length - 1) c.append(document.createElement('wbr')); });
  return c;
}
function shSrc(...keys) { const s = D.src || {}; for (const k of keys) if (s[k]) return s[k]; return null; }
function shRankRule() {
  if (!shJ()) return D.fix_rule || 'Fix first lists the best-ranked production finding of each kind in the analysis order, scored by severity, change and role.';
  return "Fix first follows the judge's rank order: a finding comes first when no other finding is at least as bad on all five criteria (witnesses, changes per month, trend, blast radius, fix effort) and worse on one; within such a tier, findings an open pull request touches come first, then the one that lands in the top 5 most often over 4,000 random weightings of the criteria, so no hand-set weight or score decides.";
}
function shHow() {
  const box = $('view-how'); if (box.dataset.ready) return; box.dataset.ready = '1';
  const M = shM(), j = shJ() || {}, RN = D.run || {}, fu = shFunnel(), t = shTokens(), cost = shCost();
  const art = el('article', 'doc');
  art.append(el('h1', null, 'How it works'));
  art.append(el('p', 'lede', `repojudge reads one commit of ${D.repo} (${M.head ? M.head.slice(0, 7) : ''}) and its git history, computes every fact with fixed rules, and only then lets an LLM write one judgment per top finding, on those facts. Same commit in, same report out.`));
  const pipe = el('p', 'pipe', null, { 'aria-label': 'The seven stages' });
  ['Repository', 'Parse', 'Model', 'Visualize', 'Analyze', 'LLM judge', 'Explain'].forEach((n, k) => {
    if (k) pipe.append(el('span', 'arr', '→', { 'aria-hidden': 'true' }));
    pipe.append(el('span', 'pipe-s' + (k >= 5 ? ' llm' : ''), `${k + 1} ${n}`));
  });
  const pipeNote = el('p', 'pipe-note', 'Stages 1–5 are deterministic engineering; stages 6–7 put the LLM on top of their facts, not instead of them.');
  art.append(pipe, pipeNote);
  const ir = M.internal_resolution_rate != null ? Math.round(M.internal_resolution_rate * 1000) / 10 + '%' : '–';
  const st = (D.metro || {}).stats || {};
  const kinds = fu ? Object.keys(j.funnel.by_kind_candidates || {}).length : 0;
  const S7 = [
    ['1', 'Repository', 'How much history?', `One commit plus its git history: ${fmt(M.n_commits)} commits in the ${RN.window_months || 6}-month window for change cost${D.drift ? `, and ${D.drift.snapshots.length} snapshots from ${shMonth(D.drift.snapshots[0].date)} to today for before and after March 2025` : ''}.`,
      'commits and changed lines per file, renames followed, who changed what and when.', 'older history in the ranking; squash merges hide single edits; a commit is not a bug.', shSrc('history')],
    ['2', 'Parse', 'Broad or precise?', `Broad: every Java, TypeScript/JavaScript and Python file, ${fmt(M.n_files)} files and ${fmt(M.n_functions)} functions.`,
      'import statements (tree-sitter) and per-function cyclomatic complexity (lizard).', 'other languages, types and calls; nothing is executed or type-resolved in fast mode.', shSrc('parse')],
    ['3', 'Model', 'Which level of detail?', `Files → ${fmt(M.n_modules)} modules (folders at adaptive depth, or the repo's declared modules for the judge) → at most 25 stations on the map.`,
      `import edges between files, ${ir} of in-repo imports resolved, ${fmt(M.imports_unresolved)} third-party imports ignored.`, 'dependency injection by name, reflection, REST or message calls; a folder is not always a boundary the team meant.', shSrc('model', 'modules')],
    ['4', 'Visualize', 'How to visualize?', 'A computed metro map: stations are modules, rows by how much a module is imported, lines along its heaviest import routes, the same positions in every snapshot.',
      st.imports_total ? `${fmt(Object.keys(DOM).length)} stations, each at most 10% of the lines of code; the lines carry ${Math.round(100 * st.share_on_lines)}% of ${fmt(st.imports_total)} imports.` : `${fmt(Object.keys(DOM).length)} stations, each at most 10% of the lines of code.`,
      'positions mean nothing beyond rows and lines; a station hides its inner structure until you open it.', shSrc('metro', 'payload', 'domains')],
    ['5', 'Analyze', 'Which metrics matter?', fu ? `Published design and architecture smells at March 2025 and today, plus the repo's own rules: ${fmt(fu.candidates)} candidates from ${fmt(kinds)} detectors; ${fmt(fu.survived)} pass the three-witness check.` : `${fmt(F.length)} findings from fixed detectors (cycles, hubs, hotspots, coupling, complexity, size, rule violations).`,
      'per finding: the team rule it breaks, the published rule it meets, and the change cost in history (at least 2 of 3 must agree).', 'fixed thresholds from the papers, not tuned per repo; intent the code does not show (a rejected finding keeps its reason).', shSrc('gates', 'analyze')],
    ['6', 'LLM judge', 'What do you send?', `Only the top 5: their facts and the cited lines, never the whole repo${cost ? ` (≈ ${shTimes(cost.x)}× cheaper than the whole repo on ${cost.model}, ${cost.label})` : ''}.`,
      t.on ? `${fmt(t.n)} tokens in this report (${t.why}); every number and line it writes is checked against the evidence, or the judgment is withheld.` : 'nothing in this report: the LLM was off, so every text is deterministic.',
      'anything outside the facts and lines it is given; it cannot add a finding or change the order.', shSrc('llm')],
    ['7', 'Explain', 'How do you rank?', 'The same 5 in report.md, results.json and this page, each with its facts, one judgment, the witnesses and the cited code.',
      'the rank order below; effort S / M / L from the number of files or services to touch.', 'effort is an estimate from the facts, not measured time.', shSrc('explain')],
  ];
  const grid = el('div', 'stages');
  for (const [n, name, q, ans, meas, blind, src] of S7) {
    const b = el('section', 'stage' + (+n >= 6 ? ' llm' : ''), null, { 'data-stage': n, 'aria-label': `Stage ${n}: ${name}` });
    const h = el('h2'); h.append(el('span', 'stage-n tnum', n), document.createTextNode(' ' + name));
    b.append(h, el('p', 'stage-q', q), el('p', 'stage-a', ans), el('p', 'stage-m', 'Measures: ' + meas), el('p', 'stage-c', "Can't see: " + blind));
    if (n === '7') b.append(el('p', 'rank-rule', shRankRule(), { 'data-rank-rule': '' }));
    b.append(shPath(src || 'backend/src/repojudge'));
    grid.append(b);
  }
  art.append(grid);
  // words used in the evidence cards, each in one line
  const G = [
    ['Three witnesses', 'a finding counts only if at least 2 of 3 agree: Team (it breaks the repo\'s own rules), Science (a published design rule), History (it measurably costs changes).'],
    ['Pareto tier', 'a finding ranks above another only if it is at least as bad on every criterion and worse on one.'],
    ['SMAA', 'we draw 4,000 random weightings of the five criteria and count how often each finding lands in the top 5, so nobody picks the weights.'],
    ['CCN', 'cyclomatic complexity: the number of independent paths through a function.'],
    ['WMC', 'the sum of the CCN of all methods of a class.'],
    ['God class', 'a class that is very complex (WMC ≥ 47) and reaches into many other classes (Lanza and Marinescu 2006).'],
    ['Promiscuous controller', 'a web controller with more than 10 routes or more than 3 injected services (Aniche et al. 2018).'],
    ['Brain controller', 'a web controller that holds business logic of its own (Aniche et al. 2018).'],
    ['Fat / brain repository', 'a data-access class that serves several entities / hides complex logic in its queries (Aniche et al. 2018).'],
    ['Hidden coupling', 'two files that change together without importing each other.'],
    ['Unstable interface', 'a file many others depend on that keeps changing together with them (Mo et al. 2021).'],
    ['Crossing', 'a file with many dependents and many dependencies that changes with both sides (Mo et al. 2021).'],
    ['Modularity violation', 'files in different modules that change together but never import each other (Mo et al. 2021).'],
    ['Rule break', 'an import the repo\'s own module rules forbid; "now allowed" = on a rule\'s own ignore list.'],
  ];
  const gl = el('section', 'gloss', null, { 'aria-labelledby': 'how-words' }); gl.append(el('h2', null, 'Words used in the evidence cards', { id: 'how-words' }));
  const dl = el('dl'); G.forEach(([a, b]) => dl.append(el('dt', null, a), el('dd', null, b))); gl.append(dl); art.append(gl);
  const rb = RN.robust || {};
  const tr = el('section', 'trust', null, { 'aria-labelledby': 'how-trust' }); tr.append(el('h2', null, 'Run it twice', { id: 'how-trust' }));
  tr.append(el('p', null, rb.same_commit ? `Two runs on the same commit in separate processes gave the same top 10 in the same order (Jaccard ${shPy(rb.same_commit.top10_jaccard)})${rb['vs_HEAD~20'] ? `; 20 commits earlier the top 10 overlap with Jaccard ${shPy(rb['vs_HEAD~20'].top10_jaccard)}` : ''}. Ties break by id and layouts are computed, never random${j.hash ? `; the judge's result hash is ${j.hash}` : ''}.` : 'No run-twice record for this report.'));
  tr.append(el('p', null, `Grades and composite scores are not shown: whether to show them at all is ${D.prov || 'provisional (team decision pending)'}.`));
  tr.append(shPath(shSrc('cli') || 'backend/src/repojudge/commands/analyze.py'));
  art.append(tr);
  box.append(art);
}
function renderHow() { shHow(); }

/* ---------- views, routing, keyboard (replace app.js's versions) */
function setView(v) {
  v = SH_GONE[v] || v;
  if (!SH_VIEWS.includes(v)) v = 'overview';
  S.view = v; if (typeof closePop === 'function') closePop(); if ($('tip')) $('tip').hidden = true;
  for (const x of SH_VIEWS) { $('view-' + x).hidden = x !== v; $('tab-' + x).setAttribute('aria-selected', String(x === v)); $('tab-' + x).tabIndex = x === v ? 0 : -1; }
  for (const x of Object.keys(SH_GONE)) { const e = $('view-' + x); if (e) e.hidden = true; }
  if (v === 'overview') shSafe('map', () => { const f = shFn('ensureDomainMap'); if (f) f(); else shCall(shMap(), 'fit'); });
  if (v === 'issues') shSafe('findings', () => { if (shFn('renderChips')) renderChips(); if (shFn('renderList')) renderList(); if (S.sel < 0 && shFn('showIssueEmpty')) showIssueEmpty(); });
  if (v === 'drift') shSafe('drift', () => { if (!D.drift) shNoDrift(); else if (shFn('openDrift')) openDrift(); });
  if (v === 'how') shSafe('how', shHow);
}
function shNoDrift() {   // judge-only run: no drift.json, so no before/after; say what is missing and how to get it
  const box = $('view-drift'); if (box.dataset.ready) return; box.dataset.ready = '1';
  const d = el('div', 'nodrift'), p = el('p');
  p.append(`No before/after for ${D.repo || 'this repository'}: this run has no drift.json (it ran without the snapshot step). Run `, el('code', null, 'repojudge drift <repo>'), ' (same --out), then open the report again.');
  d.append(el('h2', null, 'Before vs after March 2025'), p); box.append(d);
}
function go(v) { setView(v); setHash(v === 'overview' ? '' : v); }
function routeHash() {
  const h = decodeURIComponent(location.hash.slice(1));
  if (h.startsWith('f=') && FBYID.has(h.slice(2))) {
    const fid = h.slice(2), fx = shFix();
    setView((D.fix_first || []).includes(fid) ? 'overview' : 'issues');
    if (fx && typeof fx.select === 'function' && (D.fix_first || []).includes(fid)) fx.select(fid);
    else if (shFn('openFinding')) openFinding(FBYID.get(fid), true);
    return;
  }
  if (h.startsWith('d=') && DOM[h.slice(2)]) { setView('overview'); if (!shCall(shMap(), 'open', h.slice(2)) && shFn('drillDomain')) drillDomain(h.slice(2), true); return; }
  if (h === 'drift' || h === 'tab=drift') { setView('drift'); return; }
  if (h === 'rejected') { setView('issues'); return; }   // findings.js' #rejected hook sets the filter
  if (h.startsWith('how')) { setView('how'); const t = document.getElementById(h); if (t && h !== 'how') t.scrollIntoView(); return; }
  if (SH_VIEWS.includes(h)) { setView(h); return; }
  setView('overview');   // every report opens on the Overview (the Judge tab is gone, D3)
}
function keysHelp() {
  const box = el('div', 'pop-in'); box.append(el('h3', null, 'Keyboard'));
  const dl = el('dl', 'kv keys');
  [['1 – 4', 'Overview, Findings, Before/after AI, How it works'], ['Esc', 'Go up one map level, close a panel'], ['/', 'Search findings'],
    ['j / k', 'Next / previous finding (Findings tab)'], ['Enter', 'Open the selected finding'], ['Space / →', 'Next demo beat (index.html?demo=1)'], ['?', 'This help']]
    .forEach(([k, v]) => { const dt = el('dt'); k.split(' ').forEach(p => dt.append(p.length <= 5 && !['/', '–'].includes(p) ? el('kbd', null, p) : document.createTextNode(' ' + p + ' '))); dl.append(dt, el('dd', null, v)); });
  box.append(dl); return box;
}
function shKeys() {
  document.addEventListener('keydown', e => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
    if (Demo.on && !typing && (e.key === ' ' || e.key === 'ArrowRight' || e.key === 'PageDown')) { e.preventDefault(); Demo.next(); return; }
    if (Demo.on && !typing && (e.key === 'ArrowLeft' || e.key === 'PageUp')) { e.preventDefault(); Demo.prev(); return; }
    if (e.key === 'Escape') { if (typeof popFor !== 'undefined' && popFor) { closePop(); return; } if (typing) { e.target.blur(); return; } if (shFn('escBack')) escBack(); else shCall(shMap(), 'up'); return; }
    if (typing) return;
    if (/^[1-4]$/.test(e.key)) { go(SH_VIEWS[+e.key - 1]); return; }
    if (e.key === '?') { togglePop($('keys-btn'), keysHelp); return; }
    if (e.key === '/') { e.preventDefault(); if (S.view !== 'issues') go('issues'); $('q').focus(); return; }
    if (S.view !== 'issues') return;
    if (e.key === 'j' || e.key === 'k' || e.key === 'ArrowDown' || e.key === 'ArrowUp') { if (!shFn('stepIssue')) return; e.preventDefault(); stepIssue(e.key === 'j' || e.key === 'ArrowDown' ? 1 : -1); return; }
    if (e.key === 'Enter' && typeof Findings === 'object' && Findings && Findings.cur >= 0 && (e.target === document.body || e.target === $('list'))) { e.preventDefault(); Findings.open(Findings.cur); return; }
    if (e.key === 'Enter' && S.sel >= 0) { const h = $('detail').querySelector('h2'); if (h) h.focus(); return; }
    if (e.key === 'm' && S.sel >= 0 && shFn('showOnMap')) showOnMap(S.sel);
  });
  const tl = document.querySelector('.tabs');   // arrow keys move between tabs (WAI-ARIA tabs pattern)
  tl.addEventListener('keydown', e => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft' || Demo.on) return;
    const tabs = [...tl.querySelectorAll('[role="tab"]')].filter(b => !b.hidden); const k = tabs.indexOf(document.activeElement); if (k < 0) return;
    e.preventDefault(); e.stopPropagation(); const n = tabs[(k + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length]; n.focus(); go(n.dataset.view);
  });
}
function shFindingsInit() {   // inputs of the Findings tab (were in app.js boot)
  let tq = null;
  $('q').oninput = e => { clearTimeout(tq); tq = setTimeout(() => { S.q = e.target.value.trim().toLowerCase(); if (shFn('renderList')) renderList(); }, 120); };
  $('filter-clear').onclick = () => { S.ids = null; S.domain = null; S.kinds.clear(); S.layers.clear(); S.q = ''; $('q').value = '';
    if (shFn('renderChips')) renderChips(); if (shFn('renderList')) renderList(); };
}

/* ---------- demo mode: index.html?demo=1, presenter beats with Space / →; ?demo=auto runs them timed.
   <html data-demo data-demo-beat="0..5" data-demo-step="funnel|cost|rules|replay|trace">. Beats play in place next to
   the map; the Fix-first list is never animated or delayed. Any later key or click ends a running count at its end. */
const Demo = {
  on: false, beat: 0, auto: false, timers: [], anims: [], rb: null,
  init() {
    const q = new URLSearchParams(location.search).get('demo');
    if (q == null || q === '0') return;
    this.on = true; this.auto = q === 'auto';
    const h = document.documentElement; h.dataset.demo = this.auto ? 'auto' : '1'; h.dataset.demoBeat = '0'; h.dataset.demoStep = '';
    this.caption();
    ['pointerdown', 'wheel'].forEach(t => document.addEventListener(t, () => this.finish(), { capture: true, passive: true }));
    if (this.auto) SH_DEMO_STEPS.forEach((_, k) => this.timers.push(setTimeout(() => this.go(k + 1), 2000 + k * 6000)));
  },
  next() { if (this.on) this.go(Math.min(SH_DEMO_STEPS.length, this.beat + 1)); },
  prev() { if (this.on) this.go(Math.max(0, this.beat - 1)); },
  go(k) {
    if (!this.on || k === this.beat) return;
    this.finish(); this.leave();
    this.beat = k; const step = SH_DEMO_STEPS[k - 1] || '';
    const h = document.documentElement; h.dataset.demoBeat = String(k); h.dataset.demoStep = step;
    this.caption();
    if (S.view !== 'overview') setView('overview');
    setTimeout(() => shSafe('demo beat ' + step, () => this.play(step)), 0);   // after other key listeners (e.g. Motion.stop)
  },
  caption() {
    const n = $('tabs-note'); if (!n) return;
    const T = { '': 'Demo: press Space or → for the first beat', funnel: 'Less noise: candidates → rejected → three witnesses → Fix first',
      cost: 'Cost of the judgment: the top 5 only, same model on both sides', rules: 'March 2025 → today: rule breaks under today\'s rules',
      replay: 'Replay 2023 → today: stations appear when their module is born', trace: 'Fix first #1: from the map down to its lines of code' };
    const step = SH_DEMO_STEPS[this.beat - 1] || '';
    n.textContent = `Demo ${this.beat} of ${SH_DEMO_STEPS.length} · ${T[step]}`;
  },
  cell(step) { document.querySelectorAll('#hero-facts .hf').forEach(c => c.classList.toggle('is-beat', c.dataset.step === step)); return document.querySelector(`#hero-facts .hf[data-step="${step}"]`); },
  play(step) {
    if (step === 'funnel' || step === 'cost') { const c = this.cell(step); if (c) this.countUp(c.querySelectorAll('.hf-n')); return; }
    if (step === 'rules') { const c = this.cell(step); if (c) this.countDown(c); this.fadeBreaks(); return; }
    this.cell(null);
    if (step === 'replay') { shCall(shMotion(), 'replay'); return; }
    if (step === 'trace') {
      const fid = (D.fix_first || [])[0]; if (!fid) return;
      if (shCall(shMotion(), 'trace', fid)) return;
      const fx = shFix(); if (fx && typeof fx.select === 'function') { fx.select(fid); return; }
      const b = document.querySelector(`#fix li[data-fid="${CSS.escape(fid)}"]`); const t = b && b.querySelector('button, a, [role=button]'); if (t) t.click();
    }
  },
  frames(ms, onFrame) {   // eased 0 -> 1; a timer always lands on 1 (frames do not fire in hidden tabs)
    const a = { done: false, onFrame }; const t0 = performance.now();
    const end = () => { if (a.done) return; a.done = true; onFrame(1); };
    a.end = end; this.anims.push(a);
    if (SH_RM) { end(); return; }
    const tick = () => { if (a.done) return; const p = Math.min(1, (performance.now() - t0) / ms); if (p >= 1) { end(); return; } onFrame(1 - Math.pow(1 - p, 3)); requestAnimationFrame(tick); };
    requestAnimationFrame(tick); setTimeout(end, ms + 250);
  },
  countUp(nodes) {
    const ns = [...nodes].map(b => ({ b, to: +b.dataset.to, txt: b.textContent, pre: b.dataset.pre || '', post: b.dataset.post || '' }));
    this.frames(900, p => ns.forEach(({ b, to, txt, pre, post }) => { b.textContent = p >= 1 ? txt : pre + (to >= 10 ? fmt(Math.round(to * p)) : String(Math.round(to * p * 10) / 10)) + post; }));
  },
  countDown(c) {
    const a = c.querySelector('.hf-a'), b = c.querySelector('.hf-b'); if (!a || !b) return;
    const from = +a.dataset.to, to = +b.dataset.to; b.textContent = fmt(from);
    this.frames(1400, p => { b.textContent = fmt(Math.round(from + (to - from) * p)); });
  },
  // the map's rule-break lines (dm edges .rb) start lit as at March 2025 and turn grey for today. When the map or
  // motion script offers its own beat (Motion.rules), that one is used instead.
  fadeBreaks() {
    if (shCall(shMotion(), 'rules')) return;
    if (typeof dm === 'undefined' || !dm) return;
    const rb = dm.edges('.rb').filter(e => e.visible()); if (!rb.length) return;
    this.rb = rb.map(e => [e, e.style('opacity')]);
    rb.style('opacity', 1);
    this.frames(1400, p => rb.style('opacity', 1 - 0.8 * p));
  },
  finish() { this.anims.splice(0).forEach(a => a.end()); },
  leave() {
    this.cell(null);
    if (this.rb) { this.rb.forEach(([e]) => e.removeStyle('opacity')); this.rb = null; }
  },
};

/* ---------- public API (COMMON brief) */
const Shell = { tab: id => go(String(id || 'overview').replace(/^tab-/, '').replace(/^view-/, '')), next: () => Demo.next() };

/* ---------- boot: shell first, then the other parts (each guarded so one failure keeps the rest and the static
   server-rendered verdict + Fix-first list stay readable) */
function boot() {
  const t0 = performance.now();
  document.documentElement.classList.add('js');
  shSafe('header', shHeader);
  shSafe('tabs', shTabs);
  shSafe('verdict', shVerdict);
  shSafe('hero', shHero);
  shSafe('factline', shFactline);
  shSafe('d4 trace layout', () => {   // nested :has() is invalid CSS, so the overview gets a class while #insp holds a trace
    const ov = $('view-overview'), insp = $('insp'); if (!ov || !insp) return;
    const sync = () => ov.classList.toggle('d4-tr', !!insp.querySelector('pre.code, .ec, .nocode, [data-file], .lc, .fc'));
    new MutationObserver(sync).observe(insp, { childList: true, subtree: true }); sync();
  });
  { const pb = $('proof-btn'); if (pb) pb.onclick = () => go('how'); }
  shSafe('fix', () => { const f = shFn('renderFix'); if (f) f(); });
  shSafe('fix head', shFixHead);
  shSafe('findings', shFindingsInit);
  $('keys-btn').onclick = e => { e.stopPropagation(); togglePop($('keys-btn'), keysHelp); };
  shKeys();
  window.addEventListener('hashchange', routeHash);
  window.addEventListener('resize', () => { if (typeof closePop === 'function') closePop(); });
  shSafe('map note', shMapNote);   // before the map is built: the note takes map height
  shSafe('route', routeHash);
  shSafe('demo', () => Demo.init());
  document.documentElement.dataset.boot = `${Math.round(performance.now() - t0)}ms boot, ${Math.round(performance.now())}ms since navigation`;
}
