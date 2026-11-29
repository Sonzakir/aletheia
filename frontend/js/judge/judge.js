/* ---------- Judge view (Counterproof). Only when D.judge is embedded. All repo strings via el()/textContent.
   Layout: home strip (verdict, funnel) on top; left column = tour, top-5 cards, tables; right column = module map + code panel. */
const J = D.judge || null;
const JW = (J && J.view) || {};
const JMAP = JW.map || null;
const VERDICT_CLS = { 'FIX': 'v-fix', 'DECISION NEEDED': 'v-dec', 'DECISION (deliberate)': 'v-del', 'SUPPRESSED': 'v-sup' };
if (J && JW.code) { D.code = D.code || {}; for (const k in JW.code) if (!D.code[k]) D.code[k] = JW.code[k]; }  // cited code for the panel

/* ---------- small helpers */
function jlink(e) {
  if (!D.base || !e || !e.file) return null;
  const p = String(e.file).split('/').map(encodeURIComponent).join('/');
  return safeHref(`${D.base}/${p}#L${parseInt(e.start || 1, 10)}-L${parseInt(e.end || e.start || 1, 10)}`);
}
function prLink(n) {
  if (!D.base) return null;
  const m = /^https:\/\/github\.com\/([^/]+\/[^/]+)\//.exec(D.base);
  return m ? safeHref(`https://github.com/${m[1]}/pull/${parseInt(n, 10)}`) : null;
}
function aEl(href, txt, cls) { const a = el(href ? 'a' : 'span', cls, txt); if (href) { a.href = href; a.target = '_blank'; a.rel = 'noopener'; } return a; }
const kfmt = n => (n >= 1000 ? `${Math.round(n / 100) / 10}k` : String(n || 0));
const clip = (s, n) => (String(s).length > n ? String(s).slice(0, n - 1) + '…' : String(s));
const rangeOf = e => `${e.start}${e.end && e.end !== e.start ? '–' + e.end : ''}`;

/* ---------- plain words (same rules as report/judge_report.py): repo prose without markup, our labels without jargon */
const MARKUP_COMMENT = /<!--[\s\S]*?-->|\{\/\*[\s\S]*?\*\/\}/g;
const MARKUP_CLOSE = /<\/[A-Za-z][\w.:-]*\s*>/g;                                // </Callout>, </summary>
const MARKUP_OPEN = /(^|[^\w$])<[A-Za-z][\w.:-]*(?:\s[^<>]*)?\/?>/g;           // <Callout variant={...}>, <br/>; not List<String>
function plainQuote(s) {          // quoted docs / PR / commit text: MDX, JSX and HTML tags and ** removed; shown via textContent only
  const open = t => t.replace(MARKUP_OPEN, '$1 ');   // twice: back-to-back tags share the separator character
  return open(open(String(s == null ? '' : s).replace(MARKUP_COMMENT, ' ').replace(MARKUP_CLOSE, ' '))).replace(/\*\*/g, '').replace(/\s+/g, ' ').trim();
}
const CRITERION_TEXT = { witnesses: 'more independent sources (witnesses)', interest: 'more changes per month (interest)', trend: 'changes speeding up (trend)',
  blast: 'more code depends on it (blast radius)', neg_effort: 'cheaper to fix (effort)' };
const CRITERION_NAME = { witnesses: 'independent sources', interest: 'change cost', trend: 'trend', blast: 'blast radius', neg_effort: 'effort' };
const GENEALOGY_TEXT = { born: 'new since A', worsened: 'already there at A, worse now', persisting: 'already there at A, about the same', improved: 'already there at A, better now' };
const TERM_TIP = {
  witness: 'Witness = an independent source that backs the finding: the team’s own written or tested rule, a published definition from research, or a costly change history. A finding needs 2 of 3.',
  gate: 'Gate = a check every candidate must pass before it is shown (repo rule contract, lineage: moved code is not new, change cost, witnesses, team habit, documented trade-off). A failed check sends it to Appeals with the reason.',
  weighting: 'Weighting = one random mix of the 5 ranking criteria. Instead of choosing weights, the judge tries 4,000 random mixes (SMAA) and counts how often a finding lands in the top 5.',
  range: 'Rank range = best and worst rank over 200 resamples of the change history (bootstrap). A wide range means the exact position is uncertain, not the finding.',
  tier: 'Pareto tier = tier 1 holds findings that no other finding beats on every criterion at once; tier 2 is beaten only by tier 1, and so on. No weights involved.',
  genealogy: 'Genealogy = was this problem already there at A (March 2025)? new since A, worse, about the same, or better.',
  severity: 'How serious developers rate this smell type, 1 to 5 (survey medians: Aniche et al. 2018; Palomba et al. 2014 for god classes; the tool’s default for the other kinds).',
  criteria: 'The 5 ranking criteria: independent sources (witnesses), change cost (changes per month on its files), trend (changes speeding up), blast radius (how much code depends on it), effort (fewer files or services = cheaper to fix).',
  rbo: 'Rank-biased overlap: 1 = the same top 10 in the same order, 0 = nothing in common. It weighs the top places more.',
  hash: 'Fingerprint of the ranked ids: the same inputs always give the same hash, so nobody can tune the ranking by hand unnoticed.',
};
function plainCriteria(t) {        // 'ranks above #2: worse on interest, trend; ...' -> 'ranks above #2 on: more changes per month (interest), ...'
  return String(t || '').replace(/: worse on ([^;]+)/, (_, names) => {
    const ns = names.split(',').map(x => x.trim());
    return ns.length === 1 && ns[0] === 'the same criteria' ? ' ties on every criterion' : ' on: ' + ns.map(n => CRITERION_TEXT[n] || n).join(', ');
  });
}
function termEl(txt, key, tag) { const s = el(tag || 'span', 'j-term', txt); s.title = TERM_TIP[key] || ''; s.tabIndex = 0; return s; }   // dotted underline + tooltip
function groupOfModule(m) { return JMAP && m ? (JMAP.module_group || {})[m] || null : null; }
function moduleOfFile(file, fallback) { return (JW.file_module || {})[file] || fallback || null; }
function groupById(g) { return JMAP ? (JMAP.groups || []).find(x => x.id === g) : null; }
function section(id, title, sub) { const s = el('section', 'j-sec'); s.id = 'js-' + id; s.append(el('h2', null, title)); if (sub) s.append(el('p', 'j-sub', sub)); return s; }
function emptyNote(txt) { return el('p', 'j-empty', txt); }

/* ---------- traceability: every file:line opens the in-app code panel and highlights its module on the map */
function evidenceLink(e, module) {
  const w = el('span', 'j-evl');
  const b = el('button', 'j-ev', `${String(e.file).split('/').pop()}:${rangeOf(e)}`, { type: 'button', title: `Show ${e.file} lines ${rangeOf(e)} in the code panel` });
  b.onclick = () => showCode(e, module);
  w.append(b);
  const h = jlink(e); if (h) { const a = aEl(h, 'GitHub ↗', 'j-gh'); a.setAttribute('aria-label', `Open ${e.file} on GitHub`); w.append(a); }
  return w;
}
function showCode(e, module) {
  const p = $('j-code'); if (!p) return; p.replaceChildren(); p.scrollTop = 0;
  const h = el('div', 'j-code-h'); h.append(el('span', 'j-code-f', `${e.file}:${rangeOf(e)}`));
  const gh = jlink(e); if (gh) h.append(aEl(gh, 'Open on GitHub ↗', 'j-gh'));
  p.append(h);
  if (e.why) p.append(el('p', 'j-code-why', e.why));
  const m = moduleOfFile(e.file, module); const g = groupOfModule(m);
  if (g) p.append(el('p', 'j-small', `Module ${m}: highlighted on the map (box “${(groupById(g) || {}).label || g}”).`));
  p.append(codeBlock(e));
  highlightGroups(g ? [g] : []);
}
function showGroup(g) {
  const d = groupById(g); const p = $('j-code'); if (!d || !p) return; p.replaceChildren(); p.scrollTop = 0;
  p.append(el('div', 'j-code-h', `${d.label}: ${d.n_members} declared module(s)`));
  p.append(el('p', 'j-small', `${fmt(d.loc)} lines of code · ${fmt(d.files)} files · ${d.n_members} declared module(s), ${d.locked} locked by a module-access rule · ` +
    `${fmt(d.in_lines)} import lines come in, ${fmt(d.out_lines)} go out`));
  const ul = el('ul', 'j-members');
  d.members.forEach(([m, loc, files, locked]) => { const li = el('li'); li.append(el('span', 'mono', m), el('span', 'j-small', ` ${fmt(loc)} LOC · ${fmt(files)} files${locked ? ' · locked by rule' : ''}`)); ul.append(li); });
  if (d.n_members > d.members.length) ul.append(el('li', 'j-small', `… ${d.n_members - d.members.length} more`));
  p.append(el('h3', null, 'Declared modules in this box'), ul);
  const lk = ((JMAP.links || {}).shown || []).filter(x => x.a === g || x.b === g);
  if (lk.length) {
    const ll = el('ul', 'j-members');
    lk.forEach(x => ll.append(el('li', null, `${x.a} → ${x.b}: ${fmt(x.lines)} import lines` + (x.violation ? ` · ✕ ${fmt(x.violation)} break the module rule` : '') + (x.new_pairs ? ` · ${x.new_pairs} new module pair(s) since A` : ''))));
    p.append(el('h3', null, 'Links shown on the map'), ll);
  }
  highlightGroups([g]);
}
function highlightGroups(ids) {
  const on = new Set(ids);
  document.querySelectorAll('#j-map [data-g]').forEach(n => n.classList.toggle('hl', on.has(n.dataset.g)));
  document.querySelectorAll('#j-map [data-a]').forEach(n => n.classList.toggle('dim', on.size > 0 && !on.has(n.dataset.a) && !on.has(n.dataset.b)));
}

/* ---------- module map: declared modules folded into <= 9 boxes; hub in the centre, the rest on a ring */
const MAPW = 560, MAPH = 290, BW = 124, BH = 46;

/* ---------- home strip: verdict + funnel */
function commitLink(sha) {
  const href = D.base && sha ? safeHref(String(D.base).replace(/\/blob\/[^/]+$/, '/commit/' + encodeURIComponent(sha))) : null;
  const a = aEl(href, String(sha || '').slice(0, 10), 'mono'); if (href) a.setAttribute('aria-label', `Open commit ${String(sha).slice(0, 10)} on GitHub`); return a;
}

/* ---------- start-here tour: 5 fixed steps, each with a file:line */

/* ---------- top-5 argument cards */
function grid100(p, label) {          // frequency framing: "77 of 100" as a 10x10 icon array (Galesic 2009)
  const n = Math.round(100 * (p || 0)); const w = el('div', 'j-grid', null, { role: 'img', 'aria-label': `${n} of 100 ${label}` });
  for (let i = 0; i < 100; i++) w.append(el('i', i < n ? 'on' : ''));
  const box = el('div', 'j-gridbox'); box.append(w, el('div', 'j-gridtxt', `${n} of 100 ${label}`)); return box;
}
function witnessBadges(f) {
  const w = f.witnesses || {}; const box = el('div', 'j-wit');
  [['team', 'Team’s own rule'], ['science', 'Research definition'], ['history', 'Costly change history']].forEach(([k, t]) => {
    const on = !!w[k]; const b = el('span', 'j-badge ' + (on ? 'on' : 'off'), (on ? '✓ ' : '– ') + t);
    b.title = on ? (k === 'team' ? `${w.team.type}: ${plainQuote(w.team.source).slice(0, 200)}` : k === 'science' ? String(w.science.source) : w.history.why)
      : `Not found for this finding: ${t.toLowerCase()}.`;
    box.append(b);
  });
  const ev = f.tool_evidence || {}; const names = Object.keys(ev).sort();
  if (names.length) {   // precise mode: external tools that flag the same files with a smell of the same concern
    const t = el('span', 'j-badge on', `+ ${names.length} tool${names.length > 1 ? 's' : ''} agree`);
    t.title = names.map(n => `${n}: ${ev[n].join(', ')}`).join('\n'); box.append(t);
  }
  return box;
}
function cardHeader(f, n) {
  const h = el('header', 'j-card-h');
  h.append(el('span', 'j-num', '#' + n), el('h3', null, f.title), el('span', 'j-verdict ' + (VERDICT_CLS[f.verdict] || ''), f.verdict));
  const g = groupOfModule(f.module);
  if (g) { const b = el('button', 'chip', `${f.module} · on map`, { type: 'button', title: 'Highlight this module on the map' }); b.onclick = () => showGroup(g); h.append(b); }
  return h;
}
function cardGrounds(f) {
  const gr = el('div', 'j-grounds'); gr.append(el('b', null, 'Evidence'), el('span', 'j-small', '  click a location to read the cited lines'));
  const ul = el('ul');
  (f.evidence || []).slice(0, 4).forEach(e => { const li = el('li'); li.append(evidenceLink(e, f.module), document.createTextNode(' ' + (e.why || ''))); ul.append(li); });
  gr.append(ul);
  return gr;
}
function cardWarrant(f) {
  const head = el('b'); head.append(document.createTextNode(`Backed by ${f.n_witnesses} of 3 `), termEl('independent sources', 'witness'));
  const wr = el('div', 'j-warrant'); wr.append(head, witnessBadges(f));
  const w = f.witnesses || {};
  if (w.team) { const q = el('p', 'j-quote'); q.append(document.createTextNode(`${w.team.type}: “${plainQuote(w.team.source).slice(0, 220)}” `)); if (w.team.cite) q.append(evidenceLink(w.team.cite, null)); wr.append(q); }
  if (w.history) wr.append(el('p', 'j-small', 'History: ' + w.history.why));
  else if (f.szz) wr.append(el('p', 'j-small', 'Bug archaeology (extra evidence, not a witness): ' + f.szz.text));
  ((f.szz || {}).llm4szz || []).filter(x => x.status === 'ok').slice(0, 2).forEach(x => wr.append(el('p', 'j-small',
    `LLM4SZZ (citations checked): fix ${x.fix.slice(0, 8)} was most likely introduced by ${x.pr ? 'PR #' + x.pr : x.introducing.slice(0, 8)}` + (x.agrees_with_r_szz ? ' (agrees with SZZ)' : ' (differs from SZZ)'))));
  return wr;
}
function cardFix(f) {
  const rk = f.rank || {}; const fx = el('div', 'j-fix'); fx.append(el('b', null, 'Fix'));
  if (f.better_example) fx.append(el('p', null, 'Copy the repo’s own pattern: ' + f.better_example.text));
  const wi = whatIfLine(f); if (wi) fx.append(wi);   // tool-computed counterfactual (frontend/js/judge/whatif.js)
  if ((rk.open_prs || []).length) {
    const p = el('p', 'j-pr'); p.append(el('b', null, 'Fix it while you’re there: '));
    rk.open_prs.slice(0, 3).forEach((n, i) => { const t = (J.open_prs || {})[n]; p.append(aEl(prLink(n), `#${n}` + (t ? ` ${t.title}` : ''), 'mono')); if (i < Math.min(3, rk.open_prs.length) - 1) p.append(document.createTextNode(' · ')); });
    const why = el('span', 'j-small', ' — findings shown on work in progress get fixed far more often (>70% vs ~0% from lists).');
    why.title = 'Reported for Facebook’s Infer analyser (Distefano et al., CACM 2019): issues shown while the change is under review got fixed over 70% of the time, issues sent as batch lists almost never.';
    p.append(why);
    fx.append(p);
  }
  if (f.jit_open_pr) fx.append(el('p', 'j-small', 'Review with care: ' + f.jit_open_pr.text));
  if (fx.childNodes.length === 1) fx.append(el('p', 'j-small', 'No in-repo example found; see the grounds.'));
  appendGuardrailLine(fx, f);
  return fx;
}
function cardDecision(f) {
  const box = el('div', 'j-decision'); const q = f.decision_question;
  box.append(el('b', null, 'Decision'));
  if (!q) { box.append(el('p', 'j-small', decisionNote(f))); return box; }
  box.append(el('p', null, q.prompt));
  const ul = el('ul', 'j-options');
  (q.options || []).forEach(option => {
    const li = el('li'); li.append(el('b', null, option.label + ': '), document.createTextNode(`the tool will ${option.action}.`)); ul.append(li);
  });
  box.append(ul);
  const wi = whatIfLine(f); if (wi) box.append(wi);
  return box;
}
/* same text as judge.md (judge/decision_questions.py decision_note): only a deliberate decision is "recorded" */
function decisionNote(f) {
  return f.verdict === 'DECISION (deliberate)' ? 'This trade-off is already recorded; see the evidence and gates.'
    : 'Question not generated (re-run the judge).';
}
function cardAction(f) { return f.verdict === 'FIX' ? cardFix(f) : cardDecision(f); }
function cardCertainty(f) {
  const rk = f.rank || {}; const ce = el('div', 'j-cert');
  const grid = grid100(rk.p_top5, 'random weightings put it in the top 5'); grid.title = TERM_TIP.weighting; ce.append(grid);
  const t = el('div', 'j-certtxt'); const nTiers = (J.robustness || {}).n_tiers;
  const first = el('div'); first.append(document.createTextNode(`#1 in ${Math.round(100 * (rk.p_first || 0))} of 100 `), termEl('weightings', 'weighting'),
    document.createTextNode(' · '), termEl('tier', 'tier'), document.createTextNode(` ${rk.tier}` + (nTiers ? ` of ${nTiers}` : '')));
  const range = el('div');
  if (rk.lo) range.append(termEl('Rank range', 'range'), document.createTextNode(` ${rk.lo}–${rk.hi} when the change history is resampled` + (rk.uncertain ? ' (wide: the exact rank is uncertain)' : '')));
  else range.append(termEl('Rank range', 'range'), document.createTextNode(': not computed (outside the leading tiers)'));
  const next = el('div', 'j-small', rk.vs_next ? 'Why above the next: ' + plainCriteria(rk.vs_next) : ''); if (rk.vs_next) next.title = TERM_TIP.criteria;
  t.append(first, range, next);
  ce.append(t);
  return ce;
}
function card(f, n) {
  const c = el('article', 'j-card'); c.id = 'j-' + f.id;
  c.append(cardHeader(f, n));
  const claim = el('p', 'j-claim'); claim.append(el('b', null, 'Claim  '), document.createTextNode(`${f.principle}. `), el('span', 'j-paper', f.paper)); c.append(claim);
  c.append(cardGrounds(f), cardWarrant(f), cardAction(f), cardCertainty(f));
  if (f.judgment && f.judgment.status === 'ok') c.append(el('p', 'j-llm', `LLM (${f.judgment.agreement} samples valid, citations checked): ${f.judgment.judgment}`));
  c.append(cardHistoryLine(f));
  if (typeof cardOrigin === 'function') { const o = cardOrigin(f); if (o) c.append(o); }  // origin.js
  if (typeof cardFixPlan === 'function') { const fp = cardFixPlan(f); if (fp) c.append(fp); }  // fix_plan.js
  c.append(buildCardAppealBox(f, c));   // "Not useful → appeal" (frontend/js/judge/appeals.js)
  return c;
}
function cardHistoryLine(f) {   // was "Genealogy vs A: born · developer-perceived severity 4/5"
  const p = el('p', 'j-small');
  p.append(termEl('Since A', 'genealogy'), document.createTextNode(`: ${GENEALOGY_TEXT[f.genealogy] || f.genealogy || 'unknown'}`));
  if (f.dev_severity != null) p.append(document.createTextNode(' · '), termEl('developers rate this kind', 'severity'), document.createTextNode(` ${f.dev_severity} of 5`));
  return p;
}

/* ---------- tables and lists below the cards */

/* ---------- side column: map on top, code panel below */
