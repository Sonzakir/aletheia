/* ---------- "AI fix plan" box on a Top-5 card (judge/fix_plan.py + llm/fix_plan.py). LLM text only via
   el()/textContent. Shown only when the plan passed the checks (status ok | partial); rejected plans show why. */
function cardFixPlan(f) {
  const p = f.fix_plan;
  if (!p) return null;
  const box = el('div', 'j-llm j-fixplan');
  if (p.status === 'rejected' || p.status === 'no answer') {
    box.append(el('b', null, 'AI fix plan: not shown  '), document.createTextNode(`(${p.status}: ${p.reason || ''})`));
    return box;
  }
  const head = el('p');
  head.append(el('b', null, 'AI fix plan  '),
    el('span', 'j-chip', `checked against the code${p.status === 'partial' ? ' · some steps dropped' : ''}`));
  if (p.risk) head.append(document.createTextNode(' '), el('span', 'j-chip', `risk ${p.risk}`));
  if (p.effort) head.append(document.createTextNode(' '), el('span', 'j-chip', `effort ${p.effort}`));
  box.append(head, el('p', null, p.problem || ''));
  const ol = el('ol');
  (p.steps || []).forEach(s => ol.append(el('li', null, s.action)));
  box.append(ol);
  if (p.safety_test) { const t = el('p', 'j-small'); t.append(el('b', null, 'First test  '), document.createTextNode(p.safety_test)); box.append(t); }
  if ((p.affected_files || []).length) box.append(el('p', 'j-small', 'Files: ' + p.affected_files.join(', ')));
  if ((p.new_names || []).length) box.append(el('p', 'j-small', 'New (proposed): ' + p.new_names.join(', ')));
  if ((p.dropped || []).length) {
    const d = el('p', 'j-small');
    d.append(document.createTextNode(`${p.dropped.length} step(s) dropped by the checks: ` + p.dropped.map(x => x.reason).join('; ')));
    box.append(d);
  }
  box.append(el('p', 'j-small', 'AI-drafted from the facts and code above; every name and number was checked against them. Not a tested patch.'));
  return box;
}

/* The same plan in the Fix-first evidence card (detail.js evidenceCard), collapsed so the card keeps its 1280x720 fit:
   <details class="ec-plan"><summary>AI fix plan · N steps · checked</summary> box </details>. null when the card has no plan. */
function ecFixPlan(card) {
  const p = card && card.fix_plan;
  if (!p || !(p.status === 'ok' || p.status === 'partial')) return null;   // no answer / rejected: nothing to show, never a failure block
  const d = el('details', 'ec-plan');
  const sum = `AI fix plan · ${(p.steps || []).length} steps · checked against the code${p.status === 'partial' ? ' (some steps dropped)' : ''}`;
  d.append(el('summary', null, sum), cardFixPlan(card));
  return d;
}
