/* ---------- "Said vs. Did" section of the Judge tab (judge/intent_check.py → judge.json said_vs_did).
   What each PR SAID about module structure vs what the dependency graph shows it DID. Git decides every verdict.
   Repo strings only via el()/textContent; links only via prLink()/safeHref(). Also used by delta_dsm.js (cell provenance). */
const SVD = (J && J.said_vs_did) || null;
const SVD_VERDICT_CLS = { 'CONTRADICTED': 'v-fix', 'REVERSED LATER': 'v-dec', 'HOLDS': 'svd-holds', 'NOT CHECKABLE': 'v-sup' };
const SVD_TIP = {
  'CONTRADICTED': 'The PR text says something about the module structure that git shows was false at the merge commit.',
  'REVERSED LATER': 'True at the merge commit, reversed later: no longer true at B because a later change went against it.',
  'HOLDS': 'True at the merge commit and still true at B.',
  'HOLDS (trivial)': 'True, but never violated: 0 import lines before the PR, at the merge and at B. Nothing the PR had to do.',
  'NOT CHECKABLE': 'The sentence names nothing the dependency graph can measure (or server and client disagree).',
  'EXPLICIT': 'Documentation state: the PR that made this change states it in its own words.',
  'CONTRADICTS CLAIM': 'Documentation state: a PR claim about this dependency was already false at its merge commit.',
  'CLAIM REVERSED LATER': 'Documentation state: a PR claim about this dependency was true at its merge commit and reversed later.',
  'RELOCATED': 'Documentation state: the dependency came from moved code or a module extraction, not from new code.',
  'NOT CHECKED (LLM off)': 'Documentation state: whether the PR text explains this would need the LLM to read it; no key, so it is not guessed.',
  'UNDOCUMENTED': 'Documentation state: the PR that made it was read and says nothing about it. Information, not a warning.',
  'INDETERMINATE': 'Documentation state: the PR text could not be read.',
  'RULE BREAK': 'Impact: the import lines break one of the repo’s own module rules.',
  'NEW 2-CYCLE': 'Impact: module A now imports B and B imports A (a direct two-way dependency) that did not exist at A.',
  'GROWTH': 'Impact: at least two later PRs added more import lines to this dependency.',
  'NONE FOUND': 'Impact: no rule break, no new two-way dependency, no growth found.',
};

function svdChip(label, cls) { const c = el('span', 'j-verdict ' + (cls || 'v-sup'), label); if (SVD_TIP[label]) c.title = SVD_TIP[label]; return c; }
function svdBadge(axis, label) { const b = el('span', 'j-badge svd-badge', `${axis}: ${label}`); b.title = SVD_TIP[label] || ''; return b; }
function svdPrRef(pr, title) { const a = aEl(pr ? prLink(pr) : null, pr ? `PR #${pr}` : 'a commit without PR', 'mono'); if (title) a.title = title; return a; }

/* ---------- code panel: the cited lines AT THAT COMMIT (merge or B), shown in the existing panel */

/* ---------- one card */

/* ---------- header lines */

/* ---------- all claims (collapsed) */

/* ---------- the section */

/* ---------- Delta DSM: who caused a new cell (used by delta_dsm.js) */
const SVD_PAIRS = new Map(((SVD && SVD.pairs) || []).map(p => [`${p.src}→${p.dst}`, p]));
function svdPairOf(a, b) { return SVD_PAIRS.get(`${a}→${b}`) || null; }
function svdCellText(a, b) {
  const p = svdPairOf(a, b); if (!p || !p.caused_by) return '';
  const ex = (p.expanded_by || []).map(n => '#' + n).join(', ');
  return `Introduced or moved by ${p.caused_by.pr ? 'PR #' + p.caused_by.pr : 'commit ' + p.caused_by.short}` + (p.born_by ? ` (${p.born_by})` : '') + (ex ? `; expanded by ${ex}` : '') + (p.expanded_more ? ` (+${p.expanded_more})` : '');
}
function svdCellBox(a, b) {
  const p = svdPairOf(a, b); if (!p || !p.caused_by) return null;
  const box = el('p', 'j-small j-origin svd-cell');
  box.append(el('b', null, 'Introduced or moved by '), p.caused_by.pr ? svdPrRef(p.caused_by.pr) : el('span', 'mono', 'commit ' + p.caused_by.short), document.createTextNode(` (${p.caused_by.date}, ${p.born_by})`));
  if ((p.expanded_by || []).length) { box.append(document.createTextNode('; expanded by ')); p.expanded_by.forEach((n, i) => { if (i) box.append(document.createTextNode(', ')); box.append(svdPrRef(n)); }); }
  box.append(document.createTextNode(' '));
  box.append(svdBadge('Documentation', p.documentation)); p.impact.forEach(s => box.append(svdBadge('Impact', s)));
  const checked = (SVD.claims || []).filter(c => (p.claims || []).includes(c.id));
  checked.forEach(c => { box.append(document.createTextNode(' ')); box.append(svdChip(c.verdict, SVD_VERDICT_CLS[c.verdict])); box.append(el('span', 'j-small', ` PR #${c.pr} ${c.kind}`)); });
  return box;
}
