/* ---------- "What if" line on a Judge card / ranked row: the tool's own counterfactual, never LLM text.
   New judge.json: finding.what_if = {action, effect, rank_after, computed_by: "tool"}. Older judge.json: only tangles carry
   finding.counterfactual = {cut: [a, b], lines, frees}, which the counterfactual gate (judge/gates.py) computed. */
const WHATIF_TOOL_TAG = 'computed by the tool, not an LLM';
function rankChangeText(before, w) {   // rank_after: null = leaves the ranking after the fix; equal = honestly stays
  if (before == null || !w || !('rank_after' in w)) return '';
  if (w.rank_after == null) return ` (rank #${before} → leaves the ranking)`;
  if (w.rank_after === before) return ` (stays #${before})`;
  return ` (rank #${before} → ${typeof w.rank_after === 'number' ? '#' + w.rank_after : w.rank_after})`;
}
function whatIfText(f) {
  const w = f && f.what_if;
  if (w && w.action) {
    const effect = String(w.effect || 'no measurable change');
    const saysRank = f.position != null && new RegExp(`#${f.position}(?!\\d)`).test(effect);   // backend effect may already say "moves from #1 to #78"
    return `What if: ${w.action} → ${effect}${saysRank ? '' : rankChangeText(f.position, w)}`;
  }
  const cf = f && f.counterfactual;
  if (cf && cf.cut) return `What if: cut ${cf.cut[0]} → ${cf.cut[1]} (${cf.lines} import lines) frees ${cf.frees} module(s).`;
  return null;
}
function whatIfSourceTag(f) {
  const by = f.what_if && f.what_if.action ? f.what_if.computed_by : 'tool';
  return by == null || by === 'tool' ? WHATIF_TOOL_TAG : `computed by ${by}`;
}
function whatIfLine(f, cls) {          // null when the finding has no counterfactual at all
  const t = whatIfText(f);
  if (!t) return null;
  const p = el('p', cls || 'j-whatif');
  p.append(el('span', null, t + ' '), el('span', 'j-tooltag', whatIfSourceTag(f)));
  return p;
}
