// Delta DSM (dependency structure matrix): module x module import lines at A vs B (Smaling & de Weck 2007).
// Row imports column. Marks never rely on colour alone: + new since A, − removed since A, outline = line count changed.
// One A/B toggle swaps the shading between snapshots; the marks always describe the change A → B.
const DSM_MARK = { new: '+', removed: '−' };
const DSM_WORD = { new: 'new since A', removed: 'removed since A', changed: 'changed', same: 'unchanged' };

function renderDeltaDsm(section, change) {
  const d = change && change.dsm;
  if (!section || !d || !d.modules || !d.modules.length) return;
  const box = el('div', 'j-dsm'), tip = el('div', 'j-dsm-tip', null, { hidden: '' }), files = el('div', 'j-dsm-files', null, { 'aria-live': 'polite' });
  const st = { snap: 'b', svg: null };
  box.append(el('h3', null, 'Before vs after: module dependency matrix'), el('p', 'j-small', dsmSummaryText(d)));
  box.append(dsmToggle(st, () => dsmShade(st.svg, d, st.snap)), dsmLegend());
  const wrap = el('div', 'j-dsm-wrap'); st.svg = dsmMatrixSvg(d); wrap.append(st.svg, tip); box.append(wrap, files);
  dsmShade(st.svg, d, st.snap);
  dsmWireHoverAndClick(st.svg, tip, files, d);
  section.append(box);
}

function dsmSummaryText(d) {
  const n = d.counts || {}, shown = d.modules.filter(m => m.state !== 'other').length;
  const rest = d.hidden_modules ? ` (largest by import lines, cycles first; the other ${d.hidden_modules} are folded into the last row/column)` : '';
  return `${shown} of ${d.total_modules} declared modules${rest}. Row imports column; modules come after what they import, so marks above the diagonal are upward dependencies that close a cycle. ` +
    `Cells: ${n.new || 0} new, ${n.removed || 0} removed, ${n.changed || 0} changed, ${n.same || 0} unchanged since A.`;
}

function dsmToggle(st, onChange) {
  const bar = el('div', 'j-dsm-toggle', null, { role: 'group', 'aria-label': 'Snapshot shown' });
  const label = s => `${s.toUpperCase()} · ${((J && J[s] && J[s].date) || '').slice(0, 10)} ${((J && J[s] && J[s].sha) || '').slice(0, 8)}`;
  const btns = ['a', 'b'].map(s => { const b = el('button', null, label(s), { type: 'button', 'aria-pressed': String(s === st.snap) }); b.onclick = () => { st.snap = s; btns.forEach((x, i) => x.setAttribute('aria-pressed', String(['a', 'b'][i] === s))); onChange(); }; return b; });
  bar.append(el('span', 'j-small', 'Shading shows import lines at '), ...btns);
  return bar;
}

function dsmLegend() {
  const lg = el('div', 'j-dsm-legend');
  const item = (draw, txt) => { const s = sv('svg', { width: 16, height: 16, viewBox: '0 0 16 16', 'aria-hidden': 'true' }); draw(s); const span = el('span'); span.append(s, el('span', null, txt)); lg.append(span); };
  item(s => s.append(sv('rect', { x: 1, y: 1, width: 14, height: 14, fill: dsmFill(40, 40), stroke: '#c6cdd5' })), 'import lines (darker = more)');
  item(s => { s.append(sv('rect', { x: 1, y: 1, width: 14, height: 14, fill: '#fff', stroke: '#c6cdd5' })); s.append(dsmGlyph('new', 8, 8, 14)); }, 'new since A');
  item(s => { s.append(sv('rect', { x: 1, y: 1, width: 14, height: 14, fill: '#fff', stroke: '#c6cdd5' })); s.append(dsmGlyph('removed', 8, 8, 14)); }, 'removed since A');
  item(s => s.append(sv('rect', { x: 2, y: 2, width: 12, height: 12, fill: '#fff', stroke: '#16202b', 'stroke-width': 1.6 })), 'line count changed');
  item(s => s.append(sv('rect', { x: 1, y: 1, width: 14, height: 14, fill: 'none', stroke: '#a5620a', 'stroke-width': 1.6, 'stroke-dasharray': '3 2' })), 'cycle at B');
  return lg;
}

function dsmGeometry(n) {
  const cell = Math.max(10, Math.min(18, Math.floor(550 / n))), label = 178, head = 26;
  return { cell, label, head, w: label + n * cell + 2, h: head + n * cell + 2 };
}

function dsmShortName(m, i) {
  const pre = m.state === 'new' ? '+ ' : m.state === 'gone' ? '− ' : '';
  const name = pre + m.id;
  return `${i + 1}  ${name.length > 26 ? '…' + name.slice(-25) : name}`;
}

function dsmMatrixSvg(d) {
  const n = d.modules.length, g = dsmGeometry(n);
  const svg = sv('svg', { viewBox: `0 0 ${g.w} ${g.h}`, width: g.w, class: 'j-dsm-svg', role: 'img', 'aria-label': `Delta dependency matrix of ${n} modules` });
  d.modules.forEach((m, i) => {
    const y = g.head + i * g.cell + g.cell / 2, x = g.label + i * g.cell + g.cell / 2;
    svg.append(sv('text', { x: g.label - 4, y: y + 3.5, 'text-anchor': 'end', class: 'dsm-row dsm-l' + i + (m.state !== 'kept' ? ' dsm-' + m.state : '') }, dsmShortName(m, i)));
    svg.append(sv('text', { x, y: g.head - 5, 'text-anchor': 'middle', class: 'dsm-col dsm-l' + i }, i + 1));
    svg.append(sv('rect', { x: g.label + i * g.cell, y: g.head + i * g.cell, width: g.cell, height: g.cell, fill: '#dfe3e8' }));
  });
  svg.append(sv('rect', { x: g.label, y: g.head, width: n * g.cell, height: n * g.cell, fill: 'none', stroke: '#c6cdd5' }));
  dsmCycleBlocks(d.modules).forEach(([s, e]) => svg.append(sv('rect', { x: g.label + s * g.cell, y: g.head + s * g.cell, width: (e - s + 1) * g.cell, height: (e - s + 1) * g.cell, fill: 'none', stroke: '#a5620a', 'stroke-width': 1.6, 'stroke-dasharray': '4 2', 'pointer-events': 'none' })));
  d.cells.forEach((c, k) => {
    const x = g.label + c.c * g.cell, y = g.head + c.r * g.cell;
    svg.append(sv('rect', { x: x + 0.5, y: y + 0.5, width: g.cell - 1, height: g.cell - 1, class: 'dsm-cell', 'data-k': k, fill: '#fff' }));
    if (c.s === 'changed') svg.append(sv('rect', { x: x + 1.5, y: y + 1.5, width: g.cell - 3, height: g.cell - 3, fill: 'none', stroke: '#16202b', 'stroke-width': 1.1, 'pointer-events': 'none' }));
    if (DSM_MARK[c.s]) svg.append(dsmGlyph(c.s, x + g.cell / 2, y + g.cell / 2, g.cell));
  });
  return svg;
}

function dsmCycleBlocks(mods) {           // contiguous runs of the same cycle id (the order keeps each SCC together)
  const out = []; let s = 0;
  for (let i = 1; i <= mods.length; i++) {
    const c = mods[s].cycle;
    if (i === mods.length || mods[i].cycle !== c) { if (c != null && i - s > 1) out.push([s, i - 1]); s = i; }
  }
  return out;
}

function dsmGlyph(kind, cx, cy, size) {   // + / − drawn as strokes (font-independent), with a white halo for dark cells
  const r = size * 0.3, gEl = sv('g', { 'pointer-events': 'none' });
  const line = (x1, y1, x2, y2) => { gEl.append(sv('line', { x1, y1, x2, y2, stroke: '#fff', 'stroke-width': 3.4, 'stroke-linecap': 'round' })); gEl.append(sv('line', { x1, y1, x2, y2, stroke: kind === 'new' ? '#16202b' : '#c2570c', 'stroke-width': 1.7, 'stroke-linecap': 'round' })); };
  line(cx - r, cy, cx + r, cy);
  if (kind === 'new') line(cx, cy - r, cx, cy + r);
  return gEl;
}

function dsmFill(v, max) {               // single-hue sequential grey-blue, log scale; white = no import at this snapshot
  if (!v) return '#ffffff';
  const t = Math.min(1, Math.log1p(v) / Math.log1p(Math.max(2, max)));
  const mix = (a, b) => Math.round(a + (b - a) * (0.18 + 0.82 * t));
  return `rgb(${mix(233, 52)},${mix(240, 88)},${mix(251, 150)})`;
}

function dsmShade(svg, d, snap) {
  const max = Math.max(1, ...d.cells.map(c => Math.max(c.a, c.b)));
  svg.querySelectorAll('.dsm-cell').forEach(r => { const c = d.cells[+r.getAttribute('data-k')]; r.setAttribute('fill', dsmFill(c[snap], max)); });
}

function dsmCellText(d, c) {
  const a = d.modules[c.r].id, b = d.modules[c.c].id;
  const who = c.s === 'new' && typeof svdCellText === 'function' ? svdCellText(a, b) : '';   // Said vs. Did provenance
  return `${a} → ${b}: A ${c.a} lines → B ${c.b} lines (${DSM_WORD[c.s]})` + (who ? `. ${who}` : '');
}

function dsmWireHoverAndClick(svg, tip, files, d) {
  let lit = [];
  const light = c => { lit.forEach(x => x.classList.remove('on')); lit = c ? [...svg.querySelectorAll(`.dsm-l${c.r}, .dsm-l${c.c}`)] : []; lit.forEach(x => x.classList.add('on')); };
  svg.addEventListener('mousemove', ev => {
    const k = ev.target.getAttribute && ev.target.getAttribute('data-k');
    if (k == null) { tip.hidden = true; light(null); return; }
    const c = d.cells[+k];
    tip.textContent = dsmCellText(d, c); tip.hidden = false; light(c);
    tip.style.left = Math.max(4, Math.min(ev.clientX + 14, window.innerWidth - 330)) + 'px';
    tip.style.top = (ev.clientY + 34 > window.innerHeight ? ev.clientY - 40 : ev.clientY + 16) + 'px';
  });
  svg.addEventListener('mouseleave', () => { tip.hidden = true; light(null); });
  svg.addEventListener('click', ev => {
    const k = ev.target.getAttribute && ev.target.getAttribute('data-k');
    if (k != null) dsmListFiles(files, d, d.cells[+k]);
  });
}

function dsmListFiles(files, d, c) {
  files.textContent = '';
  const at = c.b ? 'B' : 'A';
  files.append(el('p', 'j-small', `${dsmCellText(d, c)}. Importing files at ${at}: ${c.f.length} of ${c.nf} shown.`));
  const who = c.s === 'new' && typeof svdCellBox === 'function' ? svdCellBox(d.modules[c.r].id, d.modules[c.c].id) : null;
  if (who) files.append(who);
  const ul = el('ul'); c.f.forEach(i => ul.append(el('li', 'mono', d.files[i]))); files.append(ul);
}
