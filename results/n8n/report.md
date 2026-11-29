# Quality report: n8n

Commit `fb1aec9c267d` · 28944 source files · 5847595 LOC · 382607 functions · 78 modules (adaptive) · 8237 commits analysed

Import resolution: 124994 internal, 28466 external/unresolved.

## Scores: overall 56 — provisional (team decision pending)

Fixed 0–100 formulas; whether to show a composite score at all is open (conflict C6).

`mean of non-None dimension scores`

- **maintainability**: 66 — `100*exp(-density/3.0); density = sum severity(complex_function, large_file) / production kLOC` (20 findings)
- **modularity**: 58 — `100*exp(-(cycle_share/0.5 + hub_density/0.25)); cycle_share = modules in a module-level cycle / #modules; hub_density = sum severity(unstable hub_file) / production kLOC` (20 findings)
- **change_risk**: 43 — `100*exp(-density/0.5); density = sum severity(hotspot_file, hidden_coupling) / production kLOC` (20 findings)
- **security**: not measured — `not measured (no semgrep/osv-scanner run)` (0 findings)

## Fix first

_Fix first lists the judge's top 5 in its DEC-003 rank order (Pareto tiers, then how often a finding lands in the top 5 over random criterion weightings; weight-free, no score), and without a judge run the first open rule violation, then the best-ranked production issue of each other kind by score = severity × change weight × role weight._

- Unstable interface: instance-ai-approval.schema.ts — rank 11 of 3840, judge #1 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 71 of 100 weightings; weight-free, no score); effort basis: 9 files to touch — effort: L — packages/@n8n/api-types/src/schemas/instance-ai-approval.schema.ts:209
- dto.ts: crossing, unstable interface — rank 12 of 3840, judge #2 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 62 of 100 weightings; weight-free, no score); effort basis: 11 files to touch — effort: L — packages/@n8n/api-types/src/agents/dto.ts:359
- frontend-settings.ts: crossing, hidden coupling, unstable interface — rank 13 of 3840, judge #3 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 33 of 100 weightings; weight-free, no score); effort basis: 14 files to touch — effort: L — packages/@n8n/api-types/src/frontend-settings.ts:84
- Unstable interface: mcp.schema.ts — rank 14 of 3840, judge #4 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 32 of 100 weightings; weight-free, no score); effort basis: 6 files to touch — effort: M — packages/@n8n/api-types/src/schemas/mcp.schema.ts:13
- instance-ai-settings.service.ts: crossing, unstable interface — rank 15 of 3840, judge #5 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 32 of 100 weightings; weight-free, no score); effort basis: 11 files to touch — effort: L — packages/cli/src/modules/instance-ai/instance-ai-settings.service.ts:277

## Top 25 findings (analysis order)

### 1. Complex function execute in Salesforce.node.ts (CCN 492, 2182 NLOC)
`complex_function` · score 5.8636 · severity 6.0356 · modules: packages/nodes-base

Facts: ccn=492, nloc=2182, file_commits=10

Why ranked here: score 5.86 = severity 6.04 [1+log2(CCN 492/15)] x change 0.97 (commits p94) x prod 1.0
- [packages/nodes-base/nodes/Salesforce/Salesforce.node.ts:1125-3378](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/nodes-base/nodes/Salesforce/Salesforce.node.ts#L1125-L3378) CCN 492, 2182 NLOC

### 2. Complex function execute in HubspotV2.node.ts (CCN 339, 2010 NLOC)
`complex_function` · score 4.9004 · severity 5.4983 · modules: packages/nodes-base

Facts: ccn=339, nloc=2010, file_commits=3

Why ranked here: score 4.90 = severity 5.50 [1+log2(CCN 339/15)] x change 0.89 (commits p78) x prod 1.0
- [packages/nodes-base/nodes/Hubspot/V2/HubspotV2.node.ts:1059-3150](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/nodes-base/nodes/Hubspot/V2/HubspotV2.node.ts#L1059-L3150) CCN 339, 2010 NLOC

### 3. Hotspot: instance-ai.adapter.service.ts changed in 219 commits, 838 decision points
`hotspot_file` · score 4.804 · severity 4.8042 · modules: packages/cli

Facts: churn_lines=7171, commits=219, authors=52, decisions=838, total_ccn=1219

Why ranked here: score 4.80 = severity 4.80 [sqrt(log2(1+219/10)*log2(1+838/25))] x change 1.00 (commits p100) x prod 1.0
- [packages/cli/src/modules/instance-ai/instance-ai.adapter.service.ts:2779-3120](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/modules/instance-ai/instance-ai.adapter.service.ts#L2779-L3120) most complex function runStep (CCN 38); file changed in 219 commits

### 4. Hotspot: instance-ai.service.ts changed in 233 commits, 515 decision points
`hotspot_file` · score 4.517 · severity 4.5171 · modules: packages/cli

Facts: churn_lines=16141, commits=233, authors=33, decisions=515, total_ccn=732

Why ranked here: score 4.52 = severity 4.52 [sqrt(log2(1+233/10)*log2(1+515/25))] x change 1.00 (commits p100) x prod 1.0
- [packages/cli/src/modules/instance-ai/instance-ai.service.ts:2567-3386](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/modules/instance-ai/instance-ai.service.ts#L2567-L3386) most complex function executeRun (CCN 99); file changed in 233 commits

### 5. Hotspot: AgentBuilderView.vue changed in 152 commits, 586 decision points
`hotspot_file` · score 4.3037 · severity 4.3043 · modules: packages/frontend

Facts: churn_lines=8172, commits=152, authors=23, decisions=586, total_ccn=856

Why ranked here: score 4.30 = severity 4.30 [sqrt(log2(1+152/10)*log2(1+586/25))] x change 1.00 (commits p100) x prod 1.0
- [packages/frontend/editor-ui/src/features/agents/views/AgentBuilderView.vue:3023-3237](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/frontend/editor-ui/src/features/agents/views/AgentBuilderView.vue#L3023-L3237) most complex function initialize (CCN 46); file changed in 152 commits

### 6. Complex function reduceEvent in agent-run-reducer.ts (CCN 138, 408 NLOC)
`complex_function` · score 4.188 · severity 4.2016 · modules: packages/@n8n/api-types

Facts: ccn=138, nloc=408, file_commits=36

Why ranked here: score 4.19 = severity 4.20 [1+log2(CCN 138/15)] x change 1.00 (commits p99) x prod 1.0
- [packages/@n8n/api-types/src/schemas/agent-run-reducer.ts:237-745](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/schemas/agent-run-reducer.ts#L237-L745) CCN 138, 408 NLOC

### 7. Unstable hub: instance-ai.schema.ts has 331 dependents in 7 modules, imports 18 files, 104 decision points, 192 commits
`hub_file` · score 3.916 · severity 3.9164 · modules: packages/@n8n/api-types, packages/@n8n/backend-services, packages/@n8n/decorators, packages/@n8n/instance-ai, packages/@n8n/telemetry, packages/cli

Facts: fan_in=545, fan_in_prod=331, fan_out=18, dependent_modules=7, decisions=104, commits=192, volatility=0.647

Why ranked here: score 3.92 = severity 3.92 [(1+log2(fan-in 331/10)) x volatility 0.65] x change 1.00 (commits p100) x prod 1.0
- [packages/@n8n/api-types/src/schemas/instance-ai.schema.ts:3394-3445](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/schemas/instance-ai.schema.ts#L3394-L3445) imported by 331 production files in 7 modules; imports 18 files; most complex function findSeedFolderIssues (CCN 16)
- [packages/@n8n/backend-services/src/services/ai-preference.service.ts:1-1](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/backend-services/src/services/ai-preference.service.ts#L1-L1) imports instance-ai.schema.ts
- [packages/@n8n/decorators/src/pubsub/pubsub.event-map.ts:1-1](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/decorators/src/pubsub/pubsub.event-map.ts#L1-L1) imports instance-ai.schema.ts
- [packages/@n8n/instance-ai/evaluations/ab-bench/context-report.ts:1-1](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/instance-ai/evaluations/ab-bench/context-report.ts#L1-L1) imports instance-ai.schema.ts
- [packages/@n8n/telemetry/src/events/instance-ai.ts:1-1](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/telemetry/src/events/instance-ai.ts#L1-L1) imports instance-ai.schema.ts

### 8. Large file: emojiData.ts (9904 LOC, 0 functions)
`large_file` · score 3.3593 · severity 4.308 · modules: packages/frontend

Facts: loc=9904, n_functions=0

Why ranked here: score 3.36 = severity 4.31 [1+log2(LOC 9904/1000)] x change 0.78 (commits p56) x prod 1.0
- [packages/frontend/@n8n/design-system/src/components/N8nIconPicker/emojiData.ts:1-9904](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/frontend/%40n8n/design-system/src/components/N8nIconPicker/emojiData.ts#L1-L9904) 9904 LOC, 0 functions

### 9. Large file: interfaces.ts (4884 LOC, 10 functions)
`large_file` · score 3.2875 · severity 3.2881 · modules: packages/workflow

Facts: loc=4884, n_functions=10

Why ranked here: score 3.29 = severity 3.29 [1+log2(LOC 4884/1000)] x change 1.00 (commits p100) x prod 1.0
- [packages/workflow/src/interfaces.ts:1-4884](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/workflow/src/interfaces.ts#L1-L4884) 4884 LOC, 10 functions

### 10. Large file: generate-types.ts (4553 LOC, 233 functions)
`large_file` · score 3.1441 · severity 3.1868 · modules: packages/@n8n/workflow-sdk

Facts: loc=4553, n_functions=233

Why ranked here: score 3.14 = severity 3.19 [1+log2(LOC 4553/1000)] x change 0.99 (commits p97) x prod 1.0
- [packages/@n8n/workflow-sdk/src/generate-types/generate-types.ts:1-4553](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/workflow-sdk/src/generate-types/generate-types.ts#L1-L4553) 4553 LOC, 233 functions

### 11. Unstable interface: instance-ai-approval.schema.ts
`unstable_interface` · judge #1 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 71 of 100 weightings; weight-free, no score) · modules: packages/@n8n/api-types, packages/@n8n/instance-ai, packages/frontend

Facts: co_changing_dependents=8, examples=['packages/@n8n/api-types/src/index.ts', 'packages/@n8n/api-types/src/schemas/instance-ai.schema.ts', 'packages/@n8n/instance-ai/src/approval-review/approval-review.ts', 'packages/@n8n/instance-ai/src/approval-review/pending-approval.ts', 'packages/@n8n/instance-ai/src/stream/map-chunk.ts', 'packages/@n8n/instance-ai/src/types.ts', 'packages/frontend/editor-ui/src/features/ai/instanceAi/alwaysAllow.ts', 'packages/frontend/editor-ui/src/features/ai/instanceAi/approvalDetails.ts'], fan_in=34

Why ranked here: Fix first #1 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 71 of 100 criterion weightings (SMAA); rank interval 1–1 over history resamples; 2/3 witnesses, verdict DECISION NEEDED
- [packages/@n8n/api-types/src/schemas/instance-ai-approval.schema.ts:209-216](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/schemas/instance-ai-approval.schema.ts#L209-L216) 34 dependents, 8 change with it; export autoApprovalPayloadSchema, imported by 2 of the cited files
- [packages/@n8n/api-types/src/schemas/instance-ai-approval.schema.ts:7-7](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/schemas/instance-ai-approval.schema.ts#L7-L7) declaration
- [packages/@n8n/api-types/src/index.ts:1080-1080](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/index.ts#L1080-L1080) imports instance-ai-approval.schema.ts, co-changed 5x
- [packages/@n8n/api-types/src/schemas/instance-ai.schema.ts:3-3](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/schemas/instance-ai.schema.ts#L3-L3) imports instance-ai-approval.schema.ts, co-changed 4x
- [packages/@n8n/instance-ai/src/approval-review/approval-review.ts:8-8](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/instance-ai/src/approval-review/approval-review.ts#L8-L8) imports instance-ai-approval.schema.ts, co-changed 2x

### 12. dto.ts: crossing, unstable interface
`crossing` · judge #2 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 62 of 100 weightings; weight-free, no score) · modules: packages/@n8n/api-types, packages/@n8n/instance-ai, packages/cli

Facts: crossing={'co_in': 31, 'co_out': 5, 'fan_in': 56, 'fan_out': 19}, unstable_interface={'co_changing_dependents': 31, 'examples': ['packages/@n8n/api-types/src/agents/index.ts', 'packages/@n8n/api-types/src/schemas/instance-ai.schema.ts', 'packages/@n8n/instance-ai/src/types.ts', 'packages/cli/src/modules/agents/agent-chat.controller.ts', 'packages/cli/src/modules/agents/agent-draft.contracts.ts', 'packages/cli/src/modules/agents/agent-execution.service.ts', 'packages/cli/src/modules/agents/agent-integrations.controller.ts', 'packages/cli/src/modules/agents/agent-mcp-access.service.ts'], 'fan_in': 56}

Why ranked here: Fix first #2 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 62 of 100 criterion weightings (SMAA); rank interval 2–44 over history resamples; 2/3 witnesses, verdict DECISION NEEDED
- [packages/@n8n/api-types/src/agents/dto.ts:359-359](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/agents/dto.ts#L359-L359) fan-in 56, fan-out 19, co-changes both ways; export clientMintedAgentIdSchema, imported by 1 of the cited files
- [packages/@n8n/api-types/src/agents/dto.ts:59-59](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/agents/dto.ts#L59-L59) declaration
- [packages/@n8n/api-types/src/agents/index.ts:24-24](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/agents/index.ts#L24-L24) imports dto.ts, co-changed 13x
- [packages/@n8n/api-types/src/schemas/instance-ai.schema.ts:33-33](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/schemas/instance-ai.schema.ts#L33-L33) imports dto.ts, co-changed 4x
- [packages/@n8n/instance-ai/src/types.ts:20-20](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/instance-ai/src/types.ts#L20-L20) imports dto.ts, co-changed 3x

### 13. frontend-settings.ts: crossing, hidden coupling, unstable interface
`crossing` · judge #3 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 33 of 100 weightings; weight-free, no score) · modules: packages/@n8n/api-types, packages/cli, packages/@n8n/config, packages/@n8n/backend-common, packages/frontend

Facts: crossing={'co_in': 10, 'co_out': 3, 'fan_in': 23, 'fan_out': 7}, modularity_violation={'co_changes': 3, 'modules': ['client/@n8n/api-types', 'client/@n8n/config']}, unstable_interface={'co_changing_dependents': 10, 'examples': ['packages/@n8n/api-types/src/index.ts', 'packages/cli/src/events/maps/relay.event-map.ts', 'packages/cli/src/modules/knowledge/knowledge.module.ts', 'packages/cli/src/modules/scim/scim.module.ts', 'packages/cli/src/services/frontend.service.ts', 'packages/frontend/@n8n/frontend-test-utils/src/defaults.ts', 'packages/frontend/@n8n/stores/src/settings.store.ts', 'packages/frontend/editor-ui/src/Interface.ts'], 'fan_in': 23}

Why ranked here: Fix first #3 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 33 of 100 criterion weightings (SMAA); rank interval 2–12 over history resamples; 2/3 witnesses, verdict DECISION NEEDED
- [packages/@n8n/api-types/src/frontend-settings.ts:84-84](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/frontend-settings.ts#L84-L84) fan-in 23, fan-out 7, co-changes both ways
- [packages/@n8n/api-types/src/index.ts:7-7](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/index.ts#L7-L7) imports frontend-settings.ts, co-changed 28x
- [packages/cli/src/events/maps/relay.event-map.ts:5-5](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/events/maps/relay.event-map.ts#L5-L5) imports frontend-settings.ts, co-changed 2x
- [packages/cli/src/modules/knowledge/knowledge.module.ts:1-1](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/modules/knowledge/knowledge.module.ts#L1-L1) imports frontend-settings.ts, co-changed 2x
- [packages/@n8n/api-types/src/frontend-settings.ts:3-3](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/frontend-settings.ts#L3-L3) imports agent-json-config.schema.ts, co-changed 3x

### 14. Unstable interface: mcp.schema.ts
`unstable_interface` · judge #4 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 32 of 100 weightings; weight-free, no score) · modules: packages/@n8n/api-types, packages/cli

Facts: co_changing_dependents=5, examples=['packages/@n8n/api-types/src/index.ts', 'packages/cli/src/modules/mcp/mcp-protected-resource.ts', 'packages/cli/src/modules/mcp/mcp-scopes.ts', 'packages/cli/src/modules/mcp/mcp.service.ts', 'packages/cli/src/modules/oauth-server/oauth-server.service.ts'], fan_in=12

Why ranked here: Fix first #4 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 32 of 100 criterion weightings (SMAA); rank interval 2–13 over history resamples; 2/3 witnesses, verdict DECISION NEEDED
- [packages/@n8n/api-types/src/schemas/mcp.schema.ts:13-13](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/schemas/mcp.schema.ts#L13-L13) 12 dependents, 5 change with it; export MCP_AGENT_SCOPES, imported by 1 of the cited files
- [packages/@n8n/api-types/src/schemas/mcp.schema.ts:5-5](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/schemas/mcp.schema.ts#L5-L5) declaration
- [packages/@n8n/api-types/src/index.ts:911-911](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/api-types/src/index.ts#L911-L911) imports mcp.schema.ts, co-changed 14x
- [packages/cli/src/modules/mcp/mcp-protected-resource.ts:1-1](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/modules/mcp/mcp-protected-resource.ts#L1-L1) imports mcp.schema.ts, co-changed 10x
- [packages/cli/src/modules/mcp/mcp-scopes.ts:1-1](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/modules/mcp/mcp-scopes.ts#L1-L1) imports mcp.schema.ts, co-changed 12x

### 15. instance-ai-settings.service.ts: crossing, unstable interface
`crossing` · judge #5 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 32 of 100 weightings; weight-free, no score) · modules: packages/cli

Facts: crossing={'co_in': 10, 'co_out': 9, 'fan_in': 18, 'fan_out': 36}, unstable_interface={'co_changing_dependents': 10, 'examples': ['packages/cli/src/events/maps/relay.event-map.ts', 'packages/cli/src/modules/instance-ai/instance-ai-model.service.ts', 'packages/cli/src/modules/instance-ai/instance-ai-setup-telemetry.service.ts', 'packages/cli/src/modules/instance-ai/instance-ai-verification.service.ts', 'packages/cli/src/modules/instance-ai/instance-ai.adapter.service.ts', 'packages/cli/src/modules/instance-ai/instance-ai.controller.ts', 'packages/cli/src/modules/instance-ai/instance-ai.module.ts', 'packages/cli/src/modules/instance-ai/instance-ai.service.ts'], 'fan_in': 18}

Why ranked here: Fix first #5 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 32 of 100 criterion weightings (SMAA); rank interval 3–44 over history resamples; 2/3 witnesses, verdict DECISION NEEDED
- [packages/cli/src/modules/instance-ai/instance-ai-settings.service.ts:277-281](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/modules/instance-ai/instance-ai-settings.service.ts#L277-L281) fan-in 18, fan-out 36, co-changes both ways; export AdminCredentialSelection, imported by 2 of the cited files
- [packages/cli/src/modules/instance-ai/instance-ai-settings.service.ts:284-284](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/modules/instance-ai/instance-ai-settings.service.ts#L284-L284) declaration
- [packages/cli/src/events/maps/relay.event-map.ts:52-52](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/events/maps/relay.event-map.ts#L52-L52) imports instance-ai-settings.service.ts, co-changed 2x
- [packages/cli/src/modules/instance-ai/instance-ai-model.service.ts:24-24](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/modules/instance-ai/instance-ai-model.service.ts#L24-L24) imports instance-ai-settings.service.ts, co-changed 6x
- [packages/cli/src/modules/instance-ai/instance-ai-setup-telemetry.service.ts:20-20](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/cli/src/modules/instance-ai/instance-ai-setup-telemetry.service.ts#L20-L20) imports instance-ai-settings.service.ts, co-changed 2x

### 16. Complex function execute in HubspotV1.node.ts (CCN 296, 1743 NLOC)
`complex_function` · score 4.726 · severity 5.3026 · modules: packages/nodes-base

Facts: ccn=296, nloc=1743, file_commits=3

Why ranked here: score 4.73 = severity 5.30 [1+log2(CCN 296/15)] x change 0.89 (commits p78) x prod 1.0
- [packages/nodes-base/nodes/Hubspot/V1/HubspotV1.node.ts:847-2660](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/nodes-base/nodes/Hubspot/V1/HubspotV1.node.ts#L847-L2660) CCN 296, 1743 NLOC

### 17. Complex function execute in HttpRequestV3.node.ts (CCN 180, 864 NLOC)
`complex_function` · score 4.4706 · severity 4.585 · modules: packages/nodes-base

Facts: ccn=180, nloc=864, file_commits=11

Why ranked here: score 4.47 = severity 4.58 [1+log2(CCN 180/15)] x change 0.98 (commits p95) x prod 1.0
- [packages/nodes-base/nodes/HttpRequest/V3/HttpRequestV3.node.ts:115-1230](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/nodes-base/nodes/HttpRequest/V3/HttpRequestV3.node.ts#L115-L1230) CCN 180, 864 NLOC

### 18. Complex function execute in SlackV2.node.ts (CCN 163, 1339 NLOC)
`complex_function` · score 4.294 · severity 4.4418 · modules: packages/nodes-base

Facts: ccn=163, nloc=1339, file_commits=9

Why ranked here: score 4.29 = severity 4.44 [1+log2(CCN 163/15)] x change 0.97 (commits p93) x prod 1.0
- [packages/nodes-base/nodes/Slack/V2/SlackV2.node.ts:406-1888](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/nodes-base/nodes/Slack/V2/SlackV2.node.ts#L406-L1888) CCN 163, 1339 NLOC

### 19. Complex function execute in Jira.node.ts (CCN 211, 1235 NLOC)
`complex_function` · score 4.2908 · severity 4.8142 · modules: packages/nodes-base

Facts: ccn=211, nloc=1235, file_commits=3

Why ranked here: score 4.29 = severity 4.81 [1+log2(CCN 211/15)] x change 0.89 (commits p78) x prod 1.0
- [packages/nodes-base/nodes/Jira/Jira.node.ts:542-1904](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/nodes-base/nodes/Jira/Jira.node.ts#L542-L1904) CCN 211, 1235 NLOC

### 20. Complex function execute in ClickUp.node.ts (CCN 218, 1283 NLOC)
`complex_function` · score 4.1409 · severity 4.8613 · modules: packages/nodes-base

Facts: ccn=218, nloc=1283, file_commits=2

Why ranked here: score 4.14 = severity 4.86 [1+log2(CCN 218/15)] x change 0.85 (commits p70) x prod 1.0
- [packages/nodes-base/nodes/ClickUp/ClickUp.node.ts:439-1750](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/nodes-base/nodes/ClickUp/ClickUp.node.ts#L439-L1750) CCN 218, 1283 NLOC

### 21. Complex function execute in InvoiceNinja.node.ts (CCN 207, 1010 NLOC)
`complex_function` · score 4.0772 · severity 4.7866 · modules: packages/nodes-base

Facts: ccn=207, nloc=1010, file_commits=2

Why ranked here: score 4.08 = severity 4.79 [1+log2(CCN 207/15)] x change 0.85 (commits p70) x prod 1.0
- [packages/nodes-base/nodes/InvoiceNinja/InvoiceNinja.node.ts:342-1359](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/nodes-base/nodes/InvoiceNinja/InvoiceNinja.node.ts#L342-L1359) CCN 207, 1010 NLOC

### 22. Complex function buildWorkflow in build-workflow.ts (CCN 125, 667 NLOC)
`complex_function` · score 4.0477 · severity 4.0589 · modules: packages/@n8n/instance-ai

Facts: ccn=125, nloc=667, file_commits=39

Why ranked here: score 4.05 = severity 4.06 [1+log2(CCN 125/15)] x change 1.00 (commits p99) x prod 1.0
- [packages/@n8n/instance-ai/evaluations/harness/build-workflow.ts:610-1580](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/instance-ai/evaluations/harness/build-workflow.ts#L610-L1580) CCN 125, 667 NLOC

### 23. Complex function (anonymous) in build-workflow.tool.ts (CCN 124, 915 NLOC)
`complex_function` · score 4.0456 · severity 4.0473 · modules: packages/@n8n/instance-ai

Facts: ccn=124, nloc=915, file_commits=89

Why ranked here: score 4.05 = severity 4.05 [1+log2(CCN 124/15)] x change 1.00 (commits p100) x prod 1.0
- [packages/@n8n/instance-ai/src/tools/workflows/build-workflow.tool.ts:611-1871](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/%40n8n/instance-ai/src/tools/workflows/build-workflow.tool.ts#L611-L1871) CCN 124, 915 NLOC

### 24. Complex function execute in MongoDb.node.ts (CCN 134, 681 NLOC)
`complex_function` · score 4.0406 · severity 4.1592 · modules: packages/nodes-base

Facts: ccn=134, nloc=681, file_commits=10

Why ranked here: score 4.04 = severity 4.16 [1+log2(CCN 134/15)] x change 0.97 (commits p94) x prod 1.0
- [packages/nodes-base/nodes/MongoDb/MongoDb.node.ts:254-1028](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/nodes-base/nodes/MongoDb/MongoDb.node.ts#L254-L1028) CCN 134, 681 NLOC

### 25. Complex function handleEvent in useAgentChatStream.ts (CCN 121, 375 NLOC)
`complex_function` · score 4.0075 · severity 4.012 · modules: packages/frontend

Facts: ccn=121, nloc=375, file_commits=62

Why ranked here: score 4.01 = severity 4.01 [1+log2(CCN 121/15)] x change 1.00 (commits p100) x prod 1.0
- [packages/frontend/editor-ui/src/features/agents/composables/useAgentChatStream.ts:1180-1594](https://github.com/n8n-io/n8n/blob/fb1aec9c267dcf5684ef1820c65635141666a4ca/packages/frontend/editor-ui/src/features/agents/composables/useAgentChatStream.ts#L1180-L1594) CCN 121, 375 NLOC

_3840 findings total; full list in results.json._
