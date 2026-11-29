# external-tools: DesigniteJava, RefactoringMiner, ARCADE, archlint in `--precision precise`

**What:** `scripts/install_tools.sh` (idempotent, official GitHub sources, sha256 checked, prints versions) installs all 4 tools into `~/hackatum-tools` (`REPOJUDGE_TOOLS_DIR`). DesigniteJava is built from `3321c56` + `scripts/patches/designitejava.patch` (JDT 3.40; new TCC + foreign-data columns for ATFD; fixes an out-of-memory bug in its inheritance depth that broke Keycloak `storage`). Adapters in `integrations/external_tools.py` (was `judge/tools.py`): `git archive` export to /tmp (RMiner reads a `--shared --no-checkout` clone), cache per (tool, sha) in `out/<repo>/tool_cache/` (successful runs only, stamped with the tool version), 900 s timeout per call, "not installed" / "timed out" / "failed" without breaking the run.
**Uses:** exact Lanza–Marinescu God Class (WMC ≥ 47, TCC < 1/3, ATFD > 5) from Designite metrics, approximation as labelled fallback; per-finding `tool_agreement` / `tool_evidence` / science witness `agreeing_tools` (same file, same concern: size / coupling / cycle / layering), +0.1 on the witness ranking criterion per agreeing tool; RefactoringMiner moves turn "born" imports into moves (lineage gate) and match renamed classes for the genealogy; judge.md table per tool (ran, findings, runtime, agrees with top 20) and a Judge-card badge.

**Run:** `scripts/install_tools.sh`, then `uv run repojudge judge ~/hackatum-repos/artemis --a 2025-03-01 --b d8fc4519 --no-gh --precision precise --out /tmp/x`.

**Real numbers** (machine shared with 3 other judge runs, so runtimes are upper bounds):
| Repo | Tool | Ran | Findings at B | Runtime (A+B) | Agrees with top 20 |
|---|---|---|---|---|---|
| Artemis | DesigniteJava | yes, 36 modules | 1,844 (God Classes 44 → 112) | 193 s | 10 |
| Artemis | RefactoringMiner | 79/80 commits (cap 80 of 298 wanted) | 1,280 moves | 704 s | n/a (lineage: 17 genealogy matches via renamed classes, 0 suppressions flipped) |
| Artemis | ARCADE | yes | 27 (components 103 → 215) | 25 s | 18 |
| Artemis | archlint | yes | 659 | 3 s | 2 |
| Keycloak | DesigniteJava | yes, 96 modules | 6,774 (God Classes 95 → 133) | 230 s | 11 |
| Keycloak | RefactoringMiner | 80/80 (of 746 wanted) | 324 moves | 282 s | n/a (9 genealogy matches, 0 flips) |
| Keycloak | ARCADE | yes | 35 (components 315 → 391) | 402 s | 16 |
| Keycloak | archlint | yes | 170 | 3 s | 0 |
- Whole precise run: Artemis 18 min, Keycloak 18 min wall (fast mode ~2 / ~4.5 min). No tool passed 15 min, so no per-module fallback beyond Designite's.
- Hash: fast mode unchanged (Artemis `0db94e0abd6061d2`, Keycloak `182c9a033445bbf8`, base = new). Precise: Artemis `cfc65926e70cdcd2`, Keycloak `4e8f151715ca907c`: the exact God Class rule keeps 130 of 244 (Artemis) and 165 of 354 (Keycloak) God Class candidates, and tool agreement reorders ties.
- After the DEC-005 merge (tools from cache, so only the judge re-ran): fast hashes = references (Artemis `efb469f04791130d`, Keycloak `eb51309b9998212a`); precise Artemis `70a360708a24211a` (147 s), Keycloak `809bee8e53095fff` (100 s). Top-20 agreement there: Artemis Designite 10 / ARCADE 18 / archlint 2; Keycloak 2 / 17 / 0 (stable/main's new team-prior gate sends 142 Keycloak God Class findings to Appeals, so Designite has less to agree with).
- Caveat: ARCADE's agreement is weak: ACDC clusters are package-sized and its link-overload smell covers most big packages.

**Tests:** `uv run pytest -q`: 177 passed on the DEC-005 layout (14 in `backend/tests/integrations/test_external_tools.py`, 5 in `backend/tests/judge/test_external_evidence.py`; `backend/tests/conftest.py` hides installed tools from tests).
**Not done:** ARCADE topic smells (need Mallet); archlint only at B; RefactoringMiner capped at 80 commits (`REPOJUDGE_RMINER_MAX_COMMITS`); n8n precise not run.
