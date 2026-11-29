# Judge tab polish: no broken edges, no contradictions (branch soner/feat-polish)
Presentation only: ranking code untouched. Modules: `report/judge_report.py`, `report/judge_view.py` (one label), `judge/rules_on_a.py` (empty manifest section), `commands/judge.py` (+1 field `robustness.top10_kept_leave_one_criterion_out`, outside the hash), `frontend/js/judge/{judge,rules_on_a,demo_hero}.js`, additive CSS at the end of `style.css`. No Samet file touched.

Before/after (Artemis `--a 2025-03-01 --b d8fc4519 --no-gh`; PR-quote items from an offline run reusing `results/artemis/github_cache.json`):
1. **Raw MDX** — before: `locked by <Callout variant={CalloutVariant.danger}> **Legacy Angular decorators …` (judge.md + tab). After: `locked by Legacy Angular decorators (…) must not be used in client code. Use Angular's signal-based APIs instead.` One cleaner (`plain_quote` / `plainQuote`) on doc rules, team-rule quotes, PR/commit text, gate notes, appeal reasons, tour text. Keeps `List<String>`. Tab text only via `textContent` (no innerHTML in `js/judge/`).
2. **Empty sections** — before: Keycloak/n8n `Boundaries locked: 0 new module-access rule(s): `; Artemis empty npm table; n8n `Module rules: 0/0 -> 0/0`; Keycloak/n8n `tangle 0 modules (0%) -> 0`. After, e.g. Keycloak: `Boundaries locked: none for this repo (the repo has no module-access tests (ArchUnit-style) at A or B; its dependency rules live in the maven build files, see below)`; Artemis: `Declared-dependency rule applied to March 2025: none for this repo: no import line breaks a dependency declared in its npm build files, at A or at B`. Bonus tables now follow the decision bullets (no bullets glued under a table).
3. **Duplicate timeline items** — before: calendar, hyperion, videosource ×2 (server + client). After: one item each, e.g. `New module calendar #12681 · 17 files in client + 10 files in server`; judge.md: `17 new declared modules (14 features: calendar, hyperion, videosource each have a server and a client module …)`.
4. **Off-topic "PR says:"** — before: 11 birth quotes incl. weaviate-cli and "malicious-looking participation". After: a quote shows only if the PR created the module and the sentence names it: 1 left (notification: "These are intentional — notifications reference message domain classes by direct import."). judge.md deliberate lines cite the PR and mark it weak evidence instead of quoting an off-topic sentence.
5. **Funnel** — before: `1462 candidates -> 516 survived … 338 in Appeals` (608 unexplained). After: `1,462 candidates -> 338 rejected with a reason (Appeals) -> 608 merged into same-file cards -> 516 survived … (1,462 − 338 − 608 = 516)`; same chain in the home strip.
6. **A and B** — Judge header and judge.md: `A = last commit before 2025-03-01 (93eba08f05, 2025-02-28) · B = analysed commit (d8fc451956, 2026-11-27)` (SHAs link to GitHub).
7. **Two counts** — `Two counts, two questions: Issues tab: 998 raw signals from the map analysis of B · this tab: 516 judged findings after the gates (how)`; the hero says "1,462 candidates", no longer "signals".
8. **Jargon** — "Warrant: 3 of 3 witnesses" → "Backed by 3 of 3 independent sources"; "Genealogy vs A: born" → "Since A: new since A"; "Rank interval 1–39 over history resamples (uncertain)" → "Rank range 1–39 when the change history is resampled (wide: the exact rank is uncertain)"; "worse on witnesses, neg_effort" → "on: more independent sources (witnesses), cheaper to fix (effort)"; "Leave-one-criterion-out RBO" → "Drop one ranking criterion, and this many of today's top 10 stay: without change cost 0 of 10 …" (Keycloak); "developer-perceived severity" → "developers rate this kind 4 of 5" (source in tooltip). Every term keeps a tooltip. Numbers unchanged.

Hashes (fresh runs with this code): Artemis 94ed31bbc5aef119 (= baseline run on c536ed1), Keycloak eb51309b9998212a. UI: Artemis + Keycloak pages re-rendered through the final code, headless Chrome: 0 console messages; Artemis visible text has 0 "Callout", 0 "Warrant", 1 "New module calendar"; screenshot (Keycloak) /tmp/polish.png. `uv run pytest -q`: 335 passed. Tests: 11 new (`backend/tests/report/test_judge_polish.py`, `frontend/tests/test_frontend_judge_polish.py`).
Not done: n8n run/check (stopped in speed mode), Artemis screenshot; the deliberate gate still accepts off-topic PR sentences (changing it changes verdicts on gh-enabled runs; follow-up).

PR title: Judge tab polish: plain quotes, honest empty states, funnel that adds up, A/B defined, plain ranking words

PR body:
```
Adds: MDX/JSX/HTML stripped from quoted repo text; "none for this repo" + reason instead of empty 0 -> 0 sections;
one timeline item per feature; PR quotes only when they name the module; funnel arithmetic in judge.md and the tab;
A/B defined once; Issues-vs-Judge count note; plain-word labels with tooltips; "x of 10 stay" robustness counter.
Modules: report (judge_report, judge_view), judge (rules_on_a), commands/judge (+1 robustness field), frontend/js/judge, style.css (additive).
Run: uv run repojudge judge ~/hackatum-repos/artemis --a 2025-03-01 --b d8fc4519 --no-gh --out /tmp/x
Tests: uv run pytest -q = 335 passed (11 new). LLM tokens: 0. Ranking hash unchanged (Artemis 94ed31bbc5aef119, Keycloak eb51309b9998212a).
```

PITCH block: Wow line: "Every number on the Judge page adds up: 1,462 − 338 − 608 = 516." Real numbers: Artemis judge.json (hash 94ed31bbc5aef119). Why it matters for CHECK24: a reviewer can check the page in one minute, no raw markup, no empty tables, no two contradicting counts. 10-second demo: open the Judge tab, read the A/B line and the funnel, click "(how)" next to "998 raw signals vs 516 judged findings".
