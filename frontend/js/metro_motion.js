'use strict';
/* metro_motion.js. Public API: Motion.drawIn(), Motion.trace(fid), Motion.replay(), Motion.stop();
   also Motion.morph(fn, kind) (run a synchronous map change, then fade/grow what it changed: level transitions, hover feedback) and
   Motion.running(), Motion.stats (last runs, for tests). Classic script with one top-level name (Motion); everything else stays inside (the bundle is one script).
   Rules: the Cytoscape stylesheet always holds the final state. Motion only sets temporary style bypasses on `dm` elements (opacity,
   width/height, line-dash), animates them with dm's animation API and removes them when done, so a failed or interrupted script leaves the
   map as drawn. Never display/visibility, never positions, never the camera. Any pointerdown/keydown/wheel ends every running animation in
   its final state before the event is handled (window capture listeners, registered before the app's own). prefers-reduced-motion: no
   line draws and no size changes, opacity/colour changes stay (short). Durations and easing come from TOKENS (tokens.css). */
var Motion = (function () {
  const TK = typeof TOKENS !== 'undefined' && TOKENS ? TOKENS : {};
  const DUR = Object.assign({ feedback: 120, level: 380, levelUp: 220, entrance: 700, trace: 700, replay: 6000 }, TK.duration || {});
  const EASE = (TK.ease && TK.ease.out) || 'ease-out';
  const W = typeof window !== 'undefined' ? window : null;
  const MQ = W && typeof W.matchMedia === 'function' ? W.matchMedia('(prefers-reduced-motion: reduce)') : null;
  const reduced = () => !!(MQ && MQ.matches);
  const ms = k => { const r = reduced() && TK.reducedMotion && TK.reducedMotion.duration; return r && r[k] != null ? r[k] : DUR[k]; };
  const raf = f => (typeof requestAnimationFrame === 'function' ? requestAnimationFrame(f) : setTimeout(f, 16));
  const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now());
  const cyi = () => { try { return typeof dm !== 'undefined' && dm && typeof dm.elements === 'function' ? dm : null; } catch (_) { return null; } };
  // other packages' APIs (classic globals; called only when they exist). `Map` is the built-in with static methods added by metro.js.
  const fn = (o, name) => (o && typeof o[name] === 'function' ? o[name].bind(o) : null);
  const mapFn = name => { try { return fn(typeof Map !== 'undefined' ? Map : null, name); } catch (_) { return null; } };
  const mapFlag = name => { try { return typeof Map !== 'undefined' && !!Map && Map[name] === true; } catch (_) { return false; } };
  const codeFn = name => { try { return fn(typeof Code !== 'undefined' ? Code : null, name); } catch (_) { return null; } };

  /* ---------- jobs: everything that runs registers one; finishing a job puts its final state in place, synchronously */
  const jobs = [];
  const stats = {};  // last runs (read by tests): drawIn {at, lines, ms}, trace {fid, at, code}, replay {at, snapshots}
  let stoppedReplayAt = -1e9, inStep = false;
  function job(finish, deadline, tag) {
    const j = { finish, tag, done: false, timer: null };
    j.promise = new Promise(r => { j.resolve = r; });
    jobs.push(j);
    if (deadline != null && isFinite(deadline)) j.timer = setTimeout(() => end(j), Math.max(0, deadline));  // watchdog: never stuck mid-way
    return j;
  }
  function end(j) {
    if (!j || j.done) return;
    j.done = true; clearTimeout(j.timer);
    const k = jobs.indexOf(j); if (k >= 0) jobs.splice(k, 1);
    try { j.finish(); } catch (e) { if (typeof console !== 'undefined') console.warn('motion:', e && e.message); }
    j.resolve(true);
  }
  function drop(j) { if (j.done) return; j.done = true; clearTimeout(j.timer); const k = jobs.indexOf(j); if (k >= 0) jobs.splice(k, 1); j.resolve(false); }
  function endTag(tag) { jobs.filter(j => j.tag === tag).forEach(end); }
  // byInput: the event type of a pointerdown/keydown/wheel (a pointerdown is remembered: a click on a running replay only stops it)
  function stopAll(byInput) {
    if (!jobs.length) return;
    if (byInput === 'pointerdown' && jobs.some(j => j.tag === 'replay')) stoppedReplayAt = now();
    for (let guard = 0; jobs.length && guard < 1000; guard++) end(jobs[0]);
  }
  // public stop(): ignored while one of our own trace steps runs (Map.open/light may call Motion.stop() themselves)
  function stop() { if (!inStep) stopAll(false); }

  /* ---------- scenes: style bypasses + dm animations on elements, all undone when the scene's job ends */
  function bypassOf(e, p) {
    try { const s = e._private.style[p]; return s && s.bypass ? (s.strValue != null ? s.strValue : s.value) : null; } catch (_) { return null; }
  }
  function restore(e, prev) {
    const rm = [], put = {};
    for (const p in prev) { if (prev[p] == null) rm.push(p); else put[p] = prev[p]; }
    if (rm.length) e.removeStyle(rm.join(' '));
    if (Object.keys(put).length) e.style(put);
  }
  // opts.tag: job tag; opts.deadline: watchdog ms; sc.done() = end the scene when every started animation has completed
  function scene(c, opts) {
    const touched = Object.create(null), timers = [];
    let left = 0, autoEnd = false;
    const rec = (e, style) => { const id = e.id(); const r = touched[id] || (touched[id] = { e, prev: {} }); for (const p in style) if (!(p in r.prev)) r.prev[p] = bypassOf(e, p); };
    const fin = () => { left--; if (autoEnd && left <= 0) end(j); };
    const j = job(() => {
      timers.forEach(clearTimeout);
      c.batch(() => { for (const id in touched) { const r = touched[id]; try { r.e.stop(true, false); restore(r.e, r.prev); } catch (_) { /* element gone */ } } });
    }, opts.deadline, opts.tag);
    return {
      job: j,
      set(e, style) { if (j.done || !e || e.removed()) return; rec(e, style); e.style(style); },
      anim(e, style, dur, delay) {
        if (j.done || !e || e.removed()) return;
        rec(e, style); left++;
        const go = () => {
          if (j.done || e.removed()) { fin(); return; }
          try { e.animation({ style, duration: Math.max(1, dur), easing: EASE, complete: fin }).play(); } catch (_) { fin(); }
        };
        if (delay > 0) timers.push(setTimeout(go, delay)); else go();
      },
      at(t, f) { timers.push(setTimeout(() => { if (!j.done) f(); }, Math.max(0, t))); },
      done() { autoEnd = true; if (left <= 0) end(j); },
    };
  }
  const onScreen = c => { try { const el = c.container(); return !!el && el.getClientRects().length > 0 && c.width() > 0 && c.height() > 0; } catch (_) { return false; } };
  const solid = e => e.style('line-style') === 'solid';
  // polyline length in model units (the dash pattern is drawn in model space, so zoom does not matter)
  function edgeLen(e) {
    try {
      const mid = e.segmentPoints() || e.controlPoints() || [];
      const pts = [e.sourceEndpoint()].concat(mid, [e.targetEndpoint()]);
      let L = 0; for (let k = 1; k < pts.length; k++) L += Math.hypot(pts[k].x - pts[k - 1].x, pts[k].y - pts[k - 1].y);
      if (e.controlPoints()) L *= 1.2;
      if (isFinite(L) && L > 0) return L + 4;
    } catch (_) { /* not projected yet */ }
    const a = e.source().position(), b = e.target().position();
    return Math.hypot(a.x - b.x, a.y - b.y) * 1.5 + 4;
  }
  // a line drawing itself: dash pattern [L, L]; offset L hides it, 0 shows it from the source end, 2L from the target end
  function drawLine(sc, e, dur, delay, fromTarget) {
    const L = edgeLen(e);
    sc.set(e, { 'line-style': 'dashed', 'line-dash-pattern': [L, L], 'line-dash-offset': L });
    sc.anim(e, { 'line-dash-offset': fromTarget ? 2 * L : 0 }, dur, delay);
  }

  /* ---------- morph: run a synchronous change (classes, added elements), then ease every element whose opacity changed from its old
     value to the new one; new elements fade in (and grow from 40 % unless reduced motion). Positions stay where the change put them. */
  function morph(change, kind, opt) {
    const c = cyi();
    if (!c) return change();
    const dur = typeof kind === 'number' ? kind : ms(kind || 'level');
    endTag('fade');  // a running fade ends first, so the capture reads stylesheet values, not a mid-way bypass
    if (!dur) return change();
    const before = Object.create(null);
    c.elements().forEach(e => { before[e.id()] = e.numericStyle('opacity'); });
    const out = change();
    const grow = !(opt && opt.grow === false) && !reduced();
    const sc = scene(c, { tag: 'fade', deadline: dur + 250 });
    c.batch(() => c.elements().forEach(e => {
      if (!e.visible()) return;
      const was = before[e.id()], isNew = was === undefined, to = e.numericStyle('opacity'), from = isNew ? 0 : was;
      const a = {}, z = {};
      if (Math.abs(from - to) > 0.02) { a.opacity = from; z.opacity = to; }
      if (isNew && grow && e.isNode() && !e.isParent()) {
        const w = e.numericStyle('width'), h = e.numericStyle('height');
        if (w > 0 && h > 0) { a.width = w * 0.4; a.height = h * 0.4; z.width = w; z.height = h; }
      }
      if (Object.keys(z).length) { sc.set(e, a); sc.anim(e, z, dur); }
    }));
    sc.done();
    return out;
  }

  /* ---------- 1. entrance: the L1 lines draw in once (map only), after the final state has been painted */
  let drawn = false, pending = null;
  function drawIn() {
    if (drawn) return Promise.resolve(false);
    if (pending) return pending;
    const total = ms('entrance');
    if (!total) { drawn = true; return Promise.resolve(false); }
    pending = new Promise(resolve => {
      let tries = 0;
      const pre = job(() => { drawn = true; pending = null; resolve(false); }, 4000, 'entrance');  // input before the start: no entrance
      const attempt = () => {
        if (pre.done) return;
        const c = cyi();
        const l1 = c && onScreen(c) && c.nodes('.dom').filter(n => n.visible()).nonempty();  // the network level only (map only)
        const edges = l1 ? c.edges().filter(e => e.visible() && e.numericStyle('opacity') > 0.01 && e.numericStyle('width') > 0) : null;
        if (!edges || !edges.length) {  // map not drawn yet: try for about a second, then leave it to an explicit call
          if (++tries < 60) raf(attempt); else { drop(pre); pending = null; resolve(false); }
          return;
        }
        drop(pre); drawn = true; pending = null; stats.drawIn = { at: Math.round(now()), lines: edges.length, ms: total };
        const list = edges.sort((a, b) => b.numericStyle('width') - a.numericStyle('width') || (a.id() < b.id() ? -1 : 1));
        const per = Math.round(total * 0.64), spread = total - per, n = list.length;
        const sc = scene(c, { tag: 'entrance', deadline: total + 300 });
        c.batch(() => list.forEach((e, k) => {
          const delay = n > 1 ? Math.round(spread * k / (n - 1)) : 0;  // heaviest lines first
          if (solid(e)) drawLine(sc, e, per, delay, false);
          else { const o = e.numericStyle('opacity'); sc.set(e, { opacity: 0 }); sc.anim(e, { opacity: o }, per, delay); }  // dashed rule breaks fade in
        }));
        sc.done(); sc.job.promise.then(() => resolve(true));
      };
      raf(() => raf(attempt));  // two frames: the final state is on screen before anything moves
    });
    return pending;
  }

  /* ---------- 2. the trace moment: light the line, open the district out of its station, then the file, then the cited lines (≤ trace) */
  function index(fid) {
    try {
      if (typeof FBYID !== 'undefined' && FBYID && FBYID.has(fid)) return FBYID.get(fid);
      if (typeof fid === 'number' && typeof F !== 'undefined' && F[fid]) return fid;
    } catch (_) { /* no findings */ }
    return null;
  }
  const domOf = f => f.dom || (typeof domainOfF === 'function' ? domainOfF(f) : null);
  // the shown code panel of an evidence item: exact label first ("<file> lines a to b"), else any panel of that file
  function codePanel(ev, exact) {
    if (!ev || typeof document === 'undefined' || !document.querySelectorAll) return null;
    const all = [...document.querySelectorAll('pre.code')].filter(p => p.getClientRects().length);
    const want = `${ev.file} lines ${ev.start} to ${ev.end}`;
    const hit = all.filter(p => p.getAttribute('aria-label') === want);
    const any = exact ? [] : all.filter(p => (p.getAttribute('aria-label') || '').startsWith(ev.file + ' lines '));
    return hit.length ? hit[hit.length - 1] : any.length ? any[any.length - 1] : null;
  }
  // focus mode: Map.light (metro.js); before metro.js lands, the wave-1 domain pin of graph.js on the network level
  // last resort (neither Map.light nor graph.js' hiliteDomain): on dm itself, `.hl` on d:<dom> and its lines, every other element
  // `.faded`; where the stylesheet has no fade for it, an opacity bypass of 0.3 (fade, never hide), removed by the next trace or replay
  let dimmed = null;
  function undim() { if (dimmed) { try { dimmed.removeStyle('opacity'); } catch (_) { /* gone */ } dimmed = null; } }
  function dmLight(c, dom) {
    undim();
    const st = dom ? c.getElementById('d:' + dom) : null;
    c.batch(() => {
      c.elements().removeClass('hl faded');
      if (!st || st.empty()) return;
      const lit = st.union(st.connectedEdges());
      st.addClass('hl'); st.connectedEdges().addClass('hl');
      const rest = c.elements().not(lit).not(st.neighborhood('node'));
      rest.addClass('faded');
      dimmed = rest.filter(e => e.numericStyle('opacity') > 0.35);
      dimmed.style('opacity', 0.3);
    });
  }
  function localLight(dom) {
    if (typeof hiliteDomain !== 'function') { const c = cyi(); if (c) dmLight(c, dom); return; }
    const d = dom && typeof DOM !== 'undefined' && DOM[dom] ? dom : null;
    if (typeof S === 'object' && S && S.view !== 'overview' && typeof setView === 'function') setView('overview');
    if (typeof ensureDomainMap === 'function') ensureDomainMap();
    const card = typeof document !== 'undefined' && document.querySelector && document.querySelector('#insp article.ec');
    if (typeof DM === 'object' && DM && DM.d && typeof renderDomainTop === 'function' && !card) renderDomainTop();  // it would clear #insp
    try { PIN = d; } catch (_) { /* no pin variable */ }
    hiliteDomain(d);
  }
  function lightStep(f, dom, quick, dur, drawMs) {
    const light = mapFn('light');
    morph(() => { if (light) light(f.id); else localLight(dom); }, quick ? 0 : dur);
    const c = cyi(), st = c && dom ? c.getElementById('d:' + dom) : null;
    if (quick || reduced() || !st || st.empty() || !drawMs) return;
    const lit = st.connectedEdges().filter(e => e.visible() && solid(e) && e.numericStyle('opacity') > 0.5);
    if (!lit.length) return;
    const sc = scene(c, { tag: 'line', deadline: drawMs + 250 });
    c.batch(() => lit.forEach(e => drawLine(sc, e, drawMs, 0, e.source().same(st))));  // each lit line runs into the finding's station
    sc.done();
  }
  // the district opens out of its station. Map.open (metro.js) is used only when it opens the district in place, i.e. keeps the
  // L1 stations on the map (metro.js says so with Map.openInPlace = true); otherwise the station itself opens: it swells and
  // settles (size only) and the map stays on the network level, so no station disappears and the camera does not move.
  function openStep(f, dom, quick, dur) {
    const c = cyi(), st = c && dom ? c.getElementById('d:' + dom) : null, open = mapFn('open'), light = mapFn('light');
    if (open && dom && mapFlag('openInPlace')) {
      morph(() => { if (!(st && st.nonempty() && st.isParent())) open(dom); if (light) light(f.id); }, quick ? 0 : dur);
      return;
    }
    if (quick || reduced() || !dur || !st || st.empty() || !st.visible()) return;
    const w = st.numericStyle('width'), h = st.numericStyle('height');
    if (!(w > 0 && h > 0)) return;
    const sc = scene(c, { tag: 'open', deadline: dur + 250 }), half = Math.round(dur * 0.45);
    sc.set(st, { width: w, height: h });
    sc.anim(st, { width: w * 1.5, height: h * 1.5 }, half);
    sc.anim(st, { width: w, height: h }, dur - half, half + 16);
    sc.done();
  }
  // the file: Code.show. The evidence card is never redrawn here: Fix.select draws it
  // before it calls trace(). Older pages only: graph.js' pin shows the code next to the map.
  function codeStep(f, i, ev) {
    if (ev && codePanel(ev, true)) return;  // already shown
    const show = codeFn('show');
    if (show) { if (ev) show(ev.file, ev.start, ev.end); return; }
    if (typeof pinFix === 'function') pinFix(i);
  }
  // the cited lines: their highlight fades in (colour only)
  function linesStep(ev, quick, dur) {
    const pre = codePanel(ev, false);
    if (!pre || quick || !dur) return;
    const rows = [...pre.querySelectorAll('.ln.hit')].filter(r => typeof r.animate === 'function');
    if (!rows.length) return;
    const base = getComputedStyle(pre).backgroundColor;
    const anims = rows.map(r => r.animate([{ backgroundColor: base }, { backgroundColor: getComputedStyle(r).backgroundColor }], { duration: dur, easing: EASE }));
    const j = job(() => anims.forEach(a => { try { a.finish(); } catch (_) { /* gone */ } }), dur + 200, 'lines');
    Promise.all(anims.map(a => a.finished.catch(() => null))).then(() => end(j));
  }
  // timeline (T = DUR.trace, 700 ms): light 0 (fade 22 %, lit lines draw 40 %), open 22 % (+36 %), file 42 %, lines 52 % (+40 %) = 92 %
  function trace(fid) {
    if (inStep) return Promise.resolve(false);  // a step called back into trace() (Fix.select): ignore
    stopAll(false); undim();
    const i = index(fid);
    if (i == null) return Promise.resolve(false);
    const f = F[i], ev = (f.evidence || [])[0] || null, dom = domOf(f);
    const T = reduced() ? 0 : ms('trace'), at = x => Math.round(T * x), fb = ms('feedback'), t0 = now();
    const st = stats.trace = { fid: f.id, at: Math.round(t0), code: ev && codePanel(ev, true) ? 0 : null, ms: T };
    const steps = [
      [0, q => lightStep(f, dom, q, T ? at(0.22) : fb, at(0.4))],
      [at(0.22), q => openStep(f, dom, q, T ? at(0.36) : fb)],
      [at(0.42), () => { codeStep(f, i, ev); if (st.code == null && codePanel(ev, false)) st.code = Math.round(now() - t0); }],
      [at(0.52), q => linesStep(ev, q, T ? at(0.4) : fb)],
    ];
    let next = 0;
    const run = q => { inStep = true; try { steps[next++][1](q); } catch (e) { if (typeof console !== 'undefined') console.warn('motion trace:', e && e.message); } finally { inStep = false; } };
    const timers = [];
    const seq = job(() => { timers.forEach(clearTimeout); while (next < steps.length) run(true); }, T + 1000, 'trace');
    steps.forEach(([t], k) => { if (t > 0) timers.push(setTimeout(() => { if (seq.done) return; while (next <= k) run(false); if (next >= steps.length) end(seq); }, t)); });
    while (next < steps.length && steps[next][0] <= 0) run(false);
    if (next >= steps.length) end(seq);
    return seq.promise.then(() => Promise.all(jobs.filter(j => j.tag !== 'replay').map(j => j.promise))).then(() => true);
  }

  /* ---------- 3. replay 2023 -> today from real snapshot data only (drift.json snapshots, HEAD module names). A station exists at
     snapshot k when one of its modules is not in snapshots[k].born (today's modules born after k; else: has files in snapshots[k].modules);
     a line exists at k when snapshots[k].edges has an import between a module of each of its two stations (either way). The caption
     shows the date, lines of code and the station count of each snapshot. Button-triggered (and the demo's replay beat). */
  const SNAPS = () => {
    try { const s = (typeof D !== 'undefined' && D && D.drift && D.drift.snapshots) || []; return s.filter(x => x && x.date && x.modules).slice().sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0)); }
    catch (_) { return []; }
  };
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const monthYear = d => `${MON[+d.slice(5, 7) - 1] || ''} ${d.slice(0, 4)}`;
  const kfmt = n => (typeof fmtK === 'function' ? fmtK(n) : String(n));
  const stName = n => n.data('name') || n.id().replace(/^d:/, '');
  function birthIndex(n, snaps) {
    const dd = typeof DOM !== 'undefined' && DOM ? DOM[stName(n)] : null, mods = (dd && dd.modules) || [];
    if (!mods.length) return 0;
    for (let k = 0; k < snaps.length; k++) {
      const b = snaps[k].born;
      if (Array.isArray(b) ? mods.some(m => !b.includes(m)) : mods.some(m => ((snaps[k].modules[m] || {}).loc || 0) > 0)) return k;
    }
    return snaps.length - 1;  // on today's map, so it exists today
  }
  // per snapshot: the set of station pairs "a|b" (a < b) with at least one import between their modules
  function pairSets(snaps) {
    const of = typeof DOMOF !== 'undefined' && DOMOF ? DOMOF : {}, dom = {};
    if (typeof DOM !== 'undefined' && DOM) for (const d in DOM) for (const m of DOM[d].modules || []) dom[m] = d;
    const home = m => of[m] || dom[m] || null;
    return snaps.map(s => {
      const set = new Set();
      for (const e of Array.isArray(s.edges) ? s.edges : []) {
        const a = home(e[0]), b = home(e[1]);
        if (a && b && a !== b) set.add(a < b ? a + '|' + b : b + '|' + a);
      }
      return set;
    });
  }
  function lineBirth(e, sets, born) {
    const s = e.source(), t = e.target(), last = sets.length - 1;
    const ends = Math.max(born[s.id()] || 0, born[t.id()] || 0);
    if (!s.hasClass('dom') || !t.hasClass('dom') || !sets.length) return Math.max(ends, last);  // not a station-to-station line
    const a = stName(s), b = stName(t), key = a < b ? a + '|' + b : b + '|' + a;
    for (let k = ends; k <= last; k++) if (sets[k].has(key)) return k;
    return last;
  }
  function toTop(c) {
    const clear = mapFn('clear'), up = mapFn('up');
    if (clear) clear(); else if (typeof hiliteDomain === 'function') hiliteDomain(null);
    const atTop = () => { const s = c.nodes('.dom'); return s.nonempty() && !s.some(n => n.isParent()); };
    for (let k = 0; k < 4 && !atTop() && up; k++) up();
    if (!atTop() && typeof renderDomainTop === 'function') renderDomainTop();  // pre-metro.js map
  }
  // the date label: [data-replay-cap] (made next to the shell's Replay button or in the map header when missing); the shell's
  // history band (#history .hist-line > li, one per snapshot) gets aria-current="step" on the shown snapshot
  let capEl = null;
  function caption(text, k) {
    if (typeof document === 'undefined' || !document.querySelector) return;
    if (!capEl || !capEl.isConnected) capEl = document.querySelector('[data-replay-cap]');
    if (!capEl && text) {
      // in the map's header row (it narrates the map; a fixed-height row, so nothing reflows); else next to the Replay button
      const head = document.querySelector('#view-overview .map-h'), at = head || document.querySelector('.hist-play, [data-replay]');
      if (at) {
        capEl = document.createElement('span'); capEl.className = 'replay-cap tnum'; capEl.setAttribute('data-replay-cap', ''); capEl.setAttribute('aria-live', 'polite');
        const cr = head && head.querySelector('.crumbs, #crumbs');
        if (cr && cr.parentElement === head) cr.after(capEl); else if (at.matches('.map-h')) at.append(capEl); else at.after(capEl);
      }
    }
    if (capEl) { capEl.textContent = text || ''; capEl.hidden = !text; }
    document.querySelectorAll('#history .hist-line > li').forEach((li, n) => { if (text && n === k) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current'); });
  }
  // timeline (DUR.replay, 6 s): snapshot 0 at once, then one snapshot per step; a station born at k grows in, a line born at k draws in
  function replay() {
    if (now() - stoppedReplayAt < 800) { stoppedReplayAt = -1e9; return Promise.resolve(false); }  // the click that stopped a replay
    stopAll(false); undim();
    const c = cyi(), snaps = SNAPS();
    if (!c || snaps.length < 2) return Promise.resolve(false);
    toTop(c);
    const st = c.nodes('.dom').filter(n => n.visible());
    if (!st.length) return Promise.resolve(false);
    const N = st.length, last = snaps.length - 1, red = reduced();
    const marker = (D.drift && (D.drift.ai_marker || (D.drift.ai_era || {}).marker)) || null;
    const fade = ms('feedback'), draw = Math.min(ms('entrance') || fade, Math.round(ms('replay') * 0.25));
    const step = Math.max(fade, Math.round((ms('replay') - draw) / last)), grow = Math.min(step, ms('levelUp'));
    const born = Object.create(null);
    st.forEach(n => { born[n.id()] = birthIndex(n, snaps); });
    const sets = pairSets(snaps);
    const shown = k => st.filter(n => born[n.id()] <= k).length;
    const text = k => {
      const s = snaps[k];
      return `${k === last ? 'Today' : monthYear(s.date)} · ${kfmt(s.loc)} lines · ${shown(k)} of ${N} stations`
        + (marker && s.date >= marker && (k === 0 || snaps[k - 1].date < marker) ? ' · after-AI period starts' : '');
    };
    const tEnd = last * step + draw;
    const sc = scene(c, { tag: 'replay', deadline: tEnd + 1500 });
    const fin = Object.create(null);  // final (stylesheet) opacity per element, read before anything is held
    const nodes = c.nodes().filter(n => n.visible()), edges = c.edges().filter(e => e.visible());
    nodes.union(edges).forEach(e => { fin[e.id()] = e.numericStyle('opacity'); });
    const homeOf = n => (n.hasClass('dom') ? n.id() : n.data('home') || null);
    const bornAt = n => { const h = homeOf(n); return h && born[h] != null ? born[h] : 0; };
    const eBorn = Object.create(null);
    edges.forEach(e => { eBorn[e.id()] = lineBirth(e, sets, born); });
    const appear = (n, dur) => {
      const z = { opacity: fin[n.id()] };
      if (!red && n.hasClass('dom')) { const w = n.numericStyle('width'), h = n.numericStyle('height'); sc.set(n, { width: w * 0.4, height: h * 0.4 }); z.width = w; z.height = h; }
      sc.anim(n, z, dur);
    };
    const drawIn = (e, dur) => {
      if (!red && solid(e)) { sc.set(e, { opacity: fin[e.id()] }); drawLine(sc, e, dur, 0, false); }
      else { sc.set(e, { opacity: 0 }); sc.anim(e, { opacity: fin[e.id()] }, dur); }
    };
    // start (snapshot 0): what is not there yet goes out (opacity only); lines of snapshot 0 stay
    c.batch(() => {
      nodes.filter(n => bornAt(n) > 0).forEach(n => { sc.set(n, { opacity: fin[n.id()] }); sc.anim(n, { opacity: 0 }, fade); });
      edges.filter(e => eBorn[e.id()] > 0).forEach(e => { sc.set(e, { opacity: fin[e.id()] }); sc.anim(e, { opacity: 0 }, fade); });
    });
    caption(text(0), 0);
    for (let k = 1; k <= last; k++) sc.at(k * step, () => {
      c.batch(() => {
        nodes.filter(n => bornAt(n) === k).forEach(n => { n.stop(true, false); appear(n, grow); });
        edges.filter(e => eBorn[e.id()] === k).forEach(e => { e.stop(true, false); drawIn(e, k === last ? draw : step); });
      });
      caption(text(k), k);
    });
    sc.at(tEnd + 40, () => end(sc.job));
    job(() => caption(''), tEnd + 1500, 'caption');  // the last caption stays a moment, any input clears it
    stats.replay = { at: Math.round(now()), snapshots: snaps.length, step, ms: tEnd, born: st.map(n => born[n.id()]), lines: edges.map(e => eBorn[e.id()]) };
    return sc.job.promise.then(() => true);
  }

  /* ---------- wiring: interrupts, the replay button, the entrance after boot */
  if (W && typeof W.addEventListener === 'function') ['pointerdown', 'keydown', 'wheel'].forEach(t => W.addEventListener(t, () => stopAll(t), { capture: true, passive: true }));
  function bindReplay() {
    if (typeof document === 'undefined' || !document.querySelector || SNAPS().length < 2) return;
    let b = document.querySelector('[data-replay]');
    if (!b && document.querySelector('.hist-play')) return;  // the shell's Replay button calls Motion.replay() itself
    if (!b) {  // no slot from the shell: put the button in the map header (never over the map)
      const head = document.querySelector('#view-overview .map-h');
      if (!head) return;
      const wrap = document.createElement('span'); wrap.className = 'replay';
      b = document.createElement('button'); b.type = 'button'; b.className = 'link'; b.setAttribute('data-replay', '');
      const cap = document.createElement('span'); cap.className = 'replay-cap tnum'; cap.setAttribute('data-replay-cap', ''); cap.setAttribute('aria-live', 'polite'); cap.hidden = true;
      wrap.append(b, ' ', cap); head.append(wrap);
    }
    if (!b.textContent.trim()) b.textContent = `Replay ${SNAPS()[0].date.slice(0, 4)} \u2192 today`;
    b.addEventListener('click', () => replay());
  }
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(() => { try { bindReplay(); drawIn(); } catch (e) { if (typeof console !== 'undefined') console.warn('motion:', e && e.message); } });

  return { drawIn, trace, replay, stop, morph, running: () => jobs.length > 0, stats };
})();
