// Shared headless-Chrome helpers for ui_probe.mjs and t2_click.mjs (puppeteer-core + system Chrome).
import puppeteer from 'puppeteer-core';
import { pathToFileURL } from 'node:url';
import path from 'node:path';

export const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const READY_TIMEOUT_MS = 6000;

// opts (v2 probes): width/height of the viewport (default 1440x900 as in v1), query appended to the file URL ('?demo=1')
export async function open(file, opts = {}) {
  const { width = 1440, height = 900, query = '' } = opts;
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: 'new', args: ['--no-sandbox'] });
  const page = await browser.newPage();
  await page.setViewport({ width, height });
  const errors = [];
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  // v2 readiness: the app sets window.__ready = true once the map is interactive; record when (ms after the load event)
  await page.evaluateOnNewDocument(() => { let v; Object.defineProperty(window, '__ready', { configurable: true, get: () => v,
    set: (x) => { v = x; if (x === true && window.__readyAt == null) window.__readyAt = performance.now(); } }); });
  await page.goto(pathToFileURL(path.resolve(file)).href + query, { waitUntil: 'load', timeout: 120000 });
  const ready = { ok: true, ms: null };
  try { await page.waitForFunction(() => window.__ready === true, { timeout: READY_TIMEOUT_MS, polling: 50 }); }
  catch { ready.ok = false; errors.push(`not ready: window.__ready !== true ${READY_TIMEOUT_MS} ms after load`); }
  if (ready.ok) ready.ms = await page.evaluate(() => Math.max(0, Math.round(window.__readyAt - performance.getEntriesByType('navigation')[0].loadEventEnd)));
  await page.evaluate(() => document.fonts.ready.then(() => true));
  await page.evaluate(() => {
    // visible = laid out, non-zero box, not inside a hidden ancestor, not transparent
    window.__vis = (e) => { if (!e) return false; const r = e.getBoundingClientRect(); if (r.width <= 0 || r.height <= 0) return false;
      for (let x = e; x; x = x.parentElement) { if (x.hidden) return false; const s = getComputedStyle(x); if (s.display === 'none' || s.visibility === 'hidden' || s.opacity === '0') return false; } return true; };
    // in view = visible, box fully inside the viewport (1 px tolerance) and inside every clipping ancestor
    // (overflow hidden/auto/scroll/clip), and the element (or a descendant) is what a click at its centre hits
    window.__inview = (e) => { if (!window.__vis(e)) return false; const r = e.getBoundingClientRect(), t = 1;
      if (r.top < -t || r.left < -t || r.bottom > innerHeight + t || r.right > innerWidth + t) return false;
      for (let x = e.parentElement; x && x !== document.documentElement; x = x.parentElement) { const s = getComputedStyle(x);
        if (/hidden|auto|scroll|clip/.test(s.overflowX + ' ' + s.overflowY)) { const q = x.getBoundingClientRect();
          if (r.top < q.top - t || r.left < q.left - t || r.bottom > q.bottom + t || r.right > q.right + t) return false; } }
      const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!h && (h === e || e.contains(h)); };
    // a code line is in view when its full height and its start (first 40 px, or all of it if shorter) are inside the
    // viewport and every clipping ancestor, and a click at its start hits it (long lines may run on, clipped, to the right)
    window.__lineinview = (e) => { if (!window.__vis(e)) return false; const r = e.getBoundingClientRect(), t = 1, w = Math.min(40, r.width);
      const ok = (q) => r.top >= q.top - t && r.bottom <= q.bottom + t && r.left >= q.left - t && r.left + w <= q.right + t;
      if (!ok({ top: 0, left: 0, bottom: innerHeight, right: innerWidth })) return false;
      for (let x = e.parentElement; x && x !== document.documentElement; x = x.parentElement) { const s = getComputedStyle(x);
        if (/hidden|auto|scroll|clip/.test(s.overflowX + ' ' + s.overflowY) && !ok(x.getBoundingClientRect())) return false; }
      const h = document.elementFromPoint(r.left + w / 2, r.top + r.height / 2); return !!h && (h === e || e.contains(h)); };
  });
  return { browser, page, errors, ready };
}

// real mouse click at the element's centre where it is now (no scrolling); null if it has no box
export async function clickHere(page, handle) {
  const b = await handle.boundingBox();
  if (!b) return null;
  await page.mouse.click(b.x + b.width / 2, b.y + b.height / 2);
  return b;
}

// real mouse click at the centre of a visible element (hit-testing included)
export async function clickEl(page, handle) {
  await handle.evaluate((e) => e.scrollIntoView({ block: 'center' }));
  await sleep(150);
  const b = await handle.boundingBox();
  if (!b) return false;
  await page.mouse.click(b.x + b.width / 2, b.y + b.height / 2);
  return true;
}

export async function tab(page, id) {
  const h = await page.$('#' + id);
  if (!h || !(await h.evaluate((e) => window.__vis(e)))) return false;
  await clickEl(page, h);
  await sleep(800);
  return true;
}

// real click on a cytoscape node: rendered position -> page coordinates
export async function clickNode(page, cyVar, sel) {
  const pt = await page.evaluate((cyVar, sel) => {
    const c = window.eval(cyVar); if (!c) return null;
    const n = (sel.startsWith('id=') ? c.getElementById(sel.slice(3)) : c.$(sel)).filter((x) => x.visible())[0]; if (!n) return null;
    const r = c.container().getBoundingClientRect(); const p = n.renderedPosition();
    return { x: r.left + p.x, y: r.top + p.y, id: n.id() };
  }, cyVar, sel);
  if (!pt) return null;
  await page.mouse.click(pt.x, pt.y);
  return pt.id;
}

// highlighted node ids (visible graph containers only) and visible cited code lines with their file
export const STATE = `(() => { const hl = []; for (const c of [typeof cy !== 'undefined' ? cy : null, typeof dm !== 'undefined' ? dm : null, typeof dcy !== 'undefined' ? dcy : null]) {
  if (!c) continue; const el = c.container(); if (!el || !window.__vis(el)) continue; const r = el.getBoundingClientRect(); if (r.width < 50 || r.height < 50) continue;
  c.nodes('.hl').filter(x => x.visible() && x.style('opacity') > 0.5).forEach(n => hl.push(n.id())); }
  const lines = [...document.querySelectorAll('pre.code .ln.hit')].filter(e => window.__vis(e) && (e.querySelector('.tx') || e).textContent.trim().length > 0);
  const files = [...new Set(lines.map(e => { const p = e.closest('pre.code'); const l = p && p.getAttribute('aria-label') || ''; return l.replace(/ lines \\d+ to \\d+$/, ''); }))];
  const panels = [...document.querySelectorAll('pre.code')].filter(p => window.__vis(p)).map(p => ({ label: p.getAttribute('aria-label') || '',
    rows: [...p.querySelectorAll('.ln')].slice(0, 400).map(l => ({ no: (l.querySelector('.no') || {}).textContent || null, tx: (l.querySelector('.tx') || {}).textContent ?? null,
      hit: l.classList.contains('hit'), cut: l.classList.contains('cut') })) }));
  return { hl_ids: hl, hl_nodes: hl.length, code_lines: lines.length, code_files: files, code_panels: panels }; })()`;

export const CLEAR = `(() => { for (const c of [typeof cy !== 'undefined' ? cy : null, typeof dm !== 'undefined' ? dm : null, typeof dcy !== 'undefined' ? dcy : null]) if (c) c.elements().removeClass('hl');
  document.querySelectorAll('pre.code').forEach(p => p.remove()); })()`;
