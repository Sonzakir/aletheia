# Probe: n8n speed + weak result (code 313a305, private worktree, 2026-11-28)

Scratch: `/tmp/probe-n8n/` (logs, `prof.out`, `prof-artemis.out`, `prof-n8n-summary.txt`). Machine load avg was 48 to 140 during the runs (other sessions ran 6+ judges), so wall times are high; CPU time is the fairer number.

## 1. Speed: measured (`--no-gh`, fresh folder)
| Run | wall | CPU (user) | RSS | judge `seconds` |
|---|---|---|---|---|
| n8n plain | 506 s | 375 s | 2.6 GB | 478.9 |
| Artemis plain | 158 s | 134 s | 1.5 GB | 150.3 |
| n8n under cProfile / Artemis under cProfile | 960 s / 430 s | | | |

Stage shares from cProfile (n8n / Artemis, profiled seconds):
- Parse A+B (`snapshots.load_snapshot` -> `core/parse.py:162`): **655 (68%) / 318 (74%)**. Of that, lizard function metrics (`parse.py:156`, pure Python) **542 / 250**; tree-sitter imports 106 / 60. Files parsed 33,258 / 17,152 (n8n B alone has 27,177 source files, 12,478 of them tests).
- Robustness leave-one-out (`judge/run.py:206`): **154 (16%) / 37 (9%)**. It calls `hist.change_count()` (2,985 times, 141 s) and `hist.months()` *per finding per criterion*, so cost = findings x commits (n8n 597 x 12,468; Artemis 517 x 2,470).
- Import archaeology, 2 `git log -p` passes (`archaeology.py:113`): 65 / 31.
- Bootstrap (`ranking.py:159`): 46 / 16; 31 s of n8n's is `months()` re-sorting 12k dates 10,800 times (`ranking.py:177`, `archaeology.py:64`).
- write_judge (B analysis + HTML) 17 / 8. Gates, candidates, what-if, citations together under 8 s. Not the bottleneck.
- **The 0% CPU phase = GitHub, not computation.** Without `--no-gh`, `github.py:47-58,69-79` runs 123 `gh api` calls one after another (1 list + 100 PR file lists + 22 PR bodies for n8n), with no timeout. I measured 1.3 s per call now, so about 160 s; the results README measured 613.9 s fresh vs 238.8 s cached, which is about 3 s per call. A fresh `--out` folder always fetches again. My guess for 21 min vs 3.5 min: the 3.5 min run reused `github_cache.json` (cached run, about 239 s). The 21 min run was a fresh folder (full gh fetch) on an overloaded machine. I could not check that morning run itself.
- n8n vs Artemis gap: 2x files to parse, 5x commits (this hits run.py:206 and months()), plus 100 open PRs to fetch.

## 1b. Fixes (ranked by gain / effort)
1. Compute `chg = hist.change_count()` and `months = hist.months()` once, before the comprehension at run.py:206. One line, saves about 150 s profiled on n8n. **Hash unchanged** (same values).
2. Cache `months()` (sort the dates once, archaeology.py:64) and pass months into bootstrap once (ranking.py:177). Saves about 45 s profiled. **Hash unchanged.**
3. gh: fetch PR files in a thread pool (8 workers), or with one GraphQL query, and add `timeout=` to `_gh`. 160 to 375 s becomes about 20 s. **Hash unchanged** for the same PR list (fresh folders already change it over time: no-gh `c65a94a5977d1778` vs gh `aa6648adc766fbdc`).
4. Parse files in parallel (ProcessPool, results put back in sorted path order) and cache by blob sha on disk. Parse goes from about 250 s real to about 40 s on 10 free cores, and re-runs are nearly free. **Hash unchanged.**
5. Run lizard only on prod files. That is about half of n8n's B. The judge reads `functions` only for prod files (roles.py:67, whatif.py:45). **Judge hash unchanged**, but results.json/report.md metrics change.
Expected n8n CPU: about 375 s -> about 100 s (fixes 1+2+4); a fresh run with gh: minus 2 to 6 min more (fix 3).

## 2. Weak result: why 0 FIX in the n8n top 5
- Funnel: 2,466 rejected into Appeals. 2,344 are rejected at the contract gate on hidden coupling: 2,332 "declared package dependency" (`manifest_rules.py:241-254` -> `gates.py:231`) and 12 feature-slice. Next: 59 god classes by the cost gate and 51 by the witness gate.
- **FIX needs a team-rule witness** (`gates.py:286`). That witness exists only for `rule_divergence`, or for a doc rule whose template matches the finding kind (`gates.py:84-92`). `docs.py:19-27` has **no template** for crossing / unstable interface / hidden coupling / god class, and n8n's 275 rule sentences match 0 templates. So 595 of 597 survivors cannot become FIX by construction. Artemis gets its FIX findings only from Java MVC detectors; Keycloak gets them from pom.xml rules.
- TypeScript role gap: `roles.py:56-60` labels every `.service.ts` as an Angular `ng_service` and labels `.controller.ts` / `.repository.ts` / `.entity.ts` as `other`. So the MVC detectors (meddling service etc.) never run on n8n's backend, and `design.py:97` skips `ng_service` for god class: 0 god-class findings on any `.service.ts`.
- Java/TS asymmetry in the contract gate: `_shared_type` (`gates.py:54-58`) suppresses Java entity/DTO crossings (Artemis 79) but not `.entity.ts`, `types.ts` or `.schema.ts` (n8n 2). As a result **47 n8n survivors sit on TS contract files, including top-5 #3 `types.ts` and #4 `agent-execution-thread.entity.ts`**, which the Java rule would have sent to Appeals.
- False FIX: `@n8n/instance-ai -> n8n` (rank 18). `stub-services.ts` is in `.boundaries-baseline.json`, and `seeded-turn.ts:16` has `// @boundaries-ignore eval-only reach-in`. A group counts as frozen only if all its imports are frozen (`manifest_rules.py:223`), and the ignore marker is never read.
- Ranking ignores the verdict. The 2 FIX findings are in tier 1 but rank 12 and 18 (no-gh), or 41 and 43 with gh, where the open-PR boost pushes them down (`ranking.py:153-155`).
- Wrong reason text: 261 backend-to-frontend pairs are suppressed as "n8n declares n8n-editor-ui ... imports it through the package index", but `packages/cli/src` has 0 imports of `n8n-editor-ui` (cli only ships the built UI). The verdict is defensible; the claim is not checked.
- **Is the judge right? Mostly yes.** n8n puts a ratchet on every rule it has. A ratchet is a baseline of known violations that may only shrink. Its turbo-boundaries baseline has 78 entries, and `.code-health-baseline.json` has 345 entries, 78 of them for the `typeorm-persistence-boundary` rule. All 29 services/controllers that import `@n8n/typeorm` at B (10 at A) are baselined. The written "never import X" rules in AGENTS.md (design-system, engine, agents module) have no unbaselined break. The only unbaselined team-rule break I found is `packages/frontend/editor-ui/vite/expression-runtime-stub.ts`: 8 relative imports into `@n8n/expression-runtime`, added on B's day in PR #45148, in a vite build stub. A weak FIX, but real. The top 5 should still have been different: #3 and #4 are contract files.

## 2b. Fixes (ranked)
1. Add TS contract names (`.entity.ts`, `types.ts`/`.types.ts`, `.dto.ts`, `.schema.ts`) to `_shared_type`. Small; about 47 findings go to Appeals, including top-5 #3 and #4. **Hash changes** (n8n).
2. Read `@boundaries-ignore`, and drop baselined or ignored importers from a group (an empty group counts as frozen). Small; removes the false FIX. **Hash changes** (n8n).
3. Use declared-dependency suppression only when a real import edge exists between the two units; otherwise give an honest reason ("joined by the HTTP API"). Small. **Hash unchanged** while the verdict stays SUPPRESSED.
4. Read team rules n8n already has: `.code-health-baseline.json` and AGENTS.md "must never import X" sentences, scoped to that folder. This gives team witnesses and shows debt as "tracked by the team". Medium effort. **Hash changes.**
5. TS roles: `@RestController` / `@Service()` decorators, `*.repository.ts`, `*.entity.ts`, and `@n8n/typeorm` as a persistence API. Medium effort. **Hash changes.**
6. Put FIX before DECISION inside a tier, or show a separate "FIX" list in judge.md. This is a DEC-003 choice for the team. Order change: **hash changes**; separate list only: **unchanged**.

## 3. Keycloak: 96 unverified citations
- All 96 are consistent with being the manifest lines that `manifest_rules.py:228` appends to every rule finding ("declared dependencies of X: Y is not listed", a `pom.xml` line). `verify_citations` (`llm/usage.py:154-169`) checks them against `snap.blobs`, which holds only source files (`core/parse.py:60-68`). Evidence: 0 of 89 shown rule findings keep a pom.xml citation; there are 106 rule candidates and 96 dropped (some merged cards cut their evidence at 10). n8n: 5 rule candidates, 5 dropped. Artemis has none: 0 dropped. These are real lines, wrongly counted as "invalid".
- Shown to the user? The dropped lines are no; they are removed in place (run.py:196) before output. But the same kind of manifest `file:line` still appears **unchecked** as the team-witness cite (`witnesses.team.cite`), and the dropped line was the key grounding of 61 Keycloak FIX findings.
- Fix: verify non-source paths with `git cat-file` at B, and also verify the witness cites. Small effort. **Hash unchanged** (evidence is not in the hash); the count becomes 1,755/1,755.
