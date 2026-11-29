# Results: Artemis, Keycloak, n8n (generated 2026-11-28)

> **Regenerated 2026-11-28 ~22:20 with the redesigned report (stable/main 8a8bedc, metro map, Fix first = judge top 5, LLM judgments on).** Open `<repo>/index.html`. Current figures:
>
> | Repo | A → B | Candidates → survived → top | Rejected | Result hash | LLM (judge) | Cold analyze+drift / judge |
>|---|---|---|---|---|---|---|
>| artemis | `93eba08f05` → `d8fc451956` | 1,456 → 511 → 5 | 338 | `fcf9b103a05205f1` | 118,409 tokens, $0.0240 (gpt-6-luna) | 290.6 s / 581.6 s |
>| keycloak | `cc4a413db0` → `94ec569eb1` | 783 → 271 → 5 | 384 | `e33133f299ec42c4` | 35,709 tokens, $0.0104 (gpt-6-luna) | 184.0 s / - s |
>| n8n | `2cb9d9e29f` → `fb1aec9c26` | 3,968 → 732 → 5 | 2,851 | `fdfb7bfffaac9145` | 39,305 tokens, $0.0111 (gpt-6-luna) | 634.3 s / 1429.3 s |
>
> The sections below describe the earlier run (branch soner/counterproof-code) and are kept for reference.


Every number below is copied from the files in each folder (`judge.json`, `judge.md`, `report.md`, `llm_plan.json`, `llm_usage.json`). Nothing is hand-edited.
Code: branch `soner/counterproof-code` at `e099d8f`; `uv run pytest -q` passes 95 tests at that commit. A = last commit before 2025-03-01, B = the pinned commit.

## Summary

| Repo | A → B | LOC at B | Runtime (fresh / cached) | Candidates → survived (FIX · DECISION) → top | Appeals | Result hash | Tokens (LLM) | LLM cost preview (no calls made) |
|---|---|---|---|---|---|---|---|---|
| [Artemis](artemis/judge.md) | `93eba08f05` (2025-02-28) → `d8fc451956` (2026-11-27) | 1,874,743 | 545.4 s / 110.1 s | 1,463 → 519 (82 · 437) → 5 | 317 | `9696039bdc989b09` | 0 (LLM off, no key) | 15 calls, ~33,075 in / ~2,250 out: $0.005296 Haiku, $0.08865 Sonnet |
| [Keycloak](keycloak/judge.md) | `cc4a413db0` (2025-02-28) → `94ec569eb1` (2026-11-27) | 1,452,928 | 460.8 s / 74.7 s | 778 → 476 (61 · 415) → 5 | 95 | `cd91330629fd3946` | 0 (LLM off, no key) | 15 calls, ~9,270 in / ~2,250 out: $0.00244 Haiku, $0.04104 Sonnet |
| [n8n](n8n/judge.md) | `2cb9d9e29f` (2025-02-28) → `fb1aec9c26` (2026-11-27) | 5,447,115 | 613.9 s / 238.8 s | 3,453 → 597 (2 · 595) → 5 | 2,466 | `aa6648adc766fbdc` | 0 (LLM off, no key) | 15 calls, ~7,608 in / ~2,250 out: $0.00224 Haiku, $0.037716 Sonnet |

- **Runtime:** "fresh" = first run into an empty folder; most of it is fetching 100 open PRs (91 for Artemis) through `gh`, one API call per PR. "Cached" = re-run into the same folder, which reuses the frozen `github_cache.json`.
- **Same input, same hash:** the cached re-run gave the same result hash on every repo (see "Re-run check" below).
- **Hash vs older runs:** Artemis matches the morning run. Keycloak and n8n differ from the morning runs (`57a3a6369b502d05`, `90cc826fb10e47a1`; also slightly different candidate counts). Possible causes: today's freshly fetched open-PR list, and judge code merged since the morning. Not checked which one.
- **Cited lines checked at B:** Artemis 2,450/2,450; Keycloak 1,659/1,755 (96 dropped); n8n 6,808/6,813 (5 dropped). A citation that cannot be verified is dropped, never shown.
- **Token usage:** no LLM call was made (no team key yet), so 0 tokens and $0 for every analysis. `llm_plan.json` holds the exact prompts that would be sent (top 5 findings × 3 samples) and their estimated cost.

## Verdicts (one line each, from `judge.md`)
- **Artemis:** better governed (module rules 0 -> 12); less local changes (2.106 -> 2.132 modules per feature commit); fix first: FileUploadSubmissionResource.java: promiscuous controller, hidden coupling.
- **Keycloak:** more local changes (1.653 -> 1.63 modules per feature commit); fix first: AuthenticationManager.java: crossing, god class, unstable interface.
- **n8n:** less local changes (1.274 -> 1.571 modules per feature commit); fix first: agent-chat-integration.ts: crossing, god class, unstable interface.

## Top 5 per repo
| # | Artemis | Keycloak | n8n |
|---|---|---|---|
| 1 | FIX: FileUploadSubmissionResource.java | DECISION: AuthenticationManager.java | DECISION: agent-chat-integration.ts |
| 2 | FIX: TeamResource.java | DECISION: KeycloakModelUtils.java | DECISION: instance-ai-settings.service.ts |
| 3 | FIX: AdminCourseResource.java | DECISION: AdminPermissionsSchema.java | DECISION: types.ts |
| 4 | FIX: FileResource.java | FIX: GroupCoreModelSchema.java (SCIM imports private SPI without declaring it) | DECISION: agent-execution-thread.entity.ts |
| 5 | DECISION: LocalCITriggerService.java | DECISION: UserConsentModel.java | DECISION: agent.repository.ts |

## Bonus: today's rules applied to March 2025 (from `judge.md`)
- **Artemis:** 12 module-access rules at B, all added after A. Breaking import lines **201 at A → 1 at B** (8 cleaned then locked, 1 locked with debt left, 3 preventive).
- **Keycloak:** declared Maven dependencies, not enforced by a check. Undeclared (transitive-only) import lines **615 at A → 1,117 at B** (module pairs 49 → 106).
- **n8n:** `turbo boundaries`, enforced since 2026-07-15 (PR #33988). Import lines reaching into another package **0 at A → 14 at B** (5 pairs, 2 in the team's frozen baseline).
- **Before/after matrix cells** (module × module, B vs A): Artemis 387 new, 24 removed, 163 changed; Keycloak 74 new, 1 removed, 298 changed; n8n 94 new, 10 removed, 3 changed.
- **Guardrails** (ready rules in the repo's own mechanism): Artemis 7 (ArchUnit), Keycloak 5 (pom.xml), n8n 0 (no top-ranked FIX finding has a fitting template).

## Judge the judge (Artemis, `selftest-artemis/`)
`repojudge selftest ~/hackatum-repos/artemis --b d8fc4519 --seed 7`: 4 planted defects and 4 harmless decoys on one mutated commit in a throwaway clone. **Caught 4/4 (2 as FIX, 3 in top 5), 0 false alarms.** Runtime 132.0 s, selftest hash `5b5b70f740233976`. One seed only. `artemis/index.html` shows this box in the Robustness section.

## Re-run check
Cached re-run with the same A, B and frozen open-PR list (runtime from `judge.json` / the run log):

| Repo | Fresh run hash | Re-run hash | Re-run runtime |
|---|---|---|---|
| Artemis | `9696039bdc989b09` | `9696039bdc989b09` | 110.1 s (this re-run also added the selftest box; its files are the ones committed) |
| Keycloak | `cd91330629fd3946` | `cd91330629fd3946` | 74.7 s (re-run in a scratch copy; committed files are the fresh run) |
| n8n | `aa6648adc766fbdc` | `aa6648adc766fbdc` | 238.8 s (re-run in a scratch copy; committed files are the fresh run) |

## Files per repo
`index.html` (open it; the Judge tab comes first) · `judge.md` (written report) · `judge.json` (full result) · `judge.sarif` (for code-scanning tools) · `llm_plan.json` · `llm_usage.json` · `guardrails/` · `report.md` (repo map, LOC) · `results.json` (raw findings) · `github_cache.json` (frozen open-PR list, makes re-runs identical). All files are under 10 MB, so nothing was dropped.

## Reproduce
```bash
uv sync
uv run repojudge judge ~/hackatum-repos/artemis  --a 2025-03-01 --b d8fc4519   --out results/artemis
uv run repojudge judge ~/hackatum-repos/keycloak --a 2025-03-01 --b 94ec569eb1 --out results/keycloak
uv run repojudge judge ~/hackatum-repos/n8n      --a 2025-03-01 --b fb1aec9c26 --out results/n8n
uv run repojudge selftest ~/hackatum-repos/artemis --b d8fc4519 --seed 7 --out results/selftest-artemis
```
Repos need full history (no `--depth`). To get `artemis/index.html` with the "Judge the judge" box, copy `selftest-artemis/selftest.json` into `results/artemis/` and run the Artemis judge again.
