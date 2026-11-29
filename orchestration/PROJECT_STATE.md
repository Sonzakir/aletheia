# Project state (orchestrator v2) — keep in sync with git
Updated: 2026-11-28 11:40 CET. Deadline: Devpost Sun 2026-11-29 10:00 CET.

## Product (what exists, verified 2026-11-28 morning)
`repojudge` + Counterproof judge, Python/uv, static HTML report. Branch `stable/main` @ 313a305 (local only, not on origin).
Runs on Artemis (~80 s), Keycloak (~5 min), n8n (21 min, slow!). 95+ tests. Results in `results/<repo>/` on stable/main.
Features: 3 witnesses + falsification gates + Appeals; weight-free ranking (Pareto + SMAA); verified citations; deterministic hash;
selftest (4/4 planted defects, 0 false alarms); rules-on-March-2025 bonus (Artemis 201 -> 1); Delta DSM; guardrails (ArchUnit/pom/boundaries);
LLM via CHECK24 proxy or own Anthropic key with token + USD ledger (LLM OFF until key: prompts + cost preview only); appeal UI + what-if.

## Branches / worktrees
| Branch | Worktree | Owner/session | State |
|---|---|---|---|
| stable/main | HackaTUM-wt/stable-main | team (DEC-006: PRs only) | 313a305 |
| soner/restructure-v2 | HackaTUM-wt/restructure | session "Repository modularization" | DEC-005 layout in progress |
| soner/feat-ai-risk | HackaTUM-wt/ai-risk | session "Feature Implementation Orchestrator" | AI-risk panel in progress (uncommitted) |
| soner/orchestration | HackaTUM-wt/orch | this orchestrator | state files |
| soner/integration | (to create) | this orchestrator | staging = stable/main + finished features |

## Live sessions (11:30)
Feature discovery (winning-feature spec), Feature Implementation Orchestrator (AI-risk), Repository modularization (DEC-005), CLI hackatum-80 (last night's orchestrator, still running commands). Asked all four for status at 11:38.

## Known weaknesses
- n8n run 21 min and 0 FIX findings in its top 5 (weak result for 1 of 3 required repos).
- LLM never run on real API (no key) -> token-usage deliverable currently only a preview.
- 08-Pitch empty: no slides yet. Devpost draft + demo script exist (06-Agents/runs/).
- stable/main not on origin; restructure v2 pending.

## Verified / mocked / blocked
- Verified: see 06-Agents/runs/feature-test-guide-2026-11-28-Soner.md.
- Blocked on key: real LLM judgments + real token usage (CHECK24_LLM_API_KEY or ANTHROPIC_API_KEY).
