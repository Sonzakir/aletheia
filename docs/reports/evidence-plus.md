# Evidence plus (Samet's exact evidence + the missing pieces of soner/feat-exact-evidence)
Base: Samet's exact evidence on `stable/main` (`bd1e9a0`, `d3203fc`, `6da9031`; `judge/evidence.py`, `antipatterns.declaration_evidence`, `roles.route_lines`, `deliberate.py`), kept as is. Ported only what it lacked, one commit each, with tests:
- a. `report/render.py` + `llm/finding_judge.py`: LLM snippets hold the WHOLE cited range (only a whole-file citation is cut to its first 40 lines), keyed `file:start:end` on both sides (`snippet_key`), lines split on `\n` only (no form-feed split, no phantom last line); HTML code panel keeps its 40-line window. Base cut every range at 40 lines, so `cited_ok` rejected the model's citation of any longer method.
- b. `llm/usage.py`, `commands/judge.py`, `report/judge_report.py`: `judge.json citations.at_line_1`, `at_line_1_by_kind`, `citations.top_20` (first 20 findings as judge.json shows them) + one judge.md line.
- e. `llm/usage.py verify_citations`: line count = parser's loc (base accepted line n+1 of an n-line file ending in a newline; 0 such citations today).
Dropped as already covered by Samet: c (crossing / unstable interface / spreading cite the import line per edge, manifest rules cite each importing line; 0 line-1 or declaration fallbacks for them), d (TS injection: only Java classes can be controllers, so the TS constructor / `inject()` path is unreachable; Samet matches names with word boundaries and counts only `*Service` imports), line-1 fixes (base top 20 already 0 line-1 cites).
Run (frozen copies, fresh folders): `PYTHONPATH=<src> /tmp/hackatum-judge-slot.sh .venv/bin/repojudge judge ~/hackatum-repos/artemis --a 2025-03-01 --b d8fc4519 --no-gh --out /tmp/evp-plus-artemis-1` (base: `/tmp/evp-base-artemis`, src `/tmp/evp-base-src` = `c53a2cf`); Keycloak `--b 94ec569eb1`. Numbers (same top-20 set: ids and order identical base vs plus; evidence identical on all 854 / 650 findings+appeals):
| | Artemis base | Artemis plus | Keycloak base | Keycloak plus |
|---|---|---|---|---|
| top-20 line-1 cites (all kinds 0) | 0/136 | 0/136 | 0/115 | 0/115 |
| all findings line-1 | 5 (not counted) | 5/3551 (4 TS imports at line 1, 1 `export enum` at line 1) | 0 | 0/2267 |
| verified | 3551/3551 | 3551/3551 | 2267/2351 | 2267/2351 |
| LLM may cite an item's whole range (`cited_ok`; top 20, first 4 items) | 66/76; ranges > 40 lines 0/10 | 76/76; 10/10 | 69/69 | 69/69 |
| hash | `94ed31bbc5aef119` | `94ed31bbc5aef119` | `eb51309b9998212a` | `eb51309b9998212a` |
Rejected in base, e.g. #2 TeamResource `238-323` (86 lines), #6 LocalCITriggerService `264-364` (101), #11 result.utils.ts `274-372` (99). Keycloak top 20 has no range > 40 lines. Hash unchanged by design: no finding, ranking or evidence changed; only what the LLM is sent and the counters. Reproducible: second fresh runs `/tmp/evp-plus-artemis-2`, `/tmp/evp-plus-keycloak-2` give the same hash, top 20, evidence and `citations` block.
Old branch (`soner/feat-exact-evidence` 09b349e, other base `837ddc2`, different top-20 set): Artemis 0/209 line-1, 209/209 accepted (12 long); Keycloak 0/160, 160/160. LLM cost: 0 calls, $0 (no key). `llm_plan.json` (top 5 x 3 samples) estimated input Artemis 21,576 -> 28,905 tokens (whole methods), Keycloak 10,212 -> 10,212; output 2,250.
Keycloak 84 dropped citations (same in base): manifest (`pom.xml`) lines; the check reads parsed source only. Tests: `uv run pytest -q` -> `286 passed` (274 before; architecture + frontend included).
Old branch items no longer needed (branch can be deleted): `judge/evidence.py` PICKERS (13 per-kind pickers), its route / constructor / injection / TS-binding / `inject()` code, manifest and module-rule edge pickers, declaration fallback, snippet context lines; all superseded by Samet's code or by a/b/e here. Not ported on purpose (extras, not gaps): repository-access lines, god-class fan-out imports, evidence inside the result hash, MAX_EVIDENCE 12.
Not done: module-rule (ArchUnit) `rule_divergence` cites only the first offending import (0 such cards on Artemis/Keycloak); manifest lines are not verifiable; n8n not run; no real LLM calls.

PR title: Whole cited ranges in LLM snippets + line-1 citation counters
PR body:
- Adds on top of Samet's exact evidence: LLM snippets carry the whole cited range keyed `file:start:end` (long methods were cut at 40 lines, so valid citations were rejected), `citations.top_20` / `at_line_1_by_kind` counters in judge.json + a judge.md line, parser-consistent line count in the citation check.
- Modules: report, llm, commands (backend only, no UI change). Run the commands above; 286 tests pass (+12).
- Artemis: own-range citations accepted 66/76 -> 76/76 (long methods 0/10 -> 10/10), top-20 line-1 0/136 per kind; hash unchanged. LLM: 0 calls; plan +7,329 input tokens for top 5 x 3.
PITCH block:
Every top-20 citation is the real code, and we prove it per kind: 0 of 136 Artemis citations point at a file header.
Real Artemis run (`d8fc4519`): 3,551/3,551 citations verified; the LLM now sees whole methods, 76/76 evidence ranges citable (was 66/76).
For CHECK24, an architecture verdict you can audit line by line, and an LLM that cannot cite what it was not shown.
Demo: open #2 TeamResource, the cited 86-line method `238-323` is in the packet and the judge.md line shows "top 20 findings 0/136".
