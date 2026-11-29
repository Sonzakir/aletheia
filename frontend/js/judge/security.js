/* ---------- Judge tab: "Security" section (judge/vulnerabilities.py). Repo + OSV strings only via el()/textContent.
   Summary A vs B, then one card per vulnerable library (worst first): advisories, fixed version, where it is used
   (file:line opens the code panel) or which library pulls it in, which PR brought it in, days exposed.
   Runtime (ships to users) before dev-only; CISA KEV = exploited in the wild; EPSS = modelled 30-day exploit chance. */
const SEV_CLS = { CRITICAL: 'v-fix', HIGH: 'v-fix', MODERATE: 'v-dec', LOW: 'v-sup' };

function sevLine(c) {
  const parts = Object.entries((c && c.by_severity) || {}).map(([k, v]) => `${v} ${k.toLowerCase()}`);
  return parts.length ? parts.join(', ') : 'none';
}
function prOrCommit(c) {
  if (!c) return el('span', null, 'unknown commit');
  const label = c.pr ? `PR #${c.pr}` : `commit ${c.short}`;
  const href = c.pr ? prLink(c.pr) : (D.base ? safeHref(D.base.replace(/\/blob\/[^/]+$/, '/commit/' + c.sha)) : null);
  const a = aEl(href, label); a.title = c.title || '';
  const s = el('span'); s.append(a, document.createTextNode(` (${c.date})`)); return s;
}
function advisoryLink(x) {
  const a = aEl(safeOsv(x.url), x.cve || x.id); a.title = x.summary || ''; return a;
}
function safeOsv(u) { return typeof u === 'string' && /^https:\/\/osv\.dev\/vulnerability\/[\w.:-]+$/.test(u) ? u : null; }

function securitySummary(sec) {
  const box = el('div', 'j-card');
  const p = el('p', 'j-claim');
  p.append(el('b', null, 'Known vulnerable libraries  '),
    document.createTextNode(`A: ${sec.a.packages} of ${sec.a.libraries} (${sevLine(sec.a)}; ${(sec.a.runtime || {}).packages ?? '?'} ship to users) → `
      + `B: ${sec.b.packages} of ${sec.b.libraries} (${sevLine(sec.b)}; ${(sec.b.runtime || {}).packages ?? '?'} ship to users`
      + (sec.kev_b ? `; ${sec.kev_b} exploited in the wild (CISA KEV)` : '') + '). '
      + `${sec.new_since_a} new, ${sec.fixed_since_a} fixed`
      + (sec.still_vulnerable_since_a ? `, ${sec.still_vulnerable_since_a} upgraded but still vulnerable` : '')
      + (sec.unverified_since_a ? `, ${sec.unverified_since_a} not verifiable` : '') + ' since A.'));
  box.append(p);
  box.append(el('p', 'j-small', `Source: ${sec.source}. Checked files: ${(sec.sources || []).join(', ') || 'none found'}.`
    + (sec.complete ? '' : ' Lookup incomplete (offline or OSV error): missing answers are not "safe".')));
  (sec.notes || []).forEach(n => box.append(el('p', 'j-small', n)));
  return box;
}
function securityCard(it, n) {
  const c = el('article', 'j-card');
  const h = el('div', 'j-card-h');
  h.append(el('span', 'j-verdict ' + (SEV_CLS[it.severity] || 'v-sup'), it.severity), el('h3', null, `${n}. ${it.name}@${it.version}`));
  if (it.kev) h.append(el('span', 'j-verdict v-fix', 'KEV: exploited in the wild', { title: `CISA KEV since ${it.kev_added}` }));
  h.append(el('span', 'j-chip', it.scope === 'runtime' ? 'ships to users' : `${it.scope}-only`),
    el('span', 'j-chip', it.ecosystem + (it.direct ? ' · direct' : ' · indirect')));
  c.append(h);
  const adv = el('p', 'j-claim'); adv.append(el('b', null, `${it.n_advisories} advisor${it.n_advisories === 1 ? 'y' : 'ies'}  `));
  (it.advisories || []).slice(0, 4).forEach((x, i) => { if (i) adv.append(document.createTextNode(' · ')); adv.append(advisoryLink(x), document.createTextNode(` ${x.severity.toLowerCase()}`)); });
  c.append(adv);
  if (it.epss !== null && it.epss !== undefined) c.append(el('p', 'j-small', `EPSS: ${(100 * it.epss).toFixed(1)}% chance of exploitation in the next 30 days (percentile ${Math.round(100 * (it.epss_percentile || 0))}).`));
  if (it.advisories && it.advisories[0]) c.append(el('p', 'j-small', it.advisories[0].summary || ''));
  c.append(el('p', 'j-small', it.fixed_in && it.fixed_in.length ? `Fixed in ${it.fixed_in.join(', ')}.` : 'No fixed version published yet.'));
  const u = it.usage || {};
  const where = el('p', 'j-small');
  if (u.files) {
    where.append(el('b', null, 'Used by  '), document.createTextNode(`${u.files} file(s) in ${(u.modules || []).slice(0, 5).join(', ')}${u.heuristic ? ' (heuristic package match)' : ''}: `));
    (u.sites || []).slice(0, 4).forEach((e, i) => { if (i) where.append(document.createTextNode(' · ')); where.append(secLink(e)); });
  } else if (it.reached_through) {
    const rt = it.reached_through; const ru = rt.usage || {};
    where.append(el('b', null, 'Pulled in via  '), document.createTextNode((it.via || []).join(' → ') + ` → ${it.name}`
      + (it.via_source ? ` (${it.via_source})` : '') + '. '));
    if (ru.files) {
      where.append(document.createTextNode(`${rt.name} is used by ${ru.files} file(s): `));
      (ru.sites || []).slice(0, 3).forEach((e, i) => { if (i) where.append(document.createTextNode(' · ')); where.append(secLink(e)); });
    }
  } else {
    where.append(document.createTextNode('No direct import found in production code.'));
  }
  c.append(where);
  const org = el('p', 'j-small');
  org.append(el('b', null, it.present_at_a ? 'Present before A' : 'Brought in by  '));
  if (!it.present_at_a) org.append(prOrCommit(it.introduced_by));
  const ex = it.exposure || {};
  if (ex.before_public) org.append(document.createTextNode(` · advisory only published later (${ex.known_since}), after this snapshot`));
  else if (ex.days !== null && ex.days !== undefined) org.append(document.createTextNode(` · exposed ${ex.days} days (advisory public since ${ex.known_since || '?'})`));
  c.append(org);
  const loc = el('p', 'j-small'); loc.append(document.createTextNode('Pinned in '), secLink({ file: it.file, start: it.line, end: it.line })); c.append(loc);
  return c;
}
/* file:line link for the Security section. In the Judge view it opens the Judge code panel (evidenceLink, unchanged);
   when that view is hidden (redesigned report: Security sits in the Fix-first evidence card) it opens the new code panel
   (detail.js Code.show; it falls back to a GitHub link when the file is not embedded). */
function secLink(e) {
  const w = evidenceLink(e, null);
  const b = w.querySelector('button');
  if (b && typeof Code === 'object' && Code && typeof Code.show === 'function') {
    const judgeCode = b.onclick;
    b.onclick = () => { const jv = $('view-judge'); if (jv && !jv.hidden) judgeCode(); else Code.show(e.file, e.start, e.end); };
  }
  return w;
}
function renderSecurity() {
  const sec = J && J.security;
  const s = section('security', 'Security: known vulnerabilities in libraries', 'OSV.dev advisories for the exact versions pinned at A and B: what ships to users, where it is used or which library pulls it in, which PR brought it in, and whether it is exploited (CISA KEV, EPSS).');
  if (!sec) { s.append(emptyNote('No security data in this judge.json (older run).')); return s; }
  s.append(securitySummary(sec));
  (sec.items || []).slice(0, 10).forEach((it, i) => s.append(securityCard(it, i + 1)));
  if ((sec.fixed || []).length) {
    const f = el('div', 'j-card'); f.append(el('p', 'j-claim', 'Fixed or changed since A (grey = not verified)'));
    const ul = el('ul');
    sec.fixed.slice(0, 8).forEach(x => {
      const li = el('li', x.verified ? null : 'j-small'); li.append(document.createTextNode(`${x.name}@${x.version} (${x.severity.toLowerCase()}, ${x.scope === 'runtime' ? 'ships to users' : x.scope + '-only'}, ${x.n_advisories} advisories) ${x.how}${x.now ? ' to ' + x.now.join(', ') : ''}`));
      if (x.fixed_by) { li.append(document.createTextNode(' by ')); li.append(prOrCommit(x.fixed_by)); }
      const ex = x.exposure || {};
      if (ex.before_public) li.append(document.createTextNode(` · before the advisory was public (${ex.known_since})`));
      else if (ex.days) li.append(document.createTextNode(` · after ${ex.days} days exposed`));
      ul.append(li);
    });
    f.append(ul); s.append(f);
  }
  return s;
}

/* The Security section (renderSecurity) in a Fix-first evidence card, collapsed, ONLY when the card's own file imports a
   known-vulnerable library (usage sites, also through the direct library that pulls it in); the repo-wide count is not a fact about one file:
   <details class="ec-sec"><summary>Security · this file uses N known vulnerable libraries</summary> section </details>.
   The section's id is cleared on this copy so it never clashes with the (hidden) Judge view's #js-security. */
function vulnLibsOf(file) {
  const sec = J && J.security; if (!sec || !file) return [];
  const uses = u => ((u && u.sites) || []).some(s => s && s.file === file);
  return (sec.items || []).filter(x => uses(x.usage) || uses((x.reached_through || {}).usage)).map(x => x.name);
}
function ecSecurity(file) {   // on every card, collapsed like the witnesses: the file's own vulnerable libraries first, else the repo-wide count
  const sec = J && J.security;
  if (!sec) return null;
  const libs = [...new Set(vulnLibsOf(file))], n = (sec.b || {}).packages;
  if (!libs.length && !n) return null;
  const d = el('details', 'ec-more ec-sec'), sm = el('summary', 'ec-more-s');
  sm.append(el('span', null, 'Security'), el('span', 'ec-more-k', libs.length
    ? `this file uses ${libs.length === 1 ? 'a known vulnerable library' : libs.length + ' known vulnerable libraries'} (${libs.slice(0, 3).join(', ')}${libs.length > 3 ? ', …' : ''})`
    : `${n} vulnerable libraries · none in this file`));
  const s = renderSecurity(); s.id = '';
  d.append(sm, s);
  return d;
}
