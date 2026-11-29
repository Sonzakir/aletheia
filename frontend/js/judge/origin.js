/* ---------- "Caused by PR" line on a Judge card (judge/origin.py). Repo strings only via el()/textContent.
   Loaded after judge.js; card() calls cardOrigin(f) when this file is present. */
function originRef(e) {
  const label = e.pr ? `PR #${e.pr}` : `commit ${e.short}`;
  const href = e.pr ? prLink(e.pr) : (D.base ? safeHref(D.base.replace(/\/blob\/[^/]+$/, '/commit/' + e.sha)) : null);
  const s = el('span', 'j-origin-ref');
  const a = aEl(href, label);
  a.title = e.title || '';
  s.append(a);
  const bits = [e.date, e.author ? 'by ' + e.author : null, e.ai_trailer ? 'AI co-author marker' : null].filter(Boolean);
  s.append(document.createTextNode(` (${bits.join(', ')})${e.what ? ': ' + e.what : ''}`));
  return s;
}
function originRow(label, items, extra) {
  const p = el('p', 'j-small j-origin');
  p.append(el('b', null, label + '  '));
  items.forEach((e, i) => { if (i) p.append(document.createTextNode(' · ')); p.append(originRef(e)); });
  if (extra) p.append(document.createTextNode(' ' + extra));
  return p;
}
function cardOrigin(f) {
  const o = f.origin;
  if (!o) return null;
  const box = el('div', 'j-origin-box');
  if ((o.caused_by || []).length) box.append(originRow('Caused by', o.caused_by, o.caused_more ? `(+${o.caused_more} more)` : ''));
  if ((o.changed_together || []).length) box.append(originRow('Changed together in', o.changed_together));
  if ((o.improved_by || []).length) box.append(originRow('Improved by', o.improved_by));
  if (o.existed_at_a) {
    const nums = Object.keys(o.at_a || {}).map(k => `${k} ${o.at_a[k]} → ${o.at_b[k]}`).join(', ');
    box.append(el('p', 'j-small', `Already present before A (${nums}).`));
  }
  if ((o.last_touched_by || []).length) {
    const p = el('p', 'j-small');
    p.append(el('b', null, 'Last touched by (git blame, not proof of cause)  '));
    o.last_touched_by.forEach((e, i) => { if (i) p.append(document.createTextNode(' · ')); p.append(aEl(e.pr ? prLink(e.pr) : null, (e.pr ? `PR #${e.pr}` : `commit ${e.short}`) + ` (${e.lines} lines)`)); });
    box.append(p);
  }
  if (!box.childNodes.length) box.append(el('p', 'j-small', 'No PR since A changed the numbers behind this finding.'));
  if (o.cosmetic_skipped) box.append(el('p', 'j-small', `${o.cosmetic_skipped} formatting-only commit(s) skipped.`));
  return box;
}
