/* ---------- Guardrails: "Lock it in" line on a Judge card (rule file in guardrails/, written by judge/guardrails.py) */
function appendGuardrailLine(parent, f) {
  const g = f && f.guardrail;
  if (!g || !g.path) return;
  const p = el('p', 'j-guard');
  p.append(el('b', null, 'Lock it in: '), document.createTextNode(g.summary + ' ('), aEl(g.path, g.path, 'mono'), document.createTextNode(')'));
  parent.append(p);
}
