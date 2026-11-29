# Speed fixes + two gate fixes + receipt (branch soner/feat-speed-fixes, base stable/main e903bce)

What it does:
1. **Speed, result hash unchanged.** `commands/judge.py`: the robustness check now computes change counts and the months span once, not once per finding per criterion. `judge/ranking.py`: the months span is computed once per rank/bootstrap. `integrations/github.py`: `gh api` calls run in parallel (8 threads, results kept in input order), each with a 30 s timeout. `prefetch_prs` fetches exactly the PRs that `pr()` would ask for later, so `github_cache.json` gets the same keys.
2. **Revert bug.** `judge/origin.py pr_of_subject`: a subject that starts with "Revert" maps only to its own PR number at the end of the subject. `Revert "Fix x (#5)"` maps to no PR; `... (#7)` maps to 7. Said vs. Did (`intent_provenance.pr_of_commit` -> `merge_commits_by_pr`) uses the same function, so it gets the fix too.
3. **Trade-off gate.** `judge/deliberate.py find_deliberate_pr_text`: a PR sentence with a marker (e.g. "for now") counts as a deliberate trade-off only if it names the finding's module, a file's class name, or a specific path segment. Generic segments such as src/main/java/service do not count. Commit sentences already had to name the class.
4. **Price receipt** (`frontend/js/judge/demo_hero.js`): the big number now compares the same model on both sides (our top-5 plan vs. the whole repo). The Opus whole-repo price moves to a secondary line, "whole repo with a stronger model".

Numbers (Artemis, `--a 2025-03-01 --b d8fc4519 --no-gh`, fresh folders, one run each):
- before (e903bce): 203.4 s judge seconds (wall user 228 s), hash `94ed31bbc5aef119`
- after (all fixes): 179.5 s, hash `94ed31bbc5aef119` (same)
- n8n (not run, estimated from probe-n8n profile): robustness 154 s of 960 s profiled (~16 % of 479 s real) -> about -70 s; bootstrap months about -15 s; fresh gh fetch of 123 serial calls (160-375 s) -> about 20-50 s with 8 workers.
- Fix 3: the folder `orch/orchestration/logs/preview/stable/artemis` does not exist, so the run measurement was skipped. Offline check instead, on an existing Artemis run with gh (`/tmp/said-vs-did-artemis-2`, older code): both "DECISION (deliberate)" findings backed by PR text lose that backing. These are spreading_module server/globalsearch (PR #12127, a weaviate setup note) and server/videosource (PR #12543, "follow-up commit ... playback bug"). Neither sentence names the module.
- Receipt on Artemis: same model (haiku) whole repo $2.83 vs. plan $0.0048, so about 590x. Opus whole repo $94.26.

Tests: `uv run pytest -q` -> 497 passed. New tests: `tests/integrations/test_github.py`, `test_origin.py` (revert), `test_intent_provenance.py` (revert), `test_real_gates.py` (PR text must name the finding), demo-hero test updated.
Not done: n8n not run (speed mode). Fix 3 was not measured with a real gh run.
