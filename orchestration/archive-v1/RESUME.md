# RESUME — read this first if you are a new/restarted session
1. `cd ~/Vaults/HackaTUM-counterproof && git status && git log --oneline -5`; `git worktree list`; read MASTER_PLAN, PROJECT_STATE, AGENT_TASKS (this folder).
2. `touch orchestration/HEARTBEAT` (and keep touching it every few minutes while you work).
3. For each feature in AGENT_TASKS not merged: check its worktree (`~/Vaults/HackaTUM-wt/<feat>`), its report in `orchestration/reports/`, run `uv run pytest -q` there. If done+green → review diff, merge into `soner/counterproof-code`, push. If unfinished → continue it yourself or dispatch a Claude subagent (Codex may be out of quota: check `codex exec "say ok"` once).
4. Then next item in FEATURE_BACKLOG / Wave 2 in MASTER_PLAN.
5. Keep the vault note `~/Vaults/HackaTUM/06-Agents/runs/orchestrator-2026-11-28-Soner.md` current; append status lines to `~/Vaults/HackaTUM/00-Hub/Current Status.md`; commit + push vault main.
6. Never touch `samet/*` branches. No attribution trailers. No secrets in git.
## Next actions (10:22)
- Merged + pushed on `soner/counterproof-code`: llm-proxy, multirepo (manifest rules), judge-ux, rules-on-a, selftest (+2 fixes), guardrails, bonus-all-repos. 90 tests.
- Running: subagent on `soner/feat-delta-dsm` (worktree ~/Vaults/HackaTUM-wt/delta-dsm). When done: verify tests + hash, push, merge, push.
- Then: demo script + Devpost text (08-Pitch in vault), results/ folder for 3 repos. Real LLM calls blocked on the CHECK24 key.
- Codex stalled overnight: do not use it again without a 2-minute smoke test.
