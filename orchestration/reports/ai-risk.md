# AI-generated risk (lower bound), bonus panel (2026-11-28, branch soner/feat-ai-risk)

**Pitch line (real n8n, A 2025-02-28 2cb9d9e2 → B fb1aec9c):** 4,151 of 15,005 commits after A are AI-marked (27.7%). Production files those commits changed got 6.60× more judge findings born or worsened than comparable other files (95% CI 4.27–11.40), but no clear difference in 90-day rework (1.21×, CI 0.91–1.55). Signal, not proof.

## What was built
- `core/ai_commits.py`: one `git log --numstat` pass (12 months before A .. B) → AI-marked / Copilot Autofix / bot / unknown automation / human, monthly shares, first AI-instruction file (AGENTS.md, CLAUDE.md, .claude/ …).
- `judge/ai_risk.py`: file-level exposure (AI-touched vs other), two outcomes (findings born/worsened, fix commits within 90 days), strata = size decile × churn bucket × age (existed at A / new), adjusted lift with a seeded bootstrap 95% CI; "too little signal" below 100 AI commits or 50 AI-touched files; top-5 findings at file level. Bulk commits (> 60 files) left out. Cache `ai_risk_cache.json.gz`.
- UI `frontend/js/judge/ai_risk.js` (one hook in judge.js). Details: README "AI-generated risk".

## How to run / where it shows
`uv run repojudge judge <repo> --a 2025-03-01 --b <sha> --no-gh` (on by default) → `judge.json` key `ai_risk`, `judge.md` section "Bonus: AI-generated risk (lower bound)", Judge tab → Decisions.

## Real results (`judge --no-gh --llm-top 0`)
| Repo | AI-marked after A | Findings lift [95% CI] | Rework 90 d [95% CI] | ai_risk / run |
|---|---|---|---|---|
| Artemis | 96 of 3,202 (3.0%) | too little signal (needs 100) | too little signal | 8.6 s / 210 s |
| n8n | 4,151 of 15,005 (27.7%) | 6.60× [4.27–11.40] (924 vs 41 events) | 1.21× [0.91–1.55], 3,423 censored | 19.0 s / 371 s |
| Keycloak (smoke only) | 242 (95 Copilot Autofix) | 0.94× [0.78–1.14] | 1.08× [0.69–1.62] | not a full run |
- n8n: n8n-cat-bot 798 commits = unknown automation (396 with AI trailers, not counted); 359 bulk commits left out (137 AI); 5,725 AI-touched vs 4,221 other files; all 5 top findings in AI-touched files, all new since A. Instruction files: n8n CLAUDE.md 2025-08-14; Artemis AGENTS.md 2025-12-12.
- Hash unchanged: Artemis 9696039bdc989b09, n8n aa6648adc766fbdc (with = without). `uv run pytest -q`: 160 passed in 43.3 s. Review: 14 findings (1 high, 4 medium, 9 low), all fixed.

## Not done / open
- n8n panel: last column "Files AI / other" clipped (755 px table in 738 px box, no scroll cue). Verdict prints 3 decimals, table 2. "12 months before A" vs chart caption "13 months to 2025-02".
- Findings lift partly reflects AI work on new modules (n8n agents / instance-ai). Keycloak not run in full. `selftest` skips ai_risk. Branch not pushed (needs Soner's OK).
