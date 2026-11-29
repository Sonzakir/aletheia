/* ---------- "PR X-ray" section at the top of the Before/after (Drift) view (judge/pr_xray.py → judge.json pr_xray,
   slimmed by report/judge_view.py). What each recent PR changed in the Java code: methods, new cross-module calls,
   new module edges, new cycles, team-rule breaks, REST endpoints reached, new static-analysis warnings (Semgrep team
   rules + PMD baseline) inside the changed methods. Repo strings only via el()/textContent. */
const PRX = ((typeof D !== 'undefined' && D.judge) || {}).pr_xray || null;
const PRX_CC = ((typeof D !== 'undefined' && D.judge) || {}).call_coupling || null;

/* ---------- mount once drift.js (or shell.js shNoDrift, judge-only run) has built the view: first child of #view-drift (full-width grid row, prx- CSS) */
function prxInstallMount() {
  if (typeof document === 'undefined') return;
  const box = document.getElementById('view-drift'); if (!box) return;
  prxMountIfReady(box);
  new MutationObserver(() => prxMountIfReady(box)).observe(box, { attributes: true, childList: true });
}
function prxMountIfReady(box) {
  const built = box.dataset.ready && (box.querySelector('.ba') || box.querySelector('.nodrift'));   // drift view, or shell's no-drift note
  if (!built || box.querySelector('.prx')) return;
  try { const sec = prxBuildSection(PRX, PRX_CC); if (sec) box.insertBefore(sec, box.firstChild); } catch (err) { console.error('pr x-ray:', err); }
}

/* ---------- build */
function prxBuildSection(X, CC) {
  if (!X || X.status !== 'ran') return null;   // not run for this repo: say nothing
  const sec = el('section', 'prx', null, { 'aria-labelledby': 'prx-title' });
  sec.append(el('h2', null, 'PR X-ray: what each recent PR changed in the Java code', { id: 'prx-title' }));
  if (X.status !== 'ran') { sec.append(el('p', 'prx-muted', `Not run: ${X.status}.`)); return sec; }
  sec.append(el('p', 'prx-muted', prxHeaderLine(X, CC)));
  if (X.analyzers_summary) sec.append(el('p', 'prx-muted', prxAnalyzerLine(X.analyzers_summary)));
  sec.append(prxBuildTable(prxSortItems(X.items || [])));
  if (CC) sec.append(el('p', 'prx-muted', prxCouplingLine(CC)));
  if ((X.limits || []).length) { const d = el('details', 'prx-limits'); d.append(el('summary', null, 'Limits'), el('p', 'prx-muted', X.limits.join(' '))); sec.append(d); }
  return sec;
}
function prxHeaderLine(X, CC) {
  const g = (CC && CC.graph) || {}; const b = X.callers_as_of || {};
  return `Call graph at B: ${fmt(g.methods || 0)} methods, ${fmt(g.edges || 0)} exact call edges, ${g.syntax_error_files || 0} files with syntax errors. `
    + `Callers as of B ${String(b.sha || '').slice(0, 10)}. ${X.prs} PRs in ${X.seconds} s.`;
}
function prxAnalyzerLine(S) {
  const t = S.tools || {}, sg = t.semgrep || {}, pmd = t.pmd || {};
  const part = (x, name, what) => x.version === 'not installed' ? `${name} (not installed)` : `${name} (${what}: ${x.rules || 0})`;
  return `Static analysis: ${part(sg, 'Semgrep', 'team rules')} + ${part(pmd, 'PMD', 'baseline rules')} on changed methods only. `
    + `${S.new_total || 0} new, ${S.fixed_total || 0} fixed warnings in ${S.seconds} s.`;
}
function prxCouplingLine(CC) {
  if (CC.status !== 'ran') return `Call-level coupling: ${CC.status || 'not run'}.`;
  return `${fmt(CC.cross_module_call_sites)} cross-module call sites over ${fmt(CC.module_pairs_with_calls)} module pairs; `
    + `${CC.mutual_pairs_types_only} of ${CC.mutual_pairs} mutually importing pairs are types-only in one direction (imports, no calls).`;
}

/* ---------- order: new cycles first, then new cross-module calls, then PR number (deterministic) */
function prxCycles(it) { return ((it.calls || {}).new_module_edges_closing_cycle || []).length; }
function prxCross(it) { return (it.calls || {}).new_cross_module || 0; }
function prxSortItems(items) {
  return items.map((it, i) => [it, i]).sort(([a, i], [b, j]) => prxCycles(b) - prxCycles(a) || prxCross(b) - prxCross(a) || i - j).map(([it]) => it);
}

/* ---------- table: one button row per PR, a details row under it */
function prxBuildTable(items) {
  const wrap = el('div', 'prx-scroll');
  const t = el('table', 'prx-table'); const hd = el('tr');
  ['PR', 'Methods chg / add / rem', 'New calls (cross-module)', 'New module edges', 'New cycles', 'Rule breaks', 'New warnings', 'Endpoints'].forEach(h => hd.append(el('th', null, h)));
  const head = el('thead'); head.append(hd); const body = el('tbody');
  items.forEach((it, k) => prxAppendRows(body, it, k));
  t.append(head, body); wrap.append(t); return wrap;
}
function prxAppendRows(body, it, k) {
  const tr = el('tr', 'prx-row' + (it.status === 'ran' ? '' : ' is-muted'));
  const name = it.pr ? `#${it.pr}` : String(it.sha || '');
  const prCell = el('td', 'mono'); const a = aEl(it.pr && typeof prLink === 'function' ? prLink(it.pr) : null, name, 'mono');
  if (it.subject) a.title = it.subject; prCell.append(a); tr.append(prCell);
  if (it.status !== 'ran') { const td = el('td', 'prx-muted', it.status); td.setAttribute('colspan', '7'); tr.append(td); body.append(tr); return; }
  const m = it.methods.production || {}, c = it.calls || {}, e = it.endpoints || {};
  tr.append(el('td', 'tnum', `${m.changed || 0} / ${m.added || 0} / ${m.removed || 0}`), el('td', 'tnum', `${c.new || 0} (${c.new_cross_module || 0})`),
    el('td', 'tnum', String((c.new_module_edges || []).length)), prxCycleCell(c), el('td', 'tnum', String(c.new_cross_module_breaking_team_rule || 0)), prxWarningCell(it.analyzers),
    el('td', 'tnum', `${e.endpoints_reached_exact || 0} / ${e.endpoints_reached || 0}`));
  const det = el('tr', 'prx-det', null, { id: `prx-det-${k}` }); det.hidden = true;
  const dtd = el('td'); dtd.setAttribute('colspan', '8'); det.append(dtd);
  tr.setAttribute('tabindex', '0'); tr.setAttribute('role', 'button'); tr.setAttribute('aria-expanded', 'false'); tr.setAttribute('aria-controls', det.id);
  const toggle = () => { if (!dtd.childNodes.length) dtd.append(prxBuildDetails(it)); det.hidden = !det.hidden; tr.setAttribute('aria-expanded', String(!det.hidden)); };
  tr.onclick = ev => { if (ev && ev.target && ev.target.tagName === 'A') return; toggle(); };
  tr.onkeydown = ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); toggle(); } };
  body.append(tr, det);
}
function prxCycleCell(c) {
  const cyc = c.new_module_edges_closing_cycle || []; const td = el('td');
  if (!cyc.length) { td.append(el('span', 'prx-muted', '0')); return td; }
  const chip = el('span', 'j-verdict v-fix', `${cyc.length} new cycle${cyc.length > 1 ? 's' : ''}`);
  chip.title = cyc.map(([edge, back]) => `${edge}, back: ${back}`).join('\n'); td.append(chip); return td;
}

function prxWarningCell(a) {
  const td = el('td');
  if (!a || a.status !== 'ran') { td.append(el('span', 'prx-muted', a ? '-' : '')); if (a) td.title = a.status; return td; }
  if (!a.new_total) { td.append(el('span', 'prx-muted', '0')); td.title = `${a.fixed_total || 0} fixed`; return td; }
  const team = (a.by_tool && a.by_tool.semgrep && a.by_tool.semgrep.new) || 0;
  const chip = el('span', 'j-verdict v-fix' + (team ? ' prx-team' : ''), String(a.new_total));
  chip.title = `${a.new_total} new (${team} team rule), ${a.fixed_total || 0} fixed`; td.append(chip); return td;
}

/* ---------- details: changed methods, new cross-module calls, endpoints (capped lists, "+N more" from exact totals) */
function prxBuildDetails(it) {
  const box = el('div', 'prx-details'); const c = it.calls || {}, e = it.endpoints || {};
  (c.new_module_edges_closing_cycle || []).forEach(([edge, back]) => box.append(el('p', 'prx-cycle', `New cycle: ${edge}, path back at B: ${back}`)));
  prxAppendList(box, 'Changed / added / removed methods', it.methods.items || [], it.methods.n || 0,
    x => `${x.change} ${prxShortKey(x.key)} · ${x.file}:${x.start}${x.role === 'test' ? ' (test)' : ''}`);
  prxAppendCalls(box, c.cross_module_items || [], c.new_cross_module_pairs || 0);
  prxAppendWarnings(box, it.analyzers);
  prxAppendList(box, 'Endpoints reached', e.items || [], e.endpoints_reached || 0,
    x => `${x.verb || ''} ${x.path || ''} · ${x.file}:${x.line}${x.exact ? '' : ' (via override)'}`);
  return box;
}
function prxAppendList(box, title, rows, total, text) {
  box.append(el('h3', null, `${title} (${total})`));
  if (!rows.length) { box.append(el('p', 'prx-muted', 'none')); return; }
  const ul = el('ul', 'prx-list'); rows.forEach(x => ul.append(el('li', 'mono', text(x)))); box.append(ul);
  if (total > rows.length) box.append(el('p', 'prx-muted', `+${total - rows.length} more`));
}
function prxAppendCalls(box, rows, total) {
  box.append(el('h3', null, `New cross-module calls (${total} caller → callee pairs)`));
  if (!rows.length) { box.append(el('p', 'prx-muted', 'none')); return; }
  const ul = el('ul', 'prx-list');
  rows.forEach(x => {
    const li = el('li'); const s = x.site;
    li.append(el('span', 'mono', `${prxShortKey(x.caller)} → ${prxShortKey(x.callee)}`), el('span', 'prx-muted', ` ${x.from} → ${x.to}${s ? ` · ${s.file}:${s.line}` : ''} `));
    if (x.new_module_edge) li.append(el('span', 'j-verdict v-dec', 'new module edge'));
    if (x.closes_cycle) { const ch = el('span', 'j-verdict v-fix', 'closes a cycle'); ch.title = `path back: ${(x.cycle_path || []).join(' → ')}`; li.append(ch); }
    if (x.breaks_team_rule) li.append(el('span', 'j-verdict v-fix', 'breaks a rule'));
    ul.append(li);
  });
  box.append(ul);
  if (total > rows.length) box.append(el('p', 'prx-muted', `+${total - rows.length} more`));
}
function prxAppendWarnings(box, a) {
  if (!a) return;
  box.append(el('h3', null, `New static-analysis warnings in changed methods (${a.new_total || 0}; ${a.fixed_total || 0} fixed)`));
  if (a.status !== 'ran') { box.append(el('p', 'prx-muted', `Not run: ${a.status}.`)); return; }
  const rows = a.new || [];
  if (!rows.length) { box.append(el('p', 'prx-muted', 'none')); return; }
  const ul = el('ul', 'prx-list');
  rows.forEach(w => {
    const li = el('li');
    li.append(el('span', 'j-verdict ' + (w.tool === 'semgrep' ? 'v-fix prx-team' : 'v-dec'), w.label), el('span', 'mono', ` ${w.rule} `),
      el('span', null, w.message || ''), el('span', 'prx-muted', ` · ${prxShortKey(w.method)} · ${w.file}:${w.line}`));
    ul.append(li);
  });
  box.append(ul);
  if ((a.new_total || 0) > rows.length) box.append(el('p', 'prx-muted', `+${a.new_total - rows.length} more`));
}
function prxShortKey(k) {   // de.tum.x.Foo#bar(int) -> Foo#bar(int)
  const s = String(k || ''); const h = s.indexOf('#'); const cls = h < 0 ? s : s.slice(0, h);
  return cls.slice(cls.lastIndexOf('.') + 1) + (h < 0 ? '' : s.slice(h).replace(/\(([^)]*)\)/, (_, a) => `(${a.split(',').filter(Boolean).map(t => t.slice(t.lastIndexOf('.') + 1)).join(', ')})`));
}

prxInstallMount();
