# AI Twin Test (branch soner/feat-ai-twin, 2026-11-28)

**Adds:** a "Fair comparison: same developer (twins)" block inside the AI-risk panel (no new panel), plus a "Heating up since A" list. Each AI-marked commit after A is compared with an unmarked commit by the same developer, in the same area, with 0.5–2× the added source lines, made within 90 days. Main outcome: share of added lines changed or deleted within 30 days (`git blame --reverse`). 95% CI from resampling whole developers (2,000 draws, seed 7). Three verdicts: insufficient data / difference / no detectable difference + upper bound. It ports the frozen pre-registration and uses 0 LLM tokens.

**Modules:** `judge/ai_twin.py`, `judge/ai_twin_rules.py` (new: frozen groups, time rule, areas), `judge/heating_files.py` (new), all called from `judge/ai_risk.py` (`ai_risk.twin`, `ai_risk.heating_files`, judge.md sub-sections); `frontend/js/judge/ai_risk.js` (blocks 5 and 6); additive rules at the end of `frontend/style.css`; `scripts/ai_twin_check_dev_run.py`; tests `backend/tests/judge/test_ai_twin{,_rules}.py`, `test_heating_files.py`, `frontend/tests/test_frontend_ai_twin.py`. `commands/judge.py`, `report/*`, `judge.js` and `origin*` are changed only by the stable/main merge (92b5bb9).

**Run:** `uv run repojudge judge <repo> --a 2025-03-01 --b <sha> --no-gh` (on by default with the AI-risk panel). Port check with the frozen rules: `uv run python scripts/ai_twin_check_dev_run.py ~/hackatum-repos/<repo> <B>`.

**Pre-registration:** `shasum -a 256 -c SHA256SUMS` OK before and after. Groups (the script's regexes and their order), "after A" (committer time ≥ 2025-03-01 UTC) and history start (2024-08-01) are now the frozen ones. `test_ai_twin_rules.py` pins them to verbatim, sha256-checked copies of twin_all.py lines 12-20, 33-47 and 65-70, and runs both on a fixture.
- The frozen Artemis out-of-sample run, re-run now (`twin_all.py artemis d8fc4519`), is **identical** to `docs/reports/ai-twin-artemis-prereg.out`, apart from timing lines.
- The port with frozen rules reproduces the frozen script exactly: n8n (`ai-twin-n8n-devcheck.out` vs vault `n8n_all.out`), Artemis, and Keycloak (vs a fresh `twin_all.py keycloak 94ec569eb1`).

| Repo (B) | Rules | AI-marked / first-parent commits after A | Twin pairs / devs | Rework, twins [95% CI by dev] | Verdict | Naive fix follow-ups |
|---|---|---|---|---|---|---|
| n8n (fb1aec9c) | frozen (dev run) | 4,129 / 14,949 | 1,451 / 85 | −2.5 pts [−7.1, +1.2] | no detectable difference, upper bound +1.2 (smallest detectable gap 5.9) | +8.1 [+6.2, +9.9] |
| n8n | product | not re-run (speed mode) | | | | |
| Artemis (d8fc4519) | frozen (out-of-sample) | 96 / 3,202 | 24 / 11 | −5.3 [−15.1, +3.0] | insufficient data (24 < 100; smallest detectable gap ≈13) | +14.5 [+3.6, +24.8] |
| Artemis | product rules, not the pre-registered analysis | 96 / 3,202 | 37 / 11 | −3.7 [−7.5, +4.9] | insufficient data (37 < 100; smallest detectable gap 8.9) | +14.5 [+3.5, +24.9] |
| Keycloak (94ec569e) | frozen rules (seen in dev) | 183 / 5,365 | 33 / 14 | +3.3 [−3.9, +10.1] | insufficient data (33 < 100; smallest detectable gap 10.0) | +11.2 [+1.0, +20.9] |
| Keycloak | product | not re-run (speed mode) | | | | |
- In this table, AI-marked counts are first-parent commits under the frozen markers. The file-level panel counts every non-merge commit with its own markers (n8n: 4,151 of 15,005); the caveat says so.
- n8n (frozen rules): AI-marked commits are bigger (median added source lines 235 vs 125). Their twins are the same size (298 vs 293). Matching on size closed the gap in this sample; this does not show size caused it. If the CI is not grouped by developer, rework reads [−3.9, −1.0], which would wrongly say "less rework".
- **Remaining deviations of the product rules** (listed in the last panel caveat): (1) areas = nearest package folder in the commit's own tree + language, where the script hand-wrote areas; (2) the exploratory gate "< 10 developers = insufficient data", added after the pre-registration; (3) A and the history start are derived from A's commit (the same days for `--a 2025-03-01`); (4) history starts at 00:00 UTC, so commits read differ by a few (n8n 16,852 vs 16,849; no pair changes); (5) "distinct twins" counts only pairs with a full window; (6) additions the script did not have: sensitivity lines, loose-tier sample, balance table, example pairs, agreement line.
- Heating up: rows now open the most-changed lines since A (the biggest added hunk at B), not line 1. The denominator reads "production source files at B were checked" (Artemis: 3,901).
- Artemis judge.json hash 94ed31bbc5aef119 after the stable/main merge. The twin is added after the hash, so it does not change it (not re-checked with `ai_risk` off in this round). Artemis twin step: 48 s cold.
- `uv run pytest -q`: 336 passed in 28.3 s.

**Not done (speed mode):** product re-runs on n8n and Keycloak (the old product numbers used the old rules and are dropped); headless-browser check and screenshot of this round (the node fake-DOM tests pass); a hash check with `ai_risk` off. The heating list does not feed the LLM judge yet. Vault notes not updated (worktree-only rule).

PR title: AI Twin Test: same-developer fair comparison (frozen pre-registered rules) + heating-up list inside the AI-risk panel

PR body:
```
What: "Fair comparison: same developer (twins)" block inside the AI-risk panel (naive vs fair bars with CI, group-by-developer
toggle, agreement line, details: match rate, balance, all outcomes, sensitivity, example pairs) and a "Heating up since A" list.
Groups, time rule and history are the frozen pre-registration's (pinned by tests); areas from each commit's own tree.
Modules: judge/ai_twin.py, judge/ai_twin_rules.py, judge/heating_files.py (new), judge/ai_risk.py (hook), frontend/js/judge/ai_risk.js, style.css (additive).
Run: uv run repojudge judge <repo> --a 2025-03-01 --b <sha> --no-gh
Tests: uv run pytest -q: 336 passed. LLM token cost: 0. Result hash unchanged by the twin (added after the hash).
```

PITCH block:
- **Wow line:** "27.6% of n8n's first-parent commits since March 2025 are AI-marked (4,129 of 14,949). Raw counts make them look riskier: +8.1 pts more fix follow-ups. Compared with the same developer's own commits of the same size in the same area, rework is −2.5 pts (95% CI −7.1 to +1.2)."
- **Numbers + source:** n8n, 1,451 twin pairs from 85 developers, frozen pre-registered rules (`docs/reports/ai-twin-n8n-devcheck.out`). Artemis out-of-sample: 24 pairs → insufficient data (`docs/reports/ai-twin-artemis-prereg.out`, re-run identical).
- **Why CHECK24 cares:** it answers the bonus "AI-generated risk" with the one control no dashboard has (the developer), states uncertainty in plain words, says "insufficient data" instead of guessing, and costs 0 LLM tokens.
- **10-second demo:** Judge tab → AI-risk panel → twin block: naive bar +8.1, fair bar crosses 0. Turn "Group by developer" off and the CI narrows to a misleading [−3.9, −1.0].
