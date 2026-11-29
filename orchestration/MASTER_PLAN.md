# Master plan (orchestrator v2, Sat 11:40 -> Sun 10:00)
Thesis: we already have the deepest judge (falsification gates, 3 witnesses, weight-free ranking, self-test). Winning now = (a) one visible "wow" that nobody else has, (b) all 3 repos strong, (c) flawless demo + pitch, (d) zero broken edges. Fewer, finished features.

## Phases
1. 11:30-12:30 ASSESS: adversarial judge panel on the real results; Codex as competing team; reliability probe (n8n speed + weak top 5). Collect specs from live sessions.
2. 12:30-13:00 PRIORITIZE: FEATURE_BACKLOG ranked; pick max 3 new features + fixes.
3. 13:00-20:00 BUILD: one branch + worktree + subagent per feature, from stable/main after DEC-005 lands. Independent review per branch. Merge into soner/integration when green.
4. 20:00-23:00 HARDEN: fresh-clone install test, all 3 repos end-to-end, browser check (no console errors), loading/empty/error states, results/ refreshed.
5. 23:00-02:00 PITCH: slides (08-Pitch), Devpost text, demo script v2, innovation write-up, FINAL_REPORT.
6. 03:40+ (auto-resume if quota ran out): finish open items from RESUME.md, final checks, FINAL_REPORT.

## Rules for every feature
8-question gate (DIRECTIVE.md §5) before dispatch. Acceptance criteria written in the brief. Determinism kept (hash). Real-data check on Artemis. Report in reports/<feature>.md with PR title + body.
