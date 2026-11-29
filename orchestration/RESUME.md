# RESUME — read this first if you are a fresh/resumed session
Updated: 2026-11-28 11:58 CET (real clock) by orchestrator v2 (desktop session "Hackathon orchestrator setup").
Paused because BOTH quotas ran out: Codex until 13:51, Claude 5-hour window until 13:50.

## 0. Safety checks (do these first)
- If `orchestration/STOP` exists: stop.
- If `orchestration/resume.pid` holds a live PID that is not you: another orchestrator runs; stop.
- `touch orchestration/ACTIVITY` now and at every checkpoint.
- `git -C ~/Vaults/HackaTUM pull --no-rebase`; read 00-Hub/Current Status.md (last 30 lines).
- Machine load is high: wrap every judge run as `/tmp/hackatum-judge-slot.sh <cmd>` (copy: orchestration/judge-slot.sh; max 3 parallel).

## 1. Where things are
- State: this folder (local branch `soner/orchestration`, worktree `~/Vaults/HackaTUM-wt/orch`). Commit at every checkpoint (new branches stay local, D5).
- stable/main = 59e2200 on origin (includes demo-hero, szz-jit, external-tools, ai-risk, Caused by PR, Structure tab domains; merged via PR #2 by Soner's 'Feature branch cleanup' session; soner/integration deleted).
- Assessment reports (done): reports/assess-judge-panel.md, codex-competitor.md, probe-n8n.md, blind-trial-probe.md (NO-GO). Summary in RESEARCH_FINDINGS.md.

## 2. Next actions (in order)
1. Resume wave 1 (all WIP commits on their branches, made by Codex, UNREVIEWED, tests may fail):
   - soner/feat-exact-evidence @ HackaTUM-wt/exact-evidence, brief briefs/exact-evidence.md (WIP: judge/evidence.py + test started)
   - soner/feat-verdict-decide @ HackaTUM-wt/verdict-decide, brief briefs/verdict-decide.md (WIP: verdict.py, decision_questions.py + tests, judge.js)
   - soner/feat-one-story @ HackaTUM-wt/one-story, brief briefs/one-story.md (WIP: 9 files)
   - soner/feat-said-vs-did @ HackaTUM-wt/said-vs-did, brief briefs/said-vs-did-backend.md, spec ~/Vaults/HackaTUM/06-Agents/runs/winning-feature-2026-11-28-Soner.md (approved by Soner; P0 top priority). WIP: intent_provenance.py, intent_patterns.py, llm/intent_claims.py, github.py, archaeology.py.
   For each: dispatch ONE implementer (Codex `codex exec -s workspace-write --add-dir /tmp -C <wt>` with briefs/_codex_header.md + brief + "continue from the WIP commit; read `git show HEAD` first"; or a Claude subagent with briefs/_subagent_common.md), max 2-3 at once. Then review the diff yourself, run pytest + real data, commit, write report.
2. Integrate finished branches into soner/integration (merge commits; `uv run pytest` green after each). Also: soner/feat-demo-hero (session "hackaTUM 2026 CHECK24 brainstorming" is porting it to v2; SHA comes by message), soner/feat-ai-risk (session "Feature Implementation Orchestrator"), soner/feat-szz-jit + soner/feat-external-tools (hackatum-80 porting).
3. Wave 2 (FEATURE_BACKLOG.md): n8n speed (hash-neutral), calibration fixes (TS data types/roles, @boundaries-ignore, manifest citations, test-jar deps, wildcard imports), Said vs. Did UI.
4. Harden: fresh clone + `uv sync` + 3 repos end-to-end from soner/integration, browser check, refresh results/.
5. Pitch: 08-Pitch/PITCH.md (shared, update per feature), Devpost v2 (fix the unsupported claims listed in reports/assess-judge-panel.md), demo script v2. Never claim the ranking predicts future fixes (blind-trial NO-GO).
6. FINAL_REPORT.md: verified vs mocked vs blocked; Soner's morning actions (LLM key in .env, run all 3 repos with LLM, open PRs into stable/main).

## 2b. Soner's merge rule (D15)
When a feature is done: build a preview (branch preview/<feature> = latest stable/main + feature; run Artemis, Keycloak; serve under http://127.0.0.1:8811/<feature>/), write a 10-line test guide, message Soner, and WAIT for his go before merging anything new. If he is unreachable (night), leave it unmerged and listed in FINAL_REPORT.md.

## 2c. Rules from Soner (D17, D18)
- Wave-1 features may be merged into stable/main after review + fixes + pytest + real runs (push fast-forward, no force). After each merge, message session "Feature branch cleanup" the SHA; it deletes the branch (local + GitHub) and worktree.
- Samet owns the UI: never change his files/tabs (see briefs/_subagent_common.md); new displays in frontend/js/judge/ following his patterns.

## 3. Never
Force-push; touch samet/* branches; commit secrets; open PRs (Soner does); claim unverified results; add Claude attribution; retry an exhausted Codex/Claude quota in a loop.
