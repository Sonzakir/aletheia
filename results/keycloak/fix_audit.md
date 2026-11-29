# Fix Audit: keycloak

A = 2025-03-01 (cc4a413db0, 2025-02-28), B = HEAD (94ec569eb1, 2026-11-27). Bars frozen on A. No LLM. 92.0 s.

| Measure | Value |
|---|---|
| File-level findings at A | 243 |
| Gone at B (file-level) | 16 |
| Only renamed (still there at B) | 7 |
| Real fix | 4 |
| Cosmetic | 0 |
| Smell moved | 2 |
| Code deleted | 0 |
| File deleted | 9 |
| Unresolved | 0 |
| History-based findings at A / gone (measurement effect) | 145 / 89 |
| One-file re-analysis reproduces A findings | 241 / 243 |
| First-parent commits A..B | 5365 |

## AI-marked removing commits (lower bound: only marked commits count)

| Group | AI-marked | Of | Share |
|---|---|---|---|
| All first-parent commits A..B (base rate) | 242 | 5365 | 4.5% |
| Real fix | 0 | 4 | 0.0% |
| Cosmetic | 0 | 0 | - |
| Smell moved | 0 | 2 | 0.0% |
| Code deleted | 0 | 0 | - |
| File deleted | 0 | 9 | 0.0% |

## Real fix: the metric fell under the bar and the code did not land in a new finding (4)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `LDAPServerCapabilitiesManager.java` | `128384ca15` (#15253) 2026-02-20 | no | wmc 47->46, fan_out 14->14; moved into BERDecoder.java, PasswordPolicyControl.java, LDAPEmbeddedServer.java (none became a finding) | `LDAPServerCapabilitiesManager.java:202`@2b47045369 |
| god_class | `DBusMatchRule.java` | `993022abe2` 2026-04-06 | no | wmc 71->28, fan_out 10->7; moved into AbstractConnectionBase.java, Message.java, DBusObjects.java (none became a finding) | `DBusMatchRule.java:8`@5c0e8e1590 |
| god_class | `Environment.java` | `9dff965e9b` (#38514) 2025-07-02 | no | wmc 49->42, fan_out 6->4; moved into AbstractStartCommand.java, AbstractCommand.java, KeycloakMain.java (none became a finding) | `Environment.java:36`@3760e726cd |
| god_class | `ClientPermissionsV2.java` | `56389c44c8` 2025-04-24 | no | wmc 52->34, fan_out 16->12; moved into RolePermissionsV2.java, FineGrainedAdminPermissionEvaluator.java, ModelRecord.java (none became a finding) | `ClientPermissionsV2.java:25`@a39a64e4d1 |

## Smell moved: the code went into another file that became a finding (2)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `AbstractConnection.java` | `993022abe2` 2026-04-06 | no | AbstractConnectionBase.java became a god_class in the same commit (+644 lines, 117 of them moved from this file; WMC 88, fan-out 24) | `AbstractConnectionBase.java:1`@993022abe2 |
| god_class | `JWTClientValidator.java` | `1e5d52975e` (#42472) 2025-09-10 | no | AbstractJWTClientValidator.java became a god_class in the same commit (+274 lines, 26 of them moved from this file; WMC 51, fan-out 12) | `AbstractJWTClientValidator.java:1`@1e5d52975e |

## File deleted: no rename, no fix credit (9)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `Marshalling.java` | `62a304b1f0` 2026-04-07 | no | file deleted without rename, no other file became a finding | `Marshalling.java:1`@993022abe2 |
| god_class | `RemoteInvocationHandler.java` | `62a304b1f0` 2026-04-07 | no | file deleted without rename, no other file became a finding | `RemoteInvocationHandler.java:1`@993022abe2 |
| god_class | `SASL.java` | `62a304b1f0` 2026-04-07 | no | file deleted without rename, no other file became a finding | `SASL.java:1`@993022abe2 |
| god_class | `DBusConnection.java` | `62a304b1f0` 2026-04-07 | no | file deleted without rename, no other file became a finding | `DBusConnection.java:1`@993022abe2 |
| god_class | `DBusSignal.java` | `62a304b1f0` 2026-04-07 | no | file deleted without rename, no other file became a finding | `DBusSignal.java:1`@993022abe2 |
| god_class | `ExportedObject.java` | `62a304b1f0` 2026-04-07 | no | file deleted without rename, no other file became a finding | `ExportedObject.java:1`@993022abe2 |
| god_class | `Message.java` | `62a304b1f0` 2026-04-07 | no | file deleted without rename, no other file became a finding | `Message.java:1`@993022abe2 |
| god_class | `UserStorageSyncManager.java` | `96aea99d6c` 2025-11-27 | no | file deleted without rename, no other file became a finding | `UserStorageSyncManager.java:1`@7167262909 |
| god_class | `CacheManagerFactory.java` | `eafe08a73a` 2025-04-28 | no | file deleted without rename, no other file became a finding | `CacheManagerFactory.java:1`@660217dc41 |

## Measurement effects (not credited)

| Kind | Gone at B |
|---|---|
| crossing | 14 |
| god_class | 1 |
| modularity_violation | 62 |
| unstable_interface | 12 |

## Limits

- Each file is re-analysed alone at each commit; imports resolve against the files at A and B (not the exact tree); TS barrel re-exports are not followed, so TS fan-out can differ from the full snapshot (see consistency_at_a).
- Fast mode only: God Class uses the WMC>=47 and fan-out>5 approximation (no DesigniteJava TCC/ATFD).
- First-parent commits only: a merge commit is credited as one change (the PR), its inner commits are not split.
- Cosmetic signals are textual (type names still used after the import is removed, @SuppressWarnings added).

