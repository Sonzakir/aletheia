/* Fix Audit (D.fix_audit) at the end of How it works, #how-fix-audit. Text via el(), links via safeHref(). */
const FA = D.fix_audit || null;
const FA_LABELS = {   // [badge, class, meaning]
  real_fix: ['Real fix', 'svd-holds', 'the metric fell under the bar; the code became no finding elsewhere.'],
  cosmetic: ['Cosmetic', 'v-dec', 'the detector went quiet, the problem is still there.'],
  smell_moved: ['Smell moved', 'v-fix', 'the code went into another file that became a finding.'],
  code_deleted: ['Code deleted', 'v-del', 'the commit mostly removed code; no fix credit.'],
  file_deleted: ['File deleted', 'v-del', 'deleted without a rename; no fix credit.'],
  unresolved: ['Unresolved', 'v-sup', 'the one-file re-analysis disagrees with the snapshot.'],
};
const FA_NOT_COUNTED = { measurement_effect: 'measurement effect (co-change findings: the history window moved, not the code)',
  renamed: 'renamed (only moved; the finding is still there at B)' };
const faN = k => fmt(((FA && FA.by_label) || {})[k] || 0);

function faInstallMount() {
  const box = typeof document !== 'undefined' && document.getElementById('view-how'); if (!box) return;
  faMountIfReady(box);
  if (typeof MutationObserver === 'function') new MutationObserver(() => faMountIfReady(box)).observe(box, { attributes: true, childList: true });
}
function faMountIfReady(box) {
  const art = box.dataset.ready && !$('how-fix-audit') && box.querySelector('.doc'); if (!art) return;
  try { art.append(renderFixAudit()); faScrollIfLinked(); } catch (err) { console.error('fix audit:', err); }
}
function faScrollIfLinked() {
  const s = $('how-fix-audit');
  if (typeof location !== 'undefined' && location.hash === '#how-fix-audit' && s.scrollIntoView) setTimeout(() => s.scrollIntoView(), 150);
}

function renderFixAudit() {
  const s = el('section', 'fa', null, { id: 'how-fix-audit' });
  s.append(el('h2', null, 'Fix Audit: which findings were really fixed'));
  if (!FA) { s.append(emptyNote('No fix_audit.json next to results.json (repojudge fix-audit).')); return s; }
  s.append(faIntro(), faLabelGlossary(), faCountsLine(), el('p', 'j-small', faNotCountedText()), el('p', 'j-small', faAiText()));
  s.append(FA.cases.length ? faCaseTable(FA.cases) : emptyNote('No finding gone at B has a fix label.'));
  return s;
}
function faIntro() {
  const at = x => `${x.date}, ${String(x.sha).slice(0, 10)}`;
  return el('p', null, `Every finding present at A (${at(FA.a)}) and gone at B (${at(FA.b)}): which commit made it disappear, and was that a real fix? Git and the same detectors decide; no LLM.`);
}
function faLabelGlossary() {
  const box = el('section', 'gloss'), dl = el('dl');
  Object.values(FA_LABELS).forEach(([name, , what]) => dl.append(el('dt', null, name), el('dd', null, what)));
  box.append(dl); return box;
}
function faCountsLine() {
  const n = FA.by_label, p = el('p', 'fa-counts');
  ['real_fix', 'cosmetic', 'smell_moved'].forEach(k => p.append(faBadge(k, `${FA_LABELS[k][0]} ${faN(k)}`), ' '));
  p.append(faBadge('file_deleted', `Deleted ${fmt((n.code_deleted || 0) + (n.file_deleted || 0))} (code ${faN('code_deleted')}, file ${faN('file_deleted')})`));
  if (n.unresolved) p.append(' ', faBadge('unresolved', `Unresolved ${faN('unresolved')}`));
  return p;
}
function faNotCountedText() { return `Not counted: ${Object.entries(FA_NOT_COUNTED).map(([k, t]) => `${faN(k)} ${t}`).join('; ')}.`; }
function faAiText() {
  const ai = FA.ai || {}, base = ai.base_rate || {}, rf = ai.real_fix || {};
  return base.of == null ? '' : `AI co-authored: ${fmt(rf.ai)} of ${fmt(rf.of)} real fixes, vs ${fmt(base.ai)} of ${fmt(base.of)} first-parent commits A..B.`;
}
function faBadge(label, text) {
  const [, cls, what] = FA_LABELS[label] || [];
  const b = el('span', 'j-verdict ' + (cls || 'v-sup'), text); b.title = what || ''; return b;
}

function faCaseTable(cases) {
  const t = el('table', 'j-table fa-cases'), head = el('tr');
  ['Label', 'Finding at A', 'Metric', 'Removed by', 'Evidence'].forEach(h => head.append(el('th', null, h)));
  t.append(head, ...cases.map(faCaseRow));
  return t;
}
function faCaseRow(c) {
  const tr = el('tr', 'fa-case');
  tr.append(faCell(faBadge(c.label, (FA_LABELS[c.label] || [c.label])[0])), faFindingCell(c), faCell(el('span', 'mono', faMetricText(c))),
    faCommitCell(c.commit), faEvidenceCell(c));
  return tr;
}
function faCell(...nodes) { const td = el('td'); td.append(...nodes); return td; }
function faFindingCell(c) {
  const td = faCell(el('div', null, c.title || c.kind), el('div', 'mono muted', c.file_at_a));
  if (c.file_at_b && c.file_at_b !== c.file_at_a) td.append(el('div', 'mono muted', `now ${c.file_at_b}`));
  return td;
}
function faMetricText(c) {
  return c.metric ? `${c.metric} ${c.before == null ? '?' : fmt(c.before)} → ${c.after == null ? '(file gone)' : fmt(c.after)}` : '–';
}
function faCommitCell(k) {
  if (!k) return faCell(el('span', 'muted', 'no commit found'));
  const top = el('div'); top.append(commitLink(k.sha));
  if (k.pr) top.append(' ', aEl(prLink(k.pr), `PR #${parseInt(k.pr, 10)}`, 'mono'));
  if (k.is_ai) top.append(' ', el('span', 'j-badge on', 'AI co-authored'));
  return faCell(top, el('div', 'j-small', `${k.date || ''} ${k.subject || ''}`));
}
function faEvidenceCell(c) {
  const td = faCell(el('div', null, c.reason || ''));
  (c.evidence || []).forEach(e => {
    const line = el('div', 'j-small'); line.append(aEl(faBlobLink(e), `${e.file}:${parseInt(e.line || 1, 10)}`, 'mono'), ` ${e.why || ''}`);
    td.append(line);
  });
  return td;
}
function faBlobLink(e) {   // rev "A"/"B" = the audit's snapshots, else a commit sha
  const rev = String({ A: FA.a.sha, B: FA.b.sha }[e.rev] || e.rev || '');
  if (!D.base || !e.file || !/^[0-9a-f]{7,40}$/.test(rev)) return null;
  const path = String(e.file).split('/').map(encodeURIComponent).join('/');
  return safeHref(String(D.base).replace(/\/blob\/[^/]+$/, `/blob/${rev}/${path}#L${parseInt(e.line || 1, 10)}`));
}

faInstallMount();
