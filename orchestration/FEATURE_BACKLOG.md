# Feature backlog (ranked; orchestrator edits only)
Score 1-5: N novelty, V user value, J judging impact, F feasibility (5 = easy), R risk (5 = safe). Gate = 8 questions passed?

| Rank | Item | N | V | J | F | R | Status | Notes |
|---|---|---|---|---|---|---|---|---|
| - | AI-risk panel (bonus 3) | 4 | 3 | 4 | 3 | 3 | in progress (other session) | tiebreaker bonus |
| - | Said vs. Did (PR intent vs measured architecture change) | 5 | 4 | 5 | 2 | 2 | spec done (main 39f4e77, v2 paths + no-key pattern tier), awaiting Soner; builder = me if he approves (soner/feat-said-vs-did from 837ddc2) | LLM tier mocked until key; spec 06-Agents/runs/winning-feature-2026-11-28-Soner.md |
| - | n8n speed (hash-neutral: compute counts once, parallel gh with timeout, parse cache) | 1 | 4 | 4 | 4 | 4 | queued wave 2 | probe: 375 s CPU -> ~100 s expected |
| - | Calibration: TS entity/types as data types, TS backend roles, @boundaries-ignore + baseline, manifest-line citations, Keycloak test-jar deps not 'declared', wildcard imports not cross-module edges | 2 | 4 | 5 | 3 | 3 | queued wave 2 | probe: 47 extra n8n findings incl. top-5 #3/#4; 1 false FIX; Keycloak 96 citations |
| - | Exact-line evidence: cite the import lines / members that create each finding instead of `File.java:1` | 2 | 4 | 5 | 3 | 4 | queued (after v2) | Codex weakness #2 (Traceability) |
| - | Hide 120-row survivors table behind audit-trail download | 1 | 3 | 3 | 5 | 5 | queued (integration) | Codex #4.1 dilution; touches judge.js (demo-hero, ai-risk also edit it) |
| - | Demo hero strip | 3 | 4 | 5 | 4 | 4 | MERGED into soner/integration | |
| - | AI Twin Test (feature #2 spec, 06-Agents/runs/winning-feature-2-2026-11-28-Soner.md) | ? | ? | 4 | ? | ? | awaiting Soner; re-scoped (main 028186d): one block "same developer (twins)" inside the AI-risk panel, branch soner/feat-ai-twin after ai-risk merges | merge after Said vs. Did |
| - | Pitch deck + Devpost final | 1 | 5 | 5 | 4 | 5 | later (phase 5) | 08-Pitch empty |

## Rejected (with reason)
- Blind Future Trial (judge frozen at March 2025 vs later team fixes): measured NO-GO, loses to file size / per-kind fix rate on Artemis, artefact hits on Keycloak (reports/blind-trial-probe.md).
- Chatbot over the report: slop, not deterministic, no new evidence.
