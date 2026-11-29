'use strict';
/* metro.js. The metro map `dm` (Cytoscape; top-level, the probes read it):
   L1 network = the display domains as stations, drawn exactly where report/metro.py computed them;
   L2 district = a domain's sub-folders as a small metro inside the compound node d:<dom> (computed here on first open,
   memoised, so positions stay stable), or L2 directory for catch-alls whose members barely import each other;
   L3 station plan = the member's files (HTML, [data-file] rows) beside the district.
   Navigation: click / Enter / double-click opens, ctrl-wheel or pinch past a threshold (with hysteresis) opens or goes
   up, a plain wheel never changes anything (the page scrolls), Esc goes up and returns focus, breadcrumb, + − Fit,
   "← All modules", hash routing (#d=<dom>, #d=<dom>&s=<member>, #f=<fid>). Focus mode for a Fix-first trace
   (Map.light): the finding's station, its neighbours and the lines between them stay lit, everything else fades.
   API: Map.open(domId), Map.up(), Map.fit(), Map.light(fid), Map.clear(), Map.route(hash), Map.openSub(key),
   Map.level() — static methods on the built-in Map constructor, so `new Map()` keeps working. */

let dm = null;              // the map; `dm.nodes('.dom')` = the <= 25 L1 stations (only they carry .dom)
let PIN = null;             // domain lit by the current Fix-first trace (read by app.js)
// Everything else lives in this closure: all APP_FILES share one script, so top-level names would collide.
const MapApi = (() => {
/* ---------- state */
const METRO = D.metro || {};
const MT = TOKENS, MC = TOKENS.color;
const ST_FONT = METRO.font_px || MT.fontSize.station;
const MIN_Z = 14 / ST_FONT + 0.002;              // station labels are drawn at >= 14 px; below that zoom they would hide
const SUBS = (D.dom && D.dom.subs) || {};
const DNAMES = Object.keys(DOM).sort();
const LBOX = { includeNodes: false, includeEdges: false, includeLabels: true, includeMainLabels: true, includeSourceLabels: false,
  includeTargetLabels: false, includeOverlays: false, includeUnderlays: false };
const BBOX = { includeLabels: false, includeOverlays: false, includeUnderlays: false };
const MS = { level: 'top', d: null, sub: null, focus: null, from: null, vp: null, l1: null, lay: {}, fitZ: 1, lock: 0, ready: false, hover: null, pre: null, rbOn: true };   // rule breaks show by default (the team's own rules, our strongest evidence)
let faceReady = !(document.fonts && document.fonts.load);
const faceP = faceReady ? Promise.resolve() : document.fonts.load(`${MT.fontWeight.station} ${ST_FONT}px ${MT.font.face}`)
  .catch(() => null).then(() => { faceReady = true; });

/* ---------- small helpers */
// #dmap[data-level]: network (L1), domain (L2 district / directory), module (L3 station plan)
function setLevel(l) { MS.level = l; const b = $('dmap'); if (b) b.dataset.level = l === 'top' ? 'network' : l; }
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
/* ---------- camera: level changes and traces glide (ease-out, interruptible); everything else sets the viewport at once.
   MS.glide = ms for the next cam() (set by user-initiated level changes and traces); a cam() while a glide runs (the trace layout
   resizes the map mid-way) retargets it with the time left; any pointerdown / keydown / wheel ends it at its target first. */
const REDUCED = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const CAM_EASE = 'cubic-bezier(0.33, 1, 0.68, 1)';   // ease-out-cubic: a camera move needs visible travel (the expo token spends 85% in the first 80 ms)
function cam(vp, from) {
  const now = performance.now(), left = (MS.camEnd || 0) - now;
  const ms = MS.glide || (left > 60 ? left : 0); MS.glide = 0;
  dm.stop(true, false);
  if (!ms || REDUCED() || !MS.ready) { MS.camEnd = 0; dm.viewport(vp); return; }
  if (from) dm.viewport(from);
  MS.camEnd = now + ms; MS.camTo = vp;
  dm.animate({ zoom: vp.zoom, pan: vp.pan }, { duration: ms, easing: CAM_EASE, complete: () => { MS.camEnd = 0; } });
}
const GLIDE = { level: 420, up: 300, trace: 440, plan: 360 };   // ms
function camFinish() { if (dm && MS.camEnd && MS.camTo) { dm.stop(true, false); dm.viewport(MS.camTo); MS.camEnd = 0; } }
if (typeof window !== 'undefined') ['pointerdown', 'keydown', 'wheel'].forEach(t => window.addEventListener(t, camFinish, { capture: true, passive: true }));
let MCTX = null;
function textW(t, px = ST_FONT, wt = MT.fontWeight.station) {
  if (!MCTX) MCTX = document.createElement('canvas').getContext('2d');
  MCTX.font = `${wt} ${px}px ${MT.font.sans}`; return MCTX.measureText(String(t)).width;
}
// one line if it fits; else cut after ' · ', ': ', ', ', '/', '-' or ' ' and packed into <= 3 lines (never inside a word)
function wrapLabel(text, maxPx) {
  if (textW(text) <= maxPx) return [text];
  const SEPS = [' · ', ': ', ', ', '/', '-', ' '], toks = []; let cur = '', k = 0;
  while (k < text.length) { const s = SEPS.find(x => text.startsWith(x, k)); if (s) { toks.push(cur + s); cur = ''; k += s.length; } else { cur += text[k]; k++; } }
  if (cur) toks.push(cur);
  const lines = [''];
  for (const t of toks) { if (lines[lines.length - 1] && textW((lines[lines.length - 1] + t).trim()) > maxPx) lines.push(''); lines[lines.length - 1] += t; }
  const out = lines.map(l => l.trim()).filter(Boolean);
  return out.length <= 3 ? out : [text];
}
const fixList = () => (typeof FIX !== 'undefined' && Array.isArray(FIX) ? FIX : (D.fix_first || []).map(id => FBYID.get(id)).filter(i => i != null));
const fixRank = i => fixList().indexOf(i);
const isCatchAll = d => !!(DOM[d] && DOM[d].other);
const modLoc = (d, m) => ((DOM[d] && DOM[d].mod_loc) || {})[m] ?? (MODS[m] ? MODS[m].loc : 0);
const sideOf = m => SIDE[layerOf(m)] || layerOf(m);

/* ---------- names: display names never contain "other"; the analysis' domain ids stay as they are */
// sub-folder rows of module m inside domain d (dom.subs lists them per module, domain by domain in sorted order)
function subRows(d, m) {
  const names = ((DOM[d] || {}).sub_names || {})[m] || [], rows = SUBS[m] || [];
  let off = 0;
  for (const e of DNAMES) { if (e === d) break; if (DOM[e].modules.includes(m)) off += ((DOM[e].sub_names || {})[m] || []).length; }
  const s = rows.slice(off, off + names.length);
  if (s.length === names.length && s.every((r, i) => r.name === names[i])) return s;
  return names.map(n => rows.find(r => r.name === n)).filter(Boolean);
}
// strip the folders every name shares ("nodes/Google", "nodes/Aws" -> "Google", "Aws"); placeholder folders in words
function cleanSubs(names) {
  const segs = names.map(n => n.split('/'));
  let k = 0;
  while (segs.length > 1 && segs.every(s => s.length > k + 1 && s[k] === segs[0][k])) k++;
  return segs.map(s => s.slice(k).join('/')).map(n => n.replace('(other folders)', 'smaller folders').replace('(module root)', 'root files'));
}
const DISP = {};
// display name variants, longest first: label placement falls back to a shorter one where the long one finds no room
function dispNames(d) {
  if (DISP[d]) return DISP[d];
  const x = DOM[d]; let out = [d];
  if (x && x.other) out = [`${fmt(x.modules.length)} smaller modules`];
  else if (x) {
    const m = /^(.*?) · other(?: \d+)?$/.exec(d);
    if (m) {
      const subs = x.modules.flatMap(mm => { const rows = subRows(d, mm); return cleanSubs(rows.map(r => r.name)).map((n, i) => [n, rows[i].loc]); })
        .filter(([n]) => n !== 'smaller folders' && n !== 'root files').sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
      const all = x.modules.reduce((a, mm) => a + subRows(d, mm).length, 0);
      const name = k => `${m[1]}: ${subs.slice(0, k).map(s => s[0]).join(', ')}${all - k > 0 ? ` +${all - k}` : ''}`;
      out = (subs.length >= 2 ? [name(2), name(1)] : subs.length ? [name(1)] : []).concat([`${m[1]} +${fmt(all)}`]);
    }
  }
  if (x && x.label && x.label !== out[0]) out = [x.label].concat(out.filter(t => t !== x.label));  // render.py rule 6 label first (no "other")
  return (DISP[d] = out);
}
const dispName = d => dispNames(d)[0];
const exitName = d => dispNames(d).reduce((a, t) => (t.length < a.length ? t : a));
// crumbs name the analysis' domain too when the display name differs (probes and the analysis use the id)
const crumbName = d => exitName(d) === d ? d : `${exitName(d)} (${d})`;   // the id stays: B6 reads the clicked domain's id in #crumbs

/* ---------- files -> domains and members */
const MODKEYS = Object.keys(MODS).filter(m => m !== '(root)').sort((a, b) => b.length - a.length || (a < b ? -1 : 1));
function moduleOfFile(p) { for (const m of MODKEYS) if (p.startsWith(m + '/')) return m; return MODS['(root)'] ? '(root)' : null; }
const rootOf = (d, m) => ((DOM[d] || {}).roots || {})[m] || m;
const under = (p, r) => r === '' || r === '(root)' || p.startsWith(r + '/');
function subOfFile(d, m, p) {
  const root = rootOf(d, m), pre = root === m ? '' : root.slice(m.length + 1) + '/';
  const rel = root !== '' && root !== '(root)' && p.startsWith(root + '/') ? p.slice(root.length + 1) : p;
  let s = rel.includes('/') ? rel.split('/')[0] : '(module root)';
  s = s !== '(module root)' ? pre + s : (pre.replace(/\/$/, '') || s);
  const names = ((DOM[d] || {}).sub_names || {})[m] || [];
  if (names.includes(s)) return s;
  const o = pre + '(other folders)'; return names.includes(o) ? o : null;
}
function domOfFile(p) {
  const m = moduleOfFile(p); if (!m) return null;
  let best = null;
  for (const d of DNAMES) {
    if (!DOM[d].modules.includes(m) || !under(p, rootOf(d, m))) continue;
    const s = subOfFile(d, m, p), score = [rootOf(d, m).length, s && !s.includes('(other folders)') ? 1 : 0];
    if (!best || score[0] > best[1][0] || (score[0] === best[1][0] && score[1] > best[1][1])) best = [d, score];
  }
  return best ? best[0] : ((D.dom && D.dom.domain_of) || {})[m] || null;
}
function memberOf(d, p) {
  const x = DOM[d]; if (!x || !p) return null;
  const m = x.modules.filter(mm => under(p, rootOf(d, mm)) || p.startsWith(mm + '/')).sort((a, b) => rootOf(d, b).length - rootOf(d, a).length)[0];
  if (!m) return null;
  if (x.other) return m + '::*';
  const s = subOfFile(d, m, p); return s ? m + '::' + s : null;
}

/* ---------- geometry: octilinear routes (the same rules as report/metro.py, for L2 and rule breaks) */
const sgn = v => (v > 0) - (v < 0);
// stations (circles of radius r) a polyline runs through, other than its own ends
// Cytoscape `segments` with `edge-distances: node-position`: inner points as (weight, signed normal distance)
const boxHit = (a, b, pad = 0) => a.x1 - pad < b.x2 && b.x1 - pad < a.x2 && a.y1 - pad < b.y2 && b.y1 - pad < a.y2;
function boxPoly(b, poly) {
  for (let i = 1; i < poly.length; i++) {
    const [x0, y0] = poly[i - 1], [x1, y1] = poly[i];
    for (let k = 0; k <= 12; k++) { const t = k / 12, x = x0 + (x1 - x0) * t, y = y0 + (y1 - y0) * t; if (x > b.x1 && x < b.x2 && y > b.y1 && y < b.y2) return true; }
  }
  return false;
}

/* ---------- style */
function mapStyle() {
  const F = MT.font.sans, W = MT.fontWeight;
  return [
    { selector: 'node', style: { 'font-family': F, 'font-size': ST_FONT, 'font-weight': W.station, color: '#3f3f46', label: '', 'text-wrap': 'wrap', 'text-max-width': 400,
        'line-height': 1.2, 'min-zoomed-font-size': 14, 'text-background-opacity': 0, 'text-outline-color': MC.ground, 'text-outline-width': 1.5,
        'text-outline-opacity': 0.92 } },
    { selector: 'node.dom, node.sub', style: { width: 'data(sw)', height: 'data(sh)', shape: 'ellipse', 'background-color': MC.stationFill, 'border-width': MT.map.stationRing,
        'border-color': MC.stationRing, label: 'data(label)', 'z-index': 10 } },
    // L1 (radial): community fill, hubs ringed dark and bold, the catch-all bucket hollow + dashed; label offsets from metro.py
    { selector: 'node.dom', style: { 'z-index-compare': 'manual', 'background-color': 'data(fc)', 'background-opacity': 1, 'border-width': 1.5, 'border-color': MC.surface,
        'text-margin-x': 'data(mx)', 'text-margin-y': 'data(my)', 'font-weight': W.medium } },
    { selector: 'node.dom.hub', style: { 'border-width': 2, 'border-color': MC.stationRing, color: MC.ink1, 'font-weight': W.semibold } },
    { selector: 'node.dom.bucket', style: { 'background-color': MC.ground, 'border-color': '#a1a1aa', 'border-width': 1.5, 'border-style': 'dashed' } },
    { selector: 'node.lh-left', style: { 'text-halign': 'left', 'text-justify': 'right' } },
    { selector: 'node.lh-right', style: { 'text-halign': 'right', 'text-justify': 'left' } },
    { selector: 'node.lh-center', style: { 'text-halign': 'center', 'text-justify': 'center' } },
    { selector: 'node.lv-top', style: { 'text-valign': 'top' } }, { selector: 'node.lv-bottom', style: { 'text-valign': 'bottom' } },
    { selector: 'node.lv-center', style: { 'text-valign': 'center' } },
    { selector: 'node.lanchor', style: { width: 1, height: 1, opacity: 0, events: 'no', label: '' } },
    { selector: 'node.lab-b', style: { 'text-valign': 'bottom', 'text-halign': 'center', 'text-margin-x': 0, 'text-margin-y': 5, 'text-justify': 'center' } },
    { selector: 'node.lab-t', style: { 'text-valign': 'top', 'text-halign': 'center', 'text-margin-x': 0, 'text-margin-y': -5, 'text-justify': 'center' } },
    { selector: 'node.lab-r', style: { 'text-valign': 'center', 'text-halign': 'right', 'text-margin-x': 5, 'text-margin-y': 0, 'text-justify': 'left' } },
    { selector: 'node.lab-l', style: { 'text-valign': 'center', 'text-halign': 'left', 'text-margin-x': -5, 'text-margin-y': 0, 'text-justify': 'right' } },
    // L2 (same language as L1): members = circles in the module's own cluster hue, sized by lines; neighbours = small grey circles
    { selector: 'node.sub', style: { 'background-color': 'data(fc)', 'background-opacity': 1, 'border-width': 1.5, 'border-color': MC.surface, 'font-weight': W.medium,
      'z-index-compare': 'manual', 'z-index': 10 } },
    { selector: 'node.sub.core', style: { 'border-width': 2, 'border-color': MC.stationRing, color: MC.ink1, 'font-weight': W.semibold } },
    { selector: 'edge.sline', style: { 'curve-style': 'straight', opacity: 0.8, 'z-index': 4 } },
    { selector: 'edge.xline', style: { 'curve-style': 'straight', width: 1, 'line-color': D4_CROSS, opacity: 0.9, 'z-index': 3, events: 'no' } },
    // L2: the open station is the district box (stations and lines only; labels outside, its name at the left end)
    { selector: 'node.dom.open', style: { shape: 'round-rectangle', 'corner-radius': 10, 'background-color': MC.surfaceSunk, 'border-width': 1.5, 'border-color': MC.ruleStrong,
        padding: 5, 'compound-sizing-wrt-labels': 'exclude', 'text-valign': 'top', 'text-halign': 'center', 'text-margin-x': 'data(lmx)', 'text-margin-y': -10,
        'text-justify': 'left', 'z-index': 1 } },
    { selector: '.l2off', style: { display: 'none' } },
    { selector: 'node.district', style: { shape: 'round-rectangle', 'corner-radius': 10, 'background-color': MC.surfaceSunk, 'background-opacity': 1, 'border-width': 1,
        'border-color': MC.rule1, padding: 26, label: '', 'compound-sizing-wrt-labels': 'include', 'z-index': 1 } },
    { selector: 'node.ext, node.more', style: { shape: 'ellipse', width: 'data(sw)', height: 'data(sw)', 'background-color': '#c4c6cc', 'border-width': 1.5,
        'border-color': MC.surface, label: 'data(label)', 'font-size': 13, 'font-weight': W.medium, color: MC.ink2,
        'min-zoomed-font-size': 12, 'z-index': 10 } },
    { selector: 'node.more', style: { 'background-color': MC.ground, 'border-color': '#a1a1aa', 'border-style': 'dashed', color: MC.ink3 } },
    { selector: 'node.balloon', style: { shape: 'ellipse', width: 18, height: 18, 'background-color': MC.fix, 'border-width': 1.5, 'border-color': MC.surface,
        label: 'data(label)', 'font-size': 11, 'font-weight': W.bold, color: MC.onFix, 'text-valign': 'center', 'text-halign': 'center', 'min-zoomed-font-size': 12,
        'text-background-opacity': 0, 'text-outline-width': 0, 'z-index': 30 } },
    { selector: 'edge', style: { 'curve-style': 'segments', 'edge-distances': 'node-position', 'segment-weights': 'data(sw)', 'segment-distances': 'data(sd)', 'segment-radii': 8,
        width: 'data(lw)', 'line-color': 'data(lc)', 'line-cap': 'round', opacity: 1, 'target-arrow-shape': 'none', 'font-family': F, 'font-size': 13, 'font-weight': W.semibold,
        color: MC.ink1, 'min-zoomed-font-size': 12, 'text-background-color': MC.surface, 'text-background-opacity': 1, 'text-background-padding': 2,
        'text-background-shape': 'roundrectangle', 'z-index': 5 } },
    // L1 lines: curves computed by metro.py (unbundled-bezier, node-position control points); cross-community grey underneath
    { selector: 'edge.mline, edge.exit', style: { 'curve-style': 'unbundled-bezier', 'control-point-weights': 'data(cw)', 'control-point-distances': 'data(cd)',
        opacity: 'data(op)', 'line-cap': 'round' } },
    { selector: 'edge.xcom', style: { 'z-index': 3 } },
    // d4: the ×N import count shows on hover / keyboard focus (.hlit) and in trace focus (.lit) only
    { selector: 'edge.xn.hlit, edge.xn.lit', style: { 'z-index': 6, label: 'data(xn)', color: MC.ink2, 'font-weight': W.medium, 'text-border-width': 0,
        'text-background-shape': 'roundrectangle', 'text-background-padding': 3 } },
    { selector: 'edge.lead', style: { 'curve-style': 'straight', width: 1, 'line-color': '#a1a1aa', opacity: 0.9, 'z-index': 4, events: 'no' } },
    { selector: 'edge.rb', style: { 'curve-style': 'bezier', 'control-point-step-size': 28, display: 'none', 'text-margin-x': 'data(tmx)', 'text-margin-y': 'data(tmy)', 'line-color': MC.break, width: MT.map.breakWidth, 'line-style': 'dashed', 'line-dash-pattern': MT.map.breakDash, label: 'data(rl)',
        color: MC.break, 'font-weight': W.bold, 'font-size': 12, 'text-border-width': 0, 'text-background-color': MC.ground, 'text-background-opacity': 1, 'text-background-padding': 2, 'text-background-shape': 'roundrectangle', 'text-outline-width': 0, 'z-index-compare': 'manual', 'z-index': 11 } },
    { selector: 'edge.rb.rbon', style: { display: 'element' } },
    { selector: 'edge.rb.rbq', style: { width: 1.25, opacity: 0.6, 'z-index': 10 } },
    // hover: the node's drawn lines and its neighbours stay, everything else fades
    { selector: '.hfade', style: { opacity: 0.16 } },
    { selector: 'edge.hlit', style: { opacity: 1, 'z-index': 9 } },
    { selector: 'edge.picked', style: { opacity: 1, 'underlay-color': MC.fix, 'underlay-opacity': 0.6, 'underlay-padding': 3, 'z-index': 9 } },
    { selector: 'edge.cnt', style: { label: 'data(n)', 'text-border-width': 0, color: MC.ink1 } },
    // focus mode (trace) and hover: .dim fades, .hl always wins (opacity > 0.5 from any state)
    { selector: '.bg', style: { opacity: 0.4 } },
    { selector: '.dim', style: { opacity: MT.map.dim } },
    { selector: 'node.hl, node.nb, edge.lit', style: { opacity: 1 } },
    { selector: 'edge.lit', style: { 'line-color': MC.fix } },
    { selector: 'node.dom.hl, node.sub.hl', style: { 'underlay-color': MC.fix, 'underlay-padding': 5, 'underlay-opacity': 0.16, 'underlay-shape': 'ellipse', 'border-width': 2.5, 'border-color': MC.fix } },
    { selector: 'node.dom.open.hl', style: { 'underlay-opacity': 0, 'border-color': MC.ink1, 'border-width': 2.5 } },
    { selector: 'node.balloon.hl', style: { 'border-width': 1.5 } },
    { selector: 'node.district.hl', style: { 'border-color': MC.ink2 } },
    { selector: 'node.pre', style: { 'underlay-color': MC.fix, 'underlay-padding': 5, 'underlay-opacity': 0.16, 'underlay-shape': 'ellipse' } },
    { selector: 'node.sel', style: { 'underlay-color': MC.fix, 'underlay-padding': 5, 'underlay-opacity': 0.22, 'underlay-shape': 'ellipse', 'border-width': 2.5, 'border-color': MC.fix } },
    { selector: 'node.kfocus', style: { 'overlay-color': MC.focus, 'overlay-padding': 6, 'overlay-opacity': 0.22, 'overlay-shape': 'ellipse', 'border-color': MC.focus } },
    { selector: 'node.hov', style: { 'border-color': MC.ink1 } },
    // sub-stations: no underlay / overlay (the compound d:<dom> would grow by their padding); fill and ring instead
    { selector: 'node.sub.hl, node.sub.sel, node.sub.kfocus, node.sub.pre', style: { 'underlay-padding': 0, 'overlay-padding': 0, 'underlay-opacity': 0, 'overlay-opacity': 0 } },
    { selector: 'node.sub.hl', style: { 'background-color': MC.fix, 'border-width': 4 } },
    // the open member keeps its cluster fill (indigo = Fix first only) and gets the hub's dark ring
    { selector: 'node.sub.sel', style: { 'background-color': 'data(fc)', 'border-width': 2, 'border-color': MC.stationRing } },
    // L2 hover: the hovered member's own imports, drawn only while it is hovered (siblings: cluster tint, other modules: grey)
    { selector: 'edge.own', style: { 'curve-style': 'straight', width: 'data(lw)', 'line-color': 'data(lc)', opacity: 1, 'z-index': 8, events: 'no', label: 'data(n)',
      'font-size': 12, 'font-weight': W.medium, color: MC.ink2, 'min-zoomed-font-size': 9, 'text-background-color': MC.surface, 'text-background-opacity': 1,
      'text-background-padding': 2, 'text-border-width': 1, 'text-border-color': MC.rule2, 'text-border-opacity': 1 } },
    { selector: 'node.sub.kfocus', style: { 'border-color': MC.focus, 'border-width': 4 } },
    { selector: 'node.mz', style: { 'min-zoomed-font-size': 8 } },
    { selector: 'edge.nolab', style: { label: '' } },
  ].concat(REDUCED() ? [] : [{ selector: 'node.dom, node.sub, node.ext, node.more, edge.mline, edge.sline, edge.xline, edge.lead', style: {
    'transition-property': 'opacity, line-color, border-color, border-width', 'transition-duration': 180, 'transition-timing-function': 'ease-out' } }]);
}

/* ---------- label placement on the real Cytoscape label boxes (what the browser draws, after the face loaded) */
// items: [{ n, base, cands: [{ pos, text }] }] (candidates in order of preference); bodies: station bodies (hard);
// polys: drawn lines (soft); bounds: the model box the camera shows at the lowest legible zoom (outside = hard).
const outside = (b, B) => !!B && (b.x1 < B.x1 || b.y1 < B.y1 || b.x2 > B.x2 || b.y2 > B.y2);
function placeLabels(items, bodies, polys, bounds) {
  const meas = items.map(it => it.cands.map(c => { it.n.data('label', c.text); it.n.classes(it.base + ' lab-' + c.pos); return { pos: c.pos, text: c.text, box: it.n.boundingBox(LBOX) }; }));
  const stat = meas.map((ms, i) => ms.map(m => ({ hard: bodies.filter(([id, b]) => id !== items[i].n.id() && boxHit(m.box, b, 2)).length + (outside(m.box, bounds) ? 4 : 0),
    soft: polys.filter(([a, b, p]) => a !== items[i].n.id() && b !== items[i].n.id() && boxPoly(m.box, p)).length })));
  const choice = new Array(items.length).fill(-1);
  const score = (i, k) => { let h = stat[i][k].hard; for (let j = 0; j < items.length; j++) if (j !== i && choice[j] >= 0 && boxHit(meas[i][k].box, meas[j][choice[j]].box, 2)) h++; return [h, stat[i][k].soft, k]; };
  const less = (a, b) => a[0] !== b[0] ? a[0] < b[0] : a[1] !== b[1] ? a[1] < b[1] : a[2] < b[2];
  const pick = i => { let bk = 0, bs = score(i, 0); for (let k = 1; k < meas[i].length; k++) { const s = score(i, k); if (less(s, bs)) { bk = k; bs = s; } } return bk; };
  for (let i = 0; i < items.length; i++) choice[i] = pick(i);
  const settle = () => { for (let pass = 0; pass < 8; pass++) { let ch = false; for (let i = 0; i < items.length; i++) { const k = pick(i); if (k !== choice[i] && less(score(i, k), score(i, choice[i]))) { choice[i] = k; ch = true; } } if (!ch) break; } };
  settle();
  // two-step moves out of local minima: put a conflicted label somewhere else and let the labels it now hits move away
  const total = () => items.reduce((a, _, i) => a + score(i, choice[i])[0], 0);
  for (let round = 0; round < 6; round++) {
    let gained = false;
    for (let i = 0; i < items.length; i++) {
      if (!score(i, choice[i])[0]) continue;
      const before = total(), keep = choice.slice();
      for (let k = 0; k < meas[i].length; k++) {
        if (k === keep[i]) continue;
        choice[i] = k;
        for (let j = 0; j < items.length; j++) if (j !== i && boxHit(meas[i][k].box, meas[j][choice[j]].box, 2)) choice[j] = pick(j);
        if (total() < before) { gained = true; break; }
        keep.forEach((v, x) => { choice[x] = v; });
      }
    }
    if (!gained) break;
    settle();
  }
  return items.map((it, i) => { const m = meas[i][choice[i]]; it.n.data('label', m.text); it.n.classes(it.base + ' lab-' + m.pos); return { id: it.n.id(), pos: m.pos, text: m.text, box: m.box, base: it.base }; });
}
// candidates: every text variant, unwrapped then wrapped at the given widths (never inside a word), at every position
function labelCands(texts, order, widths) {
  const out = [], seen = new Set();
  for (const t of texts) for (const p of order) for (const w of [0].concat(widths)) {
    const tx = (w ? wrapLabel(t, w) : [t]).join('\n'), k = p + '\u0000' + tx;
    if (!seen.has(k)) { seen.add(k); out.push({ pos: p, text: tx }); }
  }
  return out;
}
// Fix-first badges: first spot around the station clear of every label box, station body, other badge and the bounds
function placeBadges(groups, labels, bodies, bounds) {
  // d4: a badge sits ON its station, touching the rim (top-right first), fanned around it; it may cross lines, never a label,
  // another station or another badge. Rings at the rim first, then a little further out, then the old spots as a last resort.
  const taken = [], out = [], BR = 10.5;
  const A0 = [-0.8, -0.4, -1.2, 0, -1.57, 0.4, -2.35, 0.8, -1.96, -2.75, 1.2, 3.14, 2.35, 1.57, 1.96, 2.75], A0F = Array.from({ length: 31 }, (_, i) => -3.1 + i * 0.2);   // groups: a finer fan too   // drawn radius: 9 px + 1.5 px white ring
  const queue = groups.slice();
  while (queue.length) {
    const g = queue.shift();
    const b = g.body, k = g.items.length, W = 21 * k - 1, cx = (b.x1 + b.x2) / 2, cy = (b.y1 + b.y2) / 2, r0 = (b.x2 - b.x1) / 2, cands = [];
    for (const gap of [0, 2, 4, 7, 11, 16]) {
      const R = r0 + 9 + gap;   // on the rim (its white ring touches the station edge)
      // pushed out along the ray only as far as needed for its number to clear the station's square box (N3)
      const Rf = a => Math.max(R, Math.min((r0 + 7.5 + gap) / Math.max(1e-6, Math.abs(Math.cos(a))), (r0 + 9.5 + gap) / Math.max(1e-6, Math.abs(Math.sin(a)))));
      for (const a0 of k > 1 ? A0.concat(A0F) : A0) for (const dir of [1, -1]) {
        let a = a0; cands.push(g.items.map((_, j) => { if (j) a += dir * 2 * Math.asin(Math.min(1, (2 * BR + 1) / (2 * Rf(a)))); const q = Rf(a); return [cx + q * Math.cos(a) - 10.5, cy + q * Math.sin(a) - 10.5]; }));
      }
    }
    const nFan = cands.length;
    // a group as one row of chips touching the station (right, left, above, below): reads as "these belong here"
    if (k > 1) for (const gap of [1, 3, 6, 10]) [[b.x2 + gap, cy - 10.5], [b.x1 - gap - 21 - 22 * (k - 1), cy - 10.5], [cx - (22 * k - 1) / 2, b.y1 - gap - 21], [cx - (22 * k - 1) / 2, b.y2 + gap],
      [b.x2 + gap - 4, b.y1 - 17 - gap], [b.x1 - gap - 17 - 22 * (k - 1), b.y1 - 17 - gap], [b.x2 + gap - 4, b.y2 + gap - 4], [b.x1 - gap - 17 - 22 * (k - 1), b.y2 + gap - 4]]
      .forEach(sp => cands.push(g.items.map((_, j) => [sp[0] + j * 22, sp[1]])));
    // 3+: also a compact two-row block (2 x ceil(k/2)) on each side and corner of the station
    if (k > 2) { const C2 = Math.ceil(k / 2), BW = 22 * C2 - 1, at = (x0, y0) => cands.push(g.items.map((_, j) => [x0 + (j % C2) * 22, y0 + Math.floor(j / C2) * 22]));
      for (const gap of [1, 3, 6]) { at(b.x2 + gap, cy - 21.5); at(b.x1 - gap - BW, cy - 21.5); at(cx - BW / 2, b.y1 - gap - 43); at(cx - BW / 2, b.y2 + gap);
        at(b.x2 + gap - 4, b.y1 - 39 - gap); at(b.x1 - gap - BW + 4, b.y1 - 39 - gap); at(b.x2 + gap - 4, b.y2 + gap - 4); at(b.x1 - gap - BW + 4, b.y2 + gap - 4); } }
    const nRow = cands.length;
    [[b.x2 + 3, b.y1 - 21], [b.x1 - 3 - W, b.y1 - 21], [b.x2 + 3, b.y2 + 1], [b.x1 - 3 - W, b.y2 + 1], [b.x2 + 4, cy - 10], [b.x1 - 4 - W, cy - 10]]
      .forEach(sp => cands.push(g.items.map((_, j) => [sp[0] + j * 21, sp[1]])));
    const circHit = (p, q) => Math.hypot(p.x1 - q.x1, p.y1 - q.y1) < 2 * BR + 1;   // badges are circles: centre distance
    const box = ([x, y]) => ({ x1: x - 0.5, y1: y - 0.5, x2: x + 20.5, y2: y + 20.5 });   // the drawn 21 px circle
    const hits = bx => labels.filter(l => boxHit(bx, l, 3)).length + bodies.filter(([id, q]) => id !== g.id && boxHit(bx, q, 1)).length
      + taken.filter(t => circHit(bx, t)).length + (outside(bx, bounds) ? 1 : 0)
      + (boxHit({ x1: bx.x1 + 4, y1: bx.y1 + 2, x2: bx.x2 - 4, y2: bx.y2 - 2 }, b, 1) ? 1 : 0);   // its number never over its own station's box (N3)
    let best = null;
    for (const c of cands) {
      const bxs = c.map(box), hard = bxs.reduce((a, bx) => a + hits(bx), 0) + bxs.filter((p, i) => bxs.some((q, j) => j < i && circHit(p, q))).length;
      // cost: hits first, then how far the badges sit from the station's box (closest wins), then the angle order
      const far = bxs.reduce((t, q) => t + Math.hypot(Math.max(b.x1 - q.x1 - 10.5, 0, q.x1 + 10.5 - b.x2), Math.max(b.y1 - q.y1 - 10.5, 0, q.y1 + 10.5 - b.y2)), 0) / k;
      const ci = cands.indexOf(c), cost = hard * 1e4 + far + (k > 2 && ci < nFan ? 12 : 0) + (ci >= nRow ? 30 : 0) + 0.002 * ci;   // 3+: a row beats an orbit
      if (!best || cost < best[2]) best = [hard, bxs, cost];
    }
    // no clear spot for the whole group: place its badges one by one, each on its own spot around the station
    if (best[0] && k > 1) { queue.unshift(...g.items.map(it => Object.assign({}, g, { items: [it] }))); continue; }
    taken.push(...best[1]);
    g.items.forEach((it, j) => out.push(Object.assign({}, it, { x: best[1][j].x1 + 10.5, y: best[1][j].y1 + 10.5 })));
  }
  return out;
}

/* ---------- L1: the network */
function ruleBreaks() {
  const agg = new Map();
  for (const f of F) {
    if (f.kind !== 'rule_violation') continue;
    const st = f.rule_status || (f.facts || {}).rule_status || 'violation';
    if (st !== 'violation') continue;
    for (const v of ((f.facts || {}).violations || [])) {
      const a = (v.file && domOfFile(v.file)) || f.dom, b = v.target_file ? domOfFile(v.target_file) : null;
      if (!a || !b || a === b || !DOM[a] || !DOM[b]) continue;
      const k = a + '\u0000' + b, g = agg.get(k) || { n: 0, files: [] }; g.n++; g.files.push([v.file, v.line || 1, f.title || f.id, f.id]); agg.set(k, g);
    }
  }
  return [...agg].map(([k, g]) => { const [a, b] = k.split('\u0000'); return { a, b, n: g.n, files: g.files }; }).sort((p, q) => q.n - p.n || (p.a + p.b < q.a + q.b ? -1 : 1));
}
// d4 Quiet precision: one grey family by Louvain community; cross-community lines lighter still
// clusters read at a glance: 6 calm hues at about the same lightness (none indigo: indigo = Fix first), lines a paler tint of their cluster
const D4_COMM = ['#7ea6d8', '#6fb7a8', '#d9a467', '#c98fb0', '#9bb77a', '#a99ad6'], D4_LINE = ['#b3c9e8', '#a9d3c8', '#e9c9a1', '#e2bcd1', '#c6d8b0', '#cec5ea'], D4_CROSS = '#e3e5e9';
const lineColor = c => (c >= 0 ? D4_COMM[c % D4_COMM.length] : MC.lineMuted);
const D4_HUB = '#cfd2d8';   // a hub's lines into other clusters: neutral, a step darker than the cross-cluster curves
const lineTint = c => (c >= 0 ? D4_LINE[c % D4_LINE.length] : D4_HUB);
function l1Build() {
  const ST = METRO.stations || {}, els = [], pos = {}, xn = new Set(METRO.xn || []);
  DNAMES.forEach((d, i) => {
    const s = ST[d] || { x: 60 + (i % 5) * 100, y: 40 + Math.floor(i / 5) * 90, r: 9, color: 0, label: { halign: 'center', valign: 'bottom', mx: 0, my: 4 }, imports_in: 0, imports_out: 0 };
    const L = s.label || {}, r = s.r || 9;
    pos[d] = [s.x, s.y];
    els.push({ group: 'nodes', data: { id: 'd:' + d, name: d, loc: DOM[d].loc, label: L.text || dispName(d), sw: 2 * r, sh: 2 * r, fc: lineColor(s.color || 0), mx: L.mx || 0, my: L.my || 0,
      iin: s.imports_in || 0, iout: s.imports_out || 0, comm: s.comm || 0 }, position: { x: s.x, y: s.y },
      classes: 'dom' + (s.hub ? ' hub' : '') + (s.bucket ? ' bucket' : '') + ` lh-${L.halign || 'center'} lv-${L.valign || 'bottom'}` });
    if (s.lead) {   // leader line: a thin edge to an invisible anchor where the label starts
      els.push({ group: 'nodes', data: { id: 'la:' + d, home: 'd:' + d }, position: { x: s.lead[2], y: s.lead[3] }, classes: 'lanchor', grabbable: false, selectable: false });
      els.push({ group: 'edges', data: { id: 'ld:' + d, source: 'd:' + d, target: 'la:' + d, lw: 1, lc: MC.ink3, home: 'd:' + d }, classes: 'lead' });
    }
  });
  for (const e of METRO.edges || []) {
    if (!DOM[e.source] || !DOM[e.target]) continue;
    // ink by meaning: a cluster's own lines in its tint; a hub's spoke in the tint of the cluster it reaches (hub = shared
    // infrastructure, the colour says who depends on it); curves between two other clusters a pale hairline underneath
    const hubs = METRO.hubs || [], far = e.color >= 0 ? e.color : (hubs.includes(e.source) && !hubs.includes(e.target) ? (ST[e.target] || {}).color
      : hubs.includes(e.target) && !hubs.includes(e.source) ? (ST[e.source] || {}).color : null);
    const cross = e.kind === 'cross', lc = cross ? D4_CROSS : far != null && far >= 0 ? lineTint(far) : D4_HUB;
    const lw = +(cross ? clamp(e.width * 0.55, 1, 3) : e.kind === 'hub' && e.color < 0 ? clamp(e.width * 0.7, 1.2, 6) : clamp(e.width * 0.85, 1.4, 8)).toFixed(1);
    els.push({ group: 'edges', data: { id: 'me:' + e.id, source: 'd:' + e.source, target: 'd:' + e.target, w: e.imports, fwd: e.fwd, back: e.back, lw, lc,
      op: cross ? 0.55 : e.color < 0 ? 0.7 : 0.85, cw: e.weights.join(' '), cd: e.distances.join(' '), n: fmt(e.imports), xn: '×' + fmt(e.imports) },
      classes: 'mline' + (e.kind === 'cross' ? ' xcom' : '') + (xn.has(e.id) ? ' xn' : '') });
  }
  // 3+ breaks into one module read as one fact: its heaviest line keeps its count, the others stay (each clickable, its own
  // count and files in the card) but thinner, quieter and without a count on the map
  const RB = ruleBreaks(), into = new Map();
  RB.forEach(r => { const g = into.get(r.b) || { n: 0, k: 0, top: r }; g.n += r.n; g.k++; if (r.n > g.top.n) g.top = r; into.set(r.b, g); });
  for (const r of RB) {
    const g = into.get(r.b), merged = g.k >= 3, lead = merged && g.top === r;
    els.push({ group: 'edges', data: { id: 'rb:' + r.a + '|' + r.b, source: 'd:' + r.a, target: 'd:' + r.b, w: r.n, lw: MT.map.breakWidth, lc: MC.break,
      n: merged && !lead ? '' : '✕' + r.n, rl: '', files: r.files, tmx: 0, tmy: 0 }, classes: 'rb' + (merged ? (lead ? ' rblead' : ' rbq') : '') });
  }
  return { els, polys: [] };
}
// rule breaks: hidden until the legend toggle, the demo's rules beat, or a focused finding's own station
function syncBreaks() {
  if (!dm) return;
  const all = MS.rbOn || document.documentElement.dataset.demoStep === 'rules';
  dm.batch(() => {
    dm.edges('.rb').removeClass('rbon');
    if (all) dm.edges('.rb').addClass('rbon');
    else if (MS.focus) { const f = F[FBYID.get(MS.focus)]; if (f && f.dom) dm.getElementById('d:' + f.dom).connectedEdges('.rb').addClass('rbon'); }
    if (MS.level !== 'top') dm.edges('.rb').removeClass('rbon');   // L2 shows exits, not the network's rule breaks
  });
  requestAnimationFrame(() => requestAnimationFrame(breakLabels));   // once drawn: lines just shown have their label sizes then
}
// the ✕N count of each shown rule break slides along its line to the first spot clear of stations, labels, badges and counts
function breakLabels() {
  const on = dm.edges('.rb.rbon'); if (!on.length || MS.level !== 'top') return;
  on.forEach(e => e.data('rl', e.data('n')));
  const quiet = on.filter(e => !e.data('n'));
  const nst = dm.nodes('.dom').length, taken = dm.nodes('.dom').map(n => n.boundingBox(BBOX)).concat(dm.nodes('.balloon').map(n => n.boundingBox(BBOX)), dm.nodes('.dom').map(n => n.boundingBox(LBOX)), dm.edges('.xn.hlit, .xn.lit').filter(e => e.visible()).map(e => e.boundingBox(LBOX)));
  on.not(quiet).sort((a, b) => (b.data('w') - a.data('w')) || (a.id() < b.id() ? -1 : 1)).forEach(e => {   // heaviest count first
    const m = e.midpoint(), s = e.source().position(), t = e.target().position(); let best = null;
    const L = Math.hypot(t.x - s.x, t.y - s.y) || 1, nx = -(t.y - s.y) / L, ny = (t.x - s.x) / L;
    for (const o of [0]) for (const f of [0, 0.1, -0.1, 0.2, -0.2, 0.3, -0.3, 0.4, -0.4, 0.5, -0.5, 0.6, -0.6]) {
      const q = f >= 0 ? s : t, a = Math.abs(f); e.data({ tmx: +((q.x - m.x) * a + nx * o).toFixed(1), tmy: +((q.y - m.y) * a + ny * o).toFixed(1) });
      const b = e.boundingBox(LBOX), h = taken.reduce((k, x, i) => k + (boxHit(b, x, 2) ? (i < nst ? 10 : 4) : 0), 0) + Math.abs(o) / 50;
      if (!best || h < best[0]) best = [h, e.data('tmx'), e.data('tmy'), b];
      if (h < 1) break;
    }
    // no clear spot: no count on the map (the edge card and the tooltip have it), never a count over something else
    e.data({ tmx: best[1], tmy: best[2], rl: best[0] < 1 ? e.data('n') : '' }); if (best[0] < 1) taken.push(best[3]);
  });
}
if (typeof MutationObserver === 'function') new MutationObserver(() => syncBreaks()).observe(document.documentElement, { attributes: true, attributeFilter: ['data-demo-step'] });
function renderTop(keepFocus) {
  if (!dm) return;
  MS.level = 'top'; MS.d = null; MS.sub = null; if (!keepFocus) { MS.focus = null; PIN = null; }
  setLevel('top');
  const first = !MS.l1;
  if (first) MS.l1 = l1Build();
  l1Reset();
  if (first || !MS.l1.placed) placeTop();
  if (MS.vp) { const vp = MS.vp; MS.vp = null; cam(vp, MS.upFrom ? MS.upFrom(vp) : null); MS.upFrom = null; } else fitLevel();
  crumbs(); legend(); controls(); groupKey(); sideTop();
  if (MS.focus) applyFocus(); else { syncBreaks(); if (MS.pre) preview(MS.pre); }
  markReady();
}
// the probes' readiness signal: the map is drawn with its labels and answers clicks
function markReady() {
  if (MS.ready || !faceReady) return;
  MS.ready = true; window.__ready = true;
  if (MS.level === 'top' && typeof Motion === 'object' && Motion && typeof Motion.drawIn === 'function') try { Motion.drawIn(); } catch (e) { /* motion is optional */ }
}
// the model box the camera shows at the lowest zoom with legible labels, centred on the stations (labels stay inside it)
function l1Bounds() {
  const w = dm.width(), h = dm.height(); if (!w || !h) return null;
  const hull = dm.nodes('.dom').boundingBox(BBOX), hw = w / MIN_Z / 2 - 5, hh = h / MIN_Z / 2 - 5;
  const cx = (hull.x1 + hull.x2) / 2, cy = (hull.y1 + hull.y2) / 2;
  return { x1: cx - hw, x2: cx + hw, y1: cy - hh, y2: cy + hh, cx, cy, key: Math.round(w) + 'x' + Math.round(h) };
}
const D8 = [['right', 'center', 1, 0], ['left', 'center', -1, 0], ['center', 'bottom', 0, 1], ['center', 'top', 0, -1], ['right', 'bottom', 1, 1], ['left', 'bottom', -1, 1], ['right', 'top', 1, -1], ['left', 'top', -1, -1]];
function placeTop() {
  if (!faceReady || !dm.width()) return;
  dm.remove(dm.nodes('.balloon'));
  const stations = dm.nodes('.dom'), B = l1Bounds(), C = METRO.center || [0, 0];
  const bodies = stations.map(n => [n.id(), n.boundingBox(BBOX)]);
  // metro.py placed every label on its station's ray with estimated text widths; the browser's real boxes decide:
  // a label that hits another label or station slides further out (4 px steps, <= 48 px), nudged across, else wraps
  const order = stations.sort((a, b) => (b.hasClass('hub') - a.hasClass('hub')) || (b.data('sw') - a.data('sw')) || (a.id() < b.id() ? -1 : 1));
  const placed = [];
  order.forEach(n => {
    // slide away from the station on the side the label sits (top/bottom: vertical, left/right: horizontal)
    const v = n.hasClass('lv-top') ? [0, -1] : n.hasClass('lv-bottom') ? [0, 1] : n.hasClass('lh-left') ? [-1, 0] : n.hasClass('lh-right') ? [1, 0] : [n.position().x - C[0], n.position().y - C[1]];
    const L = Math.hypot(v[0], v[1]) || 1, ux = v[0] / L, uy = v[1] / L;
    const mx0 = +n.data('mx') || 0, my0 = +n.data('my') || 0;
    const hits = b => placed.filter(q => boxHit(b, q, 1)).length + bodies.filter(([id, q]) => id !== n.id() && boxHit(b, q, 1)).length + (outside(b, B) ? 5 : 0);
    const slide = () => {
      n.data({ mx: mx0, my: my0 });
      let best = [hits(n.boundingBox(LBOX)) * 1e3, 0, 0];
      for (let k = 0; k <= 12 && best[0] >= 1e3; k++) for (const s of [0, 8, -8, 16, -16, 32, -32]) {   // out from the station, then a nudge across
        if (!k && !s) continue;
        n.data({ mx: +(mx0 + ux * 4 * k - uy * s).toFixed(1), my: +(my0 + uy * 4 * k + ux * s).toFixed(1) });
        const h = hits(n.boundingBox(LBOX)) * 1e3 + 4 * k + Math.abs(s); if (h < best[0]) best = [h, k, s];
        if (h < 1e3) break;
      }
      return best;
    };
    let best = slide();
    const t0 = n.data('label'), wr = wrapLabel(t0, 120);   // still in the way: try it on two lines
    if (best[0] >= 1e3 && wr.length > 1) { n.data('label', wr.join('\n')); const b2 = slide(); if (b2[0] < best[0]) best = b2; else n.data('label', t0); }
    const ox = ux * 4 * best[1] - uy * best[2], oy = uy * 4 * best[1] + ux * best[2];
    n.data({ mx: +(mx0 + ox).toFixed(1), my: +(my0 + oy).toFixed(1) });
    const la = dm.getElementById('la:' + n.data('name'));   // its leader line follows the label
    if (la.length && (ox || oy)) la.position({ x: la.position('x') + ox, y: la.position('y') + oy });
    if (best[0] >= 1e3) {   // still in the way: the first clear spot in 8 directions close to the station (no leader line)
      const keep = [n.data('label'), n.data('mx'), n.data('my'), n.classes()], LC = 'lh-left lh-center lh-right lv-top lv-center lv-bottom';
      let ok = false;
      for (const t of [...new Set([t0].concat(wr.length > 1 ? [wr.join('\n')] : [], dispNames(n.data('name')).slice(1).filter(t => t.length < t0.length)))]) for (let d = 2; d <= 42 && !ok; d += 4) for (const [h, v, sx, sy] of D8) {
        n.data({ label: t, mx: sx * d, my: sy * d }); n.removeClass(LC).addClass(`lh-${h} lv-${v}`);
        if (!hits(n.boundingBox(LBOX))) { ok = true; break; }
      }
      if (ok) { n.data('nolead', 1); dm.remove(la.connectedEdges().union(la)); } else { n.data({ label: keep[0], mx: keep[1], my: keep[2] }); n.classes(keep[3]); }
    }
    placed.push(n.boundingBox(LBOX));
  });
  const labels = stations.map(n => ({ id: n.id(), mx: n.data('mx'), my: n.data('my'), label: n.data('label'), cls: n.classes(), nolead: n.data('nolead'), la: (q => q.length ? Object.assign({}, q.position()) : null)(dm.getElementById('la:' + n.data('name'))), box: n.boundingBox(LBOX) }));
  const groups = [];
  fixList().forEach((i, k) => { const f = F[i], d = f && f.dom; if (!d || !DOM[d]) return; let g = groups.find(x => x.id === 'd:' + d);
    if (!g) { const n = dm.getElementById('d:' + d); g = { id: 'd:' + d, body: n.boundingBox(BBOX), items: [] }; groups.push(g); } g.items.push({ k, i, fid: f.id }); });
  const badges = placeBadges(groups, labels.map(l => l.box), bodies, B).map(b => ({ group: 'nodes', data: { id: 'fb:' + b.k, label: String(b.k + 1), fi: b.i, fid: b.fid, home: 'd:' + F[b.i].dom },
    position: { x: b.x, y: b.y }, classes: 'balloon', grabbable: false }));
  dm.add(badges);
  MS.l1.placed = { labels, badges, key: B && B.key, B };
}
// L1 fit: everything with its labels, never below the legible zoom; when that does not fit, centre on the stations
// (their labels were placed inside exactly that box)
// the part of the map a trace or a station plan is about: the lit finding's station(s) and their neighbours, or the
// open station and the circles it is drawn to; null = nothing to frame (the whole level is fitted)
function framed() {
  if (MS.level === 'module' && MS.sub) { const n = dm.getElementById('s:' + MS.sub); if (!n.length) return null;
    return { core: n, all: n.union(n.connectedEdges().filter(e => e.visible()).connectedNodes()) }; }
  if (!MS.focus) return null;
  const core = dm.nodes('.hl').filter(n => n.visible() && !n.hasClass('open') && !n.hasClass('balloon')); if (!core.length) return null;
  return { core, all: core.union(dm.nodes('.nb').filter(n => n.visible())).union(dm.nodes('.balloon.hl')) };
}
// camera on a part: all of it when it fits at a legible zoom, else centred on its core, never below the legible zoom;
// an L1 trace always shows its whole lit path (the lines to the neighbours are the story; the labels may shrink)
function frameTo(fr, w, h, pad) {
  const LB = { includeLabels: true, includeOverlays: false, includeUnderlays: false };
  const fitZ = bb => Math.min((w - 2 * pad) / Math.max(bb.w, 1), (h - 2 * pad) / Math.max(bb.h, 1));
  const path = MS.level === 'top' && !!MS.focus, lo = path ? dm.minZoom() : MIN_Z;
  let bb = fr.all.boundingBox(LB), cap = path ? 1 : 1.3;
  if (!path && fitZ(bb) < MIN_Z) { bb = fr.core.boundingBox(LB); cap = MIN_Z; }   // centred on it, as much around it as legible
  const z = clamp(Math.min(fitZ(bb), cap), lo, 1.6);
  cam({ zoom: z, pan: { x: w / 2 - (bb.x1 + bb.x2) / 2 * z, y: h / 2 - (bb.y1 + bb.y2) / 2 * z } });
}
// the whole level (with its labels) fits the canvas at the legible zoom
function levelBox() {
  const LB = { includeLabels: true, includeOverlays: false, includeUnderlays: false };
  if (MS.level === 'top') return dm.nodes('.dom, .balloon').boundingBox(LB);
  const eles = MS.d ? dm.getElementById('d:' + MS.d).union(dm.getElementById('d:' + MS.d).descendants()) : dm.elements();
  return (MS.d && MS.lay[MS.d] && MS.lay[MS.d].own ? MS.lay[MS.d].own : eles).boundingBox(LB);
}
function fitsWhole(w, h, pad) { const bb = levelBox(); return Math.min((w - 2 * pad) / Math.max(bb.w, 1), (h - 2 * pad) / Math.max(bb.h, 1)) >= MIN_Z; }
function fitLevel() {
  if (!dm || !dm.width()) return;
  const w = dm.width(), h = dm.height(), pad = 10; MS.sz = [w, h];
  const fr = MS.level === 'module' ? null : framed();   // the mini map beside the file list shows its whole level (nothing cut off)
  // a small map (trace, station plan) that cannot show its whole level legibly frames what the user opened
  if (fr && !fitsWhole(w, h, pad)) { frameTo(fr, w, h, pad); MS.fitZ = MS.camEnd ? MS.camTo.zoom : dm.zoom(); return; }
  if (MS.level === 'top') {
    const bb = dm.nodes('.dom, .balloon').boundingBox({ includeLabels: true, includeOverlays: false, includeUnderlays: false });
    const zf = Math.min((w - 2 * pad) / Math.max(bb.w, 1), (h - 2 * pad) / Math.max(bb.h, 1)), z = clamp(zf, MIN_Z, 1.3);   // labels <= 18 px: the verdict stays the loudest type
    const B = MS.l1 && MS.l1.placed && MS.l1.placed.B, c = zf < MIN_Z && B ? { x: B.cx, y: B.cy } : { x: (bb.x1 + bb.x2) / 2, y: (bb.y1 + bb.y2) / 2 };
    cam({ zoom: z, pan: { x: w / 2 - c.x * z, y: h / 2 - c.y * z } });
  } else {
    // L2 / L3: every visible element of the level (circles, labels, badges) inside the frame, with room to breathe
    const own = MS.d && MS.lay[MS.d] && MS.lay[MS.d].own, eles = (own ? own.filter(e => e.inside()) : dm.elements()).filter(e => e.visible() && !e.hasClass('own'));
    const bb = eles.boundingBox({ includeLabels: true, includeOverlays: false, includeUnderlays: false }), p2 = MS.level === 'module' ? 18 : pad;
    const zf = Math.min((w - 2 * p2) / Math.max(bb.w, 1), (h - 2 * p2) / Math.max(bb.h, 1));
    const z = clamp(zf, MS.level === 'module' ? Math.min(MIN_Z, zf) : MIN_Z, 1.6);   // the mini map beside the file list: fit wins over label size
    const vp = { zoom: z, pan: { x: w / 2 - (bb.x1 + bb.x2) / 2 * z, y: h / 2 - (bb.y1 + bb.y2) / 2 * z } };
    cam(vp, MS.diveFrom ? MS.diveFrom(vp) : null); MS.diveFrom = null;
  }
  MS.fitZ = MS.camEnd ? MS.camTo.zoom : dm.zoom();
  dm.nodes('.sub, .ext, .more, .balloon').toggleClass('mz', MS.level === 'module');   // mini map: labels stay drawn when it is fitted small
}
// the container changed size (window, layout, a note above the map): new label bounds at L1, then fit again
function onResize() {
  if (!dm) return;
  dm.resize();
  const w = dm.width(), h = dm.height(), was = MS.sz || [0, 0]; MS.sz = [w, h];   // cy's width() reads the container live: compare with the last fitted size
  if (!w || !h) return;
  if (MS.level === 'top' && MS.l1 && MS.l1.placed && l1Bounds().key !== MS.l1.placed.key) { placeTop(); if (MS.focus) applyFocus(); }
  if (w !== was[0] || h !== was[1] || MS.level === 'top') fitLevel();
}

/* ---------- L2: district (small metro of sub-folders) or directory (catch-all grid) */
function districtModel(d) {
  const x = DOM[d], other = isCatchAll(d), mem = [];
  if (other) x.modules.forEach(m => { const rows = subRows(d, m); mem.push({ key: m + '::*', mod: m, raw: base(m) || m, loc: modLoc(d, m), n_files: rows.reduce((a, r) => a + r.n_files, 0), rows }); });
  else x.modules.forEach(m => { const rows = subRows(d, m), cl = cleanSubs(rows.map(r => r.name)); rows.forEach((r, i) => mem.push({ key: m + '::' + r.name, mod: m, raw: cl[i], loc: r.loc, n_files: r.n_files, rows: [r] })); });
  const cnt = {}; mem.forEach(u => { cnt[u.raw] = (cnt[u.raw] || 0) + 1; });
  mem.forEach(u => { u.label = cnt[u.raw] > 1 ? `${u.raw} · ${sideOf(u.mod)}` : u.raw; });
  const seen = {}; mem.forEach(u => { if (seen[u.label]) u.label = `${u.label} (${base(u.mod)})`; seen[u.label] = 1; });
  const has = new Set(mem.map(u => u.key)), keyOf = k => other ? k.split('::')[0] + '::*' : k;
  const w = new Map(); let inner = 0;
  for (const [a, b, n] of x.edges || []) { const A = keyOf(a), B = keyOf(b); if (A === B || !has.has(A) || !has.has(B)) continue; const k = A + '\u0000' + B; w.set(k, (w.get(k) || 0) + n); inner += n; }
  const ext = new Map(); let out = 0;
  for (const [a, t, n] of x.ext || []) { const A = keyOf(a); if (!has.has(A) || !DOM[t] || t === d) continue; out += n;
    const e = ext.get(t) || { t, n: 0, src: new Map() }; e.n += n; e.src.set(A, (e.src.get(A) || 0) + n); ext.set(t, e); }
  const exits = [...ext.values()].sort((p, q) => q.n - p.n || (p.t < q.t ? -1 : 1));
  exits.forEach(e => { e.from = [...e.src].sort((p, q) => q[1] - p[1] || (p[0] < q[0] ? -1 : 1))[0][0]; });
  mem.forEach(u => { u.exits = exits.map(e => [e.t, e.src.get(u.key) || 0]).filter(v => v[1] > 0).sort((p, q) => q[1] - p[1]); });
  return { d, other, mem, w, exits, inner, out, kind: inner < 0.1 * out ? 'directory' : 'district' };
}
// L2 speaks L1's language: the module's members as circles in its own cluster hue (size ~ lines), the heaviest (lines +
// imports from its siblings) in the centre, the rest on one or two rings around it (deterministic: sorted, evenly spaced);
// pale straight lines for the imports between them; the modules it talks to as a quiet outer ring of small grey circles,
// each with one thin line from the member that imports it most. Directory (members barely import each other): the same
// circles in a tidy grid, largest first. Labels are never wrapped: a name that finds no room is shortened with an ellipsis.
const BAND_MAX = 12, EXIT_MAX = 6;   // circles drawn; the list beside the map has all of them
function ellip(t, px, size = ST_FONT) {
  if (textW(t, size) <= px) return t;
  let k = t.length; while (k > 3 && textW(t.slice(0, k) + '…', size) > px) k--;
  const s = t.slice(0, k).replace(/[\s·:,/(-]+$/, '');
  return (s || t.slice(0, Math.max(1, k))) + '…';   // never just the ellipsis
}
const textVariants = (t, size) => [...new Set([t, ellip(t, 150, size), ellip(t, 110, size), ellip(t, 84, size), ellip(t, 60, size)])];
function layoutRadial(M, cx, cy, AX, AY) {
  const mem = M.mem, n = mem.length, maxLoc = Math.max(1, ...mem.map(u => u.loc)), pos = {}, ang = {}, rad = {}, wi = {};
  mem.forEach(u => { rad[u.key] = +clamp(7 + 21 * Math.sqrt(u.loc / maxLoc), 7, 28).toFixed(1); wi[u.key] = 0; });
  M.w.forEach((c, k) => { const b = k.split('\u0000')[1]; if (b in wi) wi[b] += c; });
  const maxWi = Math.max(1, ...Object.values(wi)), wt = u => u.loc / maxLoc + wi[u.key] / maxWi;
  const byW = mem.slice().sort((a, b) => wt(b) - wt(a) || (a.key < b.key ? -1 : 1));
  let core = null, outer = 1.12;
  if (M.kind === 'directory') {
    const o = mem.slice().sort((a, b) => b.loc - a.loc || (a.key < b.key ? -1 : 1));
    const cols = clamp(Math.round(Math.sqrt(n * AX / AY)), 1, n), rows = Math.ceil(n / cols);
    const gx = Math.min(170, 1.25 * AX / cols), gy = Math.min(95, 1.15 * AY / rows);
    o.forEach((u, i) => { const r = Math.floor(i / cols), c = i % cols, inRow = Math.min(cols, n - r * cols);
      pos[u.key] = [cx + (c - (inRow - 1) / 2) * gx, cy + (r - (rows - 1) / 2) * gy]; ang[u.key] = Math.atan2(pos[u.key][1] - cy, (pos[u.key][0] - cx) * AY / AX); });
    outer = 1.08;
  } else {
    const [c0, ...rest] = byW; core = c0.key; pos[c0.key] = [cx, cy]; ang[c0.key] = null;
    const r1 = rest.slice(0, rest.length <= 7 ? 7 : 6), r2 = rest.slice(r1.length);
    const ring = (list, f, off) => list.forEach((u, i) => { const a = -Math.PI / 2 + off + 2 * Math.PI * i / list.length; ang[u.key] = a;
      pos[u.key] = [+(cx + f * AX * Math.cos(a)).toFixed(1), +(cy + f * AY * Math.sin(a)).toFixed(1)]; });
    ring(r1, r2.length ? 0.5 : 0.6, r1.length % 2 ? 0 : Math.PI / r1.length);   // spread: the centre label needs room
    ring(r2, 0.9, Math.PI / Math.max(1, r2.length) + 0.3);
  }
  // the outer ring: free slots, each neighbour in the slot nearest to the member that imports it most (largest first)
  const drawn = new Set(mem.map(u => u.key)), shown = M.exits.slice(0, EXIT_MAX), more = M.exits.length - shown.length;
  const K = Math.max(12, 2 * (shown.length + 1)), free = Array.from({ length: K }, (_, i) => -Math.PI / 2 + 2 * Math.PI * i / K), maxN = Math.max(1, ...shown.map(e => e.n));
  const near = a => { let bi = 0; free.forEach((s, i) => { const d0 = Math.abs(Math.atan2(Math.sin(s - a), Math.cos(s - a))), d1 = Math.abs(Math.atan2(Math.sin(free[bi] - a), Math.cos(free[bi] - a))); if (d0 < d1 - 1e-9) bi = i; }); return free.splice(bi, 1)[0]; };
  const exits = [];
  shown.forEach((e, i) => {
    const src = [...e.src].filter(([k]) => drawn.has(k)).sort((p, q) => q[1] - p[1] || (p[0] < q[0] ? -1 : 1))[0], from = src ? src[0] : null;
    const want = from && ang[from] != null ? ang[from] : -Math.PI / 2 + 2 * Math.PI * (i + 0.5) / Math.max(1, shown.length), a = near(want);
    exits.push({ e, from, a, r: +(5 + 4 * Math.sqrt(e.n / maxN)).toFixed(1), x: +(cx + outer * AX * Math.cos(a)).toFixed(1), y: +(cy + outer * AY * Math.sin(a)).toFixed(1) });
  });
  if (more > 0) { const a = near(Math.PI / 4); exits.push({ e: { t: null, more }, from: null, a, r: 5, x: +(cx + outer * AX * Math.cos(a)).toFixed(1), y: +(cy + outer * AY * Math.sin(a)).toFixed(1) }); }
  return { pos, ang, rad, core, exits, cx, cy };
}
// L2 replaces the network on the canvas (the L1 elements are hidden, l1Reset draws them again on the way up)
function l2Build(d) {
  const M = districtModel(d), s = (METRO.stations || {})[d] || { x: 0, y: 0 }, T = dm.getElementById('d:' + d);
  const fc = (T.length && T.data('fc')) || lineColor(s.color || 0), lc = lineTint(s.color || 0);
  let capped = 0;
  if (M.mem.length > BAND_MAX) { capped = M.mem.length - BAND_MAX; M.mem = M.mem.slice().sort((a, b) => b.loc - a.loc || (a.key < b.key ? -1 : 1)).slice(0, BAND_MAX); }
  const W = (dm.width() || 560) / MIN_Z, H = (dm.height() || 420) / MIN_Z;
  const AX = Math.max(170, (W / 2 - 120) / 1.12), AY = Math.max(120, (H / 2 - 40) / 1.12);   // outer ring at 1.12 stays on the canvas
  const L = layoutRadial(M, s.x, s.y, AX, AY), mem = M.mem, els = [], P = 'd:' + d;
  mem.slice().sort((a, b) => L.pos[a.key][0] - L.pos[b.key][0] || L.pos[a.key][1] - L.pos[b.key][1] || (a.key < b.key ? -1 : 1)).forEach(u => els.push({ group: 'nodes',
    data: { id: 's:' + u.key, key: u.key, home: P, label: u.label || base(u.mod) || u.key, label0: u.label || base(u.mod) || u.key, sw: 2 * L.rad[u.key], sh: 2 * L.rad[u.key], loc: u.loc, fc, ang: L.ang[u.key] },
    position: { x: L.pos[u.key][0], y: L.pos[u.key][1] }, classes: 'sub' + (u.key === L.core ? ' core' : '') }));
  // internal imports, both directions on one line; only the heaviest (2 per member) so the picture stays calm
  const pairs = new Map();
  M.w.forEach((c, k) => { const [a, b] = k.split('\u0000'); if (!L.pos[a] || !L.pos[b]) return; const kk = a < b ? a + '\u0000' + b : b + '\u0000' + a; pairs.set(kk, (pairs.get(kk) || 0) + c); });
  [...pairs].sort((p, q) => q[1] - p[1] || (p[0] < q[0] ? -1 : 1)).slice(0, Math.max(8, Math.round(1.5 * mem.length))).forEach(([k, n]) => {
    const [a, b] = k.split('\u0000');
    els.push({ group: 'edges', data: { id: 'se:' + k, source: 's:' + a, target: 's:' + b, w: n, lw: +clamp(Math.sqrt(n) * 0.55, 1, 7).toFixed(1), lc, n: fmt(n), xn: '×' + fmt(n) }, classes: 'sline xn' });
  });
  L.exits.forEach(x => {
    const id = x.e.t ? 'x:' + x.e.t : 'x:+more';
    els.push({ group: 'nodes', data: { id, dom: x.e.t, label: x.e.t ? exitName(x.e.t) : `+${x.e.more} more`, sw: 2 * x.r, n: x.e.n || 0, home: P, ang: x.a },
      position: { x: x.x, y: x.y }, classes: x.e.t ? 'ext' : 'more' });
    if (x.from) els.push({ group: 'edges', data: { id: 'xe:' + x.e.t, source: 's:' + x.from, target: id, w: x.e.n, home: P, lw: 1, lc: D4_CROSS }, classes: 'xline' });
  });
  return { M, L, els, capped, placed: null, lc };
}
// Cytoscape keeps the data and position objects it is given: always add copies, so moving a node never edits the source
const copyEls = list => list.map(e => Object.assign({}, e, { data: Object.assign({}, e.data), position: e.position ? Object.assign({}, e.position) : undefined }));
// label sides: away from the centre first (the centre circle: below), never wrapped, shorter (ellipsis) before crossing anything
function sideOrder(a) {
  if (a == null) return ['b', 't', 'r', 'l'];
  const c = Math.cos(a), s = Math.sin(a);
  return c > 0.6 ? ['r', 'b', 't', 'l'] : c < -0.6 ? ['l', 'b', 't', 'r'] : s > 0 ? ['b', 'r', 'l', 't'] : ['t', 'r', 'l', 'b'];
}
function renderDistrict(d) {
  const lay = MS.lay[d] || (MS.lay[d] = l2Build(d)), P = 'd:' + d;
  dm.batch(() => { dm.elements().addClass('l2off'); dm.add(copyEls(lay.els)); });
  const subs = dm.nodes('.sub'), exits = dm.nodes('.ext, .more');
  const baseOf = n => n.classes().filter(c => !/^lab-/.test(c)).join(' ');
  if (!lay.placed) {
    const bodies = subs.union(exits).map(n => [n.id(), n.boundingBox(BBOX)]);
    const polys = dm.edges('.sline, .xline').map(e => [e.source().id(), e.target().id(), [[e.source().position('x'), e.source().position('y')], [e.target().position('x'), e.target().position('y')]]]);
    const items = subs.union(exits).sort((a, b) => (b.hasClass('sub') - a.hasClass('sub')) || (b.data('sw') - a.data('sw')) || (a.id() < b.id() ? -1 : 1))
      .map(n => ({ n, base: baseOf(n), cands: labelCands(textVariants(n.data('label'), n.hasClass('sub') ? ST_FONT : 13), sideOrder(n.data('ang')), []) }));
    const labels = placeLabels(items, bodies, polys, null);
    const groups = [];
    fixList().forEach((i, k) => { const f = F[i]; if (!f || f.dom !== d) return; const key = memberOf(d, (f.evidence[0] || {}).file), n = key && dm.getElementById('s:' + key);
      if (!n || !n.length) return; let g = groups.find(x => x.id === n.id()); if (!g) { g = { id: n.id(), body: n.boundingBox(BBOX), items: [] }; groups.push(g); } g.items.push({ k, i, fid: f.id, key }); });
    const badges = placeBadges(groups, labels.map(l => l.box), bodies, null).map(b => ({ group: 'nodes', data: { id: 'fs:' + b.k, label: String(b.k + 1), fi: b.i, fid: b.fid, home: 's:' + b.key },
      position: { x: b.x, y: b.y }, classes: 'balloon', grabbable: false }));
    lay.placed = { labels, badges };
  } else dm.batch(() => { lay.placed.labels.forEach(l => { const n = dm.getElementById(l.id); n.data('label', l.text); n.classes(l.base + ' lab-' + l.pos); }); });
  dm.add(copyEls(lay.placed.badges));
  lay.own = dm.elements().not('.l2off');
  return lay;
}
// back to the network exactly as it was drawn: fresh copies of the L1 elements, the placed labels and badges
function l1Reset() {
  dm.batch(() => {
    dm.elements().remove(); dm.add(copyEls(MS.l1.els));
    if (MS.l1.placed) { MS.l1.placed.labels.forEach(l => { const n = dm.getElementById(l.id), la = dm.getElementById('la:' + n.data('name')); n.data({ mx: l.mx, my: l.my, label: l.label }); n.classes(l.cls);
      if (l.nolead) dm.remove(la.connectedEdges().union(la)); else if (l.la && la.length) la.position(l.la); }); dm.add(copyEls(MS.l1.placed.badges)); }
  });
}

/* ---------- levels */
function open(d, opts = {}) {
  if (!DOM[d]) return;
  if (S.view !== 'overview') setView('overview');
  if (later(() => open(d, opts))) return;
  if (MS.level !== 'top' && MS.d === d) { if (MS.level === 'module') up(); return; }
  const user = !opts.api && !opts.fromHash, st0 = dm.getElementById('d:' + d), p0 = MS.level === 'top' && st0.length ? st0.renderedPosition() : null;
  if (MS.level === 'top') MS.vp = { zoom: dm.zoom(), pan: Object.assign({}, dm.pan()) };
  else l1Reset();
  // the district opens out of its station: the camera starts small on the station where it was drawn and glides to the district's fit
  if (user) { MS.glide = GLIDE.level; const s = (METRO.stations || {})[d] || { x: 0, y: 0 };
    MS.diveFrom = vp => { const z = vp.zoom * 0.42, at = p0 || { x: dm.width() / 2, y: dm.height() / 2 }; return { zoom: z, pan: { x: at.x - s.x * z, y: at.y - s.y * z } }; }; }                                                  // another district was open: the network as drawn first
  unhover(); hideTip();
  MS.d = d; MS.sub = null; MS.focus = null; PIN = null; MS.from = 'd:' + d; MS.pre = null;
  setLevel('domain');
  renderDistrict(d); syncBreaks(); fitLevel();
  crumbs(); legend(); controls(); groupKey(); sideDistrict(d, !opts.api); markReady();
  if (!opts.fromHash) pushHash('d=' + encodeURIComponent(d));
}
// calls that arrive before the network is drawn (hash routes, a trace at load) run once it is, in their order
function later(fn) {
  ensureDomainMap(); if (!dm) return true;
  if (MS.l1) return false;
  if (faceReady) { renderTop(true); return false; }
  faceP.then(() => { if (!MS.l1) renderTop(true); fn(); }); return true;
}
// user input runs level changes through Motion.morph when motion is there (fade + grow; never the camera)
function anim(fn, kind) {
  if (typeof Motion === 'object' && Motion && typeof Motion.morph === 'function') { try { return Motion.morph(fn, kind); } catch (e) { /* motion is optional */ } }
  return fn();
}
function openSub(key, opts = {}) {
  if (later(() => openSub(key, opts))) return;
  const d = MS.d || domOfKey(key); if (!d || !DOM[d]) return;
  if (MS.level === 'top' || MS.d !== d) open(d, { fromHash: true, api: opts.api });
  const n = dm.getElementById('s:' + key); if (!n.length) return;
  MS.level = 'module'; MS.sub = key; MS.from = 's:' + key;
  setLevel('module');
  unhover(); hideTip();
  dm.batch(() => { dm.nodes('.sel').removeClass('sel'); n.addClass('sel'); });
  crumbs(); controls(); sidePlan(d, key, opts.file, !opts.api);
  // the file list opens beside the map (it shrinks): glide to the fit once the layout settled, so the target uses the new size
  const go = () => { if (!dm || MS.level !== 'module') return; dm.resize(); if (!opts.api) MS.glide = GLIDE.plan; fitLevel(); MS.glide = 0; };
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(() => requestAnimationFrame(go)); else go();
  if (!opts.fromHash) pushHash('d=' + encodeURIComponent(d) + '&s=' + encodeURIComponent(key));
}
const domOfKey = key => DNAMES.find(d => DOM[d].modules.includes(key.split('::')[0]) && (isCatchAll(d) ? key.endsWith('::*') : (((DOM[d].sub_names || {})[key.split('::')[0]] || []).includes(key.split('::').slice(1).join('::')))));
function up(glide) {
  if (!dm) return;
  if (MS.level === 'module') { const from = MS.from; MS.level = 'domain'; MS.sub = null; setLevel('domain'); dm.nodes('.sel').removeClass('sel'); clearFocusClasses(); MS.focus = null;
    crumbs(); controls(); sideDistrict(MS.d); replaceHash('d=' + encodeURIComponent(MS.d)); returnFocus(from); return; }
  if (MS.level === 'domain') { const from = 'd:' + MS.d; hideTip(); if (glide) pullBack(MS.d); renderTop(); replaceHash(''); returnFocus(from); return; }
  if (MS.focus || PIN) { const from = PIN ? 'd:' + PIN : null; clear(); returnFocus(from); return; }
  closeEdge();
}
// an open edge card: Esc, its × or a click on empty map closes it and unpicks the line
// going up: the network starts zoomed in on the station we leave and pulls back to the viewport it had
function pullBack(d) {
  const s = (METRO.stations || {})[d]; if (!s) return;
  MS.glide = GLIDE.up; MS.upFrom = vp => { const z = Math.min(dm.maxZoom(), vp.zoom * 2.1), at = { x: s.x * vp.zoom + vp.pan.x, y: s.y * vp.zoom + vp.pan.y };
    return { zoom: z, pan: { x: at.x - s.x * z, y: at.y - s.y * z } }; };
}
function closeEdge() { if (!dm || !dm.edges('.picked').length) return false; dm.edges('.picked').removeClass('picked'); if (MS.level === 'top') sideDrop(); return true; }
function fit() { if (dm) { dm.resize(); fitLevel(); } }
function zoomBy(f) { if (!dm) return; const c = { x: dm.width() / 2, y: dm.height() / 2 }; dm.zoom({ level: clamp(dm.zoom() * f, dm.minZoom(), dm.maxZoom()), renderedPosition: c }); }
/* ---------- focus mode (Fix-first trace) */
function clearFocusClasses() { if (dm) dm.elements().removeClass('dim hl nb lit cnt nolab'); }
// trace counts on the lit lines: heaviest first, a count that would sit on a lit station, its label or another count is
// left off (the edge card and the tooltip keep it)
function declutterCounts() {
  const lab = dm.edges('.lit').filter(e => e.visible() && !e.hasClass('rb') && (e.hasClass('cnt') || e.hasClass('xn')));
  if (!lab.length) return;
  const on = dm.nodes('.hl, .nb').filter(n => n.visible() && !n.hasClass('open'));
  const taken = on.map(n => n.boundingBox(BBOX)).concat(on.filter(n => n.data('label')).map(n => n.boundingBox(LBOX)));
  dm.batch(() => lab.sort((a, b) => (b.data('w') || 0) - (a.data('w') || 0) || (a.id() < b.id() ? -1 : 1)).forEach(e => {
    const b = e.boundingBox(LBOX);
    if (!(b.w > 0) || taken.some(x => boxHit(b, x, 6))) e.removeClass('cnt').addClass('nolab'); else taken.push(b);
  }));
}
function applyFocus() {
  const fid = MS.focus, i = FBYID.get(fid), f = F[i]; if (!f || !dm) return;
  syncBreaks();
  const T = dm.getElementById('d:' + f.dom); if (!T.length) return;
  let core = T;
  if (MS.level !== 'top') { const key = memberOf(f.dom, (f.evidence[0] || {}).file), n = key ? dm.getElementById('s:' + key) : dm.collection(); if (n.length) core = core.union(n); }
  dm.batch(() => {
    clearFocusClasses();
    const edges = (MS.level === 'top' ? T : core.not(T)).connectedEdges().filter(e => e.visible());
    const nbs = edges.connectedNodes();
    dm.elements().not('.spoke').addClass('dim');
    if (MS.level !== 'top') T.removeClass('dim');
    core.removeClass('dim').addClass('hl');
    nbs.removeClass('dim').addClass('nb');
    edges.removeClass('dim').addClass('lit');
    top3(edges.filter(e => !e.hasClass('rb') && (e.data('first') !== false))).addClass('cnt');
    dm.nodes('.balloon').filter(b => b.data('fid') === fid).removeClass('dim').addClass('hl');
  });
  declutterCounts();
}
function light(fid) {
  const i = FBYID.get(fid), f = F[i]; if (!f) return;
  if (S.view !== 'overview') setView('overview');
  if (later(() => light(fid))) return;
  const d = f.dom && DOM[f.dom] ? f.dom : null;
  hideTip(); unhover();
  if (!d) { clear(); return; }
  if (MS.level !== 'top' && MS.d !== d) renderTop(true);
  MS.focus = fid; PIN = d;
  // a finding inside the catch-all bucket ("25 smaller modules"): the network stays (focus dims, never hides), the bucket names the real module
  const ev0 = (f.evidence[0] || {}).file, bn = dm.getElementById('d:' + d);
  dm.nodes('.bucket').forEach(n => { if (n.data('label0') != null) { n.data('label', n.data('label0')); n.removeData('label0'); } });
  if (bn.hasClass('bucket') && ev0 && MS.level === 'top') { const key = memberOf(d, ev0); if (key) { bn.data('label0', bn.data('label')); bn.data('label', `${bn.data('label')}\n› ${memberLabel(d, key)}`); } }
  else if (MS.level === 'module') { const key = memberOf(d, ev0); if (key && key !== MS.sub) openSub(key, { fromHash: true, api: true, file: ev0 }); else if (key) markFile(ev0); }
  MS.glide = GLIDE.trace; applyFocus(); crumbs(); controls(); fitLevel(); MS.glide = 0;
  replaceHash('f=' + encodeURIComponent(fid));
}
function clear() {
  if (dm) dm.nodes('.bucket').forEach(n => { if (n.data('label0') != null) { n.data('label', n.data('label0')); n.removeData('label0'); } });
  MS.focus = null; PIN = null; clearFocusClasses(); syncBreaks(); crumbs(); controls(); fitLevel();
  if (MS.level === 'top' && /^#f=/.test(location.hash)) replaceHash('');
}
// hovering a Fix-first row previews its station (a ring, nothing fades)
function preview(d) { MS.pre = d || null; if (!dm) return; dm.nodes('.pre').removeClass('pre'); if (d && !MS.focus) dm.getElementById('d:' + d).filter('.dom').addClass('pre'); }

/* ---------- hover / keyboard focus: counts, sizes and spokes appear only here (progressive disclosure) */
const top3 = es => es.sort((a, b) => (b.data('w') || 0) - (a.data('w') || 0)).slice(0, 3);
function hover(n, on) {
  if (!dm) return;
  unhover();
  if (!on || !n || !n.length) return;
  MS.hover = n.id(); n.addClass('hov');
  if (n.hasClass('sub') && !MS.focus) ownLinks(n);
  MS.hovE = top3(n.connectedEdges().filter(e => e.visible() && !e.hasClass('rb') && !e.hasClass('lead') && !e.hasClass('own'))).filter(e => !e.hasClass('cnt')).addClass('cnt');
  { const on = n.connectedEdges().connectedNodes().filter(x => x.visible()), taken = on.map(x => x.boundingBox(BBOX)).concat(on.filter(x => x.data('label')).map(x => x.boundingBox(LBOX)));
    MS.hovE.sort((a, b) => (b.data('w') || 0) - (a.data('w') || 0)).forEach(e => { const b = e.boundingBox(LBOX); if (!(b.w > 0) || taken.some(x => boxHit(b, x, 4))) e.removeClass('cnt'); else taken.push(b); }); }
  if (!MS.focus && ((n.hasClass('dom') && MS.level === 'top') || (n.hasClass('sub') && MS.level === 'domain'))) {   // its drawn lines and neighbours stay, everything else fades
    const es = n.connectedEdges().filter(e => e.visible() && !e.hasClass('lead')), keep = es.connectedNodes().union(n);
    const own = keep.union(es).union(dm.nodes('.lanchor, .balloon').filter(x => keep.contains(dm.getElementById(x.data('home')))));
    dm.batch(() => { dm.elements().not(own).not(dm.edges('.lead').filter(e => keep.contains(e.source()))).addClass('hfade'); es.addClass('hlit'); });
  }
  showTip(n);
}
// L2: the hovered member's own imports as temporary thin lines (with the count), to the siblings and the drawn neighbours it imports
function ownLinks(n) {
  const lay = MS.d && MS.lay[MS.d], key = n.data('key'), u = lay && lay.M.mem.find(x => x.key === key); if (!u) return;
  const els = [];
  lay.M.w.forEach((c, k) => { const [a, b] = k.split('\u0000'); if (a !== key || !c || !dm.getElementById('s:' + b).visible()) return;
    els.push({ group: 'edges', data: { id: 'ow:s:' + b, source: n.id(), target: 's:' + b, lw: +clamp(Math.sqrt(c) * 0.4, 1, 3).toFixed(1), lc: lay.lc || D4_CROSS, n: fmt(c) }, classes: 'own' }); });
  u.exits.forEach(([t, c]) => { if (!dm.getElementById('x:' + t).visible()) return;
    els.push({ group: 'edges', data: { id: 'ow:x:' + t, source: n.id(), target: 'x:' + t, lw: 1, lc: D4_CROSS, n: fmt(c) }, classes: 'own' }); });
  if (els.length) dm.add(els);
}
function unhover() { if (!dm) return; dm.edges('.own').remove(); dm.elements('.hfade, .hlit').removeClass('hfade hlit'); dm.nodes('.hov').removeClass('hov'); if (MS.hovE) MS.hovE.filter(e => e.inside() && !e.hasClass('lit')).removeClass('cnt'); MS.hovE = null; MS.hover = null; }
function tipEl() { let t = $('tip'); if (!t) { t = el('div', 'tip', null, { id: 'tip' }); t.hidden = true; document.body.append(t); } return t; }
function hideTip() { const t = $('tip'); if (t) t.hidden = true; }
// the station tooltip never outlives the pointer leaving the map (a click on a file row, card or tab hides it)
if (typeof document !== 'undefined') document.addEventListener('pointerdown', e => { if (!(e.target.closest && e.target.closest('#dmap'))) hideTip(); }, true);
/* one-line purpose per station from the module passports (judge.json module_passports: a quote from the repo's own
   docs/manifest, LLM text only quote-locked); several passports on one station -> the largest one's */
let PURPOSE = null;
const puKey = k => { const rn = String(((D.judge || {}).repo) || '').toLowerCase().split(/[\/ ]/).pop();
  let t = String(k).toLowerCase().replace(/\/+$/, '').split('/').pop(); if (rn && t.startsWith(rn + '-')) t = t.slice(rn.length + 1); return t; };
function purposeOf(d) {
  if (!PURPOSE) { PURPOSE = {}; const it = (((D.judge || {}).module_passports || {}).items) || [];
    it.forEach(i => { if (!i.purpose) return; const sz = (i.size || {}).loc || 0, v = { t: String(i.purpose).replace(/\*\*/g, '').replace(/\s+/g, ' ').trim(), sz, q: i.quote, basis: i.basis };
      [i.map_module, i.module].filter(Boolean).forEach(k => [k, 'k:' + puKey(k)].forEach(kk => { const o = PURPOSE[kk]; if (!o || sz > o.sz) PURPOSE[kk] = v; })); }); }
  const ks = [d, ...((DOM[d] || {}).modules || [])], c = [...ks.map(k => PURPOSE[k]), ...ks.map(k => PURPOSE['k:' + puKey(String(k).split(' · ')[0])])].filter(Boolean);
  return c[0] || null;   // exact key first, then the folder name
}
const shortPurpose = (t, n = 110) => t.length > n ? t.slice(0, t.lastIndexOf(' ', n - 1) > 40 ? t.lastIndexOf(' ', n - 1) : n - 1) + '…' : t;
function showTip(n) {
  const t = tipEl(); let head = '', sub = '';
  if (n.hasClass('dom')) { const d = n.data('name'), x = DOM[d]; head = dispName(d);
    sub = `${fmtK(x.loc)} lines · ${fmt(x.n_files)} files · ${plural(x.n_issues, 'issue')} · imports ${fmt(n.data('iout'))} out, ${fmt(n.data('iin'))} in`;
    const pu = purposeOf(d); if (pu) sub = [shortPurpose(pu.t), sub]; }
  else if (n.hasClass('sub')) { const u = memberByKey(n.data('key')); if (!u) return; head = u.label; sub = `${fmtK(u.loc)} lines · ${plural(u.n_files, 'file')}${u.exits && u.exits.length ? ' · most imports to ' + dispName(u.exits[0][0]) : ''}`;
    const hid = (u.exits || []).filter(([t]) => !dm.getElementById('x:' + t).length).length; if (hid) sub += ` · also imports ${plural(hid, 'more module')}`; }
  else if (n.hasClass('ext')) { head = dispName(n.data('dom')); sub = `${fmt(n.data('n'))} imports from ${dispName(MS.d)} · click to open`; }
  else return;
  t.replaceChildren(el('b', null, head), ...(Array.isArray(sub) ? [el('span', 'tip-pu', sub[0]), el('span', null, sub[1])] : [el('span', null, sub)])); t.hidden = false;
  const r = dm.container().getBoundingClientRect(), p = n.renderedPosition(), tw = t.offsetWidth || 200, th = t.offsetHeight || 40, rr = n.renderedWidth() / 2 + 8;
  // the corner that covers the fewest other station labels / bodies (a tooltip must never hide a member's name)
  const boxes = dm.nodes('.sub, .ext, .more, .dom').filter(x => x.visible() && !x.same(n)).map(x => x.renderedBoundingBox({ includeLabels: true, includeOverlays: false, includeUnderlays: false }));
  const cands = [[rr, rr], [rr, -rr - th], [-rr - tw, rr], [-rr - tw, -rr - th]].map(([dx, dy]) => ({ x: p.x + dx, y: p.y + dy }));
  const cost = c => boxes.filter(b => b.x1 < c.x + tw && b.x2 > c.x && b.y1 < c.y + th && b.y2 > c.y).length + (c.x < 0 || c.y < 0 || c.x + tw > r.width || c.y + th > r.height ? 0.5 : 0);
  const best = cands.reduce((a, c) => (cost(c) < cost(a) ? c : a), cands[0]);
  t.style.left = Math.round(r.left + best.x) + 'px'; t.style.top = Math.round(r.top + best.y) + 'px';
}
const memberByKey = key => { const lay = MS.d && MS.lay[MS.d]; return lay ? lay.M.mem.find(u => u.key === key) : null; };

/* ---------- gestures: ctrl-wheel / pinch zoom, past a threshold it opens or goes up (hysteresis); plain wheel: nothing */
function onWheel(e) {
  if (!dm || !(e.ctrlKey || e.metaKey)) return;
  e.preventDefault();
  if (typeof Motion === 'object' && Motion && typeof Motion.stop === 'function') try { Motion.stop(); } catch (x) { /* optional */ }
  const r = dm.container().getBoundingClientRect(), p = { x: e.clientX - r.left, y: e.clientY - r.top };
  const z = clamp(dm.zoom() * Math.exp(-e.deltaY * 0.01), dm.minZoom(), dm.maxZoom());
  dm.zoom({ level: z, renderedPosition: p });
  const now = performance.now(); if (now < MS.lock) return;
  if (MS.level === 'top' && z > MS.fitZ * 2.2) {
    const near = dm.nodes('.dom').map(n => [n, Math.hypot(n.renderedPosition('x') - p.x, n.renderedPosition('y') - p.y)]).sort((a, b) => a[1] - b[1])[0];
    if (near && near[1] < 120) { MS.lock = now + 500; open(near[0].data('name')); }
  } else if (MS.level !== 'top' && z < MS.fitZ * 0.55) { MS.lock = now + 500; if (MS.level === 'module') up(); up(); }
}

/* ---------- hash routing (browser Back goes up one level) */
function pushHash(h) { const u = h ? '#' + h : location.pathname + location.search; if (location.hash !== (h ? '#' + h : '')) history.pushState(null, '', u); }
function replaceHash(h) { history.replaceState(null, '', h ? '#' + h : location.pathname + location.search); }
function route(hash) {
  const raw = String(hash == null ? location.hash : hash).replace(/^#/, '');
  if (!faceReady && (!raw || /^[df]=/.test(raw))) { if (S.view !== 'overview') setView('overview'); faceP.then(() => route(raw)); return true; }
  if (!raw) { if (S.view !== 'overview') setView('overview'); ensureDomainMap(); if (dm && MS.level !== 'top') renderTop(); return true; }
  if (raw.startsWith('d=')) {
    const q = new URLSearchParams(raw), d = q.get('d'), s = q.get('s');
    if (!DOM[d]) return false;
    if (S.view !== 'overview') setView('overview');
    ensureDomainMap();
    if (MS.level === 'top' || MS.d !== d) open(d, { fromHash: true });
    if (s) { if (MS.sub !== s) openSub(s, { fromHash: true }); } else if (MS.level === 'module') up();
    return true;
  }
  if (raw.startsWith('f=')) {
    const fid = decodeURIComponent(raw.slice(2)); if (!FBYID.has(fid)) return false;
    if (typeof Fix === 'object' && Fix && typeof Fix.select === 'function') Fix.select(fid); else pinFix(FBYID.get(fid));
    return true;
  }
  return false;
}
// the app's router (shell.js / app.js routeHash, run on hashchange and at boot) keeps every view and #f=; the map takes
// #d=<dom>[&s=<station>] and the way back to the network (browser Back from a level to an empty hash)
if (typeof routeHash === 'function') {
  const appRoute = routeHash;
  routeHash = function () { const raw = location.hash.slice(1); if ((/^d=/.test(raw) || (!raw && dm && MS.level !== 'top')) && route(raw)) return; appRoute(); };
}

/* ---------- breadcrumb, legend, controls, side panel */
function crumbs() {
  const c = $('crumbs'); if (!c) return; c.replaceChildren();
  const add = (t, fn, cur, cls) => { const b = el(cur ? 'span' : 'button', (cur ? 'cur' : 'link') + (cls ? ' ' + cls : ''), t, cur ? { 'aria-current': 'location' } : { type: 'button' }); if (!cur) b.onclick = fn; c.append(b); return b; };
  const sep = () => c.append(typeof icon === 'function' ? icon('chev', 'sepc') : el('span', 'sepc', '›'));
  add('All modules', () => toTop(), MS.level === 'top' && !MS.focus);
  if (MS.level !== 'top') { sep(); add(crumbName(MS.d), () => up(), MS.level === 'domain'); }
  if (MS.level === 'module') { const u = memberByKey(MS.sub); sep(); add(u ? u.label : MS.sub, null, true); }
  if (MS.focus) {
    const f = F[FBYID.get(MS.focus)], e = f.evidence[0] || {}, key = memberOf(f.dom, e.file), k = fixRank(FBYID.get(MS.focus));
    c.append(el('span', 'route-h', k >= 0 ? `Fix first #${k + 1}:` : 'Finding:'));
    if (MS.level === 'top') { add(dispName(f.dom), () => open(f.dom), false, 'route'); }
    if (key) { sep(); add(memberLabel(f.dom, key), () => openSub(key, { file: e.file }), false, 'route'); }
    if (e.file) { sep(); add(base(e.file), () => { if (key) openSub(key, { file: e.file }); }, false, 'route'); }
  }
}
function memberLabel(d, key) { const lay = MS.lay[d]; const u = lay && lay.M.mem.find(x => x.key === key); if (u) return u.label; const [m, s] = key.split('::'); return s === '*' ? base(m) : cleanSubs([s])[0]; }
function legend() {
  const lg = $('dlegend'); if (!lg) return; lg.replaceChildren();
  const glyph = (cls, t) => { const s = el('span', 'lg'); s.append(el('i', 'lg-' + cls), el('span', null, t)); return s; };
  if (MS.level === 'top') {
    const st = METRO.stats || {};
    lg.append(el('span', 'lg-t', st.imports_total ? `Colour = import group; lines carry ${Math.round(100 * st.share_on_lines)}% of ${fmt(st.imports_total)} imports.` : 'No imports between these modules were resolved, so the map has no lines.'));
    lg.append(glyph('hub', 'centre hub'));
    const nrb = dm ? dm.edges('.rb').length : 0;
    if (nrb) { const b = el('button', 'lg lg-btn', null, { type: 'button', 'aria-pressed': MS.rbOn ? 'true' : 'false', id: 'rb-toggle' }); b.append(el('i', 'lg-rb'), el('span', null, `${typeof rbName === 'function' ? rbName() : 'Rule breaks'} (${fmt(nrb)})`)); if (typeof rbTip === 'function') b.title = rbTip();
      b.onclick = () => { MS.rbOn = !MS.rbOn; b.setAttribute('aria-pressed', MS.rbOn ? 'true' : 'false'); syncBreaks(); }; lg.append(b); }
  } else {
    const lay = MS.lay[MS.d];
    lg.append(el('span', 'lg-t', lay && lay.M.kind === 'directory' ? `Its parts barely import each other: ${plural(lay.M.mem.length + lay.capped, 'part')}, sized by lines; grey = modules they import. Esc goes back.` : 'Circles are its folders, sized by lines; lines are their imports; grey = modules it imports. Esc goes back.'));
  }
  lg.append(glyph('fix', 'Fix first'));
}
// the colour key: each import group named by its largest module (tooltip: the whole group); L1 only, in the header row
function groupKey() {
  const head = document.querySelector('#view-overview .map-h') || document.querySelector('.map-h'); if (!head || !dm) return;
  let k = $('dgroups'); if (!k) { k = el('div', 'mgrp', null, { id: 'dgroups', 'aria-label': 'Colour key: import groups' }); const ctl = $('map-ctl') || $('mctl'); ctl && ctl.parentElement === head ? head.insertBefore(k, ctl) : head.append(k); }
  k.replaceChildren(); k.hidden = MS.level !== 'top'; if (k.hidden) return;
  const G = new Map(), ST = METRO.stations || {};
  dm.nodes('.dom').filter(n => !n.hasClass('bucket')).forEach(n => { const c = (ST[n.data('name')] || {}).color; if (c == null || c < 0) return; if (!G.has(c)) G.set(c, []); G.get(c).push(n); });
  [...G.entries()].sort((a, b) => b[1].length - a[1].length || a[0] - b[0]).forEach(([c, ns]) => {
    ns.sort((a, b) => (b.data('loc') || 0) - (a.data('loc') || 0) || (a.id() < b.id() ? -1 : 1));
    const s = el('span', 'lg-grp'), sw = el('i', 'lg-sw'); sw.style.background = lineColor(c);
    const short = n => String(dispName(n.data('name'))).split(':')[0].trim();   // "nodes-base: Google" -> "nodes-base"
    s.append(sw, el('span', null, short(ns[0]) + (ns.length > 1 ? ` +${ns.length - 1}` : '')));
    s.title = `Import group: ${ns.map(n => dispName(n.data('name'))).join(', ')}`; k.append(s);
  });
}
function controls() {
  let box = $('map-ctl') || $('mctl');
  if (!box) { box = el('div', 'mctl', null, { id: 'mctl' }); (document.querySelector('.map-h') || $('dmap').parentElement).append(box); }
  if (!box.dataset.built) {
    box.dataset.built = '1'; box.classList.add('mctl'); box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'Map controls');
    const b = (id, t, lab, fn) => { const x = el('button', 'mbtn', t, { id, type: 'button', 'aria-label': lab, title: lab }); x.onclick = fn; box.append(x); return x; };
    b('map-up', '← All modules', 'Back to all modules', () => { const from = MS.d ? 'd:' + MS.d : PIN ? 'd:' + PIN : null; toTop(); returnFocus(from); });
    b('map-zin', '+', 'Zoom in', () => zoomBy(1.25)); b('map-zout', '−', 'Zoom out', () => zoomBy(0.8)); b('map-fit', 'Fit', 'Fit the map', () => fit());
  }
  $('map-up').hidden = MS.level === 'top' && !MS.focus;
}
// "All modules" / "← All modules": back to the network from any level, focus mode off
function toTop() { if (MS.level === 'top') clear(); else { if (MS.d) pullBack(MS.d); renderTop(); replaceHash(''); } }
// #insp belongs to the evidence card and the hero facts show while it is empty: the map writes its district and
// station-plan lists only into its own child #mside (first child), and removes it at the network level
function sideHost() { return document.querySelector('[data-map-side]') || $('insp') || null; }
function planHost() {
  const insp = sideHost();
  if (!insp) { let h = $('mplan'); if (!h) { h = el('aside', 'mplan', null, { id: 'mplan', 'aria-live': 'polite' }); $('dmap').after(h); } return h; }
  let m = $('mside');
  if (!m || m.parentElement !== insp) { if (m) m.remove(); m = el('div', 'mside', null, { id: 'mside' }); insp.prepend(m); }
  m.replaceChildren(); insp.scrollTop = 0; return m;
}
function sideDrop() {
  const m = $('mside'); if (m) m.remove(); const p = $('mplan'); if (p) p.replaceChildren();
  const insp = sideHost(); if (MS.parked && insp && !insp.querySelector('.ec')) insp.append(MS.parked); MS.parked = null;
}
// an evidence card in #insp wins while a trace or the API opens a level; a click by the user on the map parks it
// (taken out whole, put back when the map returns to the network) so the district or station plan can show
function sideOk(user) {
  const insp = sideHost(), ec = insp && insp.querySelector('.ec');
  if (!ec) return true;
  if (!user) return false;
  const top = ec.parentElement === insp ? ec : [...insp.children].find(c => c.contains(ec));
  MS.parked = top; top.remove(); return true;
}
// the keyboard way through the network: a visually hidden roving list next to the map; focus draws the ring on the node
function keyHost() {
  let k = $('mkeys');
  if (!k) { k = el('div', 'mkeys', null, { id: 'mkeys' }); $('dmap').after(k); }
  return k;
}
// a list of stations with a roving tabindex: arrows move, Enter opens, focus draws the ring on the node
function stationList(rows, onOpen, label) {
  const ul = el('ul', 'mlist', null, { 'aria-label': label || 'Stations on the map' });
  rows.forEach((r, k) => {
    const li = el('li'), b = el('button', null, null, { type: 'button', 'data-node': r.node, tabindex: k ? '-1' : '0' });
    b.append(el('span', 'mn', r.name)); (r.cols || []).forEach(c => b.append(el('span', 'tnum mc', c)));
    b.onclick = () => onOpen(r); li.append(b); ul.append(li);
  });
  const items = () => [...ul.querySelectorAll('button[data-node]')];
  ul.addEventListener('keydown', e => {
    const it = items(), i = it.indexOf(document.activeElement); if (i < 0) return;
    const j = { ArrowDown: i + 1, ArrowRight: i + 1, ArrowUp: i - 1, ArrowLeft: i - 1, Home: 0, End: it.length - 1 }[e.key];
    if (j == null) return; e.preventDefault(); const t = it[clamp(j, 0, it.length - 1)]; it.forEach(x => { x.tabIndex = x === t ? 0 : -1; }); t.focus();
  });
  ul.addEventListener('focusin', e => { const b = e.target.closest('button[data-node]'); if (!b || !dm) return; items().forEach(x => { x.tabIndex = x === b ? 0 : -1; });
    dm.nodes('.kfocus').removeClass('kfocus'); const n = dm.getElementById(b.dataset.node); n.addClass('kfocus'); hover(n, true); });
  ul.addEventListener('focusout', () => { if (!dm) return; dm.nodes('.kfocus').removeClass('kfocus'); unhover(); hideTip(); });
  ul.addEventListener('mouseover', e => { const b = e.target.closest('button[data-node]'); if (b && dm) { const n = dm.getElementById(b.dataset.node); hover(n, true); } });
  ul.addEventListener('mouseleave', () => { unhover(); hideTip(); });
  return ul;
}
function returnFocus(nodeId) {
  if (!nodeId) return;
  requestAnimationFrame(() => { const b = document.querySelector(`.mlist button[data-node="${CSS.escape(nodeId)}"]`); if (b) b.focus({ preventScroll: true });
    else if (dm) { dm.nodes('.kfocus').removeClass('kfocus'); dm.getElementById(nodeId).addClass('kfocus'); } });
}
function sideTop() {
  sideDrop();
  const k = keyHost(); k.replaceChildren();
  k.append(stationList(DNAMES.slice().sort((a, b) => DOM[b].loc - DOM[a].loc || (a < b ? -1 : 1)).map(d => ({ node: 'd:' + d, name: dispName(d), d,
    cols: [`${fmtK(DOM[d].loc)} lines`, plural(DOM[d].n_issues, 'issue')] })), r => open(r.d), `${DNAMES.length} modules on the map, largest first`));
}
function sideDistrict(d, user) {
  if (!sideOk(user)) return;
  const k = $('mkeys'); if (k) k.replaceChildren();
  const p = planHost(), lay = MS.lay[d], x = DOM[d];
  p.append(el('h2', 'mside-h', dispName(d), dispName(d) !== d ? { title: `analysis name: ${d}` } : null), facts([[fmtK(x.loc), 'lines'], [fmt(x.n_files), 'files'], [fmt(x.n_issues), 'issues']], null));
  const pu = purposeOf(d);
  if (pu) { const q = pu.q || {}, w = el('p', 'mside-pu', shortPurpose(pu.t, 220));
    w.title = q.file ? `Quoted from ${q.file}:${q.line}${/llm/.test(pu.basis || '') ? ' (LLM summary, quote-checked)' : ''}` : (pu.basis || ''); p.append(w); }
  const fx = fixList().filter(i => F[i] && F[i].dom === d);
  if (fx.length) { p.append(el('h3', null, 'Fix first here')); const ul = el('ul', 'mini'); fx.forEach(i => { const li = el('li'), b = el('button', null, `#${fixRank(i) + 1} ${base((F[i].evidence[0] || {}).file || F[i].title)}`, { type: 'button' });
    b.onclick = () => pinFix(i); li.append(b); ul.append(li); }); p.append(ul); }
  const dir = lay.M.kind === 'directory';
  p.append(el('h3', null, dir ? `Parts (${fmt(lay.M.mem.length + lay.capped)}), by lines` : 'Folders'));
  const hd = el('div', 'mlist-h' + (dir ? ' dir' : '')); hd.append(el('span', null, dir ? 'Part' : 'Folder'), el('span', null, 'Lines'), el('span', null, dir ? 'Imports most from' : 'Files')); p.append(hd);
  const all = districtModel(d).mem.sort((a, b) => b.loc - a.loc || (a.label < b.label ? -1 : 1));
  p.append(stationList(all.map(u => ({ node: 's:' + u.key, key: u.key, name: u.label, cols: [fmtK(u.loc), dir ? (u.exits[0] ? exitName(u.exits[0][0]) : '–') : fmt(u.n_files)] })), r => openSub(r.key)));
  if (dir) p.lastElementChild.classList.add('dir');
  const uses = lay.M.exits.slice(0, 5);
  if (uses.length) { p.append(el('h3', null, 'Imports most from')); const ul = el('ul', 'mini'); uses.forEach(e => { const li = el('li'), b = el('button', null, dispName(e.t), { type: 'button' }); b.onclick = () => open(e.t); li.append(b, el('span', 'tnum', `${fmt(e.n)} imports`)); ul.append(li); }); p.append(ul); }
}
function sidePlan(d, key, file, user) {
  if (!sideOk(user)) return;
  const lay = MS.lay[d], u = lay && districtModel(d).mem.find(x => x.key === key); if (!u) return;
  const p = planHost();
  const [m] = key.split('::'), fx = new Map();
  fixList().forEach((i, k) => { const e = F[i] && F[i].evidence[0]; if (e) fx.set(e.file, (fx.get(e.file) || []).concat(k)); });
  const nm = u.rows.length === 1 ? u.rows[0].name : '', root = nm && !nm.includes('(') ? (m === '(root)' ? nm : `${m}/${nm}`) : rootOf(d, m);
  p.append(el('h2', 'mside-h', u.label), el('code', 'mside-path', root), facts([[fmtK(u.loc), 'lines'], [fmt(u.n_files), 'files']], sideOf(m)));
  const shown = u.rows.reduce((a, r) => a + r.files.length, 0);
  p.append(el('h3', null, shown < u.n_files ? `Files: ${fmt(shown)} of ${fmt(u.n_files)} (most issues, then largest)` : 'Files (most issues, then largest)'));
  const groups = u.rows.length > 1 ? u.rows.map(r => [cleanSubs([r.name])[0], r.files]) : groupByFolder(u.rows[0], root);
  const head = el('div', 'fhead', null, { 'aria-hidden': 'true' }); head.append(el('span', null, 'File'), el('span', null, 'lines'), el('span', null, 'issues')); p.append(head);
  for (const [g, files] of groups) {
    if (groups.length > 1) p.append(el('div', 'fgroup', g));
    const ul = el('ul', 'flist');
    files.forEach(([path, loc, nf]) => {
      const li = el('li', path === file ? 'hit' : null, null, { 'data-file': path }), b = el('button', null, null, { type: 'button', title: path });
      b.append(el('span', 'fn', base(path)), el('span', 'tnum muted', fmt(loc)), nf ? el('span', 'cnt tnum', String(nf)) : el('span'));
      (fx.get(path) || []).forEach(k => b.append(el('span', 'ball xs', String(k + 1), { 'aria-label': `Fix first #${k + 1}` })));
      b.onclick = () => selectFile(path); li.append(b); ul.append(li);
    });
    p.append(ul);
  }
  const conn = u.exits.slice(0, 6), inner = [];
  (lay.M.w || new Map()).forEach((c, k2) => { const [a, b] = k2.split('\u0000'); if (a === key) inner.push([b, c]); });
  if (conn.length || inner.length) {
    p.append(el('h3', null, `How ${u.label} connects (imports)`));
    const row = el('div', 'chips');
    conn.forEach(([t, c]) => { const b = el('button', 'chip', `→ ${dispName(t)} ${fmt(c)}`, { type: 'button' }); b.onclick = () => open(t); row.append(b); });
    inner.sort((a, b) => b[1] - a[1]).slice(0, 6).forEach(([k3, c]) => { const v = districtModel(d).mem.find(x => x.key === k3); if (!v) return; const b = el('button', 'chip', `→ ${v.label} ${fmt(c)}`, { type: 'button' }); b.onclick = () => openSub(k3); row.append(b); });
    p.append(row);
  }
}
// a clicked line: "admin → core · 329 imports in 41 files", the top file pairs and rule breaks as file:line chips (Code.show)
function edgeCard(e) {
  if (!sideOk(true)) return;
  const a = e.source().data('name') || e.source().data('dom'), b = e.target().data('name') || e.target().data('dom');
  const A = e.source().hasClass('sub') ? memberLabel(MS.d, e.source().data('key')) : dispName(a), Bn = dispName(b);
  const ef = (D.dom && D.dom.edge_files) || {}, x = ef[a + '|' + b] || null, y = ef[b + '|' + a] || null, p = planHost();
  const fwd = e.data('fwd') != null ? e.data('fwd') : e.data('w'), back = e.data('back') || 0;
  const xb = el('button', 'mside-x', '×', { type: 'button', 'aria-label': 'Close' }); xb.onclick = () => closeEdge(); p.append(xb);
  p.append(el('h2', 'mside-h', e.hasClass('rb') ? `${A} → ${Bn} · ${plural(e.data('w'), 'rule break')}` : `${A} → ${Bn} · ${fmt((x && x.imports) || fwd)} imports${x && x.files ? ' in ' + plural(x.files, 'file') : ''}`));
  if (back) p.append(el('p', 'mfacts', `${Bn} → ${A}: ${fmt((y && y.imports) || back)} imports${y && y.files ? ' in ' + plural(y.files, 'file') : ''}`));
  const chip = (file, line, txt) => { const c = el('button', 'chip', txt || `${base(file)}:${line}`, { type: 'button', title: `${file}:${line}`, 'data-file': file });
    c.onclick = () => { if (typeof Code === 'object' && Code && typeof Code.show === 'function') Code.show(file, line, line); }; return c; };
  const pairs = [].concat((x && x.top) || [], (y && y.top) || []).slice(0, 8);
  if (pairs.length) { p.append(el('h3', null, 'Top file pairs')); const ul = el('ul', 'mini');
    pairs.forEach(([sf, sl, tf, n]) => { const li = el('li'); li.append(chip(sf, sl), el('span', 'tnum', `→ ${base(tf)} · ${fmt(n)}`)); ul.append(li); }); p.append(ul); }
  const rbs = [].concat((x && x.rule_breaks) || [], (y && y.rule_breaks) || []).map(r => [r[0], r[1], r[2]]);
  if (!rbs.length) dm.edges('.rb').filter(r => r.source().same(e.source()) && r.target().same(e.target()) || r.same(e)).forEach(r => (r.data('files') || []).forEach(f => rbs.push(f)));
  if (rbs.length) { p.append(el('h3', null, `Rule breaks (${fmt(rbs.length)})`)); const row = el('div', 'chips'); rbs.slice(0, 12).forEach(([f, l, rule]) => { const c = chip(f, l); if (rule) c.title = `${f}:${l} · ${rule}`; row.append(c); }); p.append(row); }
  if (!x && !pairs.length) p.append(el('p', 'mfacts', 'File pairs for this line are not in this report.'));
  dm.batch(() => { dm.edges('.picked').removeClass('picked'); e.addClass('picked'); });
}
// one line of figures: "110k lines · 597 files · 69 issues"
function facts(pairs, note) {
  const f = el('p', 'mfacts');
  pairs.forEach(([v, k], i) => { if (i) f.append(document.createTextNode(' · ')); f.append(el('b', 'tnum', v), document.createTextNode(' ' + k)); });
  if (note) f.append(document.createTextNode(' · ' + note));
  return f;
}
// a big station plan groups its files under their sub-folder (relative to the station's folder), largest group first
function groupByFolder(row, root) {
  if (!row || row.files.length <= 8) return [[null, row ? row.files : []]];
  const g = new Map(), pre = root && root !== '(root)' ? root + '/' : '';
  for (const f of row.files) { const dir = f[0].includes('/') ? f[0].slice(0, f[0].lastIndexOf('/')) : ''; const k = dir === root ? '' : dir.startsWith(pre) ? dir.slice(pre.length) : dir;
    g.set(k || 'in this folder', (g.get(k || 'in this folder') || []).concat([f])); }
  return g.size > 1 && g.size < row.files.length ? [...g].sort((a, b) => b[1].length - a[1].length || (a[0] < b[0] ? -1 : 1)) : [[null, row.files]];
}
function markFile(path) { document.querySelectorAll('[data-file].hit').forEach(x => x.classList.remove('hit')); const r = document.querySelector(`[data-file="${CSS.escape(path)}"]`); if (r) r.classList.add('hit'); }
function selectFile(path) {
  markFile(path);
  const ix = F.map((f, i) => [f, i]).filter(([f]) => f.evidence[0] && f.evidence[0].file === path).map(([, i]) => i);
  if (ix.length) { const i = fixList().find(k => ix.includes(k)) ?? ix[0]; pinFix(i); }
}

/* ---------- Fix first glue (app.js owns the rows, detail.js the evidence and code panel; these keep older callers working) */
function showCode(i) {
  const f = F[i], e = f && f.evidence[0]; if (!e) return;
  if (typeof Code === 'object' && Code && typeof Code.show === 'function') { Code.show(e.file, e.start, e.end, f.evidence.filter(x => x.file === e.file).map(x => [x.start, x.end])); return; }
  const p = sideHost() || planHost(); p.replaceChildren(); p.scrollTop = 0;
  const k = fixRank(i), a = typeof actOf === 'function' ? actOf(i) : { verb: '', target: f.title };
  p.append(el('div', 'p-meta', k >= 0 ? `Fix first #${k + 1}` : 'Finding'), el('h2', null, `${a.verb} ${a.target}`.trim()));
  if (a.why) p.append(el('p', null, a.why));
  p.append(el('h3', null, `${e.file}:${e.start}${e.end !== e.start ? '–' + e.end : ''}`));
  if (typeof codeBlock === 'function') p.append(codeBlock(e));
  const row = el('div', 'btn-row');
  if (typeof openFinding === 'function') { const b = el('button', 'btn', 'Open the full issue', { type: 'button' }); b.onclick = () => openFinding(i); row.append(b); }
  const back = el('button', 'link sm', 'Back to the map list', { type: 'button' }); back.onclick = () => { clear(); if (MS.level === 'top') sideTop(); else if (MS.level === 'domain') sideDistrict(MS.d); else sidePlan(MS.d, MS.sub); };
  row.append(back); p.append(row);
}
function pinFix(i) {
  const f = F[i]; if (!f) return;
  if (typeof Fix === 'object' && Fix && typeof Fix.select === 'function') { Fix.select(f.id); return; }
  light(f.id); showCode(i);
}
function renderDomainTop() { if (dm) { renderTop(); replaceHash(''); } }

/* ---------- the map instance */
function ensureDomainMap() {
  const box = $('dmap'); if (!box) return;
  if (!DNAMES.length) { if (!dm) box.replaceChildren(el('p', 'empty', 'No production modules to draw.')); window.__ready = true; return; }
  if (dm) { onResize(); return; }
  box.setAttribute('role', 'region');
  box.setAttribute('aria-label', `Module map: ${DNAMES.length} modules as stations, lines = imports. Use the station list to move with the keyboard.`);
  dm = cytoscape({ container: box, elements: [], minZoom: 0.3, maxZoom: 3, boxSelectionEnabled: false, autoungrabify: true, userZoomingEnabled: false,
    userPanningEnabled: true, style: mapStyle() });
  box.addEventListener('wheel', onWheel, { passive: false });
  const openNode = n => { const d = n.data('name'); if (MS.level !== 'top' && MS.d === d) { if (MS.level === 'module') up(); return; } anim(() => open(d), 'level'); };
  dm.on('tap', 'node.dom', ev => openNode(ev.target));
  dm.on('dbltap', 'node.dom', ev => { if (MS.level === 'top') openNode(ev.target); });
  dm.on('tap', 'node.sub', ev => openSub(ev.target.data('key')));
  dm.on('tap', 'node.ext', ev => anim(() => open(ev.target.data('dom')), 'level'));
  dm.on('tap', 'node.more', () => { const l = document.querySelector('#mside .mlist button'); if (l) l.focus(); });
  dm.on('tap', 'node.balloon', ev => pinFix(ev.target.data('fi')));
  dm.on('tap', 'edge.mline, edge.rb, edge.exit, edge.sline', ev => edgeCard(ev.target));
  dm.on('tap', ev => { if (ev.target !== dm) return; if (MS.focus) clear(); else if (MS.level === 'module') up(); else closeEdge(); });
  dm.on('mouseover', 'node.dom, node.sub, node.ext', ev => hover(ev.target, true));
  dm.on('mouseout', 'node', () => { unhover(); hideTip(); });
  dm.on('pan zoom', () => hideTip());
  let rz = 0; const later = () => { cancelAnimationFrame(rz); rz = requestAnimationFrame(() => { if (S.view === 'overview') onResize(); }); };
  window.addEventListener('resize', later);
  if (typeof ResizeObserver === 'function') new ResizeObserver(later).observe(box);
  if (faceReady) renderTop(true); else faceP.then(() => { if (!MS.ready && MS.level === 'top') renderTop(true); });
  footer();
}
// the legend sits under the map (never over the node area); the template's #dlegend moves there
function footer() {
  const box = $('dmap'), lg = $('dlegend'); if (!box || !lg || lg.closest('.mfoot') || !lg.closest('.map-h')) return;
  const f = el('div', 'mfoot'), body = box.closest('.map-body') || box;
  body.after(f); f.append(lg);
}
setTimeout(() => { if (!dm) ensureDomainMap(); }, 0);
return { open: (d, o) => open(d, Object.assign({ api: true }, o)), up, fit, light, clear, route, openSub: (k, o) => openSub(k, Object.assign({ api: true }, o)), level: () => MS.level, ensure: ensureDomainMap, pinFix, preview, renderTop: renderDomainTop, name: dispName };
})();
Object.assign(Map, { open: MapApi.open, up: MapApi.up, fit: MapApi.fit, light: MapApi.light, clear: MapApi.clear, route: MapApi.route, openSub: MapApi.openSub, level: MapApi.level });
// entry points older callers (app.js, detail.js) use
function ensureDomainMap() { MapApi.ensure(); }
function pinFix(i) { MapApi.pinFix(i); }
function hiliteDomain(d) { MapApi.preview(d && d !== PIN ? d : null); }
function drillDomain(d) { MapApi.open(d); }
function mapUp() { MapApi.up(true); }
function renderDomainTop() { MapApi.renderTop(); }
