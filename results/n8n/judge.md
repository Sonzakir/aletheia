# Judge: n8n

**Verdict:** n8n is mixed since March 2025.

- Import lines that break declared npm dependencies rose 0 → 15 (none before).
- Self-admitted debt density fell 0.294 → 0.149 comments per kLOC (−49.3%).
- Changes touch more modules (1.274 -> 1.57 modules per commit) (95% interval excludes 0).

A = last commit before 2025-03-01 (`2cb9d9e29f`, 2025-02-28) · B = analysed commit (`fb1aec9c26`, 2026-11-27).

Precision: fast (impact zone 28229 files). Result hash `fdfb7bfffaac9145`.

Funnel: 3,968 candidates -> 2,851 rejected with a reason (Appeals) -> 385 merged into same-file cards -> 732 survived the checks (2 FIX, 730 DECISION) -> top 5 below (3,968 − 2,851 − 385 = 732).

## Top 5: 0 fix + 5 decide

### Fix (0)

### Decide (5)

#### 1. Unstable interface: instance-ai-approval.schema.ts  — DECISION NEEDED
- **Claim:** Stable dependencies (dependents keep changing with it) (Mo et al., TSE 2021 (Unstable Interface)).
- **Grounds:** `packages/@n8n/api-types/src/schemas/instance-ai-approval.schema.ts:7` 34 dependents, 8 change with it; `packages/@n8n/api-types/src/index.ts:1080` imports instance-ai-approval.schema.ts, co-changed 5x; `packages/@n8n/api-types/src/schemas/instance-ai.schema.ts:3` imports instance-ai-approval.schema.ts, co-changed 4x
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 346 changes since A (top quarter starts at 4); 162 bug-fix commit touches (extra evidence only); 1 later fix(es) trace back to PR #27206 (2026-04-01) that introduced this code; 3 fix(es) since A changed lines first written in 3 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #45498, #45569, #45574, #45579, #45604, #45607, #45612, #45616, #45618, #45619 touch this code.
- **Review with care:** open PR #45574 is among the riskiest 1% of 94 open PRs (84 code files, 9 modules; files-only JIT model, AUC 0.714; suspected).
- **What if (computed by the tool, not the LLM):** put a stable interface in front of instance-ai-approval.schema.ts and point its 8 co-changing dependents (index.ts, instance-ai.schema.ts, approval-review.ts and 5 more) at it -> co-changing dependents 8 -> 0 (bar 5): no longer an unstable interface; its 34 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#1 -> out).
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: born) · counterfactual ok (not a tangle finding) · cost ok (346 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 5 of 18 unstable_interface instances present at A (28%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 71 of 100 random weightings of the 5 criteria, #1 in 43; rank range 1–1 when the change history is resampled; Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #2 on: more changes per month (interest), cheaper to fix (effort); in the top 5 in 71 vs 62 of 100 weightings.
- **LLM judgment (3/3 samples agree, citations checked):** The approval schema is an unstable, highly shared interface: it has 34 dependents and 8 co-changing dependents, with consumers re-exporting or importing it across API types and instance-AI code. This matters because schema changes can ripple across those consumers; first stabilize or narrow its exported contract.
- **Decision:** Put instance-ai-approval.schema (34 dependents, 8 change with it) behind a smaller stable interface, or declare the current interface stable?
  - **Narrow the interface:** the tool will move the finding to Fix until dependents use the smaller interface.
  - **Declare it stable:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** new since A.
- **Caused by:** [PR #44166](https://github.com/n8n-io/n8n/pull/44166) (2026-11-17): +2 import lines; [PR #38422](https://github.com/n8n-io/n8n/pull/38422) (2026-09-15): +1 import lines

#### 2. dto.ts: crossing, unstable interface  — DECISION NEEDED
- **Claim:** Modularity (change propagates through this file both ways); Stable dependencies (dependents keep changing with it) (Mo et al., TSE 2021 (Crossing); Mo et al., TSE 2021 (Unstable Interface)).
- **Grounds:** `packages/@n8n/api-types/src/agents/dto.ts:59` fan-in 56, fan-out 19, co-changes both ways; `packages/@n8n/api-types/src/agents/index.ts:24` imports dto.ts, co-changed 13x; `packages/@n8n/api-types/src/schemas/instance-ai.schema.ts:33` imports dto.ts, co-changed 4x
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 66 changes since A (top quarter starts at 4); 13 bug-fix commit touches (extra evidence only); 2 later fix(es) trace back to PR #28017 (2026-05-06) that introduced this code; 7 fix(es) since A changed lines first written in 15 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #45523, #45569, #45579, #45589, #45590, #45591, #45604, #45612, #45616, #45618 touch this code.
- **Review with care:** open PR #45612 is among the riskiest 2% of 94 open PRs (46 code files, 8 modules; files-only JIT model, AUC 0.714; suspected).
- **What if (computed by the tool, not the LLM):** put a stable interface in front of dto.ts and point its 31 co-changing dependents (index.ts, instance-ai.schema.ts, types.ts and 5 more) at it -> co-changing dependents 31 -> 0 (bar 5): no longer an unstable interface; its 56 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#2 -> out).
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: born) · counterfactual ok (not a tangle finding) · cost ok (66 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 3 of 23 crossing instances present at A (13%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 62 of 100 random weightings of the 5 criteria, #1 in 6; rank range 2–44 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #3 on: changes speeding up (trend), cheaper to fix (effort); in the top 5 in 62 vs 33 of 100 weightings.
- **LLM judgment (3/3 samples agree, citations checked):** AgentsSettingsDto is a highly connected, unstable interface: it has fan-in 56 and fan-out 19, while 31 dependents co-change with it, so changes can require broad coordination across packages. First stabilize and narrow the DTO’s responsibilities, then update its dependents against the resulting cohesive interfaces.
- **Decision:** Split dto (fan-in 56, 31 dependents change with it) into cohesive services, or declare it a core service?
  - **Split into services:** the tool will move the finding to Fix and track the split until the measured complexity falls.
  - **Declare a core service:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** new since A.
- **Caused by:** [PR #30484](https://github.com/n8n-io/n8n/pull/30484) (2026-05-15): +2 import lines; [PR #31991](https://github.com/n8n-io/n8n/pull/31991) (2026-06-11): +2 import lines; [PR #43489](https://github.com/n8n-io/n8n/pull/43489) (2026-11-12): +2 import lines (+13 more)

#### 3. frontend-settings.ts: crossing, hidden coupling, unstable interface  — DECISION NEEDED
- **Claim:** Modularity (change propagates through this file both ways); Information hiding (a change in one silently needs the other); Stable dependencies (dependents keep changing with it) (Mo et al., TSE 2021 (Crossing); Mo et al., TSE 2021 (Modularity Violation); Wong et al., ICSE 2011; Mo et al., TSE 2021 (Unstable Interface)).
- **Grounds:** `packages/@n8n/api-types/src/frontend-settings.ts:84` fan-in 23, fan-out 7, co-changes both ways; `packages/@n8n/api-types/src/index.ts:7` imports frontend-settings.ts, co-changed 28x; `packages/cli/src/events/maps/relay.event-map.ts:5` imports frontend-settings.ts, co-changed 2x
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 119 changes since A (top quarter starts at 4); 16 bug-fix commit touches (extra evidence only); 1 later fix(es) trace back to PR #42915 (2026-11-16) that introduced this code; 1 fix(es) since A changed lines first written in 1 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #45498, #45527, #45555, #45574, #45604, #45607, #45612, #45616, #45619 touch this code.
- **Review with care:** open PR #45574 is among the riskiest 1% of 94 open PRs (84 code files, 9 modules; files-only JIT model, AUC 0.714; suspected).
- **What if (computed by the tool, not the LLM):** put a stable interface in front of frontend-settings.ts and point its 10 co-changing dependents (index.ts, relay.event-map.ts, knowledge.module.ts and 5 more) at it -> co-changing dependents 10 -> 0 (bar 5): no longer an unstable interface; its 23 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; the card keeps modularity_violation and moves from #3 to #30.
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: born) · counterfactual ok (not a tangle finding) · cost ok (119 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 3 of 23 crossing instances present at A (13%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 33 of 100 random weightings of the 5 criteria, #1 in 1; rank range 2–12 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #4 on: more changes per month (interest), more code depends on it (blast radius); in the top 5 in 33 vs 32 of 100 weightings.
- **LLM judgment (3/3 samples agree, citations checked):** `FrontendSettings` is a high-fan-in shared interface with unstable dependents, crossing the `client/@n8n/api-types` and `client/@n8n/config` boundary; changes can ripple across consumers. First clarify ownership and split module-specific settings contracts to reduce that coupling.
- **Decision:** Split frontend-settings (fan-in 23, 10 dependents change with it) into cohesive services, or declare it a core service?
  - **Split into services:** the tool will move the finding to Fix and track the split until the measured complexity falls.
  - **Declare a core service:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** new since A.
- **Caused by:** [PR #14877](https://github.com/n8n-io/n8n/pull/14877) (2025-04-28): +1 import lines; [PR #22009](https://github.com/n8n-io/n8n/pull/22009) (2025-11-21): +1 import lines; [PR #25447](https://github.com/n8n-io/n8n/pull/25447) (2026-02-06): +1 import lines (+3 more)
- **Changed together in:** [PR #35994](https://github.com/n8n-io/n8n/pull/35994) (2026-08-11): changed together with a partner file; [PR #36499](https://github.com/n8n-io/n8n/pull/36499) (2026-08-18): changed together with a partner file; [PR #36727](https://github.com/n8n-io/n8n/pull/36727) (2026-08-21): changed together with a partner file

#### 4. Unstable interface: mcp.schema.ts  — DECISION NEEDED
- **Claim:** Stable dependencies (dependents keep changing with it) (Mo et al., TSE 2021 (Unstable Interface)).
- **Grounds:** `packages/@n8n/api-types/src/schemas/mcp.schema.ts:5` 12 dependents, 5 change with it; `packages/@n8n/api-types/src/index.ts:911` imports mcp.schema.ts, co-changed 14x; `packages/cli/src/modules/mcp/mcp-protected-resource.ts:1` imports mcp.schema.ts, co-changed 10x
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 346 changes since A (top quarter starts at 4); 65 bug-fix commit touches (extra evidence only); 1 later fix(es) trace back to PR #26674 (2026-03-06) that introduced this code; 1 fix(es) since A changed lines first written in 2 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #45498, #45522, #45574, #45604, #45607, #45612, #45616, #45619 touch this code.
- **Review with care:** open PR #45574 is among the riskiest 1% of 94 open PRs (84 code files, 9 modules; files-only JIT model, AUC 0.714; suspected).
- **What if (computed by the tool, not the LLM):** put a stable interface in front of mcp.schema.ts and point its 5 co-changing dependents (index.ts, mcp-protected-resource.ts, mcp-scopes.ts and 2 more) at it -> co-changing dependents 5 -> 0 (bar 5): no longer an unstable interface; its 12 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#4 -> out).
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: born) · counterfactual ok (not a tangle finding) · cost ok (346 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 5 of 18 unstable_interface instances present at A (28%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 32 of 100 random weightings of the 5 criteria, #1 in 3; rank range 2–13 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #5 on: cheaper to fix (effort); in the top 5 in 32 vs 32 of 100 weightings.
- **LLM judgment (3/3 samples agree, citations checked):** mcp.schema.ts is an unstable, high-fan-in interface: it has 12 dependents and 5 co-changing dependents, with consumers across api-types and CLI; changes therefore risk coordinated downstream edits. First stabilize and narrow the exported contract to reduce direct coupling.
- **Decision:** Put mcp.schema (12 dependents, 5 change with it) behind a smaller stable interface, or declare the current interface stable?
  - **Narrow the interface:** the tool will move the finding to Fix until dependents use the smaller interface.
  - **Declare it stable:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** new since A.
- **Last touched by (git blame, not proof of cause):** PR #31298 (1 lines)

#### 5. instance-ai-settings.service.ts: crossing, unstable interface  — DECISION NEEDED
- **Claim:** Modularity (change propagates through this file both ways); Stable dependencies (dependents keep changing with it) (Mo et al., TSE 2021 (Crossing); Mo et al., TSE 2021 (Unstable Interface)).
- **Grounds:** `packages/cli/src/modules/instance-ai/instance-ai-settings.service.ts:284` fan-in 18, fan-out 36, co-changes both ways; `packages/cli/src/events/maps/relay.event-map.ts:52` imports instance-ai-settings.service.ts, co-changed 2x; `packages/cli/src/modules/instance-ai/instance-ai-model.service.ts:24` imports instance-ai-settings.service.ts, co-changed 6x
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 38 changes since A (top quarter starts at 4); 5 bug-fix commit touches (extra evidence only); 2 later fix(es) trace back to PR #27206 (2026-04-01) that introduced this code; 9 fix(es) since A changed lines first written in 11 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #45574, #45579, #45618, #45619 touch this code.
- **Review with care:** open PR #45574 is among the riskiest 1% of 94 open PRs (84 code files, 9 modules; files-only JIT model, AUC 0.714; suspected).
- **What if (computed by the tool, not the LLM):** put a stable interface in front of instance-ai-settings.service.ts and point its 10 co-changing dependents (relay.event-map.ts, instance-ai-model.service.ts, instance-ai-setup-telemetry.service.ts and 5 more) at it -> co-changing dependents 10 -> 0 (bar 5): no longer an unstable interface; its 18 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#5 -> out).
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: born) · counterfactual ok (not a tangle finding) · cost ok (38 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 3 of 23 crossing instances present at A (13%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 32 of 100 random weightings of the 5 criteria, #1 in 2; rank range 3–44 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **LLM judgment (3/3 samples agree, citations checked):** InstanceAiSettingsService is a crossing, unstable interface: it has fan-in 18 and fan-out 36, with 10 co-changing dependents, so changes can ripple across many modules. First, separate a stable interface and shared types from the service implementation to reduce that coupling.
- **Decision:** Split instance-ai-settings.service (fan-in 18, 10 dependents change with it) into cohesive services, or declare it a core service?
  - **Split into services:** the tool will move the finding to Fix and track the split until the measured complexity falls.
  - **Declare a core service:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** new since A.
- **Caused by:** [PR #27206](https://github.com/n8n-io/n8n/pull/27206) (2026-04-01): +7 import lines; [PR #34493](https://github.com/n8n-io/n8n/pull/34493) (2026-07-27): +5 import lines; [PR #27939](https://github.com/n8n-io/n8n/pull/27939) (2026-04-02): +2 import lines (+10 more)

## Modules at a glance

Purpose quoted from the repo; LLM summaries only where no sentence defines the module, quote-locked

108 passports: quoted 44, LLM 31, no purpose 33; quotes checked 31/33, dropped 2.

| Module | Purpose | Rung | Born / extracted | In / out | Rule breaks |
|---|---|---|---|---:|---:|
| `n8n-nodes-base` | Base nodes of n8n (`packages/nodes-base/package.json:4`) | quoted (manifest) | existed at A, files 2789 → 3706 | 2 / 9 | 0 |
| `n8n` | n8n Workflow Automation Tool (`packages/cli/package.json:4`) | quoted (manifest) | existed at A, files 543 → 2635 | 1 / 48 | 11 |
| `n8n-editor-ui` | Workflow Editor UI for n8n (`packages/frontend/editor-ui/package.json:4`) | quoted (manifest) | existed at A, files 706 → 2536 | 0 / 36 | 0 |
| `@n8n/n8n-nodes-langchain` | The purpose of @n8n/n8n-nodes-langchain is not documented here; supplied identifiers include N8nOutputParser and helpers. | summarised by LLM | existed at A, files 206 → 596 | 1 / 11 | 0 |
| `@n8n/api-types` | The purpose is not documented; identifiers include agent-json-config.schema and instance-ai.schema. | summarised by LLM | existed at A, files 70 → 531 | 35 / 4 | 0 |
| `@n8n/design-system` | No purpose found | no purpose found | existed at A, files 183 → 477 | 19 / 4 | 0 |
| `@n8n/instance-ai` | Instance AI is an autonomous agent embedded in every n8n instance. (`packages/@n8n/instance-ai/docs/architecture.md:5`) | quoted | born after A, files 0 → 473 | 1 / 10 | 0 |
| `@n8n/typeorm` | Data-Mapper ORM for TypeScript, ES7, ES6, ES5. Supports PostgreSQL and SQLite databases. (`packages/@n8n/typeorm/package.json:4`) | quoted (manifest) | born after A, files 0 → 446 | 12 / 0 | 0 |
| `@n8n/ai-workflow-builder` | The purpose is not documented; the supplied identifiers include index, stream-processor, tools, types, and workflow. | summarised by LLM | born after A, files 0 → 269 | 3 / 10 | 0 |
| `@n8n/agents` | AI agent SDK for n8n's code-first execution engine (`packages/@n8n/agents/package.json:4`) | quoted (manifest) | born after A, files 0 → 215 | 3 / 4 | 0 |
| `@n8n/workflow-sdk` | TypeScript SDK for programmatically creating n8n workflows (`packages/@n8n/workflow-sdk/package.json:4`) | quoted (manifest) | born after A, files 0 → 210 | 3 / 4 | 0 |
| `@n8n/db` | The supplied identifiers for @n8n/db are abstract-entity, base-repository, index, transaction, and types-db. | summarised by LLM | born after A, files 0 → 205 | 12 / 12 | 0 |
| `n8n-core` | Core functionality of n8n (`packages/core/package.json:4`) | quoted (manifest) | existed at A, files 103 → 156 | 13 / 11 | 0 |
| `n8n-workflow` | Workflow base code of n8n (`packages/workflow/package.json:4`) | quoted (manifest) | existed at A, files 71 → 134 | 39 / 6 | 0 |
| `@n8n/ai-utilities` | Utilities for building AI nodes in n8n (`packages/@n8n/ai-utilities/package.json:4`) | quoted (manifest) | born after A, files 0 → 128 | 7 / 5 | 0 |
| `@n8n/engine` | n8n workflow execution engine (v2) (`packages/@n8n/engine/package.json:4`) | quoted (manifest) | born after A, files 0 → 117 | 2 / 6 | 0 |
| `@n8n/cli` | Client CLI for n8n — manage workflows, executions, and credentials from the terminal (`packages/@n8n/cli/package.json:4`) | quoted (manifest) | born after A, files 0 → 99 | 0 / 2 | 0 |
| `@n8n/backend-services` | This module's backend services apply RBAC, project scope, session grants, and HITL confirmation rules. (`packages/@n8n/instance-ai/docs/sandboxing.md:257`) | summarised by LLM | born after A, files 0 → 79 | 8 / 16 | 0 |
| `@n8n/decorators` | The relationship between args, rest-controller, route, scoped, and system-task is not specified. | summarised by LLM | born after A, files 0 → 77 | 14 / 6 | 0 |
| `@n8n/config` | The supplied information does not describe @n8n/config; it only lists agents.config and executions.config. | summarised by LLM | existed at A, files 30 → 69 | 22 / 2 | 0 |
| `@n8n/scheduler` | The @n8n/scheduler module is identified here by errors, schedule, task, task-handler, and types. | summarised by LLM | born after A, files 0 → 68 | 1 / 3 | 0 |
| `@n8n/eslint-plugin-community-nodes` | This module's purpose is not documented; supplied identifiers include ast-utils and constants. | summarised by LLM | born after A, files 0 → 64 | 2 / 3 | 0 |
| `@n8n/frontend-module-type-availability-policies` | The supplied information does not describe this module; it only names ContactAdminModal and type-availability-policies.store. | summarised by LLM | born after A, files 0 → 64 | 1 / 13 | 0 |
| `@n8n/expression-runtime` | Secure, isolated expression evaluation runtime for n8n (`packages/@n8n/expression-runtime/package.json:4`) | quoted (manifest) | born after A, files 0 → 63 | 3 / 3 | 0 |
| `@n8n/utils` | The purpose of @n8n/utils is not established here; its listed identifiers include ensure-error and get-error-message. | summarised by LLM | existed at A, files 5 → 58 | 45 / 1 | 0 |
| `@n8n/frontend-module-promotions` | The module’s purpose is not specified by the supplied documentation; related identifiers include promotions.constants and promotions.types. | summarised by LLM | born after A, files 0 → 57 | 1 / 12 | 0 |
| `@n8n/backend-module-apps` | This module covers apps endpoints and app versions, including apps.controller and app-version.repository. | summarised by LLM | born after A, files 0 → 53 | 1 / 15 | 0 |
| `n8n-containers` | No purpose found | no purpose found | born after A, files 0 → 53 | 0 / 0 | 0 |
| `@n8n/eslint-config` | The purpose of @n8n/eslint-config is not documented here; supplied identifiers include backend-network-boundary and unsealed-entity-write.factory. | summarised by LLM | existed at A, files 5 → 50 | 0 / 1 | 0 |
| `@n8n/chat` | A chat integration allows the users of a chat app, e.g. (`docs/backend/agent-publication.md:36`) | quoted | existed at A, files 38 → 49 | 1 / 2 | 0 |
| `@n8n/backend-network` | The supplied information does not describe this module; it only lists client-request-error and outbound-http. | summarised by LLM | born after A, files 0 → 47 | 9 / 7 | 0 |
| `@n8n/rest-api-client` | The module's purpose is not documented; its relationship to tags, types, users, utils, or workflows is unknown. | summarised by LLM | born after A, files 0 → 47 | 14 / 7 | 0 |
| `@n8n/frontend-module-sdk` | No documented purpose is supplied; identifiers include capabilityRegistry and declareCapability. | summarised by LLM | born after A, files 0 → 46 | 14 / 6 | 0 |
| `@n8n/frontend-module-inbox` | No purpose is documented for @n8n/frontend-module-inbox; supplied identifiers include inbox.constants and workflowReviews.api. | summarised by LLM | born after A, files 0 → 45 | 1 / 10 | 0 |
| `@n8n/code-health` | Static analysis and code quality enforcement for the n8n monorepo (`packages/quality/policy/code-health/package.json:5`) | quoted (manifest) | born after A, files 0 → 40 | 0 / 1 | 0 |
| `@n8n/frontend-module-mcp` | Purpose is not specified; supplied identifiers include clients.utils and mcp.constants. | summarised by LLM | born after A, files 0 → 40 | 1 / 13 | 0 |
| `@n8n/backend-module-data-table` | The module is associated with data-table.controller and data-table.service. | summarised by LLM | born after A, files 0 → 38 | 1 / 13 | 0 |
| `@n8n/mcp-browser` | Browser automation MCP tools built on Playwright, WebDriver BiDi, and safaridriver (`packages/@n8n/mcp-browser/package.json:4`) | quoted (manifest) | born after A, files 0 → 36 | 2 / 0 | 0 |
| `@n8n/telemetry` | Telemetry shows the product team how people use n8n. (`docs/backend/observability.md:33`) | quoted | born after A, files 0 → 35 | 8 / 2 | 0 |
| `@n8n/frontend-module-apps` | The supplied identifiers for this module are apps.api, apps.constants, apps.permissions, bindingKinds, and useAppVersions. | summarised by LLM | born after A, files 0 → 32 | 1 / 11 | 0 |
| `@n8n/n8n-benchmark` | Cli for running benchmark tests for n8n (`packages/quality/efficiency/scale/benchmark/package.json:4`) | quoted (manifest) | born after A, files 0 → 31 | 0 / 0 | 0 |
| `@n8n/frontend-module-roles` | Purpose is not documented; supplied identifiers include CustomRolesUpgradeModal and RoleSelectDropdown. | summarised by LLM | born after A, files 0 → 29 | 1 / 9 | 0 |
| `@n8n/mcp-apps` | MCP Apps UI resources and server helpers for n8n (`packages/@n8n/mcp-apps/package.json:4`) | quoted (manifest) | born after A, files 0 → 29 | 1 / 2 | 0 |
| `@n8n/task-runner` | The task runner is a separate process next to the main in regular mode, or next to the worker in queue mode. (`docs/backend/sandboxing.md:32`) | quoted | existed at A, files 29 → 29 | 1 / 6 | 0 |
| `@n8n/backend-module-execution-limits` | Its purpose is not specified; supplied identifiers include execution-limit-usage.repository and execution-limits-snapshot. | summarised by LLM | born after A, files 0 → 26 | 1 / 12 | 0 |
| `@n8n/backend-module-mcp-servers` | Purpose is unspecified; supplied identifiers include mcp-servers and mcp-server.entity. | summarised by LLM | born after A, files 0 → 26 | 1 / 13 | 2 |
| `@n8n/json-schema-to-zod` | Converts JSON schema objects into Zod schemas (`packages/@n8n/json-schema-to-zod/package.json:4`) | quoted (manifest) | existed at A, files 26 → 26 | 1 / 0 | 0 |
| `@n8n/errors` | The module includes bad-request.error and not-found.error. | summarised by LLM | born after A, files 0 → 25 | 32 / 0 | 0 |
| `@n8n/backend-common` | The supplied information does not describe @n8n/backend-common’s purpose; it only lists environment and logger. | summarised by LLM | born after A, files 0 → 24 | 17 / 7 | 0 |
| `@n8n/node-cli` | Official CLI for developing community nodes for n8n (`packages/@n8n/node-cli/package.json:4`) | quoted (manifest) | born after A, files 0 → 24 | 0 / 1 | 0 |
| `@n8n/permissions` | The purpose of @n8n/permissions is not established by the supplied documentation; identifiers include get-resource-permissions.ee and has-global-scope.ee. | summarised by LLM | existed at A, files 5 → 24 | 22 / 0 | 0 |
| `@n8n/backend-module-insights` | No documented purpose is provided for this module; the supplied identifiers include insights.controller and insights.service. | summarised by LLM | born after A, files 0 → 22 | 1 / 12 | 0 |
| `@n8n/frontend-module-insights` | The purpose of InsightsSummary and insights.store is not documented in the supplied information. | summarised by LLM | born after A, files 0 → 22 | 1 / 11 | 0 |
| `@n8n/stores` | The @n8n/stores module contains constants, rbac.store, settings.store, useRootStore, and users.store. | summarised by LLM | born after A, files 0 → 20 | 14 / 8 | 0 |
| `@n8n/composables` | The supplied documentation does not specify the purpose of @n8n/composables, including useClipboard and useDebounce. | summarised by LLM | existed at A, files 2 → 19 | 14 / 6 | 0 |
| `@n8n/crdt` | CRDT abstraction layer for n8n collaborative editing (`packages/@n8n/crdt/package.json:4`) | quoted (manifest) | born after A, files 0 → 19 | 0 / 0 | 0 |
| `@n8n/frontend-module-api-keys` | No purpose found | no purpose found | born after A, files 0 → 19 | 1 / 10 | 0 |
| `@n8n/frontend-module-mcp-servers` | No purpose found | no purpose found | born after A, files 0 → 18 | 1 / 10 | 0 |
| `@n8n/node-engine-compatibility` | Adapts v1 nodes and workflows to the Engine v2 execution model (`packages/@n8n/node-engine-compatibility/package.json:4`) | quoted (manifest) | born after A, files 0 → 17 | 1 / 5 | 0 |
| `@n8n/backend-module-execution-ledger` | No purpose found | no purpose found | born after A, files 0 → 16 | 1 / 11 | 2 |
| `@n8n/blob-storage` | Blob storage layer for n8n, with filesystem, S3, and Azure Blob backends (`packages/@n8n/blob-storage/package.json:4`) | quoted (manifest) | born after A, files 0 → 16 | 4 / 7 | 0 |
| `@n8n/mcp-browser-extension` | Chrome extension that lets n8n AI control browser tabs via CDP (`packages/@n8n/mcp-browser-extension/package.json:5`) | quoted (manifest) | born after A, files 0 → 15 | 0 / 1 | 0 |
| `@n8n/constants` | No purpose found | no purpose found | born after A, files 0 → 14 | 25 / 0 | 0 |
| `@n8n/frontend-module-engine-v2` | No purpose found | no purpose found | born after A, files 0 → 12 | 1 / 7 | 0 |
| `@n8n/rules-engine` | Lightweight rules engine for registering, running, and reporting rule violations (`packages/quality/policy/rules-engine/package.json:5`) | quoted (manifest) | born after A, files 0 → 12 | 1 / 0 | 0 |
| `@n8n/workflow-engine-check` | Reports whether a workflow can run on engine v2, and why not (`packages/@n8n/workflow-engine-check/package.json:4`) | quoted (manifest) | born after A, files 0 → 12 | 3 / 1 | 0 |
| `@n8n/frontend-constants` | No purpose found | no purpose found | born after A, files 0 → 11 | 13 / 0 | 0 |
| `@n8n/vitest-config` | No purpose found | no purpose found | existed at A, files 1 → 11 | 3 / 0 | 0 |
| `@n8n/code-runtime-js` | JS runtime that runs Code node tasks inside a code sandbox (`packages/@n8n/code-runtime-js/package.json:5`) | quoted (manifest) | born after A, files 0 → 10 | 0 / 3 | 0 |
| `@n8n/n8n-node-codegen` | Generates version 2 of the n8n node from the public API spec (`packages/@n8n/n8n-node-codegen/package.json:5`) | quoted (manifest) | born after A, files 0 → 10 | 0 / 2 | 0 |
| `@n8n/backend-test-utils` | No purpose found | no purpose found | born after A, files 0 → 9 | 0 / 9 | 0 |
| `@n8n/client-oauth2` | No purpose found | no purpose found | existed at A, files 8 → 9 | 4 / 2 | 0 |
| `@n8n/eslint-plugin-design-system` | No purpose found | no purpose found | born after A, files 0 → 9 | 1 / 0 | 0 |
| `@n8n/frontend-module-otel` | No purpose found | no purpose found | born after A, files 0 → 9 | 1 / 8 | 0 |
| `@n8n/frontend-module-self-healing` | No purpose found | no purpose found | born after A, files 0 → 9 | 1 / 8 | 0 |
| `@n8n/hooks-api` | Versioned in-process contract between n8n and extensions that load into the n8n process (`packages/@n8n/hooks-api/package.json:4`) | quoted (manifest) | born after A, files 0 → 9 | 1 / 0 | 0 |
| `@n8n/tournament` | Output compatible rewrite of riot tmpl (`packages/@n8n/tournament/package.json:4`) | quoted (manifest) | born after A, files 0 → 9 | 2 / 0 | 0 |
| `@n8n/backend-module-code-sandbox` | No purpose found | no purpose found | born after A, files 0 → 8 | 1 / 8 | 0 |
| `@n8n/backend-module-quick-connect` | No purpose found | no purpose found | born after A, files 0 → 8 | 1 / 9 | 0 |
| `@n8n/codemirror-lang-html` | HTML + n8n expression language support for CodeMirror 6 (`packages/@n8n/codemirror-lang-html/package.json:4`) | quoted (manifest) | born after A, files 0 → 8 | 0 / 0 | 0 |
| `@n8n/extension-sdk` | No purpose found | no purpose found | born after A, files 0 → 8 | 0 / 0 | 0 |
| `@n8n/inbound-auth` | No purpose found | no purpose found | born after A, files 0 → 8 | 5 / 3 | 0 |
| `@n8n/oxlint-config` | No purpose found | no purpose found | born after A, files 0 → 8 | 16 / 0 | 0 |
| `@n8n/syslog-client` | No purpose found | no purpose found | born after A, files 0 → 8 | 1 / 0 | 0 |
| `@n8n/backend-module-durable-leases` | No purpose found | no purpose found | born after A, files 0 → 7 | 1 / 8 | 0 |
| `@n8n/code-task-contract` | Format of the input and result files of code tasks, shared by n8n and the code runtimes (`packages/@n8n/code-task-contract/package.json:4`) | quoted (manifest) | born after A, files 0 → 7 | 2 / 3 | 0 |
| `@n8n/codemirror-lang-sql` | SQL + n8n expression language support for CodeMirror 6 (`packages/@n8n/codemirror-lang-sql/package.json:4`) | quoted (manifest) | born after A, files 0 → 6 | 1 / 1 | 0 |
| `@n8n/frontend-test-utils` | No purpose found | no purpose found | born after A, files 0 → 6 | 0 / 4 | 0 |
| `@n8n/imap` | No purpose found | no purpose found | existed at A, files 6 → 6 | 1 / 1 | 0 |
| `@n8n/leases` | Contracts for leases held by one process in a cluster (`packages/@n8n/leases/package.json:4`) | quoted (manifest) | born after A, files 0 → 6 | 1 / 0 | 0 |
| `n8n-node-dev` | CLI to simplify n8n credentials/node development (`packages/node-dev/package.json:4`) | quoted (manifest) | existed at A, files 6 → 6 | 0 / 3 | 0 |
| `@n8n/backend-module-workflow-builder` | No purpose found | no purpose found | born after A, files 0 → 5 | 1 / 5 | 0 |
| `@n8n/module-cli` | Interactive scaffolder for n8n modules (`packages/@n8n/module-cli/package.json:5`) | quoted (manifest) | born after A, files 0 → 5 | 0 / 0 | 0 |
| `@n8n/chat-hub` | No purpose found | no purpose found | born after A, files 0 → 4 | 2 / 1 | 0 |
| `@n8n/codemirror-lang` | Language support package for CodeMirror 6 in n8n (`packages/@n8n/codemirror-lang/package.json:4`) | quoted (manifest) | existed at A, files 4 → 4 | 2 / 0 | 0 |
| `@n8n/frontend-module-html-display-mode` | No purpose found | no purpose found | born after A, files 0 → 4 | 1 / 5 | 0 |
| `@n8n/backend-docs-site` | Local Starlight site that renders docs/backend in place. Run it with `pnpm docs:backend` from the repository root. (`packages/@n8n/backend-docs-site/package.json:6`) | quoted (manifest) | born after A, files 0 → 3 | 0 / 0 | 0 |
| `@n8n/frontend-module-instance-registry` | No purpose found | no purpose found | born after A, files 0 → 3 | 1 / 4 | 0 |
| `@n8n/i18n` | No purpose found | no purpose found | born after A, files 0 → 3 | 18 / 1 | 0 |
| `@n8n/scan-community-package` | Static code analyser for n8n community packages (`packages/@n8n/scan-community-package/package.json:4`) | quoted (manifest) | born after A, files 0 → 3 | 0 / 2 | 0 |
| `@n8n/stylelint-config` | No purpose found | no purpose found | born after A, files 0 → 3 | 0 / 0 | 0 |
| `@n8n/app-sdk` | Browser client that n8n apps use to reach their bound workflows, data tables, and agents (`packages/@n8n/app-sdk/package.json:4`) | quoted (manifest) | born after A, files 0 → 2 | 0 / 0 | 0 |
| `@n8n/frontend-utils` | No purpose found | no purpose found | born after A, files 0 → 2 | 3 / 0 | 0 |
| `@n8n/ai-node-sdk` | SDK for building AI nodes in n8n (`packages/@n8n/ai-node-sdk/package.json:4`) | quoted (manifest) | born after A, files 0 → 1 | 0 / 1 | 0 |
| `@n8n/create-node` | Official CLI to create new community nodes for n8n (`packages/@n8n/create-node/package.json:4`) | quoted (manifest) | born after A, files 0 → 1 | 0 / 0 | 0 |
| `@n8n/di` | No purpose found | no purpose found | existed at A, files 1 → 1 | 26 / 0 | 0 |
| `@n8n/efficiency` | No purpose found | no purpose found | born after A, files 0 → 1 | 0 / 0 | 0 |
| `@n8n/frontend-vite-config` | No purpose found | no purpose found | born after A, files 0 → 1 | 1 / 0 | 0 |

## Guardrails: lock in each fix

No top-ranked FIX finding has a fitting template in the repo's own enforcement mechanism.

## Bug archaeology (SZZ, suspected)

- B-SZZ (blame -w at the fix's parent) + R-SZZ (most recent candidate) + PR-SZZ (squash title). suspected (plain SZZ is right about half the time on Java).
- 500 fix commits analysed (cap 500, most recent first; 5639 found by title); 345 changed production Java/TS lines, 4846 lines blamed (137 skipped: merge, bulk/reformat or root commits).
- 878 candidate introducing commits (B-SZZ); 313 most-recent introducers (R-SZZ), 277 of them between A and B; 307 mapped to a PR (98%, PR-SZZ).
- Bugs stay extra evidence (DEC-002): SZZ never creates, removes or ranks a finding.
- PRs whose code later fixes changed most: #26077 (3 fixes) feat(core): Add runtime bundle and extension utilities (#26077); #42768 (3 fixes) fix(core): Let expressions read Error objects in item data (#42768); #43498 (3 fixes) feat(ai-builder): Run Assistant helper calls on a utility model (#4349; #4449 (2 fixes) feat(Microsoft Outlook Node): Node overhaul (#4449); #5101 (2 fixes) refactor(core): Add more overloads for string-type node parameters (no
- Top finding **Unstable interface: instance-ai-approval.schema.ts**: 1 later fix(es) trace back to PR #27206 (2026-04-01) that introduced this code; 3 fix(es) since A changed lines first written in 3 PR(s)/commit(s) (SZZ, suspected).
- Top finding **dto.ts: crossing, unstable interface**: 2 later fix(es) trace back to PR #28017 (2026-05-06) that introduced this code; 7 fix(es) since A changed lines first written in 15 PR(s)/commit(s) (SZZ, suspected).
- Top finding **frontend-settings.ts: crossing, hidden coupling, unstable interface**: 1 later fix(es) trace back to PR #42915 (2026-11-16) that introduced this code; 1 fix(es) since A changed lines first written in 1 PR(s)/commit(s) (SZZ, suspected).
- Top finding **Unstable interface: mcp.schema.ts**: 1 later fix(es) trace back to PR #26674 (2026-03-06) that introduced this code; 1 fix(es) since A changed lines first written in 2 PR(s)/commit(s) (SZZ, suspected).
- Top finding **instance-ai-settings.service.ts: crossing, unstable interface**: 2 later fix(es) trace back to PR #27206 (2026-04-01) that introduced this code; 9 fix(es) since A changed lines first written in 11 PR(s)/commit(s) (SZZ, suspected).
- LLM4SZZ re-rank: on; 8 fix(es) with 2+ candidates in the top findings; cost preview 8 calls, ~9831 in / ~1200 out tokens (claude-haiku-5-5 USD 0.001888, gpt-5-mini USD 0.004858, claude-sonnet-5-5 USD 0.031662). Prompts: `llm4szz_plan.json`. 5 answers passed the citation check, 0 rejected.

## Change risk per commit (JIT, Kamei et al. TSE 2013)

- Kamei et al. TSE 2013 change metrics, L2 logistic regression (numpy), SZZ labels; suspected: labels come from SZZ (about half right on Java); risk is a ranking aid, not a verdict.
- 12214 commits A..B; trained on the oldest 8549 (382 SZZ-blamed), tested on the 3665 after 2026-09-09 (306 blamed).
- Test AUC 0.764 (all features), 0.714 (files only), 0.759 (added lines only, LApredict baseline); train AUC 0.799. 0.5 = coin flip. Caveat: test commits near B had less time to be blamed by a later fix, so test labels are incomplete; and big commits have more lines a later fix can blame, so size predicts SZZ labels partly by construction.
- Strongest risk factors (standardised weights): la +0.97, nd +0.50, entropy +0.37, ndev -0.22.
- Riskiest open PRs (files-only (nf, nd, ns, nuc, ndev, age): the gh cache has file lists, not line counts or authors): #45574 feat(core): Add API-first runtime credentials with (risk 0.921); #45612 feat(ai-builder): Run eval Agents with their memor (risk 0.854); #45616 chore: Resolve master→3.x sync conflict (risk 0.853); #45527 Prototype/ligo 1510 apply credentials in flight (risk 0.831); #45523 feat(core): Run external agent approvals in the ba (risk 0.814)
- Riskiest of the latest commits: #44905 feat(core, editor): Limit the instance skill picke (risk 0.851, top 1%); #45106 feat(core, editor): Connect AI clients to custom M (risk 0.796, top 5%); #45165 feat(core): Add endpoints to run and stop agents o (risk 0.748, top 10%).

## External tools (triangulation)

Skipped: precision fast (run with `--precision precise`; install with `scripts/install_tools.sh`).

## Security: known vulnerabilities in libraries (OSV.dev)

- **A:** 156 vulnerable of 2708 libraries (20 critical, 76 high, 49 moderate, 11 low); 121 ship to users.
- **B:** 37 vulnerable of 4066 libraries (3 critical, 9 high, 23 moderate, 2 low); 26 ship to users.
- **Change:** 30 new, 125 fixed, 24 upgraded but still vulnerable.

- **CRITICAL** `handlebars@4.7.9`: CVE-2026-106446, CVE-2026-106445, CVE-2026-106444 — Handlebars: JavaScript Injection via AST Type Confusion in compile (bypass of CVE-2026-33937); EPSS 0.01. Fixed in 4.7.10. used by 3 file(s) in client/@n8n/node-cli, client/src; brought in by [PR #27880](https://github.com/n8n-io/n8n/pull/27880) (2026-04-02); exposed 50 days. (`.github/scripts/pnpm-lock.yaml:775`)
- **HIGH** `markdown-it@13.0.2`: CVE-2026-111759, GHSA-253c-mchw-3w2r, CVE-2026-2327 — markdown-it: Quadratic complexity in smartquotes with unmatched closing quotes; EPSS 0.01. Fixed in 14.1.1, 14.2.0, 14.3.1, 14.3.2. used by 10 file(s) in client/editor-ui, client/frontend, client/quality; present before A; exposed 288 days. (`pnpm-lock.yaml:23634`)
- **HIGH** `undici@6.28.0`: CVE-2026-109383, CVE-2026-87018, CVE-2026-19534 — undici vulnerable to TLS certificate validation bypass via dropped tls options in Agent; EPSS 0.01. Fixed in 6.28.1, 6.29.1, 7.29.1, 7.30.1. used by 6 file(s) in client/@n8n/agents, client/@n8n/ai-utilities, client/@n8n/backend-network, client/@n8n/instance-ai; brought in by [PR #36078](https://github.com/n8n-io/n8n/pull/36078) (2026-08-11); exposed 60 days. (`.github/scripts/pnpm-lock.yaml:1140`)
- **HIGH** `extract-zip@2.0.1`: CVE-2026-19693, CVE-2026-56876 — extract-zip allows arbitrary file writes through symlink archive entries; EPSS 0.01. Fixed in no fixed version yet. pulled in via @langchain/community@1.1.27 -> puppeteer@24.41.0 -> @puppeteer/browsers@2.13.0; @langchain/community is used by 30 file(s); present before A; exposed 154 days. (`pnpm-lock.yaml:21563`)
- **HIGH** `body-parser@2.3.0`: CVE-2026-111181 — body-parser vulnerable to Denial of Service via trailing bytes after a compressed request body; EPSS 0.00. Fixed in 1.20.9, 2.4.0. pulled in via @cyclonedx/cdxgen@12.8.9; brought in by [PR #34629](https://github.com/n8n-io/n8n/pull/34629) (2026-07-22); exposed 35 days. (`.github/scripts/pnpm-lock.yaml:547`)
- **HIGH** `zod@3.25.76`: CVE-2023-54404 — Zod can exhaust memory while validating oversized constrained collections. Fixed in 4.6.6. used by 988 file(s) in client/@n8n/agents, client/@n8n/ai-utilities, client/@n8n/ai-workflow-builder.ee, client/@n8n/api-types; brought in by [PR #35072](https://github.com/n8n-io/n8n/pull/35072) (2026-07-28); exposed 57 days. (`pnpm-lock.yaml:28342`)
- **MODERATE** `showdown@2.1.0`: CVE-2026-59710, CVE-2026-59711, CVE-2024-1899 — showdown allows stored cross-site scripting through table header ID injection; EPSS 0.01. Fixed in no fixed version yet. used by 1 file(s) in client/nodes-base; present before A; exposed 637 days. (`pnpm-lock.yaml:26231`)
- **MODERATE** `glob@10.5.0`: CVE-2026-118773 — Glob: AbortSignal cancellation bypass allows post-timeout filesystem traversal; EPSS 0.01. Fixed in 14.0.2. used by 1 file(s) in client/@n8n/typeorm; brought in by [PR #22275](https://github.com/n8n-io/n8n/pull/22275) (2025-11-25); exposed 28 days. (`pnpm-lock.yaml:21998`)
- **MODERATE** `glob@11.1.0`: CVE-2026-118773 — Glob: AbortSignal cancellation bypass allows post-timeout filesystem traversal; EPSS 0.01. Fixed in 14.0.2. used by 1 file(s) in client/@n8n/typeorm; brought in by [PR #22275](https://github.com/n8n-io/n8n/pull/22275) (2025-11-25); exposed 28 days. (`pnpm-lock.yaml:22003`)
- **MODERATE** `glob@13.0.6`: CVE-2026-118773 — Glob: AbortSignal cancellation bypass allows post-timeout filesystem traversal; EPSS 0.01. Fixed in 14.0.2. used by 1 file(s) in client/@n8n/typeorm; brought in by [PR #27083](https://github.com/n8n-io/n8n/pull/27083) (2026-03-16); exposed 28 days. (`.github/scripts/pnpm-lock.yaml:767`)

Fixed or changed since A: `convict@6.2.4` (critical) upgraded by [PR #27880](https://github.com/n8n-io/n8n/pull/27880) (2026-04-02), after 7 days exposed; `expr-eval@2.0.2` (critical) removed by [PR #21862](https://github.com/n8n-io/n8n/pull/21862) (2025-11-14), after 9 days exposed; `form-data@2.3.3` (critical) upgraded by [PR #15146](https://github.com/n8n-io/n8n/pull/15146) (2025-06-04) before the advisory was public; `form-data@2.5.1` (critical) upgraded by [PR #17573](https://github.com/n8n-io/n8n/pull/17573) (2025-07-26), after 5 days exposed; `form-data@3.0.1` (critical) upgraded by [PR #16523](https://github.com/n8n-io/n8n/pull/16523) (2025-06-20) before the advisory was public; `form-data@4.0.0` (critical) upgraded by [PR #17733](https://github.com/n8n-io/n8n/pull/17733) (2025-07-28), after 7 days exposed; `protobufjs@7.3.0` (critical) upgraded by [PR #15784](https://github.com/n8n-io/n8n/pull/15784) (2025-06-02) before the advisory was public; `proxy-addr@2.0.7` (critical) upgraded by [PR #40597](https://github.com/n8n-io/n8n/pull/40597) (2026-10-07), after 2 days exposed

_11 of 37 vulnerable libraries are dev/build-only (tests, tooling): they do not ship to users (Pashchenko et al., ESEM 2018)._
_A known-vulnerable library is not automatically exploitable here; 'used by' shows where it is imported. KEV = exploited in the wild (CISA); EPSS = modelled chance of exploitation in 30 days (FIRST)._

## Gates that use the team's own behaviour

- **Team-fix prior** (threshold: >= 10 instances at A, < 5% fixed by B, >= 6 months; never against a team-rule witness): 782 finding(s) to Appeals: god_class 782 (team fixed 4 of 113 at A).
- **Deliberate trade-off** (PR text, code comment, commit message): 0 finding(s) became DECISION (deliberate).
- **User appeals** ("not useful"): 0 of 732 shown findings (0.0%; Google's Tricorder keeps this under 10%).

## What if: the fix and its effect, first 15 ranked findings (computed by the tool, not the LLM)

- #1 Unstable interface: instance-ai-approval.schema.ts: put a stable interface in front of instance-ai-approval.schema.ts and point its 8 co-changing dependents (index.ts, instance-ai.schema.ts, approval-review.ts and 5 more) at it -> co-changing dependents 8 -> 0 (bar 5): no longer an unstable interface; its 34 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#1 -> out).
- #2 dto.ts: crossing, unstable interface: put a stable interface in front of dto.ts and point its 31 co-changing dependents (index.ts, instance-ai.schema.ts, types.ts and 5 more) at it -> co-changing dependents 31 -> 0 (bar 5): no longer an unstable interface; its 56 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#2 -> out).
- #3 frontend-settings.ts: crossing, hidden coupling, unstable interface: put a stable interface in front of frontend-settings.ts and point its 10 co-changing dependents (index.ts, relay.event-map.ts, knowledge.module.ts and 5 more) at it -> co-changing dependents 10 -> 0 (bar 5): no longer an unstable interface; its 23 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; the card keeps modularity_violation and moves from #3 to #30.
- #4 Unstable interface: mcp.schema.ts: put a stable interface in front of mcp.schema.ts and point its 5 co-changing dependents (index.ts, mcp-protected-resource.ts, mcp-scopes.ts and 2 more) at it -> co-changing dependents 5 -> 0 (bar 5): no longer an unstable interface; its 12 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#4 -> out).
- #5 instance-ai-settings.service.ts: crossing, unstable interface: put a stable interface in front of instance-ai-settings.service.ts and point its 10 co-changing dependents (relay.event-map.ts, instance-ai-model.service.ts, instance-ai-setup-telemetry.service.ts and 5 more) at it -> co-changing dependents 10 -> 0 (bar 5): no longer an unstable interface; its 18 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#5 -> out).
- #6 Unstable interface: agent-execution-thread.entity.ts: put a stable interface in front of agent-execution-thread.entity.ts and point its 5 co-changing dependents (agent-chat.controller.ts, agent-execution-orchestrator.service.ts, agent-execution.service.ts and 2 more) at it -> co-changing dependents 5 -> 0 (bar 5): no longer an unstable interface; its 24 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#6 -> out).
- #7 Unstable interface: di.ts: put a stable interface in front of di.ts and point its 5 co-changing dependents (decorators.ts, credentials.service.ts, execution-lifecycle-hooks.ts and 2 more) at it -> co-changing dependents 5 -> 0 (bar 5): no longer an unstable interface; its 1521 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#7 -> out).
- #8 Unstable interface: run-execution-data.ts: put a stable interface in front of run-execution-data.ts and point its 7 co-changing dependents (execution.repository.ts, job-processor.ts, workflow-runner.ts and 4 more) at it -> co-changing dependents 7 -> 0 (bar 5): no longer an unstable interface; its 86 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#8 -> out).
- #9 Crossing: instance-ai.adapter.service.ts: split instance-ai.adapter.service.ts into an inbound API for its 8 dependents and an outbound part for its 154 dependencies -> change stops crossing it both ways (co-changes in 6 / out 64 -> one side < 2): no longer a crossing; it leaves the ranking (#9 -> out).
- #10 Unstable interface: user.schema.ts: put a stable interface in front of user.schema.ts and point its 9 co-changing dependents (index.ts, users.controller.ts, Interface.ts and 5 more) at it -> co-changing dependents 9 -> 0 (bar 5): no longer an unstable interface; its 28 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#10 -> out).
- #11 Hidden coupling: index.ts <-> evaluation.config.ts: make the coupling explicit: add an interface or an import between index.ts (client/@n8n/api-types) and evaluation.config.ts (client/@n8n/config), or move the shared logic into one module -> the 6 co-changes get a visible dependency: no longer hidden coupling; it leaves the ranking (#11 -> out).
- #12 interfaces.ts: crossing, unstable interface: put a stable interface in front of interfaces.ts and point its 313 co-changing dependents (createVectorStoreNode.ts, types.ts, base-workflow.dto.ts and 5 more) at it -> co-changing dependents 313 -> 0 (bar 5): no longer an unstable interface; its 5066 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#12 -> out).
- #13 Unstable interface: workflows.ts: put a stable interface in front of workflows.ts and point its 6 co-changing dependents (Interface.ts, useCanvasOperations.ts, useWorkflowHelpers.ts and 3 more) at it -> co-changing dependents 6 -> 0 (bar 5): no longer an unstable interface; its 40 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#13 -> out).
- #14 Unstable interface: setup-items.ts: put a stable interface in front of setup-items.ts and point its 5 co-changing dependents (index.ts, credentials.tool.ts, workflows.tool.ts and 2 more) at it -> co-changing dependents 5 -> 0 (bar 5): no longer an unstable interface; its 10 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#14 -> out).
- #15 Unstable interface: model-providers.ts: put a stable interface in front of model-providers.ts and point its 7 co-changing dependents (agent-json-config.schema.ts, agent-model-catalog.service.ts, agent-validation.service.ts and 4 more) at it -> co-changing dependents 7 -> 0 (bar 5): no longer an unstable interface; its 18 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#15 -> out).

## Decisions between A and B (drift is not automatically bad)

- **Boundaries locked:** none for this repo (the repo has no module-access tests (ArchUnit-style) at A or B; its dependency rules live in the npm build files, see below).
- **Modules:** 31 new declared modules, 36 extracted from existing ones (lineage, not drift).
- **Self-admitted debt (TODO/FIXME/HACK):** 258 -> 382 comments.
- **Written rules in docs:** 275 rule-like sentences, 14 name an enforcement mechanism.

## Bonus: the declared-dependency rule applied to March 2025

Rule source: npm manifests, enforced since 2026-07-15 (PR #33988, `package.json:73`). Import lines breaking the declared dependencies: **0 at A → 15 at B**; baseline of frozen known issues 0 → 78.

| Rule | Import lines A → B | Module pairs A → B | Pairs frozen in the team's baseline at B |
|---|---|---|---|
| leaves-package | 0 → 15 | 0 → 4 | 1 |


## Said vs. Did: what PRs said about structure vs what the graph shows

- Not shown: suppressed: provenance not trusted (only 13 of 408 new module pairs traced to a commit; most imports use aliases this tool cannot follow through history).

## Before / after bars (each with its own denominator, no composite score)

- Module rules: none for this repo (no module-access tests at A or B)
- Largest service-level tangle: none for this repo (no group of modules depends on each other in a cycle via services or repositories, at A or B)
- Change locality: 1.274 -> 1.57 modules per feature commit
- AI-marked commits: see 'Bonus: AI-generated risk (lower bound)'

## Change A -> B

36 -> 444 module dependency pairs: 163 explained by extraction, 225 involve new modules, 20 new between old modules; 0 removed.

## Appeals (rejected candidates and why)

- Crossing: useCreateAgent.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: promotion-operations.dto.ts — shared data type (entity / DTO / constants / model): co-change with users is expected
- Crossing: evaluation.constants.ts — shared data type (entity / DTO / constants / model): co-change with users is expected
- Crossing: promotion-review.entity.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: self-healing-result.entity.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: agent-plan.service.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: self-healing-investigation.entity.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: chat-hub.constants.ts — shared data type (entity / DTO / constants / model): co-change with users is expected
- Crossing: misfire.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: eval.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: agent-config-composition.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: workflow-suggestion.service.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: agent-setup-completion.service.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: app-version.service.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: agent-definition.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: provider.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: skill-runtime.service.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: instance.ts <-> telemetry.event-relay.ts — not hidden: n8n declares @n8n/telemetry in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: index.ts <-> tags.public.controller.ts — not hidden: n8n declares @n8n/api-types in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: skill.repository.ts <-> skills.utils.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: generate-types.ts <-> output-schema-resolver.ts — not hidden: n8n-core declares @n8n/workflow-sdk in packages/core/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: number-extensions.ts <-> string-extensions.ts — not hidden: n8n-workflow declares @n8n/expression-runtime in packages/workflow/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: agent-json-config.schema.ts <-> memory.skill.ts — not hidden: n8n declares @n8n/api-types in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: agent-builder-interactive.ts <-> tool-ids.ts — not hidden: @n8n/instance-ai declares @n8n/api-types in packages/@n8n/instance-ai/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: chat-hub.settings.service.ts <-> chat.api.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: has-global-scope.ee.ts <-> auth.controller.ts — not hidden: n8n declares @n8n/permissions in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: evaluation-collection.service.ts <-> useCompareCases.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: context.ts <-> execution.service.ts — not hidden: n8n declares @n8n/workflow-sdk in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: constants.ts <-> mcp.service.ts — not hidden: n8n declares @n8n/ai-workflow-builder in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: export-package-request.dto.ts <-> export.ts — not hidden: @n8n/cli declares @n8n/api-types in packages/@n8n/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: langsmith-tracing.ts <-> instance-ai.service.ts — not hidden: n8n declares @n8n/instance-ai in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: oidc.controller.ee.ts <-> sso.store.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: constants.ts <-> get-role-scopes.ee.ts — not hidden: @n8n/db declares @n8n/permissions in packages/@n8n/db/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: memory-orchestrator.ts <-> self-healing-agent.ts — not hidden: @n8n/instance-ai declares @n8n/agents in packages/@n8n/instance-ai/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: background-job-tools.ts <-> useAgentBackgroundJobs.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: internal-messages.ts <-> threadArtifacts.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: index.ts <-> owner.controller.ts — not hidden: n8n declares @n8n/permissions in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: index.ts <-> instanceAi.api.ts — not hidden: n8n-editor-ui declares @n8n/api-types in packages/frontend/editor-ui/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: package-error.ts <-> n8n-packages.types.ts — contract and implementation of one feature ('cli') change together by design: co-change is expected, not hidden coupling
- Hidden coupling: export-package-request.openapi.ts <-> n8n-packages.service.ts — not hidden: n8n declares @n8n/api-types in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: agent-message-queue.service.ts <-> useAgentChatStream.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: index.ts <-> access.service.ts — not hidden: n8n declares @n8n/db in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: messages-envelope.ts <-> types.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: promotion-preview.dto.ts <-> instance-package.ts — not hidden: n8n declares @n8n/api-types in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: workflow-executions.handlers.ts <-> v1-execution-read.ts — not hidden: @n8n/node-engine-compatibility declares @n8n/engine in packages/@n8n/node-engine-compatibility/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: agent-runtime.ts <-> self-healing-agent.ts — not hidden: @n8n/instance-ai declares @n8n/agents in packages/@n8n/instance-ai/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: integration-context-query-executor.ts <-> useAgentApi.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: assistant-agent.provider.ts <-> useAssistantAgentMessageTelemetry.ts — not hidden: n8n declares n8n-editor-ui in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: constants.ee.ts <-> mfa.service.ts — not hidden: n8n declares @n8n/permissions in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: mcp.ts <-> instance-ai.service.ts — not hidden: n8n declares @n8n/agents in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: instance-ai-confirm-request.dto.ts <-> types.ts — not hidden: @n8n/instance-ai declares @n8n/api-types in packages/@n8n/instance-ai/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: list-workflow-review-inbox.dto.ts <-> workflow-review-request.repository.ts — not hidden: @n8n/db declares @n8n/api-types in packages/@n8n/db/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: index.ts <-> message-parser.ts — not hidden: n8n declares @n8n/api-types in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: skill-sources.schema.ts <-> github-archive.ts — not hidden: n8n declares @n8n/api-types in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: user.ts <-> password-reset.controller.ts — not hidden: n8n declares @n8n/db in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: agent-builder-interactive.ts <-> index.ts — not hidden: n8n declares @n8n/api-types in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: expressions.ts <-> init.ts — not hidden: n8n-editor-ui declares @n8n/telemetry in packages/frontend/editor-ui/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: index.ts <-> knowledge-collection.repository.ts — not hidden: n8n declares @n8n/api-types in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: scope-information.ts <-> owner.controller.ts — not hidden: n8n declares @n8n/permissions in packages/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- Hidden coupling: promotion-settings.dto.ts <-> update.ts — not hidden: @n8n/cli declares @n8n/api-types in packages/@n8n/cli/package.json and imports it through the package index, so the co-change is an explicit, declared coupling
- … 2791 more in judge.json

## Bonus: AI-generated risk (lower bound)

**Verdict:** 4151 of 15005 commits after A are AI-marked (27.7%; 1 of them Copilot Autofix). 5 of the top 5 findings are in files that AI-marked commits changed after A (file level, not line level). AI-touched production source files vs other files of the same size, churn and age: findings born or worsened 4.36x the expected rate (95% CI 2.74–7.52, higher); rework fixes within 90 days 1.00x the expected rate (95% CI 0.74–1.30, no clear difference). Lower bound, signal not proof.

- AI-marked commits: 0 from 2024-02-01 up to A (12 full months before A's month, plus A's month up to A), 4151 after A (1 Copilot Autofix); bots 304, unknown automation 798.
- Production source files changed after A: 6691 AI-touched, 4682 other (6670 / 4682 in comparable size x churn x age strata); 359 bulk commits left out.
- AI-instruction files: `CLAUDE.md` 2025-08-14 (#17868), `AGENTS.md` 2025-11-25 (#22227), `.claude/skills/create-pr/SKILL.md` 2026-01-14 (#24315)

| Outcome | AI-touched per kLOC | expected per kLOC | other per kLOC | adjusted lift | 95% CI | events AI / other | files AI / other | strata | note |
|---|---|---|---|---|---|---|---|---|---|
| Judge findings born or worsened since A (primary file), per kLOC | 0.676 | 0.155 | 0.085 | 4.358 | 2.74-7.518 | 1026 / 49 | 6670 / 4682 | 78 |  |
| Fix commits within 90 days after the defining change, per kLOC | 2.993 | 2.996 | 1.187 | 0.999 | 0.738-1.304 | 3279 / 527 | 3980 / 3462 | 77 | 3894 files censored |

Caveats:
- Lower bound (unmarked AI use is invisible): 'other' files can contain AI-written code.
- Signal, not proof: an association after size, churn and age control, not a causal effect.
- AI may be used on newer or different features (new modules, other kinds of work); feature type is not controlled.
- A module about AI features is not the same as code written by AI.
- Copilot Autofix security commits (1) count as AI-marked and are also reported apart.
- Unknown automation (n8n-cat-bot[bot] (798); 798 commits) is counted in neither group; 396 of its commits carry AI co-author trailers and are not counted as AI-marked.
- Bulk commits (> 60 files: renames, formatting, lint fixes) are left out of exposure, churn and rework for every class: 359 after A, 137 of them AI-marked. Monthly shares still include them.
- Rework starts at each file's first AI-marked change (AI-touched) or first change (other); files whose 90-day window does not fit before B are left out.
- Findings count once, on their primary file; only production source files (code the judge parses) are compared.
- The fix label is a keyword in the commit subject (fix, bug, hotfix, regression), not an issue-tracker label.

### Fair comparison: same developer (twins)

**No detectable difference.** In n8n, raw counts (all AI-marked vs all unmarked commits after A): fix follow-ups +8.1 pts, rework −3.1 pts. Compared with the same developer's similar unmarked commits (1,400 twin pairs, 85 developers): rework −2.5 pts (95% CI −7.2 pts to +1.5 pts, grouped by developer). No detectable difference: the data fit at most about 1.5 pts more rework on AI-marked commits (95% upper bound). Signal, not proof: unmarked AI use among the twins would hide a difference.

- Both show no clear difference, on different outcomes (file level: fix commits within 90 days per 1,000 lines, files of the same size, churn and age; twins: share of added lines reworked within 30 days, same developer).
- Match rate: 1,758 of 3,819 eligible AI-marked commits (46%); 1,400 pairs with a full 30-day window, 85 developers; top 5 developers hold 33% of pairs.

| Outcome | naive: AI-marked vs unmarked [95% CI] | twins: AI-marked vs twin [95% CI, by developer] | twins, not grouped [95% CI] | pairs / developers |
|---|---|---|---|---|
| Rework of added lines within 30 days (primary) | −3.1 pts [−6.4 to +0.0] | −2.5 pts [−7.2 to +1.5] | −2.5 pts [−4.1 to −0.9] | 1,400 / 85 |
| Fix follow-up within 30 days (secondary, saturated) | +8.1 pts [+6.2 to +9.8] | −1.0 pts [−4.2 to +2.9] | −1.0 pts [−3.5 to +1.5] | 1,400 / 85 |
| Tests changed alongside (secondary, saturated) | +9.0 pts [+7.5 to +10.6] | +0.1 pts [−1.8 to +2.0] | +0.1 pts [−1.4 to +1.7] | 1,400 / 85 |
| Added source lines (secondary) | +244 lines [+144, +359] | +17 lines [+6, +29] | +17 lines [+4, +30] | 1,400 / 85 |

Sensitivity (rework, grouped by developer):
- Only months where under 10% of commits are AI-marked (less hidden AI among twins): +0.9 pts [−5.7 to +7.0], 81 pairs, 27 developers
- Top 5 developers (by pairs) left out: −1.6 pts [−4.9 to +1.7], 944 pairs, 80 developers
- Loose twins: same developer within 180 days, any area and size (seeded sample of up to 500 pairs): −4.1 pts [−8.3 to +0.1], 500 pairs, 73 developers

Caveats:
- Marked vs unmarked, not proof of who wrote the code: only commits that say so (AI co-author trailers, 'Generated with' lines, AI author names) count as AI-marked. Markers undercount AI use, so some twins are probably AI-assisted too; that pulls the gap towards 0.
- Matched 1,758 of 3,819 eligible AI-marked commits (46%); unmatched commits (often big or in areas the developer rarely works in without AI) are not compared.
- Matching holds developer, area and size fixed; commit type and other unmeasured differences remain (the balance table shows the feat/fix shares of both groups).
- In neither group: Copilot Autofix (1), bots and automation such as n8n-cat-bot (1074), and commits authored by an AI tool (1).
- Counts here are first-parent commits of B (a merged pull request counts once) with the pre-registered markers; the file-level comparison above counts every non-merge commit with its own markers, so its AI-marked count differs.
- Fix follow-ups and tests changed alongside are secondary outcomes: when most commits of both groups have them (marked saturated) they can hardly differ.
- The naive rework row compares seeded samples of 300 commits per group (git blame is slow), so it moves by a few points when the groups change; the twin rows use every pair.
- Pre-registered: groups, outcomes, matching rule, seeds and decision rule were frozen in git before the out-of-sample run on Artemis; n8n was the development run.
- Differences from the pre-registered script: areas are the nearest package folder in the commit's own tree + language (the script hand-wrote areas for n8n, Keycloak and Artemis); an exploratory gate, added after the pre-registration: fewer than 10 developers in the pairs means insufficient data; A and the history start come from A's commit (the UTC midnight after it; history from the first of the month 7 months earlier) where the script hard-coded 2025-03-01 and 2024-08-01, the same days for --a 2025-03-01; history is read from 00:00 UTC that day while the script's --since=2024-08-01 is read by git at the time of day of the run, so the number of commits read can differ by a few (no pair changes); distinct twins count only pairs with a full 30-day window; additions the script did not have (sensitivity lines, loose-tier rework sample, balance table, example pairs, agreement line); the script's top-file and title-prefix printouts are left out. Run with the script's rules (judge/ai_twin_rules.build_frozen_rules, scripts/ai_twin_check_dev_run.py), this code reproduces its n8n and Artemis numbers exactly.

### Heating up since A (2025-02-28)

Production source files; left out: 5 translation files, 13 tool config files, 5 re-export-only files. Months before A: 12.93, after A: 20.93.

**Old files heating up (existed at A)**

- `packages/@n8n/permissions/src/constants.ee.ts`: 0.4 -> 5.6 changes/month · 12% of added lines reworked in 30 d (12 changes sampled) · 116 of 118 changes touched tests · 35% AI-marked · busiest developer 8% -> Start with judge finding #482 on this file: its card says what to change (and offers a guardrail when one fits).
- `packages/cli/src/workflows/workflow.service.ts`: 1.2 -> 6.3 changes/month · 1% of added lines reworked in 30 d (12 changes sampled) · 130 of 133 changes touched tests · 30% AI-marked · busiest developer 14% -> Watch: changes per month rose, no other warning sign here.
- `packages/cli/src/events/maps/relay.event-map.ts`: 2.3 -> 7.1 changes/month · 7% of added lines reworked in 30 d (12 changes sampled) · 148 of 149 changes touched tests · 36% AI-marked · busiest developer 9% -> Watch: changes per month rose, no other warning sign here.
- `packages/@n8n/api-types/src/frontend-settings.ts`: 1.2 -> 5.8 changes/month · 0% of added lines reworked in 30 d (12 changes sampled) · 113 of 121 changes touched tests · 25% AI-marked · busiest developer 11% -> Watch: changes per month rose, no other warning sign here.
- `packages/cli/src/events/relays/telemetry.event-relay.ts`: 3.2 -> 7.1 changes/month · 3% of added lines reworked in 30 d (12 changes sampled) · 143 of 148 changes touched tests · 46% AI-marked · busiest developer 11% -> Start with judge finding #74 on this file: its card says what to change (and offers a guardrail when one fits).
- `packages/frontend/editor-ui/src/features/credentials/components/NodeCredentials.vue`: 0.6 -> 4.2 changes/month · 14% of added lines reworked in 30 d (12 changes sampled) · 83 of 88 changes touched tests · 26% AI-marked · busiest developer 12% -> Start with judge finding #107 on this file: its card says what to change (and offers a guardrail when one fits).
- `packages/frontend/editor-ui/src/features/workflows/components/WorkflowSettings/WorkflowSettings.vue`: 0.7 -> 4.2 changes/month · 0% of added lines reworked in 30 d (12 changes sampled) · 77 of 87 changes touched tests · 31% AI-marked · busiest developer 14% -> Watch: changes per month rose, no other warning sign here.
- `packages/frontend/editor-ui/src/app/init/index.ts`: 0.3 -> 3.6 changes/month · 0% of added lines reworked in 30 d (12 changes sampled) · 70 of 76 changes touched tests · 32% AI-marked · busiest developer 39% -> Watch: changes per month rose, no other warning sign here.
- `packages/@n8n/db/src/repositories/workflow.repository.ts`: 0.8 -> 4.0 changes/month · 3% of added lines reworked in 30 d (12 changes sampled) · 80 of 84 changes touched tests · 32% AI-marked · busiest developer 8% -> Watch: changes per month rose, no other warning sign here.
- `packages/@n8n/permissions/src/roles/scopes/global-scopes.ee.ts`: 0.5 -> 3.5 changes/month · 5% of added lines reworked in 30 d (12 changes sampled) · 73 of 74 changes touched tests · 34% AI-marked · busiest developer 11% -> Watch: changes per month rose, no other warning sign here.

**New since A (fastest-changing)**

- `packages/frontend/editor-ui/src/features/ai/instanceAi/assistantAgent/AssistantAgentThreadView.vue`: 52.0 changes/month since its first change · 35% of added lines reworked in 30 d (3 changes sampled) · 51 of 52 changes touched tests · 62% AI-marked · busiest developer 69% -> Review before more changes: 35% of the sampled added lines were reworked within 30 days.
- `packages/cli/src/modules/instance-ai/instance-ai.service.ts`: 31.9 changes/month since its first change · 25% of added lines reworked in 30 d (12 changes sampled) · 244 of 251 changes touched tests · 44% AI-marked · busiest developer 26% -> Start with judge finding #42 on this file: its card says what to change (and offers a guardrail when one fits).
- `packages/cli/src/modules/instance-ai/assistant-agent/assistant-agent.provider.ts`: 28.3 changes/month since its first change · 24% of added lines reworked in 30 d (5 changes sampled) · 29 of 29 changes touched tests · 62% AI-marked · busiest developer 76% -> Share knowledge: one developer made 76% of the changes since A.
- `packages/cli/src/modules/instance-ai/instance-ai.adapter.service.ts`: 25.9 changes/month since its first change · 18% of added lines reworked in 30 d (12 changes sampled) · 201 of 204 changes touched tests · 51% AI-marked · busiest developer 19% -> Start with judge finding #9 on this file: its card says what to change (and offers a guardrail when one fits).
- `packages/@n8n/api-types/src/schemas/instance-ai.schema.ts`: 25.3 changes/month since its first change · 0% of added lines reworked in 30 d (12 changes sampled) · 196 of 199 changes touched tests · 52% AI-marked · busiest developer 19% -> Watch: a new file that changes often, no other warning sign here.

## Token usage (this analysis)

- Status: on; model gpt-6-luna; calls 51 (+0 cache hits, 5 errors); tokens in 25820, out 13485; cost USD 0.011055; budget USD 2.0. LLM only on the top findings (flagged hotspots), never the whole repo.
- Cost preview (no calls): 15 calls, ~7647 in / ~2250 out tokens; claude-haiku-5-5 USD 0.002245, gpt-5-mini USD 0.006412, claude-sonnet-5-5 USD 0.037794 (input = ceil(chars / 4); output = 150 per call). Prompts: `llm_plan.json`.
- Citations: 10485/10488 cited file:line ranges verified at B (3 dropped).
- Line-1 citations (usually a file header): top 20 findings 18/128 (crossing 8, modularity_violation 0, unstable_interface 10); all findings and appeals 535/10485.

## Robustness

- Result hash `fdfb7bfffaac9145`; seeds fixed (SMAA 7, bootstrap 11); input order invariant: True.
- Drop one ranking criterion, and this many of today's top 10 stay in the top 10: without independent sources 3 of 10, without change cost 2 of 10, without trend 2 of 10, without blast radius 5 of 10, without effort 6 of 10 (rank-biased overlap, 1 = same order: witnesses 0.1258, interest 0.1066, trend 0.0823, blast 0.2971, neg_effort 0.3894).
