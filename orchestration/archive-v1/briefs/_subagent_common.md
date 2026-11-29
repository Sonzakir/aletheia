Rules for every feature subagent (hackaTUM 2026, CHECK24 "visualise and judge a codebase"; Python package `repojudge`, uv, Python 3.12; vanilla JS UI in `src/repojudge/static/`):
- Work ONLY in your git worktree (given in your task); `cd` there in every Bash command. Read `README.md`, `JUDGE.md`, then only the code you need. Start coding within 10 minutes.
- After EVERY commit: `git push origin <your branch>` (only your branch). Never force-push. Never touch other branches/worktrees or any `samet/*` branch. Never modify `~/hackatum-repos/*` (read-only full clones; use temp clones/worktrees under /tmp if you must write).
- Plain commit messages; no Co-authored-by, no AI attribution. Never commit secrets.
- `uv run pytest -q` must pass at the end (95 tests on the base). Add tests for what you build; no real network or LLM calls in tests.
- Determinism: same input → same judge.json `hash`. If your feature is meant to change the ranking, say exactly why and report the hash before/after; otherwise the hash must stay identical.
- Verify on real data: Artemis `uv run repojudge judge ~/hackatum-repos/artemis --a 2025-03-01 --b d8fc4519 --no-gh --out /tmp/<feature>-artemis` (~70 s; fresh folder). Keycloak: `--b 94ec569eb1`, n8n: `--b fb1aec9c26`.
- Methods read like pseudocode: split multi-step functions into verb-first helpers whose names say everything they do; booleans start with is_/has_/can_.
- No fake results. Label anything unverified, mocked, or blocked (e.g. needs the LLM key) as such.
- Finish with `orchestration/reports/<feature>.md` (≤ 25 lines: what, how to run, real numbers, pytest line, not done), commit, push, and reply in ≤ 10 lines with the final commit SHA.
