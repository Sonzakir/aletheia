# selftest: "judge the judge" (branch soner/feat-selftest)

**Pitch line (real Artemis numbers, after the two fixes below):** we planted 4 known design defects and 4 harmless decoys in Artemis. The judge caught 4 of the 4 (2 as FIX, 3 in the top 5) and raised 0 false alarms. Before the fixes: 3 of 4 caught, 1 false alarm.

## What was built
- `repojudge selftest <repo> --b <rev> [--seed 7] [--instances 1] --out DIR`. Code: `judge/mutate.py` (operators and git plumbing), `judge/selftest.py` (run, match, report).
- It makes a throwaway `git clone --shared --no-checkout`. Inside it, it builds ONE commit on top of B using a temp `GIT_INDEX_FILE`, `read-tree`, `hash-object -w`, `update-index --cacheinfo` / `--force-remove`, `write-tree` and `commit-tree`, with a fixed author and date. It then runs the unchanged judge with A = B and B = the mutated commit (fast mode, no GitHub, no LLM) and deletes the clone. The source repo is never written.
- Plant locations come from the seed and are disjoint: one plant per declared module, and no plant edits a module that another plant imports from.
- Defects and the detector each must trigger: `controller_repository` (promiscuous_controller), `module_rule_break` (rule_divergence against the ArchUnit module-api rule), `god_class_growth` (god_class), `cycle_edge` (package_cycle).
- Decoys: `test_import`, `comment_only` (on a file that already has a smell), `file_move` (100% rename of a file that has a smell), `api_import` (import through a sanctioned `api` package).
- Matching uses file plus detector kind; tangles, which carry no files, are matched by module. A miss is explained from the Appeals list (which gate suppressed it), never by loosening the matcher.
- Output: `DIR/selftest.json` and `DIR/selftest.md` (deterministic hash, runtime not hashed). The judge output for the mutated commit goes to `DIR/run/`.
- UI: new `static/selftest.js`, inlined by `report.py` (APP_FILES). There is one hook call in judge.js: `renderSelftest(s)` at the end of `renderRobustness` (after the merge of `soner/counterproof-code`, commit b12406a). The "Judge the judge" box appears when `selftest.json` sits next to `judge.json`. Checked in headless Chrome (DOM dump shows the box and its table).

## Commands
```
uv run repojudge selftest ~/hackatum-repos/artemis --b d8fc4519 --seed 7 --out out/selftest-artemis
# show the box in the real report: copy out/selftest-artemis/selftest.json into out/artemis/, then re-run judge there
```

## Real Artemis result (seed 7, B = d8fc4519, mutated commit bf1f0012a6; 128.4 s total, judge 89.4 s)
| Plant | Result |
|---|---|
| controller_repository, CourseRequestResource | caught, FIX, rank 4 |
| module_rule_break, AssessmentUploadService (imports modeling.repository) | caught, FIX, rank 1 |
| god_class_growth, SearchableEntityDriftSweep | caught, DECISION NEEDED (no team witness), rank 3 |
| cycle_edge, OneToOneChatService (imports account.web) | MISSED: the tangle grew from 11 to 13 modules (genealogy: worsened), but the witnesses gate suppressed it |
| decoys test_import, file_move, api_import | silent |
| decoy comment_only, ConfigurationValidator | FALSE ALARM: pre-existing god class resurfaced (genealogy: persisting) |
- Selftest hash 2798629d07b56877. The mutated run has 4 survivors and 545 findings in Appeals, with no collateral findings.

## Two real judge bugs the selftest found, now fixed
1. **package_cycle could never survive.** Tangle findings had `files=[]`, so they never got a history witness and always ended with 1 witness (suppressed), in normal judge runs too. Fix (commit 5746c12, `antipatterns.py`): a tangle now carries the files whose imports create its cut edges (module edges whose single removal shrinks the tangle), plus one file:line cite per file. The counterfactual gate is unchanged (it now shares `best_cut`). Test: `test_tangle_carries_files_of_cut_edges_so_history_can_witness_it`.
2. **A comment-only edit counted as cost.** Fix (commit b39903a, `archaeology.py`): per commit and file, the removed and added diff lines are reduced to code (blank and full-line comment lines dropped, trailing `//` comments and all whitespace stripped). If both sequences are equal the file is touched but not changed, and `change_count` / `fix_count` skip it. Co-change (`cm.files`) is unchanged. Test: `test_comment_or_whitespace_only_edit_is_not_change_cost`.

## After the fixes (same command, seed 7, mutated commit bf1f0012a6; 124 s total, judge 86 s)
| Plant | Before | After |
|---|---|---|
| controller_repository | caught, FIX, rank 4 | caught, FIX, rank 4 |
| module_rule_break | caught, FIX, rank 1 | caught, FIX, rank 2 |
| god_class_growth | caught, DECISION NEEDED, rank 3 | caught, DECISION NEEDED, rank 3 |
| cycle_edge | MISSED (witness gate) | caught, DECISION NEEDED, rank 1 (worsened 11 -> 13 modules; history witness from the cut-edge files, which include OneToOneChatService) |
| decoy comment_only | FALSE ALARM | silent (no change cost, cost gate parks it) |
| other 3 decoys | silent | silent |
- Selftest hash 2798629d07b56877 -> 5b5b70f740233976.
- Normal Artemis judge (`--a 2025-03-01 --b d8fc4519 --no-gh`): hash 56aec24679ee84f6 -> 0db94e0abd6061d2. Top 5: FileUploadSubmissionResource (FIX), TeamResource (FIX), AdminCourseResource (FIX), FileResource (FIX), LocalCITriggerService (DECISION NEEDED). The 11-module tangle now survives as DECISION NEEDED (2 witnesses, 24 changes on its cut-edge files; best cut server/core -> server/course, 1 import line, frees 2), ranked 271.
- Caveat: the cut-edge file set of the mutated tangle also contains AssessmentUploadService (another plant), so in that run either file can supply the history witness.

## Verified, mocked, not done
- Verified: the Artemis run above, done once with the final code (an earlier MVP run gave the same 3 file-level catches). Synthetic test `tests/test_selftest.py` (14-module Spring repo with an ArchUnit rule): all 8 operators planted, disjoint, source repo refs and objects unchanged, identical hash and mutated SHA on a re-run. A UI embed test is in `tests/test_report.py`.
- pytest: `48 passed in 3.84s` (46 before, plus 2 new). After the merge and both fixes: `76 passed in 6.33s`.
- Not done: Artemis determinism re-run (one run only, by brief), keycloak/n8n runs, `--instances` > 1 on Artemis, and a "frozen exception" decoy. `file_move` is a pure rename that keeps the package, not an IDE-style package move.
- Observation, not caused by this work: the `~/hackatum-repos/artemis` working tree has had no `src/main/java` since the clone (02:47, from directory mtimes). The judge reads git objects, so it is unaffected.
