/* ---------- Reader appeals: "Not useful → appeal" on every finding (Judge tab).
   Kept in localStorage per repo + commit B and exported as appeals.json = {version: 1, appeals: [{id, reason, by, at}]},
   which the next `repojudge judge` run reads from its output folder. Applied appeals come back in J.appeals with a reason
   starting "appealed:" (plus appeal = {reason, by, at}); ids that match no shown finding are in J.appeals_unmatched;
   J.appeal_stats = {shown, appealed, rate} gives the not-useful rate.
   No server, no network: the page is opened from disk. All strings via el()/textContent. */
const APPEAL_PRESETS = ['not a real problem', 'deliberate decision', 'already being fixed', 'other'];
const APPEAL_NAME_KEY = 'repojudge.appeal.name';
const AP = { items: null, saved: true, views: [], bars: [], panels: [], seq: 0 };

/* ---------- store: localStorage, seeded from the appeals the judge already applied */
function readStoredText(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }
function writeStoredText(key, text) { try { window.localStorage.setItem(key, text); return true; } catch (e) { return false; } }
function appealStoreKey() {
  const b = (J && J.b) || {};
  return `repojudge.appeals.v1:${(J && J.repo) || D.repo || 'repo'}@${b.sha || b.spec || 'unknown'}`;
}
function isUserAppeal(a) { return /^appealed:/i.test(String((a && a.reason) || '')); }
function normaliseAppealRecord(r) { return { id: String(r.id), reason: String(r.reason || ''), by: String(r.by || ''), at: String(r.at || '') }; }
function parseAppealRecords(text) {     // null = nothing stored yet (or unreadable)
  if (text == null) return null;
  try { const o = JSON.parse(text); return (o && Array.isArray(o.appeals) ? o.appeals : []).filter(r => r && r.id != null).map(normaliseAppealRecord); }
  catch (e) { return null; }
}
function appliedAppealRecords() {      // reader appeals the judge applied on this run (it read appeals.json)
  return (J.appeals || []).filter(isUserAppeal).map(a => {
    const meta = a.appeal || a;
    return normaliseAppealRecord({ id: a.id, reason: meta.reason || String(a.reason).replace(/^appealed:\s*/i, ''), by: meta.by, at: meta.at });
  });
}
function appliedAppealIds() { return new Set(appliedAppealRecords().map(r => r.id)); }
function unmatchedAppealIds() { return new Set((J.appeals_unmatched || []).map(String)); }   // the judge read them, no finding matched
function loadAppealsOrSeedFromJudge() {
  if (!AP.items) AP.items = new Map((parseAppealRecords(readStoredText(appealStoreKey())) || appliedAppealRecords()).map(r => [r.id, r]));
  return AP.items;
}
function buildAppealsFile() {
  return { version: 1, appeals: [...loadAppealsOrSeedFromJudge().values()].sort((a, b) => a.id.localeCompare(b.id)) };
}
function saveAppealsAndRefreshViews() {
  AP.saved = writeStoredText(appealStoreKey(), JSON.stringify(buildAppealsFile()));
  refreshAppealViews();
}
function addAppeal(rec) { loadAppealsOrSeedFromJudge().set(String(rec.id), normaliseAppealRecord(rec)); saveAppealsAndRefreshViews(); }
function withdrawAppeal(id) { loadAppealsOrSeedFromJudge().delete(String(id)); saveAppealsAndRefreshViews(); }
function pendingAppealChanges() {      // what the next judge run would change: new appeals, and applied ones taken back
  const mine = loadAppealsOrSeedFromJudge(); const applied = appliedAppealIds(); const unmatched = unmatchedAppealIds();
  return { added: [...mine.values()].filter(r => !applied.has(r.id) && !unmatched.has(r.id)), withdrawn: [...applied].filter(id => !mine.has(id)) };
}
function downloadAppealsFile() {
  const blob = new Blob([JSON.stringify(buildAppealsFile(), null, 2) + '\n'], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = el('a', null, null, { href: url, download: 'appeals.json' });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function refreshAppealViews() {
  AP.views.forEach(markAppealView);
  AP.bars.forEach(fillAppealBar);
  AP.panels.forEach(fillUserAppealsBox);
}

/* ---------- "N appeals pending — Download appeals.json" bar (home strip) */
const countWord = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
function fillAppealBar(bar) {
  const { added, withdrawn } = pendingAppealChanges();
  bar.replaceChildren(); bar.hidden = !added.length && !withdrawn.length;
  if (bar.hidden) return;
  const what = [added.length ? countWord(added.length, 'appeal') + ' pending' : '', withdrawn.length ? countWord(withdrawn.length, 'withdrawal') + ' pending' : ''].filter(Boolean).join(', ');
  const btn = el('button', 'btn primary', 'Download appeals.json', { type: 'button' }); btn.onclick = downloadAppealsFile;
  bar.append(el('b', 'j-apbar-n', `${what} —`), btn,
    el('span', 'j-small', `Put it into out/${J.repo || D.repo || '<repo>'}/ (the folder of this index.html) and re-run judge: appealed findings then move to Appeals with your reason.`));
  if (!AP.saved) bar.append(el('span', 'j-small', ' Browser storage is blocked here: appeals last only until this page is closed.'));
}

/* ---------- per-finding control: toggle button, inline form, muted "appeal pending" state */
function registerAppealView(view) { AP.views.push(view); markAppealView(view); }
function markAppealView(v) {
  const rec = loadAppealsOrSeedFromJudge().get(v.id); const on = !!rec;
  if (on && !v.host.hidden) { v.host.hidden = true; v.slot.replaceChildren(); }   // appealed elsewhere (card vs row): close this form
  v.root.classList.toggle('is-appealed', on);
  v.btn.textContent = on ? 'Undo appeal' : v.label;
  v.btn.setAttribute('aria-label', `${v.btn.textContent}: ${v.title}`);   // visible text first (label in name)
  v.btn.setAttribute('aria-expanded', String(!on && !v.host.hidden));
  v.state.hidden = !on;
  const status = appliedAppealIds().has(v.id) ? 'Appeal applied by the judge' : 'Appeal pending';
  const why = on ? `: ${rec.reason}` + (rec.by ? ` (by ${rec.by})` : '') : '';
  v.state.textContent = !on ? '' : v.compact ? status : `${status}${why}. Download appeals.json at the top to send it to the next judge run.`;
  v.state.title = on ? status + why : '';   // compact rows: the reason is in the tooltip and in the Appeals section
}
function closeAppealForm(v) { v.host.hidden = true; v.slot.replaceChildren(); v.btn.setAttribute('aria-expanded', 'false'); v.btn.focus(); }
function openAppealForm(v, f) {
  const fm = buildAppealForm(f, rec => { addAppeal(rec); closeAppealForm(v); }, () => closeAppealForm(v));
  v.slot.replaceChildren(fm.form); v.host.hidden = false;
  v.btn.setAttribute('aria-controls', fm.form.id); v.btn.setAttribute('aria-expanded', 'true');
  fm.radios[0].focus();
}
function buildAppealToggle(f, view) {
  const btn = el('button', 'btn j-apbtn', view.label, { type: 'button', 'aria-expanded': 'false' });
  const v = Object.assign(view, { id: String(f.id), title: String(f.title), btn });
  btn.onclick = () => {
    if (loadAppealsOrSeedFromJudge().has(v.id)) { withdrawAppeal(v.id); btn.focus(); return; }
    if (v.host.hidden) openAppealForm(v, f); else closeAppealForm(v);
  };
  registerAppealView(v);
  return btn;
}
function buildCardAppealBox(f, card) {
  const box = el('div', 'j-apbox'); const host = el('div', 'j-apf-host'); host.hidden = true;
  const state = el('span', 'j-apstate');
  box.append(buildAppealToggle(f, { root: card, host, slot: host, state, label: 'Not useful → appeal', compact: false }), state, host);
  return box;
}

/* ---------- the inline form: preset reason + details + remembered name; keyboard only works (Tab, Space, Enter, Esc) */
function labelledField(id, text, input) { const w = el('div', 'j-apf-field'); w.append(el('label', null, text, { for: id }), input); return w; }
function buildReasonFieldset(uid) {
  const fs = el('fieldset', 'j-apf-reasons'); fs.append(el('legend', null, 'Why is this finding not useful?'));
  const radios = APPEAL_PRESETS.map((p, i) => {
    const lab = el('label', 'j-apf-opt'); const r = el('input', null, null, { type: 'radio', name: uid + '-reason', value: p });
    r.checked = i === 0; lab.append(r, document.createTextNode(' ' + p)); fs.append(lab);
    return r;
  });
  return { fs, radios };
}
function readAppealForm(fields, f) {   // -> {rec, by} or {error}
  const preset = APPEAL_PRESETS[Math.max(0, fields.radios.findIndex(r => r.checked))];
  const details = String(fields.details.value || '').trim(); const by = String(fields.by.value || '').trim();
  if (preset === 'other' && !details) return { error: 'Please write a short reason for “other”.' };
  return { rec: { id: f.id, reason: details ? `${preset}: ${details}` : preset, by: by || 'anonymous', at: new Date().toISOString() }, by };
}
function showAppealFormError(fields, msg) {
  fields.err.textContent = msg; fields.err.hidden = false;
  fields.details.setAttribute('aria-invalid', 'true'); fields.details.focus();
}
function buildAppealFormActions(onCancel) {
  const act = el('div', 'j-apf-act'); const cancel = el('button', 'btn ghost', 'Cancel', { type: 'button' }); cancel.onclick = onCancel;
  act.append(el('button', 'btn primary', 'Send appeal', { type: 'submit' }), cancel,
    el('span', 'j-small', 'Esc closes. Stored only in this browser until you download appeals.json.'));
  return act;
}
function buildAppealForm(f, onSubmit, onCancel) {   // -> {form, radios}
  const uid = 'j-apf-' + (++AP.seq);
  const form = el('form', 'j-apf', null, { id: uid, 'aria-label': `Appeal finding: ${clip(f.title, 80)}`, novalidate: '' });
  const reasons = buildReasonFieldset(uid);
  const details = el('input', null, null, { type: 'text', id: uid + '-d', name: 'details', maxlength: '300', 'aria-describedby': uid + '-e', placeholder: 'e.g. generated code, we never edit it' });
  const by = el('input', null, null, { type: 'text', id: uid + '-n', name: 'by', maxlength: '60', autocomplete: 'name' }); by.value = readStoredText(APPEAL_NAME_KEY) || '';
  const err = el('p', 'j-apf-err', null, { id: uid + '-e', role: 'alert' }); err.hidden = true;
  const fields = { radios: reasons.radios, details, by, err };
  form.append(reasons.fs, labelledField(uid + '-d', 'Details (optional; needed for “other”)', details),
    labelledField(uid + '-n', 'Your name (remembered in this browser)', by), err, buildAppealFormActions(onCancel));
  form.onsubmit = ev => {
    ev.preventDefault();
    const r = readAppealForm(fields, f);
    if (r.error) { showAppealFormError(fields, r.error); return; }
    if (r.by) writeStoredText(APPEAL_NAME_KEY, r.by);
    onSubmit(r.rec);
  };
  form.onkeydown = ev => { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); onCancel(); } };
  return { form, radios: reasons.radios };
}

/* ---------- Appeals section: reader appeals, kept apart from the tool's rejections */
function findingTitleById(id) {
  const f = (J.findings || []).find(x => String(x.id) === id) || (J.appeals || []).find(x => String(x.id) === id);
  return f ? { title: String(f.title), evidence: (f.evidence || [])[0], module: f.module } : { title: id };
}
function userAppealItem(rec, state, action, actionLabel) {
  const li = el('li'); const t = findingTitleById(rec.id);
  li.append(el('span', 'j-apstate-tag', state + ': '), el('span', null, t.title + ' '));
  if (t.evidence) li.append(evidenceLink(t.evidence, t.module));
  li.append(el('span', 'j-small', ` — “${rec.reason}”` + (rec.by ? ` by ${rec.by}` : '') + (rec.at ? `, ${String(rec.at).slice(0, 10)}` : '') + ' '));
  const b = el('button', 'btn ghost', actionLabel, { type: 'button', 'aria-label': `${actionLabel}: ${t.title}` }); b.onclick = action; li.append(b);
  return li;
}
function unmatchedAppealItem(id, mine) {
  const rec = mine.get(id);
  if (rec) return userAppealItem(rec, 'Appeal for a finding that no longer exists', () => withdrawAppeal(id), 'Remove');
  const li = el('li'); li.append(el('span', 'j-apstate-tag', 'Appeal for a finding that no longer exists: '), el('span', 'mono', id),
    el('span', 'j-small', ' — listed in appeals.json, but no shown finding has this id (the code or the finding changed).'));
  return li;
}
function fillUserAppealsBox(box) {
  const applied = appliedAppealRecords(); const mine = loadAppealsOrSeedFromJudge(); const appliedIds = new Set(applied.map(r => r.id));
  const unmatched = [...unmatchedAppealIds()].sort();
  const pending = [...mine.values()].filter(r => !appliedIds.has(r.id) && !unmatched.includes(r.id));
  box.replaceChildren(el('h3', null, `Reader appeals: ${applied.length} applied by the judge, ${pending.length} pending in this browser` +
    (unmatched.length ? `, ${unmatched.length} for findings that no longer exist` : '')),
    el('p', 'j-small', 'Findings a reader marked “not useful”, with the reader’s reason. They are kept apart from the tool’s own rejections below.'));
  if (!applied.length && !pending.length && !unmatched.length) { box.append(emptyNote('No reader appeals yet. Use “Not useful → appeal” on any finding above.')); return; }
  const ul = el('ul', 'j-userapps-l');
  applied.forEach(r => ul.append(mine.has(r.id)
    ? userAppealItem(r, 'Applied', () => withdrawAppeal(r.id), 'Withdraw')
    : userAppealItem(r, 'Withdrawal pending', () => addAppeal(r), 'Keep appeal')));
  pending.forEach(r => ul.append(userAppealItem(r, 'Pending (not sent yet)', () => withdrawAppeal(r.id), 'Undo')));
  unmatched.forEach(id => ul.append(unmatchedAppealItem(id, mine)));
  box.append(ul);
}

/* ---------- Robustness: the not-useful rate (J.appeal_stats from the backend) */
