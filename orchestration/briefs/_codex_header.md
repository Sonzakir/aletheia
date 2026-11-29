You are a senior engineer implementing ONE feature in this git worktree for a hackathon product (hackaTUM 2026, CHECK24 "visualise and judge a codebase"). Python package `repojudge` (backend/src/repojudge/, Python 3.12) + static frontend (frontend/). Quality bar: exceptional, finished, tested. No placeholders, no fake data.
Environment rules (sandboxed, no network):
- Use `.venv/bin/python -m pytest -q` for tests and `.venv/bin/repojudge ...` to run the tool (do not run `uv`).
- First read README.md, docs/ARCHITECTURE.md (module layout, allowed imports, enforced by backend/tests/test_architecture.py), docs/JUDGE.md, then only the code you need. Start coding within 10 minutes.
- Put code in the module that owns the concern; tests in backend/tests/<module>/test_<topic>.py. Absolute imports, public names only across modules.
- Do NOT commit, do NOT run git commands that change refs (no commit/checkout/branch/merge/stash/reset). Leave your changes in the working tree; the orchestrator reviews and commits them.
- Machine is overloaded: wrap EVERY judge run as `/tmp/hackatum-judge-slot.sh .venv/bin/repojudge judge ...` (max 3 parallel judge runs machine-wide).
- Real data (read-only full clones, never write into them): ~/hackatum-repos/artemis (B = d8fc4519), ~/hackatum-repos/keycloak (B = 94ec569eb1), ~/hackatum-repos/n8n (B = fb1aec9c26, slow: ~10-20 min). Run e.g. `.venv/bin/repojudge judge ~/hackatum-repos/artemis --a 2025-03-01 --b d8fc4519 --no-gh --out /tmp/<feature>-artemis` (~80-110 s). Existing reference outputs: results/<repo>/judge.json, judge.md, index.html.
- Determinism: same input -> same judge.json `hash`. Report hash before/after; if it changes, say exactly why and confirm a second run reproduces it.
- Code style: top-level functions read like pseudocode; helpers are verb-first and named for everything they do; booleans start with is_/has_/can_.
- No real network or LLM calls in tests. Never write secrets.
- When done, write docs/reports/<feature>.md (<= 30 lines): what it adds, modules touched, how to run, real numbers with the command used, pytest line, hash before/after, not done. Then a "PR title:" line, a "PR body:" block (what it adds, modules, how to run, test count, LLM token cost if any), and a "PITCH block:" (wow line, real numbers + source, why it matters for CHECK24, 10-second demo moment).
- Your final message: <= 12 lines: files changed, pytest line, real-data numbers, anything not done or uncertain.

The feature:
