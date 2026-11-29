# Fix Audit: n8n

A = 2025-03-01 (2cb9d9e29f, 2025-02-28), B = HEAD (fb1aec9c26, 2026-11-27). Bars frozen on A. No LLM. 268.5 s.

| Measure | Value |
|---|---|
| File-level findings at A | 221 |
| Gone at B (file-level) | 15 |
| Only renamed (still there at B) | 97 |
| Real fix | 4 |
| Cosmetic | 1 |
| Smell moved | 3 |
| Code deleted | 1 |
| File deleted | 2 |
| Unresolved | 2 |
| History-based findings at A / gone (measurement effect) | 78 / 47 |
| One-file re-analysis reproduces A findings | 184 / 221 |
| First-parent commits A..B | 14949 |

## AI-marked removing commits (lower bound: only marked commits count)

| Group | AI-marked | Of | Share |
|---|---|---|---|
| All first-parent commits A..B (base rate) | 4149 | 14949 | 27.8% |
| Real fix | 1 | 4 | 25.0% |
| Cosmetic | 0 | 1 | 0.0% |
| Smell moved | 0 | 3 | 0.0% |
| Code deleted | 0 | 1 | 0.0% |
| File deleted | 1 | 2 | 50.0% |

## Real fix: the metric fell under the bar and the code did not land in a new finding (4)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `ChainLlm.node.ts` | `1bfd128717` (#13850) 2025-03-14 | no | wmc 49->11, fan_out 8->5; moved into config.ts, promptUtils.ts, imageUtils.ts (none became a finding) | `ChainLlm.node.ts:2`@311553926a |
| god_class | `community-packages.controller.ts` | `dd599225ab` (#27636) 2026-03-30 | no | wmc 57->5, fan_out 13->3; moved into community-packages.lifecycle.service.ts, npm-utils.ts (none became a finding) | `community-packages.controller.ts:2`@5b989031c1 |
| god_class | `workflows.handler.ts` | `868a532b74` (#35830) 2026-08-10 | yes | wmc 48->44, fan_out 20->20; moved into workflows.public.controller.ts, workflow-public.dto.ts (none became a finding) | `workflows.handler.ts:56`@f0c507d638 |
| god_class | `NodeExecuteButton.vue` | `ba48c922c7` (#25525) 2026-02-10 | no | wmc 101->32, fan_out 19->7; moved into NodeSetupCard.vue, SetupPanelCards.vue (none became a finding) | `NodeExecuteButton.vue:3`@39e9a5f754 |

## Cosmetic: the detector went quiet, the problem is still there (1)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `index.ts` | `e704077864` (#15466) 2025-05-30 | no | still WMC 52 >= 47; only fan-out fell (7->3) | `index.ts:1`@e704077864 |

## Smell moved: the code went into another file that became a finding (3)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `request-helper-functions.ts` | `68f81675d7` (#31832) 2026-06-08 | no | legacy-request-adapter.ts became a god_class in the same commit (+447 lines, 201 of them moved from this file; WMC 104, fan-out 6) | `legacy-request-adapter.ts:1`@68f81675d7 |
| god_class | `WorkflowDetails.vue` | `1de80acc02` (#35502) 2026-08-06 | no | WorkflowDescriptionModal.vue became a god_class in the same commit (+81 lines, 5 of them moved from this file; WMC 47, fan-out 13) | `WorkflowDescriptionModal.vue:1`@1de80acc02 |
| god_class | `usePushConnection.ts` | `833d8e3c18` (#14529) 2025-04-30 | no | executionFinished.ts became a god_class in the same commit (+526 lines, 114 of them moved from this file; WMC 76, fan-out 19) | `executionFinished.ts:1`@833d8e3c18 |

## Code deleted: the commit mostly removes code (no fix credit) (1)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `useChatMessaging.ts` | `5382531970` (#14346) 2025-04-04 | no | wmc 53->39, fan_out 9->8; the commit deletes 51 production lines and adds only 4 | `useChatMessaging.ts:4`@73748e300e |

## File deleted: no rename, no fix credit (2)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `NDVDraggablePanels.vue` | `c0d863ec3c` (#35615) 2026-08-07 | yes | file deleted without rename, no other file became a finding | `NDVDraggablePanels.vue:1`@8fbcd7efe9 |
| god_class | `testDefinition.store.ee.ts` | `ca8f087a47` (#15550) 2025-05-26 | no | file deleted without rename, no other file became a finding | `testDefinition.store.ee.ts:1`@3ee15a8331 |

## Unresolved: the one-file re-analysis disagrees with the full snapshot (2)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `EmailReadImapV2.node.ts` | - | - | one-file re-analysis does not see the finding at A |  |
| god_class | `SeaTable.node.ts` | - | - | one-file re-analysis does not see the finding at A |  |

## Measurement effects (not credited)

| Kind | Gone at B |
|---|---|
| crossing | 14 |
| god_class | 2 |
| modularity_violation | 18 |
| unstable_interface | 13 |

## Limits

- Each file is re-analysed alone at each commit; imports resolve against the files at A and B (not the exact tree); TS barrel re-exports are not followed, so TS fan-out can differ from the full snapshot (see consistency_at_a).
- Fast mode only: God Class uses the WMC>=47 and fan-out>5 approximation (no DesigniteJava TCC/ATFD).
- First-parent commits only: a merge commit is credited as one change (the PR), its inner commits are not split.
- Cosmetic signals are textual (type names still used after the import is removed, @SuppressWarnings added).

