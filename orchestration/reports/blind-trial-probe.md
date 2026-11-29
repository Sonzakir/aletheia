# Blind Future Trial probe: did the judge frozen at 2025-03-01 predict the team's later design fixes?

**Verdict: NO-GO.** The judge does not beat the best simple baseline on precision@10 on either repo, and on Artemis it is worse.
Research only: product code unchanged. Code at 313a305 in a private worktree (since removed). n8n skipped (time, machine load avg > 100).

## Commands
```bash
git -C ~/Vaults/HackaTUM-wt/stable-main worktree add --detach /tmp/blind/code 313a305 && cd /tmp/blind/code && uv sync
uv run repojudge judge ~/hackatum-repos/artemis --a 2024-03-01 --b 93eba08f05 --no-gh --llm-top 0 --out /tmp/blind/artemis-t0
#   -> 391 candidates, 169 survive, hash 41a52ba538033553, 106 s
uv run python reports/blind-trial-probe.py <repo> 2024-03-01 <T0> <B> /tmp/blind/probe-<repo>   # runs the same run_judge in-process
#   (Artemis hash identical to the CLI run), then the outcomes and baselines below; reports/blind-trial-when.py gives the fix date
```
T0 = last commit before 2025-03-01: Artemis `93eba08f05`, Keycloak `cc4a413db0` (both 2025-02-28). A = 2024-03-01. B = `d8fc4519` / `94ec569eb1`.

## Outcome ("resolved by the team at B") and why
- **O1 (primary), structural:** follow the file to B (exhaustive git rename detection, else a unique new file with the same name, which is the judge's own genealogy rule). Resolved means:
  - design smell: the same detector re-run at B with T0's frozen thresholds no longer fires;
  - rule divergence: the forbidden edge is gone (manifest rule: the divergence is gone and both units still exist);
  - unstable interface / crossing: fan-in or fan-out at B is below the threshold;
  - hidden coupling: an import was added, or both files are now in the same module;
  - spreading module: an access rule was added.
  - A deleted file counts as not resolved. The lenient variant (deleted counts as resolved) does not change the conclusion.
  - Why primary: it is static, so it does not depend on how busy the file was.
- **O2, the judge's own check:** the full detector, including co-change, re-run at B on B's last 12 months (the fix_prior/genealogy machinery). Confounded: a co-change finding "disappears" whenever the files go quiet.
- **O3, rule lock:** a T0 import in the finding's file breaks an ArchUnit module rule that exists only at B. Artemis added 12 such rules after T0; Keycloak added 0.
- **Units and rankers:**
  - "cards" = the survivor cards (169 / 122); each card is labelled by its lead finding. "all" = all candidates before the gates (391 / 434); "ours" lists the shown cards (merged parts expanded), then the suppressed candidates.
  - Each baseline ranks the same set by the primary file: churn (commits in the 12 months before T0), size (LOC), fan-in, kind prior (that finding type's own fix rate from A to T0, taken from the judge's fix_prior, so no future data), and random (mean of seeds 0..99).

## O1 results: precision @5 / @10 / @20
| set | n | resolved | base | ours | churn | LOC | fan-in | kind prior | random |
|---|---|---|---|---|---|---|---|---|---|
| Artemis cards | 169 | 20 | .12 | .20/**.20**/.10 | .00/.20/.10 | .00/**.30**/.15 | .00/.10/.10 | .20/**.30**/.25 | .15/.14/.13 |
| Artemis all | 391 | 41 | .10 | .00/**.00**/.10 | .40/.20/.30 | .00/.00/.10 | 0/0/0 | .60/**.40**/.25 | .11/.11/.11 |
| Keycloak cards | 122 | 4 | .03 | .20/**.20**/.10 | .20/.10/.10 | .00/.10/.10 | .00/.00/.05 | 0/0/0 | .04/.03/.03 |
| Keycloak all | 434 | 11 | .03 | .00/.10/.10 | .00/.10/.05 | 0/0/0 | 0/0/0 | 0/0/0 | .03/.03/.03 |

Keycloak's 2 top-10 hits are tool artefacts when checked by hand, so its audited precision@10 is 0.0:
- **#5 ModelToRepresentation:** the divergence vanished because of "Remove wildcard imports (#44060)" (`d8275fe5df`, 2025-11-10). Our parser had resolved `import org.keycloak.models.*` to a class in model-storage.
- **#10 UserCacheSession:** it still imports `services/.../Organizations` at B. The pom only gained `keycloak-services` as a test-jar (`4bb02305c3`, 2025-07-16), and our manifest reader counts that as a declared dependency.
- Baseline hits were not checked by hand.

## Secondary outcomes, precision@10 (cards / all)
- **O2:**
  - Artemis: ours .50/.50, churn .80/.70, kind prior 1.0/1.0, random .36/.32.
  - Keycloak: ours .40/.30, churn .30/.30, kind prior .70/.90, random .45/.24.
  - Active-only (Artemis cards, files still changed in B's window): ours .40, churn .80, kind prior .90. Reading: O2 is driven by finding type. Hidden couplings "vanish" in 64 of 73 cases (Artemis) and 57 of 62 (Keycloak) anyway, so simply putting them first beats us.
- **O3:** Artemis ours .30/.00, LOC .50/.40, random .20/.17. Keycloak has no positives.

## Examples
1. **Hit:** Artemis #3, FIX `CourseService.java` (web types in the service layer, god class). Fixed by "Development: Split course service (#10942)", `e8762c4b54`, 2025-06-02: the `ResponseEntity` import is gone and the class was split.
2. **Hit:** Artemis #7, FIX `ContinuousIntegrationService.java` (web types in the service layer). Fixed by `1511ca43a6` "Development: Simplify continuous integration service", 2025-03-17, 17 days after T0, which removed `org.springframework.http.ResponseEntity`.
3. **Miss (a gate hid it):** both meddling-service findings at T0 were suppressed by the cost gate ("no change since A"). One is `TitleCacheEvictionService` (uses `EntityManagerFactory`); the team later banned exactly this with ArchUnit `shouldNotUseEntityManagerDirectly` (`51a0f0678c`, #12317, 2026-03-25) and deleted the class in #13799 (`d63a7aec45`, 2026-09-12).
   Contrast: Artemis #1, the hidden coupling on `ProgrammingPlagiarismDetectionService`, counts as "resolved" under O2 only because the two files stopped changing together; no structure changed.

## Leakage risks found
- **GitHub PR cache:** `github_cache.json` is reused even with `--no-gh` (README). An old `--out` folder leaks today's open PRs. I used fresh folders. Fix: key the cache by the B sha.
- **Date resolution:** dates resolve on today's HEAD first-parent line (only past commits; negligible; T0 passed as a SHA). **LLM:** off (`--llm-top 0`); a model trained after T0 would leak.
- **Built with hindsight (cannot be removed):** detectors, gate exceptions and thresholds were written in Nov 2026 by people who had seen these repos after 2025, and were tuned on A = 2025-03-01 -> B. This bias favours us, so the negative result is conservative.
- **No other future source:** in run.py, docs, ArchUnit rules, manifests, commit messages and history are all read at or before T0.

## Why NO-GO
- **The rule:** GO needs a clear precision@10 win over the best baseline on at least one repo, and not worse elsewhere.
- **O1:** Artemis ours .20 vs LOC / kind prior .30 (cards), .00 vs .40 (all); Keycloak .20 vs .10 is one hit, and both hits are artefacts. **O2, O3:** churn, kind prior or LOC beat ours.
- **Low base rates (3-12%):** within 21 months the teams rarely fix these smells, so a live "Blind Future Trial" would mostly show "nothing happened".
- **Not this feature, but worth fixing:** the manifest reader counts test-jar deps as declared; wildcard-import resolution creates false cross-module edges (Keycloak); the cost gate hid the one smell type the team later banned.
- **For reference:** the probe adds one B snapshot plus 12 months of history, 41-91 s on top of a 68-84 s judge run.
