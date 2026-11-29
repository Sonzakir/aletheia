/* Login page of `repojudge hub` (commands/hub.py POST /login): user name + password -> session cookie -> board. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const HEADERS = { 'Content-Type': 'application/json', 'X-Repojudge': '1' };

  fetch('/api/login-state').then(r => r.json()).then(s => { if (!s.has_users) $('login-nousers').hidden = false; }).catch(() => {});

  $('login-form').addEventListener('submit', ev => {
    ev.preventDefault();
    const err = $('login-error'), btn = $('login-submit');
    err.hidden = true;
    btn.disabled = true;
    btn.textContent = 'Signing in…';
    fetch('/login', { method: 'POST', headers: HEADERS, credentials: 'same-origin',
      body: JSON.stringify({ user: $('login-user').value.trim(), password: $('login-password').value }) })
      .then(r => r.json().then(j => ({ ok: r.ok, j })))
      .then(({ ok, j }) => {
        if (ok) { location.replace('/'); return; }
        err.textContent = (j && j.error) || 'Sign in failed.';
        err.hidden = false;
        $('login-password').value = '';
        $('login-password').focus();
      })
      .catch(() => { err.textContent = 'The hub does not answer. Is it still running?'; err.hidden = false; })
      .finally(() => { btn.disabled = false; btn.textContent = 'Sign in'; });
  });
})();
