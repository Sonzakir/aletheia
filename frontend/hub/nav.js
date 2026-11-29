/* Navigation of `repojudge hub` (docs/HUB.md), on the board and injected into every report: the app name "Aletheia" in
   the header becomes a button that opens a menu: Main board, the analyzed repositories (current one marked), log out.
   Self-contained (own styles, rjn-* classes); server data only via textContent. Without /api/repos the menu still has
   Main board and Log out. */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;
  const HEADERS = { 'Content-Type': 'application/json', 'X-Repojudge': '1' };
  const current = (window.RJ_HUB && window.RJ_HUB.repo) || null;

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function addStyles() {
    const css = `
.rjn-brand { display: inline-flex; align-items: center; gap: 6px; background: none; border: 0; padding: 4px 6px; margin: -4px -6px;
  border-radius: var(--radius-m, 6px); font: inherit; font-size: 14px; font-weight: 650; color: var(--ink-1, #0a0a0b); cursor: pointer; }
.rjn-brand:hover, .rjn-brand[aria-expanded="true"] { background: var(--surface-sunk, #fafafa); }
.rjn-brand svg { width: 10px; height: 10px; color: var(--ink-3, #62626a); transition: transform .12s; }
.rjn-brand[aria-expanded="true"] svg { transform: rotate(180deg); }
.rjn-menu { position: fixed; z-index: 1000; min-width: 260px; max-width: min(380px, calc(100vw - 24px)); max-height: min(70vh, 520px); overflow: auto;
  background: #fff; border: 1px solid var(--rule-1, #e2e2e6); border-radius: var(--radius-l, 8px); padding: 6px; margin: 0;
  font: 400 13px/1.35 var(--font-sans, system-ui, sans-serif); color: var(--ink-1, #0a0a0b); box-shadow: 0 8px 24px rgba(10,10,11,.08); }
.rjn-menu[hidden] { display: none; }
.rjn-item { display: flex; align-items: center; gap: 8px; width: 100%; padding: 7px 10px; border: 0; border-radius: var(--radius-m, 6px); background: none;
  color: inherit; text-decoration: none; text-align: left; font: inherit; cursor: pointer; }
.rjn-item:hover, .rjn-item:focus-visible { background: var(--surface-sunk, #fafafa); outline: none; }
.rjn-item[aria-current="page"] { background: var(--fix-wash, #eef0ff); color: var(--fix, #4338ca); font-weight: 600; }
.rjn-item .rjn-sub { margin-left: auto; color: var(--ink-3, #62626a); font-size: 12px; white-space: nowrap; }
.rjn-item .rjn-name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rjn-head { padding: 8px 10px 4px; color: var(--ink-3, #62626a); font-size: 11px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; }
.rjn-sep { height: 1px; background: var(--rule-2, #ececee); margin: 6px 4px; }
.rjn-empty { padding: 6px 10px; color: var(--ink-3, #62626a); }
.rjn-ico { width: 14px; height: 14px; flex: none; color: var(--ink-3, #62626a); }`;
    const s = el('style');
    s.textContent = css;
    document.head.append(s);
  }

  function icon(path) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 16 16');
    svg.setAttribute('class', 'rjn-ico');
    svg.setAttribute('aria-hidden', 'true');
    const p = document.createElementNS(ns, 'path');
    p.setAttribute('d', path);
    p.setAttribute('fill', 'none');
    p.setAttribute('stroke', 'currentColor');
    p.setAttribute('stroke-width', '1.5');
    p.setAttribute('stroke-linecap', 'round');
    p.setAttribute('stroke-linejoin', 'round');
    svg.append(p);
    return svg;
  }
  const GRID = 'M2.5 2.5h4.5v4.5h-4.5zM9 2.5h4.5v4.5h-4.5zM2.5 9h4.5v4.5h-4.5zM9 9h4.5v4.5h-4.5z';
  const OUT = 'M6 2.5h-3.5v11h3.5M10.5 5l3 3-3 3M13.5 8h-7';

  function install() {
    const brand = document.querySelector('header.top .brand');
    if (!brand || brand.dataset.rjn) return;
    addStyles();
    const btn = el('button', 'brand rjn-brand');
    btn.type = 'button';
    btn.dataset.rjn = '1';
    btn.id = 'rjn-brand';
    btn.setAttribute('aria-haspopup', 'menu');
    btn.setAttribute('aria-expanded', 'false');
    btn.setAttribute('aria-controls', 'rjn-menu');
    btn.title = 'Switch repository or go to the main board';
    btn.append(document.createTextNode(brand.textContent || 'Aletheia'));
    const chev = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    chev.setAttribute('viewBox', '0 0 10 10');
    chev.setAttribute('aria-hidden', 'true');
    const cp = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    cp.setAttribute('d', 'M2 3.5l3 3 3-3');
    cp.setAttribute('fill', 'none');
    cp.setAttribute('stroke', 'currentColor');
    cp.setAttribute('stroke-width', '1.5');
    chev.append(cp);
    btn.append(chev);
    brand.replaceWith(btn);

    const menu = el('div', 'rjn-menu');
    menu.id = 'rjn-menu';
    menu.setAttribute('role', 'menu');
    menu.setAttribute('aria-label', 'Repositories');
    menu.hidden = true;
    document.body.append(menu);

    function items() { return [...menu.querySelectorAll('.rjn-item')]; }
    function place() {
      const r = btn.getBoundingClientRect();
      menu.style.top = `${Math.round(r.bottom + 6)}px`;
      menu.style.left = `${Math.max(12, Math.round(r.left - 6))}px`;
    }
    function close(focus) {
      if (menu.hidden) return;
      menu.hidden = true;
      btn.setAttribute('aria-expanded', 'false');
      if (focus) btn.focus();
    }
    function open() {
      fill(null, null);
      place();
      menu.hidden = false;
      btn.setAttribute('aria-expanded', 'true');
      Promise.all([
        fetch('/api/repos', { credentials: 'same-origin' }).then(r => r.ok ? r.json() : null).catch(() => null),
        fetch('/api/me', { credentials: 'same-origin' }).then(r => r.ok ? r.json() : null).catch(() => null),
      ]).then(([repos, me]) => { if (!menu.hidden) { fill(repos, me); const f = items()[0]; if (f) f.focus(); } });
    }
    function fill(repos, me) {
      const board = el('a', 'rjn-item');
      board.href = '/';
      board.setAttribute('role', 'menuitem');
      if (!current) board.setAttribute('aria-current', 'page');
      board.append(icon(GRID), el('span', 'rjn-name', 'Main board'));
      const parts = [board, el('div', 'rjn-sep'), el('div', 'rjn-head', 'Repositories')];
      const done = repos ? repos.repos.filter(r => r.has_report) : null;
      if (done === null) parts.push(el('div', 'rjn-empty', 'Loading…'));
      else if (!done.length) parts.push(el('div', 'rjn-empty', 'No finished report yet.'));
      for (const r of done || []) {
        const a = el('a', 'rjn-item');
        a.href = `/r/${encodeURIComponent(r.id)}/`;
        a.setAttribute('role', 'menuitem');
        if (r.id === current) a.setAttribute('aria-current', 'page');
        const job = repos.jobs[r.id];
        const sub = job && (job.state === 'running' || job.state === 'queued') ? job.state : '';
        a.append(el('span', 'rjn-name', r.name || r.id));
        if (sub) a.append(el('span', 'rjn-sub', sub));
        parts.push(a);
      }
      parts.push(el('div', 'rjn-sep'));
      if (me && me.user) parts.push(el('div', 'rjn-empty', `Signed in as ${me.user}`));
      const out = el('button', 'rjn-item');
      out.type = 'button';
      out.setAttribute('role', 'menuitem');
      out.append(icon(OUT), el('span', 'rjn-name', 'Log out'));
      out.addEventListener('click', () => {
        fetch('/logout', { method: 'POST', headers: HEADERS, credentials: 'same-origin', body: '{}' })
          .finally(() => location.replace('/login'));
      });
      parts.push(out);
      menu.replaceChildren(...parts);
    }

    btn.addEventListener('click', () => (menu.hidden ? open() : close(false)));
    btn.addEventListener('keydown', ev => { if (ev.key === 'ArrowDown' && menu.hidden) { ev.preventDefault(); open(); } });
    menu.addEventListener('keydown', ev => {
      const list = items(), i = list.indexOf(document.activeElement);
      if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); close(true); }
      else if (ev.key === 'ArrowDown') { ev.preventDefault(); (list[i + 1] || list[0]).focus(); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); (list[i - 1] || list[list.length - 1]).focus(); }
      else if (ev.key === 'Tab') close(false);
    });
    document.addEventListener('click', ev => { if (!menu.contains(ev.target) && !btn.contains(ev.target)) close(false); }, true);
    window.addEventListener('resize', () => close(false));
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install); else install();
})();
