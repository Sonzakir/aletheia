/* ---------- Module Passports (feature #3): what a module is for (with its checked quote), its front doors, what a change
   touches, team rules vs real imports, the March-2025 stamp and the findings that live there.
   Loaded before judge.js; uses its helpers at call time (showCode, showGroup, evidenceLink, section, ...). Repo strings via el() only.
   Old judge.json files may lack any of the new fields: every reader below falls back instead of throwing. */

/* ---------- reading the payload */
function passportData() { return (J && J.module_passports) || {}; }
function passportItems() { return (passportData().items || []).filter(p => p && p.module); }
function passportOf(module) { return passportItems().find(p => p.module === module) || null; }
function passportMapModule(p) { return p.map_module || p.module; }
function passportPacket(p) { return p.packet || {}; }
function hasPassportFileLine(x) { return !!(x && x.file && x.line); }
function toPassportEvidence(x, why) { const n = parseInt(x.line || x.start, 10) || 1; return { file: String(x.file), start: n, end: n, why }; }
function passportBaseName(f) { return String(f || '').split('/').pop(); }
function describePassportEndpoint(e) { return [e.method, e.path].filter(Boolean).join(' ') || '(endpoint)'; }
function countPassportRuleBreaks(edge) { const r = edge.rule_breaks; return Array.isArray(r) ? r.length : Number(r) || 0; }
function countPassportImporters(p) { const n = p.imported_by; return Array.isArray(n) ? n.length : Number(n) || 0; }

/* ---------- rung badge and March-2025 stamp */
const PASSPORT_RUNG_TEXT = { quoted: 'quoted', manifest: 'quoted (manifest)', llm: 'summarised by LLM', none: 'no purpose found' };
function describePassportRung(p) { return PASSPORT_RUNG_TEXT[p.rung] || PASSPORT_RUNG_TEXT.none; }
function makePassportRungBadge(p) { return el('span', 'j-prung ' + (PASSPORT_RUNG_TEXT[p.rung] ? p.rung : 'none'), describePassportRung(p)); }
function describePassportBirth(birth) {
  const b = birth || {}, s = String(b.status || ''), pr = b.pr != null ? ` (PR #${b.pr})` : '';
  if (s === 'new' || s === 'born') return 'born after March 2025' + pr;
  if (s === 'extracted') return (b.parent ? `extracted from ${b.parent}` : 'extracted after March 2025') + pr;
  if (s === 'existed') return 'existed at A';
  return s;   // a status this page does not know yet: say it as stored
}
function describePassportFiles(files) {
  if (!files || (files.a == null && files.b == null)) return '';
  return `files A → B: ${fmt(files.a)} → ${fmt(files.b)}`;
}
function makePassportStamp(p) {
  const pk = passportPacket(p), birth = pk.birth || {}, row = el('div', 'j-pass-stamp');
  const born = describePassportBirth(birth); if (born) row.append(el('span', 'j-stamp', born));
  const pr = birth.pr != null && birth.status !== 'existed' ? prLink(birth.pr) : null; if (pr) row.append(aEl(pr, 'PR ↗', 'j-gh'));
  const files = describePassportFiles(pk.files); if (files) row.append(el('span', 'j-stamp', files));
  return row.childNodes.length ? row : null;
}

/* ---------- traceability: a file:line inside a passport opens the code panel and offers the way back */
function showCodeFromPassport(e, p) {
  showCode(e, passportMapModule(p));
  const panel = $('j-code'); if (!panel) return;
  const back = el('button', 'chip j-pass-back', `← Back to passport: ${p.module}`, { type: 'button' });
  back.onclick = () => showModulePassport(p.module);
  panel.replaceChildren(back, ...panel.childNodes);
}
function makePassportEvidenceLink(x, why, p) {
  const e = toPassportEvidence(x, why); const w = evidenceLink(e, passportMapModule(p));
  const b = w.querySelector('button'); if (b) b.onclick = () => showCodeFromPassport(e, p);
  return w;
}
function makePassportBlock(title) { const box = el('div', 'j-pass-block'); box.append(el('h3', null, title)); return box; }

/* ---------- line 1: name, purpose, rung; then its quote, governance row, stamp and maintainer */
function makePassportHead(p) {
  const head = el('div', 'j-pass-head'); head.append(el('div', 'j-code-h', p.module), makePassportRungBadge(p));
  const purpose = el('p', 'j-purpose', p.purpose ? plainQuote(p.purpose) : 'No purpose found in manifests or repository documentation.');
  const box = el('div', 'j-pass-top'); box.append(head, purpose); return box;
}
function makePassportQuote(p) {
  const q = p.quote; if (!q || !(q.text || q.file)) return null;
  const row = el('div', 'j-pass-quote'); const text = el('q', null, plainQuote(q.text || p.purpose || ''));
  if (!hasPassportFileLine(q)) { row.append(text); return row; }
  const b = el('button', 'j-pass-qbtn', null, { type: 'button', title: `Show ${q.file} line ${q.line} in the code panel` });
  b.append(text); b.onclick = () => showCodeFromPassport(toPassportEvidence(q, 'purpose evidence (quoted at B)'), p);
  row.append(b, makePassportEvidenceLink(q, 'purpose evidence (quoted at B)', p)); return row;
}
function makePassportGovernance(p) {
  const g = passportPacket(p).governance; if (!g || !g.feature) return null;
  const row = el('p', 'j-small', `Governance table: feature “${plainQuote(g.feature)}” `);
  if (hasPassportFileLine(g)) row.append(makePassportEvidenceLink(g, 'governance row', p));
  return row;
}
function makePassportMaintainer(p) { return p.maintainer ? el('p', 'j-small', `Maintainer (governance table): ${plainQuote(p.maintainer)}`) : null; }

/* ---------- front doors and change journeys */
function makePassportFrontDoors(p) {
  const doors = (passportPacket(p).front_doors || []).filter(Boolean); const box = makePassportBlock('Front doors');
  if (!doors.length) { box.append(emptyNote('No REST endpoint found.')); return box; }
  const ul = el('ul', 'j-pass-list');
  doors.slice(0, 5).forEach(d => ul.append(makePassportEndpointItem(d, d.controller, p)));
  if (doors.length > 5) ul.append(el('li', 'j-small', `… ${doors.length - 5} more`));
  box.append(ul); return box;
}
function makePassportEndpointItem(d, controller, p) {
  const li = el('li'); li.append(el('code', null, describePassportEndpoint(d)));
  if (controller) li.append(el('span', 'j-small', ` ${controller} `));
  if (hasPassportFileLine(d)) li.append(makePassportEvidenceLink(d, 'controller endpoint', p));
  return li;
}
function passportJourneyEndpoints(j) { return (j.endpoints || []).length ? j.endpoints.filter(Boolean) : j.endpoint ? [j.endpoint] : []; }
function makePassportJourneys(p) {
  const box = makePassportBlock('Change journey');
  box.append(el('p', 'j-small', `If you change this module: ${fmt(countPassportImporters(p))} modules import it.`));
  const journeys = (passportPacket(p).change_journeys || []).filter(Boolean);
  if (!journeys.length) { box.append(emptyNote('No controller journey found.')); return box; }
  journeys.slice(0, 5).forEach(j => box.append(makePassportJourney(j, p)));
  return box;
}
function makePassportJourney(j, p) {
  const eps = passportJourneyEndpoints(j), first = eps[0] || {}, controller = j.controller || first.controller || passportBaseName(j.file) || 'controller';
  const mods = (j.modules || []).filter(Boolean); const det = el('details', 'j-journey');
  det.append(el('summary', null, `${describePassportEndpoint(first)}${eps.length > 1 ? ` (+${eps.length - 1} more)` : ''} → ${controller} → ${mods.length} module(s)`));
  const ul = el('ul', 'j-pass-list'); eps.slice(0, 8).forEach(e => ul.append(makePassportEndpointItem(e, null, p))); det.append(ul);
  if (!mods.length) det.append(el('p', 'j-small', 'Its imports reach no other analysed module within 2 hops.'));
  mods.forEach(g => det.append(makePassportHopGroup(g, p)));
  return det;
}
function makePassportHopGroup(g, p) {
  const row = el('div', 'j-hopgroup'); row.append(el('b', null, g.module || '(unresolved)'));
  (g.hops || []).filter(Boolean).slice(0, 5).forEach(h => {
    const hop = el('div', 'j-hop'); hop.append(document.createTextNode(`${h.depth || '?'}. ${passportBaseName(h.from_file)} → ${passportBaseName(h.to_file)} `));
    if (hasPassportFileLine(h)) hop.append(makePassportEvidenceLink(h, `import hop ${h.depth || ''}`.trim(), p));
    row.append(hop);
  });
  return row;
}

/* ---------- team rules (may use / must not use) vs real imports (uses), rule breaks in red */
function makePassportRuleLine(label, names, none) {
  const row = el('p', 'j-pass-rule'); row.append(el('b', null, label + ': '), document.createTextNode((names || []).join(', ') || none)); return row;
}
function makePassportRules(p) {
  const pk = passportPacket(p), c = pk.contract || {}, edges = pk.edges || {};
  const box = makePassportBlock('Team rules vs real imports');
  box.append(makePassportRuleLine('May use', c.may_use, 'no explicit allow-list'), makePassportRuleLine('Must not use', c.must_not_use, 'no explicit deny-list'));
  if (c.source) box.append(el('p', 'j-small', `Rules from: ${c.source}`));
  const uses = el('p', 'j-pass-rule'); uses.append(el('b', null, 'Uses (real imports at B):'));
  box.append(uses, makePassportUsesList((edges.out || []).filter(Boolean), p));
  const inc = (edges.incoming || []).filter(Boolean).map(e => e.module).filter(Boolean);
  if (inc.length) box.append(el('p', 'j-small', `Used by: ${inc.slice(0, 8).join(', ')}${inc.length > 8 ? ` and ${inc.length - 8} more` : ''}`));
  return box;
}
function makePassportUsesList(out, p) {
  const ul = el('ul', 'j-pass-list');
  if (!out.length) { ul.append(el('li', 'j-small', 'Uses no other analysed module.')); return ul; }
  out.forEach(e => {
    const n = countPassportRuleBreaks(e); const files = e.files != null ? ` in ${fmt(e.files)} file(s)` : '';
    const li = el('li', n ? 'j-rulebreak' : null, `${e.module}: ${fmt(e.lines)} import lines${files}${n ? ` · ✕ ${n} rule break(s)` : ''} `);
    const first = Array.isArray(e.rule_breaks) ? e.rule_breaks.find(hasPassportFileLine) : null;
    if (first) li.append(makePassportEvidenceLink(first, `breaks the rule: imports ${e.module}`, p));
    ul.append(li);
  });
  return ul;
}

/* ---------- findings in this module: top-5 card, else the cited line, else plain text */
function makePassportFindings(p) {
  const fs = (p.findings || []).filter(Boolean); const box = makePassportBlock('Findings here');
  if (!fs.length) { box.append(emptyNote('No surviving finding in this module.')); return box; }
  const ul = el('ul', 'j-pass-list'); fs.forEach(f => ul.append(makePassportFindingItem(f, p))); box.append(ul); return box;
}
function makePassportFindingItem(f, p) {
  const li = el('li'), label = `#${f.position != null ? f.position : '?'} ${f.title || f.id || 'finding'}${f.verdict ? ` (${f.verdict})` : ''}`;
  const card = f.id ? $('j-' + f.id) : null;
  if (card) { const b = el('button', 'j-pass-link', label, { type: 'button', title: 'Jump to its card in the top 5' }); b.onclick = () => card.scrollIntoView({ behavior: 'smooth', block: 'start' }); li.append(b); }
  else if (f.file) { li.append(document.createTextNode(label + ' ')); li.append(makePassportEvidenceLink(f, 'finding location', p)); }
  else li.append(document.createTextNode(label));
  return li;
}

/* ---------- one passport, in the full code panel or under a map box */
function buildPassportCard(p) {
  const card = el('div', 'j-pass');
  card.append(...[makePassportHead(p), makePassportQuote(p), makePassportGovernance(p), makePassportStamp(p), makePassportMaintainer(p),
    makePassportFrontDoors(p), makePassportJourneys(p), makePassportRules(p), makePassportFindings(p)].filter(Boolean));
  return card;
}
function highlightPassportGroup(p) { const g = groupOfModule(passportMapModule(p)); highlightGroups(g ? [g] : []); }
function showModulePassport(module) {
  const p = passportOf(module), panel = $('j-code'); if (!p || !panel) return false;
  panel.replaceChildren(buildPassportCard(p)); panel.scrollTop = 0;
  highlightPassportGroup(p); return true;
}

/* ---------- map box: the group facts (showGroup) plus one chip per module passport in the box */

/* ---------- "Modules" section: summary line, list biggest first, filter "new since March 2025", quiz */

/* ---------- quiz box: 10 code-fact tasks, options, answer key hidden in a nested <details>, human run */
