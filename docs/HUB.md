# `repojudge hub` (prototype, branch `ziya/proto-serve` only)

A local, password-protected web page: sign in, add any git repository (HTTPS or SSH URL, optional A/B), and the hub
clones it and runs the repojudge pipeline in the background with live progress. Every finished report opens in the
same Aletheia design, with Analyze live, and the app name in the header switches between repositories.

**Prototype only:** this branch is never merged into `stable/main` and never opened as a PR.
`repojudge serve` (Analyze live for one report, Soner) is a different command and stays as it is.

```
uv run repojudge hub --add-user NAME      # once: asks the password in the terminal
uv run repojudge hub [--port 8781] [--workdir ~/.repojudge/hub]
# then open http://127.0.0.1:8781/ and sign in
```

## Rules

- Binds `127.0.0.1` only; the `Host` header must be `127.0.0.1:<port>` or `localhost:<port>`.
- Sign-in: accounts only from the terminal (`--add-user`), stored as PBKDF2-SHA256 (600 000 iterations, random salt)
  in `<workdir>/users.json`. A session is a random token in an `HttpOnly; SameSite=Strict` cookie, 12 h, in memory
  (a restart logs everyone out). A failed sign-in waits 1 s. Pages without a session redirect to `/login`, the API
  answers 401.
- Every POST needs `Content-Type: application/json` and `X-Repojudge: 1`. No CORS headers.
- Git uses the user's own git / ssh setup and never prompts (`GIT_TERMINAL_PROMPT=0`, `GCM_INTERACTIVE=never`,
  ssh `BatchMode=yes` unless `core.sshCommand` is set). URLs with credentials are refused.
- No code of the cloned repository is run: `git clone --no-checkout`, analysis reads git objects only.
- One job at a time, FIFO queue.

## Pipeline of one job (`commands/hub_jobs.py`)

| Step | Command | Core | Feeds |
|---|---|---|---|
| Clone or fetch | `git clone --no-checkout` / `git fetch` (branches + tags) | yes | |
| Analyze | `repojudge analyze <clone> --rev B` | yes | Overview, Findings, run.json |
| Before/after snapshots | `repojudge drift <clone> --from F --to B` | no | Before/after AI |
| Judge | `repojudge judge <clone> --a A --b B` | yes | Judge data, PR X-ray, index.html |
| Before/after verdict | `repojudge drift-judge <clone>` | no | Before/after AI verdict (LLM) |
| Build report | `python -c "…hub_rerender import main…" OUT CLONE` (not `-m`: see `hub_jobs.RERENDER`) | yes | index.html with all of the above |

A failed core step fails the job; any other step is shown as a warning and the report is built without it.
"How it works" stays illustrative (its own replay), so `robust`, `selftest` and `fix-audit` are not run.

Dates: an empty A is 12 months before today, or the first commit of a younger repository; B defaults to `HEAD`.
F is 2023-03-01 or the day after the first commit; with less history the snapshot step is skipped. Judge reads
12 months of history before A, or from the first commit of a younger repository.

## Work directory (`--workdir`, default `~/.repojudge/hub`)

```
registry.json   users.json   hub.lock
repos/<id>/     the clone          out/<id>/     the report folder (index.html, judge.json, drift.json, caches)
logs/<job>.log  stdout + stderr of one job
```

## Routes (`commands/hub.py`)

| Route | Session | |
|---|---|---|
| `GET /login`, `GET /api/login-state`, `GET /hub/{login.html,login.js,hub.css,aletheia.css}`, `GET /hub/fonts/*` | no | sign-in page |
| `POST /login` `{user, password}`, `POST /logout` | no | session cookie |
| `GET /` | yes | the board (`frontend/hub/board.html`) |
| `GET /api/me`, `GET /api/repos`, `GET /api/jobs/<id>` | yes | |
| `POST /api/repos` `{url, a?, b?}`, `POST /api/repos/<id>/refresh`, `POST /api/jobs/<id>/cancel` | yes | |
| `GET /r/<id>/` | yes | the report, with `window.RJ_API_BASE` in `<head>` and `/hub/nav.js` before `</body>` |
| `GET /r/<id>/api/health`, `POST /r/<id>/api/analyze`, `GET /r/<id>/api/jobs/<job>` | yes | Analyze live of that repo (`commands/hub_live.py`, reuses `commands/serve.py`) |

`/hub/aletheia.css` is the report's own stylesheet (tokens + `CSS_FILES` of `report/render.py`), so the board and the
sign-in page share the report's design.

## Navigation

`frontend/hub/nav.js` (board and every report) turns the app name "Aletheia" in the header into a menu button:
Main board, the repositories with a finished report (the current one marked), the signed-in user, Log out.
