/* Board of `repojudge hub` (docs/HUB.md): add form, one row per repository with its pipeline steps while a job runs.
   Polls GET /api/repos (1.5 s while a job is queued or running, else 10 s); rows are updated in place by id so an open
   log and form input survive a poll. Server data only via textContent / createElement. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const HEADERS = { 'Content-Type': 'application/json', 'X-Repojudge': '1' };
  const FAST = 1500, SLOW = 10000;
  const ACTIVE = new Set(['queued', 'running']);
  const rows = new Map();
  let timer = null, pollSeq = 0, lastData = null;

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function dur(s) {
    if (s == null) return '';
    s = Math.round(s);
    return s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${Math.floor(s / 3600)}h ${Math.floor(s % 3600 / 60)}m`;
  }
  function when(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    return isNaN(d) ? '' : d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  }
  function post(url, body) {
    return fetch(url, { method: 'POST', headers: HEADERS, credentials: 'same-origin', body: JSON.stringify(body || {}) })
      .then(r => {
        if (r.status === 401) { location.replace('/login'); throw new Error('log in first'); }
        return r.json().then(j => ({ ok: r.ok, status: r.status, j }));
      });
  }

  /* ---------- add form */
  function toggleAdd(open) {
    $('add-panel').hidden = !open;
    $('add-toggle').setAttribute('aria-expanded', String(open));
    if (open) $('add-url').focus();
  }
  $('add-toggle').addEventListener('click', () => toggleAdd($('add-panel').hidden));
  $('add-cancel').addEventListener('click', () => toggleAdd(false));
  $('add-form').addEventListener('submit', ev => {
    ev.preventDefault();
    const err = $('add-error'), btn = $('add-submit');
    err.hidden = true;
    btn.disabled = true;
    post('/api/repos', { url: $('add-url').value.trim(), a: $('add-a').value.trim(), b: $('add-b').value.trim() })
      .then(({ ok, j }) => {
        if (!ok) { err.textContent = j.error || 'Could not add this repository.'; err.hidden = false; return; }
        $('add-form').reset();
        toggleAdd(false);
        poll();
      })
      .catch(e => { err.textContent = e.message; err.hidden = false; })
      .finally(() => { btn.disabled = false; });
  });

  /* ---------- rows */
  function buildRow(id) {
    const li = el('li', 'hb-repo');
    li.dataset.repoId = id;
    const head = el('div', 'hb-repo-head');
    const name = el('a', 'hb-name');
    const pill = el('span', 'hb-pill');
    const url = el('span', 'hb-url');
    const meta = el('span', 'hb-meta');
    const titles = el('div', 'hb-titles');
    const line = el('div', 'hb-line');
    line.append(name, pill);
    titles.append(line, url, meta);
    const actions = el('div', 'hb-repo-actions');
    const open = el('a', 'hb-btn', 'Open report');
    const refresh = el('button', 'hb-btn', 'Refresh');
    refresh.type = 'button';
    refresh.addEventListener('click', () => {
      refresh.disabled = true;
      post(`/api/repos/${encodeURIComponent(id)}/refresh`).then(({ ok, j }) => {
        if (!ok) alertRow(rec, j.error || 'Refresh refused.');
        poll();
      }).catch(() => poll());
    });
    actions.append(open, refresh);
    head.append(titles, actions);
    const prog = el('div', 'hb-progress');
    prog.hidden = true;
    const steps = el('ol', 'hb-steps');
    const time = el('p', 'hb-time');
    const bar = el('div', 'hb-bar');
    bar.setAttribute('role', 'progressbar');
    bar.setAttribute('aria-label', 'Elapsed against the last run');
    const fill = el('span', 'hb-bar-fill');
    bar.append(fill);
    const msg = el('p', 'hb-error');
    msg.hidden = true;
    const log = el('details', 'hb-log');
    const sum = el('summary', null, 'Log');
    const pre = el('pre', 'hb-logtext');
    log.append(sum, pre);
    const cancel = el('button', 'hb-btn hb-danger', 'Cancel');
    cancel.type = 'button';
    cancel.addEventListener('click', () => {
      if (rec.jobId) post(`/api/jobs/${encodeURIComponent(rec.jobId)}/cancel`).then(poll, poll);
    });
    prog.append(steps, time, bar, msg, log, cancel);
    li.append(head, prog);
    const rec = { li, name, pill, url, meta, open, refresh, prog, steps, time, bar, fill, msg, log, pre, cancel,
                  jobId: null, autoOpened: false };
    return rec;
  }
  function alertRow(rec, text) {
    rec.msg.textContent = text;
    rec.msg.hidden = false;
    rec.prog.hidden = false;
  }

  function updateRow(rec, entry, job) {
    const running = job && ACTIVE.has(job.state);
    const status = running ? (job.state === 'queued' ? 'queued' : 'running') : entry.status || 'new';
    rec.name.textContent = entry.name || entry.id;
    if (entry.has_report) rec.name.href = `/r/${encodeURIComponent(entry.id)}/`; else rec.name.removeAttribute('href');
    rec.pill.textContent = status;
    rec.pill.className = `hb-pill st-${status}`;
    rec.url.textContent = entry.url || '';
    const run = entry.last_run || {};
    const a = run.a_sha ? run.a_sha.slice(0, 8) : entry.a || '12 months ago';
    const b = run.b_sha ? run.b_sha.slice(0, 8) : entry.b || 'HEAD';
    const last = run.finished ? `last run ${when(run.finished)} · ${dur(run.seconds)}` : '';
    rec.meta.textContent = [`${a} → ${b}`, last].filter(Boolean).join(' · ');
    if (entry.has_report) { rec.open.href = `/r/${encodeURIComponent(entry.id)}/`; rec.open.removeAttribute('aria-disabled'); }
    else { rec.open.removeAttribute('href'); rec.open.setAttribute('aria-disabled', 'true'); }
    rec.refresh.disabled = running || ACTIVE.has(entry.status);
    rec.jobId = job ? job.id : null;
    updateProgress(rec, entry, job, running);
  }

  function updateProgress(rec, entry, job, running) {
    const failed = (job && job.state === 'failed') || (!job && entry.status === 'failed');
    const warned = job && !running && (job.steps || []).some(s => s.state === 'failed');
    rec.prog.hidden = !(running || failed || warned);
    rec.cancel.hidden = !running;
    if (rec.prog.hidden) return;
    rec.steps.replaceChildren(...((job && job.steps) || []).map(s => {
      const li = el('li', `hb-step is-${s.state}`);
      li.dataset.step = s.key;
      li.append(el('span', 'hb-step-dot'), el('span', 'hb-step-label', s.label));
      const extra = s.state === 'running' && s.key === 'clone' && job.clone_pct ? `${job.clone_pct}%` : dur(s.seconds);
      if (extra) li.append(el('span', 'hb-step-time', extra));
      if (s.error) li.title = s.error;
      if (s.state === 'running') li.setAttribute('aria-current', 'step');
      return li;
    }));
    if (job && job.state === 'queued') rec.time.textContent = `Waiting, place ${job.position} in the queue`;
    else if (job && job.elapsed != null) rec.time.textContent = job.estimate ? `${dur(job.elapsed)} of about ${dur(job.estimate)}` : `${dur(job.elapsed)} so far`;
    else rec.time.textContent = '';
    rec.bar.hidden = !(running && job.estimate);
    if (!rec.bar.hidden) {
      const pct = Math.min(99, Math.round(100 * job.elapsed / job.estimate));
      rec.fill.style.width = `${pct}%`;
      rec.bar.setAttribute('aria-valuenow', String(pct));
    }
    const warnings = job ? (job.steps || []).filter(s => s.state === 'failed' && s.error) : [];
    const error = (job && job.error) || (!job && (entry.last_run || {}).error) || '';
    const text = error || (warnings.length ? `Built without: ${warnings.map(s => `${s.label} (${s.error})`).join('; ')}` : '');
    rec.msg.textContent = text;
    rec.msg.hidden = !text;
    rec.msg.className = error ? 'hb-error' : 'hb-warn';
    const tail = job && job.log_tail ? job.log_tail.join('\n') : '';
    rec.log.hidden = !tail;
    if (rec.pre.textContent !== tail) rec.pre.textContent = tail;
    if (failed && !rec.autoOpened) { rec.log.open = true; rec.autoOpened = true; }
  }

  function render(data) {
    lastData = data;
    const list = $('repo-list');
    const ids = new Set();
    for (const entry of data.repos) {
      ids.add(entry.id);
      let rec = rows.get(entry.id);
      if (!rec) { rec = buildRow(entry.id); rows.set(entry.id, rec); }
      updateRow(rec, entry, data.jobs[entry.id]);
      list.append(rec.li);  // keeps the server's order (by name); moving a node keeps its state
    }
    for (const [id, rec] of rows) if (!ids.has(id)) { rec.li.remove(); rows.delete(id); }
    $('repos-empty').hidden = data.repos.length > 0;
  }

  /* ---------- polling */
  function poll() {
    clearTimeout(timer);
    const seq = ++pollSeq;
    fetch('/api/repos', { credentials: 'same-origin' })
      .then(r => { if (r.status === 401) { location.replace('/login'); throw new Error('401'); } return r.json(); })
      .then(data => {
        if (seq !== pollSeq) return;
        $('conn-status').textContent = '';
        render(data);
        const busy = Object.values(data.jobs).some(j => ACTIVE.has(j.state));
        timer = setTimeout(poll, busy ? FAST : SLOW);
      })
      .catch(() => {
        if (seq !== pollSeq) return;
        $('conn-status').textContent = 'Hub not reachable, retrying…';
        timer = setTimeout(poll, SLOW);
      });
  }
  setInterval(() => {  // count elapsed time up between polls
    if (!lastData) return;
    for (const j of Object.values(lastData.jobs)) if (j.state === 'running' && j.elapsed != null) j.elapsed += 1;
    for (const e of lastData.repos) { const rec = rows.get(e.id); const j = lastData.jobs[e.id]; if (rec && j && j.state === 'running') updateProgress(rec, e, j, true); }
  }, 1000);
  poll();
})();
