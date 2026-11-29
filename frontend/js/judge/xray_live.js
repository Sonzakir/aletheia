/* ---------- "Analyze live" card at the top of the PR X-ray section (commands/serve.py). Only when the page is served by
   `repojudge serve` (GET /api/health answers within 800 ms); on a static file nothing is drawn. The user types a PR
   number or a commit sha, the server runs the PR X-ray on that one change and the card shows the stages, then a
   verdict line and the same detail lists as the PR X-ray table (prxBuildDetails). Repo strings only via el(). */
const XL_EXAMPLES = [['#14360', 'new module cycle'], ['#14810', 'new warnings'], ['#14168', 'cross-module calls']];
const XL_POLL_MS = 250;
const XL = { health: null, job: null, timer: null, tick: null, t0: 0 };

function xlInstall() {
  if (typeof document === 'undefined' || typeof fetch === 'undefined') return;
  if (typeof location !== 'undefined' && location.protocol === 'file:') return;   // a static file has no server (and the blocked fetch logs a console error)
  xlFetchJson('/api/health', null, 800).then(h => {
    if (!h || !h.ok) return;
    XL.health = h;
    const box = document.getElementById('view-drift'); if (!box) return;
    xlMountIfReady(box);
    new MutationObserver(() => xlMountIfReady(box)).observe(box, { childList: true, subtree: false });
  }).catch(() => {});
}
function xlMountIfReady(box) {
  const sec = box.querySelector('.prx'); if (!sec || sec.querySelector('.xl')) return;
  try { sec.insertBefore(xlBuildCard(XL.health), sec.firstChild); } catch (err) { console.error('analyze live:', err); }
}
function xlFetchJson(url, body, timeoutMs) {
  const ctl = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const t = timeoutMs && ctl ? setTimeout(() => ctl.abort(), timeoutMs) : null;
  const opt = body ? { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Repojudge': '1' }, body: JSON.stringify(body) } : {};
  if (ctl) opt.signal = ctl.signal;
  const base = typeof window !== 'undefined' && window.RJ_API_BASE;  // `repojudge hub`: /r/<id>/api/...
  if (base) url = base.replace(/\/$/, '') + url;
  return fetch(url, opt).then(r => r.json().then(j => (t && clearTimeout(t), Object.assign({ httpStatus: r.status }, j))));
}

/* ---------- card */
function xlBuildCard(h) {
  const card = el('section', 'xl', null, { 'aria-labelledby': 'xl-title' });
  const head = el('div', 'xl-head'); const titles = el('div');
  titles.append(el('h2', 'xl-title', 'Analyze any change live', { id: 'xl-title' }),
    el('p', 'xl-sub', 'Static analysis of a pull request or commit: call graph (Eclipse JDT) + PMD + Semgrep team rules. No build, runs locally.'));
  const status = el('p', 'xl-status', null, { title: `B = ${String(h.b_sha || '').slice(0, 10)}` });
  status.append(el('span', 'xl-dot', null, { 'aria-hidden': 'true' }), el('span', null, `Live · call graph ${fmt((h.graph || {}).methods)} methods ready`));
  head.append(titles, status);
  const form = el('form', 'xl-form', null, { role: 'search', 'aria-label': 'Analyze a change' });
  const input = el('input', 'xl-input', null, { id: 'xl-q', type: 'text', autocomplete: 'off', spellcheck: 'false',
    placeholder: 'PR number or commit sha, e.g. #14360 or 3efa91c112', 'aria-describedby': 'xl-kind' });
  const label = el('label', 'xl-sr', 'PR number or commit sha', { for: 'xl-q' });
  const kind = el('span', 'xl-kind', 'PR or commit', { id: 'xl-kind', 'aria-live': 'polite' });
  const btn = el('button', 'xl-go', 'Analyze', { type: 'submit' });
  const field = el('div', 'xl-field'); field.append(label, kind, input, btn);
  form.append(field);
  input.oninput = () => { kind.textContent = xlDetectKind(input.value); };
  form.onsubmit = ev => { if (ev) ev.preventDefault(); xlStart(card, input.value); };
  const chips = el('div', 'xl-examples'); chips.append(el('span', 'xl-muted', 'Try:'));
  XL_EXAMPLES.forEach(([q, what]) => {
    const b = el('button', 'xl-chip', null, { type: 'button' }); b.append(el('b', 'mono', q), el('span', null, ` ${what}`));
    b.onclick = () => { input.value = q; kind.textContent = xlDetectKind(q); xlStart(card, q); }; chips.append(b);
  });
  const live = el('div', 'xl-live', null, { 'aria-live': 'polite' });
  card.append(head, form, chips, live);
  return card;
}
function xlDetectKind(v) {
  const s = String(v || '').trim();
  if (/^#?\s*\d{1,6}$/.test(s)) return 'Pull request';
  if (/^[0-9a-fA-F]{7,40}$/.test(s)) return 'Commit';
  return s ? 'Not a PR or sha' : 'PR or commit';
}

/* ---------- run: POST, then poll the job every 250 ms */
function xlStart(card, query) {
  const live = card.querySelector('.xl-live'); const btn = card.querySelector('.xl-go');
  if (XL.busy) return;
  XL.busy = true; btn.disabled = true; XL.t0 = Date.now();
  live.replaceChildren(xlBuildProgress(null));
  xlFetchJson('/api/analyze', { query }).then(r => {
    if (r.error) { xlShowError(card, r.error); return; }
    XL.job = r.job; xlPoll(card);
  }).catch(() => xlShowError(card, { message: 'The local server did not answer.', hint: 'Is `repojudge serve` still running?' }));
}
function xlPoll(card) {
  XL.timer = setTimeout(() => {
    xlFetchJson(`/api/jobs/${XL.job}`).then(j => {
      XL.timer = null;
      if (j.state === 'done') return xlShowResult(card, j);
      if (j.state === 'error') return xlShowError(card, j.error || {});
      xlUpdateProgress(card, j); xlPoll(card);
    }).catch(() => { XL.timer = null; xlShowError(card, { message: 'Lost the connection to the local server.' }); });
  }, XL_POLL_MS);
}
function xlFinish(card) { XL.timer = null; XL.busy = false; const b = card.querySelector('.xl-go'); if (b) b.disabled = false; }

/* ---------- progress: stepper + bar + elapsed */
function xlBuildProgress(job) {
  const box = el('div', 'xl-progress');
  const top = el('div', 'xl-ptop'); top.append(el('span', 'xl-pmsg', 'Analyzing…'), el('span', 'xl-elapsed tnum', '0.0 s'));
  const bar = el('div', 'xl-bar', null, { role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': '0', 'aria-label': 'Analysis progress' });
  bar.append(el('div', 'xl-bar-fill'));
  box.append(top, bar, el('ol', 'xl-steps'));
  if (job) xlFillSteps(box, job);
  return box;
}
function xlUpdateProgress(card, job) {
  let box = card.querySelector('.xl-progress');
  if (!box) { box = xlBuildProgress(null); card.querySelector('.xl-live').replaceChildren(box); }
  xlFillSteps(box, job);
}
function xlFillSteps(box, job) {
  const steps = job.stages || []; const ol = box.querySelector('.xl-steps'); ol.replaceChildren();
  steps.forEach(s => {
    const li = el('li', `xl-step is-${s.state}`, null, { title: s.text || '' });
    li.append(el('span', 'xl-step-dot', s.state === 'done' ? '✓' : '', { 'aria-hidden': 'true' }), el('span', 'xl-step-name', s.label),
      el('span', 'xl-step-ms tnum', s.state === 'done' ? xlMs(s.ms) : s.state === 'running' ? '…' : ''));
    ol.append(li);
  });
  const done = steps.filter(s => s.state === 'done').length; const pct = steps.length ? Math.round(100 * done / steps.length) : 0;
  const bar = box.querySelector('.xl-bar'); bar.setAttribute('aria-valuenow', String(pct)); bar.firstChild.style.width = pct + '%';
  const run = steps.find(s => s.state === 'running');
  box.querySelector('.xl-pmsg').textContent = run ? `${run.label}…` : 'Analyzing…';
  box.querySelector('.xl-elapsed').textContent = `${(job.elapsed || 0).toFixed(1)} s`;
}
function xlMs(ms) { return ms == null ? '' : ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`; }

/* ---------- result: verdict line + chips + the PR X-ray detail lists, each with its source */
function xlShowResult(card, job) {
  xlFinish(card);
  const R = job.result || {}; const it = R.item || {};
  const box = el('div', 'xl-result');
  const h = el('h3', 'xl-verdict', xlVerdictText(R), { tabindex: '-1' });
  box.append(h, xlBuildChips(it), xlBuildMeta(R, job), xlBuildStepSummary(job));
  const det = typeof prxBuildDetails === 'function' && it.methods ? prxBuildDetails(it) : el('p', 'xl-muted', 'No details.');
  xlBadgeHeadings(det);
  box.append(det);
  card.querySelector('.xl-live').replaceChildren(box);
  if (h.focus) h.focus();
}
function xlName(R) { return R.pr ? `PR #${R.pr}` : `Commit ${String(R.sha || '').slice(0, 10)}`; }
function xlVerdictText(R) {
  const it = R.item || {}; const c = it.calls || {}; const a = it.analyzers || {}; const e = it.endpoints || {};
  const cyc = c.new_module_edges_closing_cycle || []; const parts = [];
  if (cyc.length) parts.push(`created ${cyc.length} new module cycle${cyc.length > 1 ? 's' : ''} (${cyc.map(([edge]) => edge.replace('->', ' → ')).join(', ')})`);
  parts.push(`added ${fmt(c.new_cross_module || 0)} cross-module call${c.new_cross_module === 1 ? '' : 's'}`);
  if (c.new_cross_module_breaking_team_rule) parts.push(`broke a team rule ${c.new_cross_module_breaking_team_rule} time${c.new_cross_module_breaking_team_rule > 1 ? 's' : ''}`);
  if (a.status === 'ran') parts.push(`${a.new_total || 0} new static-analysis warning${a.new_total === 1 ? '' : 's'}`);
  parts.push(`reaches ${e.endpoints_reached || 0} API endpoint${e.endpoints_reached === 1 ? '' : 's'}`);
  const last = parts.pop();
  return `${xlName(R)} ${parts.length ? parts.join(', ') + ' and ' : ''}${last}.`;
}
function xlBuildChips(it) {
  const c = it.calls || {}; const a = it.analyzers || {}; const e = it.endpoints || {}; const m = (it.methods || {}).production || {};
  const row = el('div', 'xl-chips');
  const chip = (cls, txt, tip) => { const s = el('span', `xl-c ${cls}`, txt); if (tip) s.title = tip; row.append(s); };
  const cyc = (c.new_module_edges_closing_cycle || []).length;
  chip(cyc ? 'is-danger' : 'is-ok', cyc ? `${cyc} new cycle${cyc > 1 ? 's' : ''}` : 'no new cycle');
  if (c.new_cross_module_breaking_team_rule) chip('is-danger', `${c.new_cross_module_breaking_team_rule} rule break${c.new_cross_module_breaking_team_rule > 1 ? 's' : ''}`);
  const team = ((a.by_tool || {}).semgrep || {}).new || 0;
  if (team) chip('is-danger', `${team} team-rule hit${team > 1 ? 's' : ''}`);
  if (a.status === 'ran') chip(a.new_total ? 'is-warn' : 'is-ok', `${a.new_total || 0} new warning${a.new_total === 1 ? '' : 's'}`, `${a.fixed_total || 0} fixed`);
  chip('is-neutral', `${fmt(c.new_cross_module || 0)} cross-module calls`);
  chip('is-neutral', `${(c.new_module_edges || []).length} new module edges`);
  chip('is-neutral', `${m.changed || 0} changed · ${m.added || 0} added · ${m.removed || 0} removed methods`);
  chip('is-neutral', `${e.endpoints_reached || 0} endpoints`);
  return row;
}
function xlBuildMeta(R, job) {
  const p = el('p', 'xl-meta');
  const link = R.pr && typeof prLink === 'function' ? prLink(R.pr) : null;
  if (R.subject) p.append(link ? aEl(link, R.subject, 'xl-subject') : el('span', 'xl-subject', R.subject));
  const commit = xlCommitLink(R.sha);
  p.append(el('span', 'xl-muted', ' · '), commit ? aEl(commit, String(R.sha).slice(0, 10), 'mono') : el('span', 'mono', String(R.sha || '').slice(0, 10)));
  if (R.date) p.append(el('span', 'xl-muted', ` · ${R.date}`));
  p.append(el('span', 'xl-time', R.from_cache ? ` · from cache in ${(job.elapsed || 0).toFixed(1)} s` : ` · analyzed in ${(R.seconds || job.elapsed || 0).toFixed(1)} s`));
  return p;
}
function xlCommitLink(sha) {
  if (typeof D === 'undefined' || !D.base || !sha) return null;
  const m = /^https:\/\/github\.com\/([^/]+\/[^/]+)\//.exec(D.base);
  return m && /^[0-9a-f]{7,40}$/.test(sha) ? safeHref(`https://github.com/${m[1]}/commit/${sha}`) : null;
}
function xlBuildStepSummary(job) {
  const p = el('p', 'xl-muted xl-steps-done');
  p.textContent = (job.stages || []).filter(s => s.state === 'done' && s.ms != null)
    .map(s => `${s.label} ${s.text === 'cached' ? 'cached' : xlMs(s.ms)}`).join(' · ');
  return p;
}
function xlBadgeHeadings(det) {
  det.querySelectorAll('h3').forEach(h => {
    const t = h.textContent; let src = null;
    if (/warnings/i.test(t)) src = 'PMD 7 · Semgrep · Artemis team rules';
    else if (/methods|calls|Endpoints/i.test(t)) src = 'Eclipse JDT call graph';
    if (src) h.append(el('span', 'xl-src', src));
  });
}

/* ---------- errors: inline, reason + suggestion */
function xlShowError(card, err) {
  xlFinish(card);
  const box = el('div', 'xl-error', null, { role: 'alert' });
  box.append(el('p', 'xl-error-msg', err.message || 'Something went wrong.'));
  if (err.hint) box.append(el('p', 'xl-muted', err.hint));
  const chips = el('div', 'xl-examples');
  XL_EXAMPLES.forEach(([q]) => { const b = el('button', 'xl-chip', q, { type: 'button' });
    b.onclick = () => { card.querySelector('.xl-input').value = q; xlStart(card, q); }; chips.append(b); });
  box.append(chips);
  card.querySelector('.xl-live').replaceChildren(box);
}

xlInstall();
