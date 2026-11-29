# real-gates (branch `soner/feat-real-gates`, merged with `stable/main`)

**What:** three gates that use the team's own behaviour, plus a tool-computed what-if for every ranked finding.
- **Team-fix prior** (`judge/gates.py` gate 6, last suppressing gate): a kind with >= 10 instances at A, < 5% of them fixed by B, over >= 6 months goes to Appeals with the numbers. Never against a team-rule witness. The 6-month floor keeps selftest (one-commit window) unaffected.
- **Deliberate** (`judge/deliberate.py`, gate 7, verdict only): PR text, or a marker comment ("intentionally", "on purpose", "trade-off", "for performance", "temporary until", ...) in the lead file's class header or within 5 lines of an evidence line that also names the finding's topic, or an A..B commit sentence naming the class. Result: DECISION (deliberate) with the quote and cite, never FIX.
- **User appeal** (`judge/appeals.py`): `--appeals PATH` (wired in `commands/judge.py`; default `<out>/appeals.json`). judge.json gets `appeal_stats` {shown, appealed, rate} and `appeals_unmatched`.
- **What-if** (`judge/whatif.py`): `what_if = {action, effect, rank_after, computed_by: "tool"}` on every survivor. It picks the one fix that clears most of the card's detectors. `rank_after` = `ranking.position_after` (tier from the findings that dominate it, SMAA over the head re-run exactly via `smaa_fast`). `None` = the finding leaves the ranking.
- judge.md shows the new sections "Gates that use the team's own behaviour" and "What if" (first 15), plus a what-if, deliberate and gates line per top-5 card. judge.json also gets `gate_effects` and `gate_rules`.

**Run:** `uv run repojudge judge ~/hackatum-repos/artemis --a 2025-03-01 --b d8fc4519 --no-gh --out /tmp/x [--appeals appeals.json]`

**Real numbers (fresh folders, --no-gh):**
| Repo | hash before -> after | survived | Appeals | team prior | deliberate |
|---|---|---|---|---|---|
| Artemis | `0db94e0abd6061d2` -> `efb469f04791130d` | 519 -> 517 | 317 -> 338 | 21 brain_repository (0 of 11 fixed) | 0 |
| Keycloak | `182c9a033445bbf8` -> `eb51309b9998212a` | 476 -> 270 | 95 -> 380 | 285 god_class (3 of 220 fixed, 1.4%) | 0 |
- The hash changes on purpose: the prior moves findings to Appeals. Artemis: most brain repositories sat inside merged cards, so only 2 cards are gone and the top 5 is unchanged. Keycloak: "god class" drops out of 4 top-5 cards, and the scim rule divergence moves up to #3.
- The same hash on the merged stable layout and with `PYTHONHASHSEED=123` (Artemis). `stable/main` before = `0db94e0abd6061d2` (integration run).
- Appeals test (Keycloak, 2 real ids + 1 stale): `appeal_stats` = 2 of 270 shown (0.74%, under Tricorder's 10%), 1 unmatched id, hash `1d6d1cc87c89f491`.
- Deliberate = 0 on both repos is a real result: Artemis has 0 marker commit messages. Keycloak's 10 marker commits never name a finding's class. The 2 marker class headers among Artemis survivors (AdminUserResource, IrisCitationService) concern fetch performance and a text format, not the smell. Unit tests cover the positive paths.
- What-if examples: Artemis #1 FileUploadSubmissionResource "split into 2 controllers ... keeps hidden coupling, #1 -> #78". #7 ParticipationTeamWebsocketService "move the 3 repository call sites ... WMC 48 -> 38, under both bars, #7 -> #102". Keycloak #1 AuthenticationManager "stable interface for its 27 co-changing dependents ... leaves the ranking".

**pytest:** 148 passed (incl. tests/test_architecture.py); new: tests/judge/test_real_gates.py (16).
**Not done:** no static/frontend changes (the UI agent owns them). Deliberate not checked against live GitHub PRs (only --no-gh runs). God-class "split" uses the metric delta (most complex methods), not a cohesion clustering. The team-prior threshold is not validated on n8n.
