# Judge: keycloak

**Verdict:** Keycloak is worse since March 2025.

- Import lines that break declared maven dependencies rose 615 → 1,117 (+81.6%).
- Self-admitted debt density rose 0.270 → 0.298 comments per kLOC (+10.4%).

A = last commit before 2025-03-01 (`cc4a413db0`, 2025-02-28) · B = analysed commit (`94ec569eb1`, 2026-11-27).

Precision: fast (impact zone 9646 files). Result hash `e33133f299ec42c4`.

Funnel: 783 candidates -> 384 rejected with a reason (Appeals) -> 128 merged into same-file cards -> 271 survived the checks (61 FIX, 210 DECISION) -> top 5 below (783 − 384 − 128 = 271).

## Top 5: 1 fix + 4 decide

### Fix (1)

#### 3. Breaks the declared dependencies: keycloak-scim-model -> keycloak-server-spi-private (transitive-only, 6 file(s))  — FIX
- **Claim:** Declared architecture (build manifests list the allowed dependencies) (Reflexion model (Murphy, Notkin, Sullivan TSE 2001) over the repo's own build manifests).
- **Grounds:** `scim/model/src/main/java/org/keycloak/scim/model/group/GroupCoreModelSchema.java:14` imports keycloak-server-spi-private (transitive-only); `scim/model/src/main/java/org/keycloak/scim/model/group/GroupResourceTypeProvider.java:27` imports keycloak-server-spi-private (transitive-only); `scim/model/src/main/java/org/keycloak/scim/model/group/GroupResourceTypeProvider.java:50` imports keycloak-server-spi-private (transitive-only)
- **Backed by 3 of 3 independent sources (witnesses):** team · science · history
  - team: declared rule (build manifest): “transitive-only: a Maven module declares every in-repo module it imports (mvn dependency:analyze)”
  - history: 32 changes since A (top quarter starts at 3); 7 bug-fix commit touches (extra evidence only); 2 later fix(es) trace back to PR #46561 (2026-03-03) that introduced this code; 5 fix(es) since A changed lines first written in 6 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #55342, #55584 touch this code.
- **Review with care:** open PR #55342 is among the riskiest 8% of 88 open PRs (20 code files, 5 modules; files-only JIT model, AUC 0.692; suspected).
- **What if (computed by the tool, not the LLM):** declare keycloak-server-spi-private in scim/model/pom.xml of keycloak-scim-model, or remove the 15 import(s) in its 6 file(s) -> rule clean: keycloak-scim-model declares every module it imports (0 divergences keycloak-scim-model -> keycloak-server-spi-private); it leaves the ranking (#3 -> out).
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (54 new import(s), first in PR #52304 (2026-09-18)) · counterfactual ok (not a tangle finding) · cost ok (32 changes since A on its files) · witnesses ok (3 of 3) · team prior ok (team fixed 3 of 49 rule_divergence instances present at A (6%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 40 of 100 random weightings of the 5 criteria, #1 in 22; rank range 1–11 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #4 on: more independent sources (witnesses), cheaper to fix (effort); in the top 5 in 40 vs 40 of 100 weightings.
- **LLM judgment (2/3 samples agree, citations checked):** keycloak-scim-model has undeclared direct coupling to keycloak-server-spi-private: 6 importers rely on a transitive dependency, contrary to the manifest rule. This can make the module’s build and dependency graph fragile; first declare keycloak-server-spi-private directly in scim/model/pom.xml.
- **Lock it in:** pom.xml: declare org.keycloak:keycloak-server-spi-private in scim/model/pom.xml (`guardrails/rule_divergence-78c40afd.xml`).
- **Since A (genealogy):** new since A.
- **Caused by:** commit 6a4f8650 (2026-04-02): +13 import lines; [PR #45978](https://github.com/keycloak/keycloak/pull/45978) (2026-02-23): +8 import lines; commit b7dbefc0 (2026-09-14): +2 import lines (+4 more)
- **AI fix plan:** not shown (no answer: budget reached or API error).

### Decide (4)

#### 1. AuthenticationManager.java: crossing, unstable interface  — DECISION NEEDED
- **Claim:** Modularity (change propagates through this file both ways); Stable dependencies (dependents keep changing with it) (Mo et al., TSE 2021 (Crossing); Mo et al., TSE 2021 (Unstable Interface)).
- **Grounds:** `services/src/main/java/org/keycloak/services/managers/AuthenticationManager.java:143` fan-in 80, fan-out 92, co-changes both ways; `services/src/main/java/org/keycloak/authentication/AuthenticationProcessor.java:66` imports AuthenticationManager.java, co-changed 2x; `services/src/main/java/org/keycloak/authentication/authenticators/browser/CookieAuthenticator.java:37` imports AuthenticationManager.java, co-changed 2x
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 43 changes since A (top quarter starts at 3); 7 bug-fix commit touches (extra evidence only); 3 later fix(es) trace back to PR #30692 (2024-07-24) that introduced this code; 28 fix(es) since A changed lines first written in 66 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #55331, #55337, #55338, #55345, #55356, #55358, #55367, #55368, #55402, #55451, #55455, #55467, #55586 touch this code.
- **Review with care:** open PR #55402 is among the riskiest 1% of 88 open PRs (44 code files, 11 modules; files-only JIT model, AUC 0.692; suspected).
- **What if (computed by the tool, not the LLM):** put a stable interface in front of AuthenticationManager.java and point its 27 co-changing dependents (AuthenticationProcessor.java, CookieAuthenticator.java, RegistrationUserCreation.java and 5 more) at it -> co-changing dependents 27 -> 0 (bar 5): no longer an unstable interface; its 80 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#1 -> out).
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: worsened) · counterfactual ok (not a tangle finding) · cost ok (43 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 11 of 36 crossing instances present at A (31%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 42 of 100 random weightings of the 5 criteria, #1 in 11; rank range 1–15 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #2 on: more changes per month (interest), changes speeding up (trend); in the top 5 in 42 vs 42 of 100 weightings.
- **LLM judgment (3/3 samples agree, citations checked):** AuthenticationManager is a highly connected, unstable boundary: it has fan-in 80 and fan-out 92, and 27 dependents co-change with it. This makes changes prone to ripple across authentication and protocol code; first split the manager’s responsibilities behind narrower, more stable interfaces.
- **Decision:** Split AuthenticationManager (fan-in 80, 27 dependents change with it) into cohesive services, or declare it a core service?
  - **Split into services:** the tool will move the finding to Fix and track the split until the measured complexity falls.
  - **Declare a core service:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** already there at A, worse now.
- **Caused by:** commit d11136f6 (2026-03-17): +3 import lines; commit 5f3e44df (2025-03-03): +2 import lines; [PR #52733](https://github.com/keycloak/keycloak/pull/52733) (2026-09-15): +2 import lines (+7 more)
- **AI fix plan:** not shown (no answer: budget reached or API error).

#### 2. KeycloakModelUtils.java: crossing, unstable interface  — DECISION NEEDED
- **Claim:** Modularity (change propagates through this file both ways); Stable dependencies (dependents keep changing with it) (Mo et al., TSE 2021 (Crossing); Mo et al., TSE 2021 (Unstable Interface)).
- **Grounds:** `server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java:112` fan-in 228, fan-out 51, co-changes both ways; `federation/ldap/src/main/java/org/keycloak/storage/ldap/mappers/membership/group/GroupLDAPStorageMapper.java:40` imports KeycloakModelUtils.java, co-changed 2x; `model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java:84` imports KeycloakModelUtils.java, co-changed 4x
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 24 changes since A (top quarter starts at 3); 2 bug-fix commit touches (extra evidence only); 2 later fix(es) trace back to commit 111ba365 (2026-01-22) that introduced this code; 6 fix(es) since A changed lines first written in 9 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #55453, #55460, #55586, #55600, #55631 touch this code.
- **Review with care:** open PR #55586 is among the riskiest 2% of 88 open PRs (21 code files, 9 modules; files-only JIT model, AUC 0.692; suspected).
- **What if (computed by the tool, not the LLM):** put a stable interface in front of KeycloakModelUtils.java and point its 17 co-changing dependents (GroupLDAPStorageMapper.java, JpaRealmProvider.java, JpaOrganizationProvider.java and 5 more) at it -> co-changing dependents 17 -> 0 (bar 5): no longer an unstable interface; its 228 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#2 -> out).
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: worsened) · counterfactual ok (not a tangle finding) · cost ok (24 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 11 of 36 crossing instances present at A (31%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 42 of 100 random weightings of the 5 criteria, #1 in 10; rank range 1–16 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #3 on: more changes per month (interest), more code depends on it (blast radius); in the top 5 in 42 vs 40 of 100 weightings.
- **LLM judgment (3/3 samples agree, citations checked):** KeycloakModelUtils is a highly connected, unstable shared utility (fan-in 228, fan-out 51, and 17 co-changing dependents) used across separate areas such as LDAP and JPA. Changes to it can therefore require coordinated updates across those dependents; first split its responsibilities into narrower APIs and migrate callers to the appropriate API.
- **Decision:** Split KeycloakModelUtils (fan-in 228, 17 dependents change with it) into cohesive services, or declare it a core service?
  - **Split into services:** the tool will move the finding to Fix and track the split until the measured complexity falls.
  - **Declare a core service:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** already there at A, worse now.
- **Caused by:** commit 00a6d5ee (2026-07-09): +3 import lines; commit 1183157d (2025-06-25): +2 import lines; [PR #46592](https://github.com/keycloak/keycloak/pull/46592) (2026-02-26): +2 import lines (+7 more)
- **AI fix plan:** not shown (no answer: budget reached or API error).

#### 4. AdminPermissionsSchema.java: crossing, unstable interface  — DECISION NEEDED
- **Claim:** Modularity (change propagates through this file both ways); Stable dependencies (dependents keep changing with it) (Mo et al., TSE 2021 (Crossing); Mo et al., TSE 2021 (Unstable Interface)).
- **Grounds:** `server-spi-private/src/main/java/org/keycloak/authorization/fgap/AdminPermissionsSchema.java:78` fan-in 80, fan-out 39, co-changes both ways; `model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java:45` imports AdminPermissionsSchema.java, co-changed 3x; `model/storage-private/src/main/java/org/keycloak/migration/migrators/MigrateTo26_6_2.java:4` imports AdminPermissionsSchema.java, co-changed 2x
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 18 changes since A (top quarter starts at 3); 4 bug-fix commit touches (extra evidence only); 1 later fix(es) trace back to PR #29037 (2024-05-02) that introduced this code; 8 fix(es) since A changed lines first written in 12 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #55520, #55586, #55622 touch this code.
- **Review with care:** open PR #55586 is among the riskiest 2% of 88 open PRs (21 code files, 9 modules; files-only JIT model, AUC 0.692; suspected).
- **What if (computed by the tool, not the LLM):** put a stable interface in front of AdminPermissionsSchema.java and point its 15 co-changing dependents (JpaRealmProvider.java, MigrateTo26_6_2.java, UserStorageManager.java and 5 more) at it -> co-changing dependents 15 -> 0 (bar 5): no longer an unstable interface; its 80 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#4 -> out).
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: worsened) · counterfactual ok (not a tangle finding) · cost ok (18 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 11 of 36 crossing instances present at A (31%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 40 of 100 random weightings of the 5 criteria, #1 in 1; rank range 1–40 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #5 on: more code depends on it (blast radius); in the top 5 in 40 vs 37 of 100 weightings.
- **LLM judgment (3/3 samples agree, citations checked):** AdminPermissionsSchema is an unstable shared boundary: its fan-in of 80 and fan-out of 39, alongside 15 co-changing dependents, indicate that changes can ripple across modules. First stabilize and narrow its interface, then decouple the dependents from it.
- **Decision:** Split AdminPermissionsSchema (fan-in 80, 15 dependents change with it) into cohesive services, or declare it a core service?
  - **Split into services:** the tool will move the finding to Fix and track the split until the measured complexity falls.
  - **Declare a core service:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** already there at A, worse now.
- **Caused by:** commit 872a6917 (2025-03-11): +11 import lines; commit a4000575 (2025-03-19): +5 import lines; commit 61cb0acb (2025-04-01): +2 import lines (+7 more)
- **AI fix plan:** not shown (no answer: budget reached or API error).

#### 5. Unstable interface: UserConsentModel.java  — DECISION NEEDED
- **Claim:** Stable dependencies (dependents keep changing with it) (Mo et al., TSE 2021 (Unstable Interface)).
- **Grounds:** `server-spi/src/main/java/org/keycloak/models/UserConsentModel.java:30` 20 dependents, 13 change with it; `model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/UserCacheSession.java:48` imports UserConsentModel.java, co-changed 2x; `model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/entities/CachedUserConsent.java:26` imports UserConsentModel.java, co-changed 2x
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 62 changes since A (top quarter starts at 3); 21 bug-fix commit touches (extra evidence only); 2 later fix(es) trace back to commit 1d54f2ad (2020-02-11) that introduced this code; 8 fix(es) since A changed lines first written in 11 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #55345, #55367, #55402, #55520, #55586 touch this code.
- **Review with care:** open PR #55402 is among the riskiest 1% of 88 open PRs (44 code files, 11 modules; files-only JIT model, AUC 0.692; suspected).
- **What if (computed by the tool, not the LLM):** put a stable interface in front of UserConsentModel.java and point its 13 co-changing dependents (UserCacheSession.java, CachedUserConsent.java, JpaUserProvider.java and 5 more) at it -> co-changing dependents 13 -> 0 (bar 5): no longer an unstable interface; its 20 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#5 -> out).
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: born) · counterfactual ok (not a tangle finding) · cost ok (62 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 11 of 40 unstable_interface instances present at A (28%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 37 of 100 random weightings of the 5 criteria, #1 in 10; rank range 2–43 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **LLM judgment (2/3 samples agree, citations checked):** UserConsentModel is an unstable interface with 20 dependents, and 13 change with it, so changes to its contract can ripple across cache, JPA, and lightweight model code. First stabilize and narrow the interface contract before extending or changing it.
- **Decision:** Put UserConsentModel (20 dependents, 13 change with it) behind a smaller stable interface, or declare the current interface stable?
  - **Narrow the interface:** the tool will move the finding to Fix until dependents use the smaller interface.
  - **Declare it stable:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** new since A.
- **Caused by:** commit 63e3bb9a (2026-05-27): +3 import lines
- **AI fix plan:** not shown (no answer: budget reached or API error).

## Modules at a glance

Purpose quoted from the repo; LLM summaries only where no sentence defines the module, quote-locked

75 passports: quoted 56, LLM 18, no purpose 1; quotes checked 18/18, dropped 0.

| Module | Purpose | Rung | Born / extracted | In / out | Rule breaks |
|---|---|---|---|---:|---:|
| `keycloak-services` | Keycloak REST Services (`services/pom.xml:31`) | quoted (manifest) | existed at A, files 1300 → 1632 | 20 / 9 | 5 |
| `keycloak-server-spi-private` | Keycloak Server Private SPI (`server-spi-private/pom.xml:31`) | quoted (manifest) | existed at A, files 543 → 657 | 31 / 4 | 0 |
| `keycloak-admin-ui` | The user interface to administrate the Keycloak server. (`js/apps/admin-ui/pom.xml:17`) | quoted (manifest) | existed at A, files 536 → 623 | 0 / 0 | 0 |
| `keycloak-model-infinispan` | The purpose of keycloak-model-infinispan is not documented here; supplied identifiers include AbstractRevisioned and InfinispanConnectionProvider. | summarised by LLM | existed at A, files 324 → 390 | 3 / 9 | 0 |
| `keycloak-core` | The supplied identifiers for this module are ClientRepresentation, Config, JsonSerialization, OAuth2Constants, and OAuthErrorException. | summarised by LLM | existed at A, files 302 → 356 | 41 / 1 | 0 |
| `keycloak-model-jpa` | The purpose of keycloak-model-jpa is not documented here; supplied identifiers include JpaConnectionProvider, RealmEntity, and UserEntity. | summarised by LLM | existed at A, files 185 → 326 | 8 / 8 | 0 |
| `keycloak-saml-core-public` | Keycloak SAML Core Public API (`saml-core-api/pom.xml:31`) | quoted (manifest) | existed at A, files 273 → 273 | 5 / 1 | 0 |
| `keycloak-server-spi` | The supplied documentation does not explain the purpose of keycloak-server-spi, ClientModel, or KeycloakSession. | summarised by LLM | existed at A, files 210 → 228 | 29 / 2 | 0 |
| `keycloak-saml-core` | The purpose of keycloak-saml-core is not documented here; supplied identifiers include PicketLinkLogger and PicketLinkLoggerFactory. | summarised by LLM | existed at A, files 165 → 167 | 2 / 2 | 0 |
| `keycloak-test-framework-core` | Keycloak testing framework based on JUnit 6 (`test-framework/core/pom.xml:32`) | quoted (manifest) | existed at A, files 99 → 157 | 16 / 8 | 0 |
| `keycloak-quarkus-server` | Keycloak Server (`quarkus/runtime/pom.xml:15`) | quoted (manifest) | existed at A, files 136 → 146 | 2 / 9 | 0 |
| `keycloak-model-storage-private` | Keycloak Database Support - Private classes (`model/storage-private/pom.xml:12`) | quoted (manifest) | existed at A, files 105 → 119 | 11 / 5 | 0 |
| `keycloak-admin-cli` | The purpose of keycloak-admin-cli is not documented here; supplied identifiers include ConfigData and ConfigUtil. | summarised by LLM | existed at A, files 81 → 94 | 0 / 2 | 0 |
| `keycloak-ldap-federation` | Keycloak LDAP UserStoreProvider (`federation/ldap/pom.xml:30`) | quoted (manifest) | existed at A, files 85 → 92 | 1 / 9 | 0 |
| `keycloak-admin-client-core` | Jackson-agnostic core of the Keycloak Admin REST Client: resource interfaces, token management, and SPI. (`integration/admin-client-core/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 85 | 5 / 2 | 0 |
| `keycloak-ssf-transmitter` | SSF Transmitter SPI and default implementation: stream management, push delivery, transmitter metadata, and admin REST resources. (`ssf/transmitter/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 82 | 1 / 9 | 0 |
| `keycloak-common` | Common library and dependencies shared with server and all adapters (`common/pom.xml:32`) | quoted (manifest) | existed at A, files 71 → 76 | 49 / 0 | 0 |
| `keycloak-ssf-core` | Common SSF (Shared Signals Framework) classes, event types, subject identifiers, and the SSF Event SPI. (`ssf/core/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 66 | 2 / 5 | 0 |
| `keycloak-operator` | The supplied identifiers for keycloak-operator are CRDUtils, Constants, ContextUtils, Keycloak, and Utils. | summarised by LLM | existed at A, files 40 → 54 | 0 / 5 | 0 |
| `keycloak-test-framework-ui` | UI extension for Keycloak Test Framework (`test-framework/ui/pom.xml:32`) | quoted (manifest) | existed at A, files 13 → 53 | 1 / 5 | 0 |
| `keycloak-saml-adapter-core` | Keycloak SAML Client Adapter Core (`adapters/saml/core/pom.xml:31`) | quoted (manifest) | existed at A, files 50 → 50 | 2 / 5 | 0 |
| `keycloak-account-ui` | The user interface to manage an account on the Keycloak server. (`js/apps/account-ui/pom.xml:17`) | quoted (manifest) | existed at A, files 40 → 44 | 0 / 0 | 0 |
| `keycloak-scim-core` | This module provides an API around the SCIM Core Schema(RFC7643) (`scim/core/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 42 | 4 / 4 | 0 |
| `keycloak-admin-v2-services` | Purpose is not documented here; supplied identifiers include BaseClientModelSchema and DefaultClientsApi. | summarised by LLM | born after A, files 0 → 39 | 0 / 9 | 0 |
| `keycloak-model-storage` | Keycloak Database Support (`model/storage/pom.xml:12`) | quoted (manifest) | existed at A, files 38 → 39 | 11 / 4 | 0 |
| `keycloak-test-framework-oauth` | OAuth extension for Keycloak Test Framework (`test-framework/oauth/pom.xml:32`) | quoted (manifest) | existed at A, files 8 → 37 | 0 / 10 | 0 |
| `keycloak-rest-admin-ui-ext` | Custom REST endpoints for the Admin UI (`rest/admin-ui-ext/pom.xml:30`) | quoted (manifest) | existed at A, files 25 → 33 | 0 / 6 | 0 |
| `keycloak-config-api` | Keycloak Configuration API (`quarkus/config-api/pom.xml:31`) | quoted (manifest) | existed at A, files 27 → 32 | 6 / 1 | 0 |
| `keycloak-authz-policy-common` | KeyCloak AuthZ: Common Policy Providers (`authz/policy/common/pom.xml:36`) | quoted (manifest) | existed at A, files 28 → 28 | 1 / 4 | 0 |
| `keycloak-saml-wildfly-subsystem` | Keycloak Wildfly SAML Adapter Subsystem (`adapters/saml/wildfly/wildfly-subsystem/pom.xml:30`) | quoted (manifest) | existed at A, files 28 → 28 | 0 / 2 | 0 |
| `vuln-to-issues` | Sync vulnerabilities to GitHub Issues (`misc/vuln-to-issues/pom.xml:33`) | quoted (manifest) | born after A, files 0 → 25 | 0 / 0 | 0 |
| `keycloak-authz-client-tests` | Keycloak Authz: Client API. This module is supposed to be used just in the Keycloak repository for the testsuite. It is NOT supposed to be used by the 3rd party applications. For the use by 3rd party applications, please use `org.keycloak:keycloak-authz-client` module. (`authz/client/pom.xml:18`) | quoted (manifest) | existed at A, files 24 → 24 | 0 / 2 | 0 |
| `keycloak-admin-v2-api` | Purpose is not documented; this module includes AdminApi and ClientsApi. | summarised by LLM | born after A, files 0 → 23 | 2 / 1 | 0 |
| `keycloak-model-storage-services` | Keycloak Database Support - REST services (`model/storage-services/pom.xml:12`) | quoted (manifest) | existed at A, files 22 → 22 | 0 / 8 | 0 |
| `keycloak-sssd-federation` | The purpose of keycloak-sssd-federation is not documented here; supplied identifiers include CLibrary and InfoPipe. | summarised by LLM | existed at A, files 167 → 21 | 0 / 5 | 0 |
| `keycloak-test-framework-builders` | Representation builders for Keycloak testing framework (`test-framework/builders/pom.xml:32`) | quoted (manifest) | born after A, files 0 → 21 | 3 / 6 | 0 |
| `keycloak-scim-model` | This module provides a Model API around the SCIM Core Schema(RFC7643) (`scim/model/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 20 | 1 / 8 | 0 |
| `keycloak-test-framework-remote` | Utility Keycloak server Suppliers for the Keycloak Test Framework (`test-framework/remote/pom.xml:33`) | quoted (manifest) | existed at A, files 13 → 15 | 0 / 5 | 0 |
| `keycloak-crypto-default` | The purpose of keycloak-crypto-default is not documented; supplied identifiers include AesKeyWrapAlgorithmProvider and Argon2Parameters. | summarised by LLM | existed at A, files 13 → 14 | 2 / 4 | 0 |
| `keycloak-saml-wildfly-elytron-adapter` | Keycloak WildFly Elytron SAML Adapter (`adapters/saml/wildfly-elytron/pom.xml:31`) | quoted (manifest) | existed at A, files 14 → 14 | 1 / 5 | 0 |
| `keycloak-admin-client-jackson3-internal` | Jackson 3 provider for the Keycloak Admin REST Client. This module is supposed to be used just in the Keycloak repository. It is NOT supposed to be used by the 3rd party applications. For the use by 3rd party applications, please use `org.keycloak:keycloak-admin-client-jackson3` module. (`integration/admin-client-jackson3/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 13 | 0 / 3 | 0 |
| `keycloak-quarkus-server-deployment` | The module’s purpose is not stated; supplied identifiers include CheckJdbcBuildStep and CheckMultipleDatasourcesBuildStep. | summarised by LLM | existed at A, files 13 → 13 | 0 / 10 | 0 |
| `keycloak-themes` | No purpose found | no purpose found | existed at A, files 13 → 12 | 0 / 0 | 0 |
| `db-compatibility-verifier-maven-plugin` | Database Compatibility Verifier (`misc/db-compatibility-verifier/pom.xml:17`) | quoted (manifest) | born after A, files 0 → 11 | 0 / 0 | 0 |
| `keycloak-adapter-spi` | The purpose of keycloak-adapter-spi is unclear from the supplied information about AuthChallenge and AuthOutcome. | summarised by LLM | existed at A, files 11 → 11 | 4 / 0 | 0 |
| `keycloak-crypto-fips1402` | Keycloak Crypto FIPS 140-2 Integration (`crypto/fips1402/pom.xml:31`) | quoted (manifest) | existed at A, files 12 → 11 | 0 / 4 | 0 |
| `keycloak-scim-client` | This module provides a SCIM Client API based on the SCIM Protocol(RFC7644) (`scim/client/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 11 | 0 / 3 | 0 |
| `keycloak-test-framework-conformance-runner` | Conformance Runner Support for Keycloak Test Framework (`test-framework/conformance-runner/pom.xml:32`) | quoted (manifest) | born after A, files 0 → 11 | 0 / 3 | 0 |
| `keycloak-test-framework-remote-providers` | Utility Keycloak server Providers for the Keycloak Test Framework (`test-framework/remote-providers/pom.xml:33`) | quoted (manifest) | existed at A, files 10 → 11 | 1 / 5 | 0 |
| `keycloak-crypto-elytron` | Keycloak Crypto Wildfly Elytron Integration (`crypto/elytron/pom.xml:31`) | quoted (manifest) | existed at A, files 10 → 10 | 0 / 4 | 0 |
| `keycloak-kerberos-federation` | No purpose is documented; the supplied identifiers include CommonKerberosConfig and SPNEGOAuthenticator. | summarised by LLM | existed at A, files 9 → 9 | 1 / 6 | 0 |
| `keycloak-ipatuura-federation` | The purpose of keycloak-ipatuura-federation is not documented here; IpatuuraAuthenticator and IpatuuraUserStorageProvider are supplied identifiers. | summarised by LLM | existed at A, files 8 → 8 | 0 / 7 | 0 |
| `keycloak-authzen-services` | This module provides the AuthZen resource endpoints (`authzen/services/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 7 | 0 / 5 | 0 |
| `keycloak-client-registration-api` | No purpose is stated; supplied identifiers include Auth and ClientRegistration. | summarised by LLM | existed at A, files 7 → 7 | 1 / 2 | 0 |
| `keycloak-test-framework-clustering` | The module purpose is not documented; identifiers include ClusteredKeycloakServer and LoadBalancer. | summarised by LLM | born after A, files 0 → 7 | 0 / 3 | 0 |
| `keycloak-ssf-services` | SSF integration module: realm resource provider that dispatches to the SSF transmitter and receiver sub-resources. (`ssf/services/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 6 | 0 / 8 | 1 |
| `keycloak-util-embedded-ldap` | The purpose of keycloak-util-embedded-ldap is not documented here; supplied identifiers include LDAPEmbeddedServer and JdbmPartitionFactoryFast. | summarised by LLM | existed at A, files 4 → 5 | 0 / 1 | 0 |
| `keycloak-admin-client-internal` | Jackson 2 provider for the Keycloak Admin REST Client. This module is supposed to be used just in the Keycloak repository. It is NOT supposed to be used by the 3rd party applications. For the use by 3rd party applications, please use `org.keycloak:keycloak-admin-client` module. (`integration/admin-client/pom.xml:31`) | quoted (manifest) | existed at A, files 80 → 4 | 1 / 1 | 0 |
| `keycloak-scim-services` | This module provides the SCIM Services based on the SCIM Protocol(RFC7644) (`scim/services/pom.xml:14`) | quoted (manifest) | born after A, files 0 → 4 | 0 / 6 | 8 |
| `keycloak-test-framework-db-edb` | EDB support for Keycloak Test Framework (`test-framework/db-edb/pom.xml:32`) | quoted (manifest) | born after A, files 0 → 4 | 0 / 2 | 0 |
| `keycloak-test-framework-email-server` | Email server extension for Keycloak Test Framework (`test-framework/email-server/pom.xml:32`) | quoted (manifest) | existed at A, files 4 → 4 | 0 / 2 | 0 |
| `keycloak-test-framework-db-mariadb` | MariaDB support for Keycloak Test Framework (`test-framework/db-mariadb/pom.xml:32`) | quoted (manifest) | existed at A, files 3 → 3 | 0 / 2 | 0 |
| `keycloak-test-framework-db-mssql` | SQL Server support for Keycloak Test Framework (`test-framework/db-mssql/pom.xml:32`) | quoted (manifest) | existed at A, files 3 → 3 | 0 / 2 | 0 |
| `keycloak-test-framework-db-mysql` | MySQL support for Keycloak Test Framework (`test-framework/db-mysql/pom.xml:32`) | quoted (manifest) | existed at A, files 3 → 3 | 0 / 2 | 0 |
| `keycloak-test-framework-db-oracle` | Oracle support for Keycloak Test Framework (`test-framework/db-oracle/pom.xml:32`) | quoted (manifest) | existed at A, files 3 → 3 | 0 / 2 | 0 |
| `keycloak-test-framework-db-postgres` | PostgreSQL support for Keycloak Test Framework (`test-framework/db-postgres/pom.xml:32`) | quoted (manifest) | existed at A, files 3 → 3 | 0 / 2 | 0 |
| `keycloak-test-framework-db-tidb` | TiDB support for Keycloak Test Framework (`test-framework/db-tidb/pom.xml:32`) | quoted (manifest) | born after A, files 0 → 3 | 0 / 3 | 0 |
| `keycloak-test-framework-infinispan-server` | Infinispan Server Support for Keycloak Test Framework (`test-framework/infinispan-server/pom.xml:32`) | quoted (manifest) | born after A, files 0 → 3 | 0 / 2 | 0 |
| `keycloak-test-framework-test-containers` | Test Containers Support for Keycloak Test Framework (`test-framework/test-containers/pom.xml:32`) | quoted (manifest) | born after A, files 0 → 3 | 10 / 1 | 0 |
| `theme-verifier-maven-plugin` | Keycloak Theme verifier (`misc/theme-verifier/pom.xml:33`) | quoted (manifest) | existed at A, files 3 → 3 | 0 / 0 | 0 |
| `keycloak-saml-adapter-api-public` | Keycloak SAML Client Adapter Public API (`adapters/saml/core-public/pom.xml:31`) | quoted (manifest) | existed at A, files 2 → 2 | 2 / 3 | 0 |
| `keycloak-dist-downloads` | Keycloak Release Downloads (`distribution/downloads/pom.xml:30`) | quoted (manifest) | existed at A, files 1 → 1 | 0 / 0 | 0 |
| `keycloak-jboss-adapter-core` | Common JBoss/Wildfly Core Classes (`adapters/spi/jboss-adapter-core/pom.xml:31`) | quoted (manifest) | existed at A, files 1 → 1 | 0 / 1 | 0 |
| `keycloak-test-framework-junit5-config` | Default test framework config for JUnit 5 (`test-framework/junit5-config/pom.xml:32`) | quoted (manifest) | born after A, files 0 → 1 | 0 / 1 | 0 |
| `keycloak-themes-vendor` | Vendored artifacts needed as shared theme resources such as NPM libraries (`js/themes-vendor/pom.xml:13`) | quoted (manifest) | existed at A, files 1 → 1 | 0 / 0 | 0 |

## Guardrails: lock in each fix

6 ready-to-merge rule(s) in the repo's own mechanism; index: `guardrails/guardrails.md`.

- **Breaks the declared dependencies: keycloak-scim-model -> keycloak-server-spi-private (transitive-only, 6 file(s))** (pom.xml): pom.xml: declare org.keycloak:keycloak-server-spi-private in scim/model/pom.xml — `guardrails/rule_divergence-78c40afd.xml`
- **ServiceProviderConfigResourceTypeProvider.java: breaks the declared dependencies** (pom.xml): pom.xml: declare org.keycloak:keycloak-server-spi in scim/model/pom.xml — `guardrails/file-2c774252.xml`
- **Attribute.java: breaks the declared dependencies, crossing, unstable interface** (pom.xml): pom.xml: declare org.keycloak:keycloak-common in scim/core/pom.xml — `guardrails/file-264d6e0e.xml`
- **ClientResourceTypeProvider.java: breaks the declared dependencies, hidden coupling** (pom.xml): pom.xml: declare org.keycloak:keycloak-model-jpa in rest/admin-v2/services/pom.xml — `guardrails/file-d322626b.xml`
- **KeycloakProcessor.java: breaks the declared dependencies** (pom.xml): pom.xml: declare org.keycloak:keycloak-server-spi in quarkus/deployment/pom.xml — `guardrails/file-d89f108a.xml`
- **DefaultSsfTransmitterProviderFactory.java: breaks the declared dependencies** (pom.xml): pom.xml: declare org.keycloak:keycloak-common in ssf/transmitter/pom.xml — `guardrails/file-06ce2cff.xml`

## Bug archaeology (SZZ, suspected)

- B-SZZ (blame -w at the fix's parent) + R-SZZ (most recent candidate) + PR-SZZ (squash title). suspected (plain SZZ is right about half the time on Java).
- 500 fix commits analysed (cap 500, most recent first; 688 found by title); 374 changed production Java/TS lines, 5221 lines blamed (86 skipped: merge, bulk/reformat or root commits).
- 805 candidate introducing commits (B-SZZ); 337 most-recent introducers (R-SZZ), 212 of them between A and B; 162 mapped to a PR (48%, PR-SZZ).
- Bugs stay extra evidence (DEC-002): SZZ never creates, removes or ranks a finding.
- PRs whose code later fixes changed most: #45316 (5 fixes) Operator logic for clients in admin api v2 (#45316); #6459 (3 fixes) KEYCLOAK-11745 Multi-factor authentication (#6459); #48901 (3 fixes) Add Shared Signals Framework Transmitter capability (#48901); #51910 (3 fixes) refactor: migrating more logic to the type provider (#51910); #7679 (2 fixes) KEYCLOAK-12137 OpenID Connect Client Initiated Backchannel Authenticat
- Top finding **AuthenticationManager.java: crossing, unstable interface**: 3 later fix(es) trace back to PR #30692 (2024-07-24) that introduced this code; 28 fix(es) since A changed lines first written in 66 PR(s)/commit(s) (SZZ, suspected).
- Top finding **KeycloakModelUtils.java: crossing, unstable interface**: 2 later fix(es) trace back to commit 111ba365 (2026-01-22) that introduced this code; 6 fix(es) since A changed lines first written in 9 PR(s)/commit(s) (SZZ, suspected).
- Top finding **Breaks the declared dependencies: keycloak-scim-model -> keycloak-serv**: 2 later fix(es) trace back to PR #46561 (2026-03-03) that introduced this code; 5 fix(es) since A changed lines first written in 6 PR(s)/commit(s) (SZZ, suspected).
- Top finding **AdminPermissionsSchema.java: crossing, unstable interface**: 1 later fix(es) trace back to PR #29037 (2024-05-02) that introduced this code; 8 fix(es) since A changed lines first written in 12 PR(s)/commit(s) (SZZ, suspected).
- Top finding **Unstable interface: UserConsentModel.java**: 2 later fix(es) trace back to commit 1d54f2ad (2020-02-11) that introduced this code; 8 fix(es) since A changed lines first written in 11 PR(s)/commit(s) (SZZ, suspected).
- LLM4SZZ re-rank: on; 10 fix(es) with 2+ candidates in the top findings; cost preview 10 calls, ~6425 in / ~1500 out tokens (claude-haiku-5-5 USD 0.001656, gpt-5-mini USD 0.004606, claude-sonnet-5-5 USD 0.02785). Prompts: `llm4szz_plan.json`. 16 answers passed the citation check, 0 rejected.

## Change risk per commit (JIT, Kamei et al. TSE 2013)

- Kamei et al. TSE 2013 change metrics, L2 logistic regression (numpy), SZZ labels; suspected: labels come from SZZ (about half right on Java); risk is a ranking aid, not a verdict.
- 3815 commits A..B; trained on the oldest 2670 (331 SZZ-blamed), tested on the 1145 after 2026-07-03 (41 blamed).
- Test AUC 0.712 (all features), 0.692 (files only), 0.675 (added lines only, LApredict baseline); train AUC 0.779. 0.5 = coin flip. Caveat: test commits near B had less time to be blamed by a later fix, so test labels are incomplete; and big commits have more lines a later fix can blame, so size predicts SZZ labels partly by construction.
- Strongest risk factors (standardised weights): la +0.67, nuc +0.52, ndev -0.26, entropy +0.25.
- Riskiest open PRs (files-only (nf, nd, ns, nuc, ndev, age): the gh cache has file lists, not line counts or authors): #55402 Centralize DPoP and mTLS access token binding veri (risk 0.917); #55586 Admin: Adding login auditing (risk 0.841); #55345 Support multiple resource parameters (risk 0.822); #55622 FGAP v2: allow delegated admins to access users wh (risk 0.816); #55350 Updating OIDCBasicResponseTypeCodeTest to the new  (risk 0.797)
- Riskiest of the latest commits: #55424 [OID4VP] Add Multi-Credential Support (#55424) (risk 0.835, top 1%); 1463de2d1d CVE-2026-133537 Fix PathMatcher suffix wildcard ig (risk 0.719, top 9%); 94ec569eb1 Validate authorization resource URI templates on e (risk 0.675, top 14%).

## PR X-ray (Java call graph)

- Not run: not installed.

## External tools (triangulation)

Skipped: precision fast (run with `--precision precise`; install with `scripts/install_tools.sh`).

## Security: known vulnerabilities in libraries (OSV.dev)

- **A:** 126 vulnerable of 1801 libraries (21 critical, 62 high, 39 moderate, 4 low); 75 ship to users.
- **B:** 69 vulnerable of 1624 libraries (11 critical, 32 high, 22 moderate, 4 low); 44 ship to users.
- **Change:** 42 new, 53 fixed, 46 upgraded but still vulnerable.

- **CRITICAL** `io.undertow:undertow-core@1.2.9.Final`: CVE-2019-10212, CVE-2025-12543, CVE-2019-3888 — Potential to access user credentials from the log files when debug logging enabled; EPSS 0.06. Fixed in 1.3.25.Final, 1.3.28, 1.3.31, 1.4.17. pulled in via org.infinispan.arquillian.container:infinispan-arquillian-impl@1.2.0.Beta3 -> org.wildfly.arquillian:wildfly-arquillian-common@1.0.2.Final -> org.wildfly.arquillian:wildfly-arquillian-testenricher-msc@1.0.2.Final -> org.wildfly.core:wildfly-server@1.0.1.Final; present before A; exposed 637 days. (`testsuite/integration-arquillian/pom.xml:177`)
- **CRITICAL** `io.undertow:undertow-core@2.2.0.Final`: CVE-2025-12543, CVE-2022-4492, CVE-2021-3859 — Undertow HTTP server core doesn't properly validate the Host header in incoming HTTP requests; EPSS 0.06. Fixed in 2.0.39.Final, 2.0.40, 2.0.40.Final, 2.2.10. pulled in via org.wildfly.arquillian:wildfly-arquillian-container-managed@3.0.1.Final -> org.wildfly.arquillian:wildfly-arquillian-common@3.0.1.Final -> org.wildfly.arquillian:wildfly-arquillian-testenricher-msc@3.0.1.Final -> org.wildfly.core:wildfly-server@13.0.0.Final; present before A; exposed 637 days. (`testsuite/integration-arquillian/pom.xml:182`)
- **CRITICAL** `io.undertow:undertow-core@2.2.3.Final`: CVE-2025-12543, CVE-2022-4492, CVE-2021-3859 — Undertow HTTP server core doesn't properly validate the Host header in incoming HTTP requests; EPSS 0.06. Fixed in 2.0.39.Final, 2.0.40, 2.0.40.Final, 2.2.10. pulled in via org.wildfly.security.elytron-web:undertow-server@1.9.0.Final; present before A; exposed 637 days. (`pom.xml:918`)
- **CRITICAL** `io.undertow:undertow-core@2.3.0.Final`: CVE-2025-12543, CVE-2022-4492, CVE-2024-4027 — Undertow HTTP server core doesn't properly validate the Host header in incoming HTTP requests; EPSS 0.06. Fixed in 2.2.24.Final, 2.2.30.Final, 2.2.31.Final, 2.2.32.Final. pulled in via io.undertow.jastow:jastow@2.2.5.Final -> io.undertow:undertow-servlet@2.3.0.Final; present before A; exposed 637 days. (`testsuite/integration-arquillian/util/pom.xml:56`)
- **CRITICAL** `io.undertow:undertow-core@2.3.3.Final`: CVE-2025-12543, CVE-2022-4492, CVE-2024-4027 — Undertow HTTP server core doesn't properly validate the Host header in incoming HTTP requests; EPSS 0.06. Fixed in 2.2.24.Final, 2.2.30.Final, 2.2.31.Final, 2.2.32.Final. pulled in via org.jboss.arquillian.container:undertow-embedded@1.0.0.Final -> org.jboss.arquillian.container:shrinkwrap-container-undertow@1.0.0.Final; present before A; exposed 637 days. (`testsuite/integration-arquillian/pom.xml:203`)
- **CRITICAL** `org.apache.mina:mina-core@2.2.3`: CVE-2024-52046, CVE-2026-41635, CVE-2026-42778 — Apache MINA Deserialization RCE Vulnerability; EPSS 0.06. Fixed in 2.0.27, 2.0.28, 2.0.29, 2.1.10. used by 1 file(s) in server/util (heuristic match); brought in by commit 531a84b1 (2026-08-04); exposed 115 days. (`pom.xml:710`)
- **CRITICAL** `org.jgroups:jgroups@3.5.0.Beta5`: CVE-2016-2141 — Improper Input Validation in JGroups; EPSS 0.05. Fixed in 3.2.16.Final, 3.6.10.Final. used by 8 file(s) in server/connections, server/jgroups, server/models, server/spi (heuristic match); present before A; exposed 637 days. (`testsuite/integration-arquillian/pom.xml:177`)
- **CRITICAL** `org.apache.sshd:sshd-common@2.4.0`: CVE-2022-45047, CVE-2024-41909, CVE-2023-35887 — Unsafe deserialization in Apache MINA SSHD; EPSS 0.04. Fixed in 2.12.0, 2.9.2, 2.9.3. pulled in via org.wildfly.arquillian:wildfly-arquillian-container-managed@3.0.1.Final -> org.wildfly.arquillian:wildfly-arquillian-common@3.0.1.Final -> org.wildfly.arquillian:wildfly-arquillian-testenricher-msc@3.0.1.Final -> org.wildfly.core:wildfly-server@13.0.0.Final; present before A; exposed 637 days. (`testsuite/integration-arquillian/pom.xml:182`)
- **CRITICAL** `org.apache.sshd:sshd-core@2.4.0`: CVE-2022-45047, CVE-2021-30129 — Unsafe deserialization in Apache MINA SSHD; EPSS 0.04. Fixed in 2.7.0, 2.9.2. pulled in via org.wildfly.arquillian:wildfly-arquillian-container-managed@3.0.1.Final -> org.wildfly.arquillian:wildfly-arquillian-common@3.0.1.Final -> org.wildfly.arquillian:wildfly-arquillian-testenricher-msc@3.0.1.Final -> org.wildfly.core:wildfly-server@13.0.0.Final; present before A; exposed 637 days. (`testsuite/integration-arquillian/pom.xml:182`)
- **CRITICAL** `org.infinispan:infinispan-core@7.0.0.Alpha4`: CVE-2019-10158, CVE-2017-15089, CVE-2016-0750 — Improper implementation of the session fixation protection in Infinispan; EPSS 0.03. Fixed in 11.0.6.Final, 14.0.25.Final, 15.0.0.Dev07, 8.2.12.Final. pulled in via org.infinispan.arquillian.container:infinispan-arquillian-impl@1.2.0.Beta3; present before A; exposed 637 days. (`testsuite/integration-arquillian/pom.xml:177`)

Fixed or changed since A: `commons-collections:commons-collections@3.2.1` (critical) upgraded by [PR #37712](https://github.com/keycloak/keycloak/pull/37712) (2025-03-03), after 3 days exposed; `log4j:log4j@1.2.17` (critical) removed by [PR #44845](https://github.com/keycloak/keycloak/pull/44845) (2025-12-11), after 286 days exposed; `org.bouncycastle:bc-fips@2.0.0` (critical) upgraded by commit a44758d4 (2025-09-29), after 48 days exposed; `org.freemarker:freemarker@2.3.32` (critical) upgraded by commit fe10b174 (2026-09-17), after 7 days exposed; `simple-git@3.27.0` (critical) upgraded by [PR #40338](https://github.com/keycloak/keycloak/pull/40338) (2025-06-10) before the advisory was public; `@remix-run/router@1.23.0` (high) removed by [PR #45148](https://github.com/keycloak/keycloak/pull/45148) (2026-01-05) before the advisory was public; `com.google.protobuf:protobuf-java@3.25.1` (high) upgraded by [PR #37712](https://github.com/keycloak/keycloak/pull/37712) (2025-03-03), after 3 days exposed; `com.googlecode.owasp-java-html-sanitizer:owasp-java-html-sanitizer@20240325.1` (high) upgraded by [PR #45201](https://github.com/keycloak/keycloak/pull/45201) (2026-01-07), after 43 days exposed

_Java: libraries pulled in by your direct ones come from deps.dev, resolved per library (approximate: your BOM/overrides are not applied)._
_25 of 69 vulnerable libraries are dev/build-only (tests, tooling): they do not ship to users (Pashchenko et al., ESEM 2018)._
_A known-vulnerable library is not automatically exploitable here; 'used by' shows where it is imported. KEV = exploited in the wild (CISA); EPSS = modelled chance of exploitation in 30 days (FIRST)._

- AI fix plans: on; 5 top finding(s); cost preview 5 calls, ~10645 in / ~3500 out tokens (claude-haiku-5-5 USD 0.003342, gpt-5-mini USD 0.009661, claude-sonnet-5-5 USD 0.05629). Prompts: `fix_plan_plan.json`. 0 ok, 0 partial, 0 rejected, 5 without answer.

## Gates that use the team's own behaviour

- **Team-fix prior** (threshold: >= 10 instances at A, < 5% fixed by B, >= 6 months; never against a team-rule witness): 288 finding(s) to Appeals: god_class 288 (team fixed 3 of 223 at A).
- **Deliberate trade-off** (PR text, code comment, commit message): 0 finding(s) became DECISION (deliberate).
- **User appeals** ("not useful"): 0 of 271 shown findings (0.0%; Google's Tricorder keeps this under 10%).

## What if: the fix and its effect, first 15 ranked findings (computed by the tool, not the LLM)

- #1 AuthenticationManager.java: crossing, unstable interface: put a stable interface in front of AuthenticationManager.java and point its 27 co-changing dependents (AuthenticationProcessor.java, CookieAuthenticator.java, RegistrationUserCreation.java and 5 more) at it -> co-changing dependents 27 -> 0 (bar 5): no longer an unstable interface; its 80 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#1 -> out).
- #2 KeycloakModelUtils.java: crossing, unstable interface: put a stable interface in front of KeycloakModelUtils.java and point its 17 co-changing dependents (GroupLDAPStorageMapper.java, JpaRealmProvider.java, JpaOrganizationProvider.java and 5 more) at it -> co-changing dependents 17 -> 0 (bar 5): no longer an unstable interface; its 228 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#2 -> out).
- #3 Breaks the declared dependencies: keycloak-scim-model -> keycloak-server-spi-private (transitive-only, 6 file(s)): declare keycloak-server-spi-private in scim/model/pom.xml of keycloak-scim-model, or remove the 15 import(s) in its 6 file(s) -> rule clean: keycloak-scim-model declares every module it imports (0 divergences keycloak-scim-model -> keycloak-server-spi-private); it leaves the ranking (#3 -> out).
- #4 AdminPermissionsSchema.java: crossing, unstable interface: put a stable interface in front of AdminPermissionsSchema.java and point its 15 co-changing dependents (JpaRealmProvider.java, MigrateTo26_6_2.java, UserStorageManager.java and 5 more) at it -> co-changing dependents 15 -> 0 (bar 5): no longer an unstable interface; its 80 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#4 -> out).
- #5 Unstable interface: UserConsentModel.java: put a stable interface in front of UserConsentModel.java and point its 13 co-changing dependents (UserCacheSession.java, CachedUserConsent.java, JpaUserProvider.java and 5 more) at it -> co-changing dependents 13 -> 0 (bar 5): no longer an unstable interface; its 20 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#5 -> out).
- #6 Unstable interface: UserVerifiableCredentialModel.java: put a stable interface in front of UserVerifiableCredentialModel.java and point its 7 co-changing dependents (UserCacheSession.java, JpaUserProvider.java, UserStorageManager.java and 4 more) at it -> co-changing dependents 7 -> 0 (bar 5): no longer an unstable interface; its 13 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#6 -> out).
- #7 TokenManager.java: crossing, unstable interface: put a stable interface in front of TokenManager.java and point its 25 co-changing dependents (KeycloakIdentity.java, OrganizationScope.java, OID4VCIRefreshTokenProvider.java and 5 more) at it -> co-changing dependents 25 -> 0 (bar 5): no longer an unstable interface; its 62 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#7 -> out).
- #8 Unstable interface: AccessToken.java: put a stable interface in front of AccessToken.java and point its 5 co-changing dependents (OID4VCIssuerEndpoint.java, TokenManager.java, OAuth2GrantTypeBase.java and 2 more) at it -> co-changing dependents 5 -> 0 (bar 5): no longer an unstable interface; its 89 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#8 -> out).
- #9 Unstable interface: IssuedVerifiableCredentialModel.java: put a stable interface in front of IssuedVerifiableCredentialModel.java and point its 6 co-changing dependents (UserCacheSession.java, JpaUserProvider.java, UserStorageManager.java and 3 more) at it -> co-changing dependents 6 -> 0 (bar 5): no longer an unstable interface; its 12 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#9 -> out).
- #10 Breaks the declared dependencies: keycloak-server-spi-private -> keycloak-common (transitive-only, 62 file(s)): declare keycloak-common in server-spi-private/pom.xml of keycloak-server-spi-private, or remove the 80 import(s) in its 62 file(s) -> rule clean: keycloak-server-spi-private declares every module it imports (0 divergences keycloak-server-spi-private -> keycloak-common); it leaves the ranking (#10 -> out).
- #11 Unstable interface: RealmModel.java: put a stable interface in front of RealmModel.java and point its 6 co-changing dependents (RealmAdapter.java, CachedRealm.java, RealmAdapter.java and 3 more) at it -> co-changing dependents 6 -> 0 (bar 5): no longer an unstable interface; its 987 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#11 -> out).
- #12 ServiceProviderConfigResourceTypeProvider.java: breaks the declared dependencies: declare keycloak-common in scim/model/pom.xml of keycloak-scim-model, or remove the 6 import(s) in its 6 file(s) -> rule clean: keycloak-scim-model declares every module it imports (0 divergences keycloak-scim-model -> keycloak-common); the card keeps rule_divergence and moves from #12 to #46.
- #13 Attribute.java: breaks the declared dependencies, crossing, unstable interface: put a stable interface in front of Attribute.java and point its 16 co-changing dependents (BaseClientModelSchema.java, OIDCClientModelSchema.java, SAMLClientModelSchema.java and 5 more) at it -> co-changing dependents 16 -> 0 (bar 5): no longer an unstable interface; its 19 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; the card keeps rule_divergence and moves from #13 to #8.
- #14 ClientResourceTypeProvider.java: breaks the declared dependencies, hidden coupling: declare keycloak-model-jpa in rest/admin-v2/services/pom.xml of keycloak-admin-v2-services, or remove the 4 import(s) in its 1 file(s) -> rule clean: keycloak-admin-v2-services declares every module it imports (0 divergences keycloak-admin-v2-services -> keycloak-model-jpa); the card keeps modularity_violation and moves from #14 to #112.
- #15 RealmRepresentation.java: hidden coupling, unstable interface: make the coupling explicit: add an interface or an import between RealmRepresentation.java (server/representations) and WebAuthnConstants.java (services/src/main/java/org/keycloak), or move the shared logic into one module -> the 3 co-changes get a visible dependency: no longer hidden coupling; the card keeps modularity_violation, unstable_interface and moves from #15 to #14.

## Decisions between A and B (drift is not automatically bad)

- **javax.* -> jakarta.***: finishing — old 3 -> 3 uses, new 846 -> 1209 → finish it
- **JUnit 4 -> JUnit 5**: finishing — old 1 -> 1 uses, new 11 -> 40 → finish it
- **Boundaries locked:** none for this repo (the repo has no module-access tests (ArchUnit-style) at A or B; its dependency rules live in the maven build files, see below).
- **Modules:** 13 new declared modules, 2 extracted from existing ones (lineage, not drift).
- **Decision needed:** Ungoverned growth: 4 existing modules newly depend on jose.
- **Decision needed:** Ungoverned growth: 4 existing modules newly depend on authentication.
- **Decision needed:** Ungoverned growth: 6 existing modules newly depend on util.
- **Decision needed:** Ungoverned growth: 4 existing modules newly depend on authorization.
- **Decision needed:** Ungoverned growth: 7 existing modules newly depend on services.
- **Decision needed:** Ungoverned growth: 4 existing modules newly depend on representations.
- **Decision needed:** Ungoverned growth: 7 existing modules newly depend on config.
- **Decision needed:** New, ungoverned integration surface: expiration is used by 4 modules.
- **Decision needed:** Ungoverned growth: 4 existing modules newly depend on http.
- **Decision needed:** Ungoverned growth: 6 existing modules newly depend on connections.
- **Decision needed:** Ungoverned growth: 5 existing modules newly depend on json.
- **Decision needed:** Ungoverned growth: 4 existing modules newly depend on email.
- **Decision needed:** Ungoverned growth: 4 existing modules newly depend on crypto.
- **Decision needed:** New, ungoverned integration surface: cache is used by 7 modules.
- **Decision needed:** Ungoverned growth: 7 existing modules newly depend on utils.
- **Self-admitted debt (TODO/FIXME/HACK):** 175 -> 246 comments.
- **Written rules in docs:** 18 rule-like sentences, 1 name an enforcement mechanism.

## Bonus: the declared-dependency rule applied to March 2025

Rule source: maven manifests, declared in build files, not enforced by a check. Import lines breaking the declared dependencies: **615 at A → 1117 at B**; baseline of frozen known issues 0 → 0.

| Rule | Import lines A → B | Module pairs A → B | Pairs frozen in the team's baseline at B |
|---|---|---|---|
| transitive-only | 615 → 1117 | 49 → 106 | 0 |


## Said vs. Did: what PRs said about structure vs what the graph shows

> LLM on: claims proposed by the LLM (1 answer + verbatim check), checked by git

- **Funnel:** 243 new module dependencies → 15 relocated (moved code or module extraction) → 48 with impact (new direct 2-cycle or rule break) → 164 PRs read (patterns; 6 by the LLM, $0.00138) → top 3.
- **Claims:** 1 found · 0 checkable · 0 hold · 0 contradicted · 0 reversed later · 0 trivially true (never violated) · 1 not checkable.
- **Provenance:** 230/243 new dependencies have a birth commit (94.7%); replayed counts equal B for 889/889 pairs (100.0%, needs ≥ 99%).
- **PR text:** PR text: 164 fetched in 6 GraphQL calls (1.6 s), 0 cached.

### 1. NEW 2-CYCLE: server/spi → server/connections ([PR #38570](https://github.com/keycloak/keycloak/pull/38570))

- **Measured:** 42 import lines server/spi → server/connections at B; none at A.
- **At merge** (`636fffe0`): `model/infinispan/src/main/java/org/keycloak/spi/infinispan/impl/remote/DefaultCacheRemoteConfigProviderFactory.java:54`
- **At B** (`94ec569e`): `model/infinispan/src/main/java/org/keycloak/spi/infinispan/impl/remote/DefaultCacheRemoteConfigProviderFactory.java:53` `import static org.keycloak.connections.infinispan.InfinispanConnectionProvider.CLUSTERED_CACHE_NAMES;`
- **Introduced or moved by** [PR #38570](https://github.com/keycloak/keycloak/pull/38570) (2025-04-16, moved code)
- **Documentation:** RELOCATED · **Impact:** NEW 2-CYCLE
- **Action:** Remove the dependency (42 import lines) to undo the new 2-cycle, or make it a rule if it is meant to stay.

### 2. NEW 2-CYCLE · GROWTH: server/cache → server/models ([PR #42610](https://github.com/keycloak/keycloak/pull/42610))

- **Measured:** 19 import lines server/cache → server/models at B; none at A.
- **At merge** (`f9ee040e`): `server-spi-private/src/main/java/org/keycloak/cache/AlternativeLookupProvider.java:3`
- **At B** (`94ec569e`): `server-spi-private/src/main/java/org/keycloak/cache/AlternativeLookupProvider.java:5` `import org.keycloak.models.ClientModel;`
- **Introduced or moved by** [PR #42610](https://github.com/keycloak/keycloak/pull/42610) (2025-09-17, new import); expanded by #43798, #44950
- **Documentation:** UNDOCUMENTED · **Impact:** NEW 2-CYCLE, GROWTH
- **Action:** Remove the dependency (19 import lines) to undo the new 2-cycle, or make it a rule if it is meant to stay.

### 3. NEW 2-CYCLE · GROWTH: server/broker → server/authentication ([PR #38952](https://github.com/keycloak/keycloak/pull/38952))

- **Measured:** 18 import lines server/broker → server/authentication at B; none at A.
- **At merge** (`025b2ba4`): `services/src/main/java/org/keycloak/broker/provider/IdpLinkAction.java:28`
- **At B** (`94ec569e`): `services/src/main/java/org/keycloak/broker/provider/IdpLinkAction.java:28` `import org.keycloak.authentication.InitiatedActionSupport;`
- **Introduced or moved by** [PR #38952](https://github.com/keycloak/keycloak/pull/38952) (2025-04-17, new import); expanded by #42472, #43967, #44325, #50430
- **Documentation:** UNDOCUMENTED · **Impact:** NEW 2-CYCLE, GROWTH
- **Action:** Remove the dependency (18 import lines) to undo the new 2-cycle, or make it a rule if it is meant to stay.


## Before / after bars (each with its own denominator, no composite score)

- Module rules: none for this repo (no module-access tests at A or B)
- Largest service-level tangle: none for this repo (no group of modules depends on each other in a cycle via services or repositories, at A or B)
- Change locality: 1.656 -> 1.633 modules per feature commit
- AI-marked commits: see 'Bonus: AI-generated risk (lower bound)'

## Change A -> B

738 -> 958 module dependency pairs: 15 explained by extraction, 127 involve new modules, 101 new between old modules; 23 removed.

## Appeals (rejected candidates and why)

- Crossing: LightweightUserAdapter.java — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: DeviceGrantType.java — shared data type (entity / DTO / constants / model): co-change with users is expected
- Hidden coupling: StoreFactoryCacheSession.java <-> PolicyEntity.java — contract and implementation of one feature ('authorization') change together by design: co-change is expected, not hidden coupling
- Breaks the declared dependencies: keycloak-kerberos-federation -> keycloak-common (transitive-only, 7 file(s)) — all 5 import changes behind it are MOVES (e.g. PR #43432), not new dependencies
- Breaks the declared dependencies: keycloak-test-framework-builders -> keycloak-server-spi (transitive-only, 1 file(s)) — no change since A: nothing is being paid on it right now
- Breaks the declared dependencies: keycloak-test-framework-email-server -> keycloak-test-framework-builders (transitive-only, 1 file(s)) — no change since A: nothing is being paid on it right now
- Breaks the declared dependencies: keycloak-test-framework-conformance-runner -> keycloak-core (transitive-only, 1 file(s)) — no change since A: nothing is being paid on it right now
- Breaks the declared dependencies: keycloak-test-framework-ui -> keycloak-common (transitive-only, 1 file(s)) — all 1 import changes behind it are MOVES (e.g. PR #49772), not new dependencies
- Breaks the declared dependencies: keycloak-ipatuura-federation -> keycloak-model-storage (transitive-only, 2 file(s)) — all 4 import changes behind it are MOVES (e.g. PR #43432), not new dependencies
- Breaks the declared dependencies: keycloak-scim-client -> keycloak-core (transitive-only, 1 file(s)) — no change since A: nothing is being paid on it right now
- Breaks the declared dependencies: keycloak-test-framework-builders -> keycloak-server-spi-private (transitive-only, 1 file(s)) — no change since A: nothing is being paid on it right now
- Breaks the declared dependencies: keycloak-crypto-default -> keycloak-common (transitive-only, 9 file(s)) — all 15 import changes behind it are MOVES (e.g. PR #43432), not new dependencies
- Breaks the declared dependencies: keycloak-test-framework-conformance-runner -> keycloak-test-framework-core (transitive-only, 3 file(s)) — all 2 import changes behind it are MOVES (e.g. PR #52271), not new dependencies
- Breaks the declared dependencies: keycloak-ssf-services -> keycloak-common (transitive-only, 2 file(s)) — no change since A: nothing is being paid on it right now
- Breaks the declared dependencies: keycloak-test-framework-ui -> keycloak-services (transitive-only, 1 file(s)) — all 1 import changes behind it are MOVES (e.g. PR #49772), not new dependencies
- Breaks the declared dependencies: keycloak-rest-admin-ui-ext -> keycloak-model-storage (transitive-only, 1 file(s)) — no change since A: nothing is being paid on it right now
- Breaks the declared dependencies: keycloak-saml-wildfly-elytron-adapter -> keycloak-saml-core-public (transitive-only, 1 file(s)) — no change since A: nothing is being paid on it right now
- Breaks the declared dependencies: keycloak-util-embedded-ldap -> keycloak-common (transitive-only, 1 file(s)) — all 6 import changes behind it are MOVES (e.g. PR #43432), not new dependencies
- Breaks the declared dependencies: keycloak-ipatuura-federation -> keycloak-common (transitive-only, 2 file(s)) — all 1 import changes behind it are MOVES (e.g. PR #43432), not new dependencies
- Breaks the declared dependencies: keycloak-client-registration-api -> keycloak-common (transitive-only, 1 file(s)) — no change since A: nothing is being paid on it right now
- Unstable interface: ResourceType.java — shared data type (entity / DTO / constants / model): co-change with users is expected
- Unstable interface: OAuth2Constants.java — shared data type (entity / DTO / constants / model): co-change with users is expected
- Unstable interface: WorkflowConstants.java — shared data type (entity / DTO / constants / model): co-change with users is expected
- Unstable interface: Constants.java — shared data type (entity / DTO / constants / model): co-change with users is expected
- Unstable interface: OID4VCConstants.java — shared data type (entity / DTO / constants / model): co-change with users is expected
- Unstable interface: Constants.java — shared data type (entity / DTO / constants / model): co-change with users is expected
- God class: LDAPIdentityStore.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: RealmAdminResource.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: LDAPStorageProvider.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: DefaultKeycloakSession.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: RedirectUtils.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: OID4VCLoginProtocolFactory.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: GroupAdapter.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: AuthorizationProvider.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: DefaultSsfTransmitterProviderFactory.java — only 1 witness (needs 2 of 3: team, science, history)
- God class: NewClientPolicy.tsx — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: GroupUtils.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: UsersResource.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: Organizations.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: InfinispanIdentityProviderStorageProvider.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: StaxParserUtil.java — no change since A: nothing is being paid on it right now
- God class: ClientResource.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: JPAPolicyStore.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: ClientScopeAdapter.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: LDAPStorageProviderFactory.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: ThemeColors.tsx — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: CertificateValidator.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: EntityDescriptorDescriptionConverter.java — only 1 witness (needs 2 of 3: team, science, history)
- God class: StoreFactoryCacheSession.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: SsfAdminResource.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: LiquibaseJpaUpdaterProvider.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: SAMLRequestWriter.java — only 1 witness (needs 2 of 3: team, science, history)
- God class: FreeMarkerEmailTemplateProvider.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: AttestationValidatorUtil.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: LDAPOperationManager.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: AuthenticationManagementResource.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: SdJwtVerificationContext.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: OID4VCIssuerEndpoint.java — team-fix prior: the team fixed 3 of 223 god_class instances present at A (1%) by B in 21 months while their files stayed (threshold: >= 10 at A and < 5% fixed): the team accepts this kind (Kim & Ernst FSE 2007)
- God class: StaxUtil.java — no change since A: nothing is being paid on it right now
- God class: KeycloakSubsystemParser.java — no change since A: nothing is being paid on it right now
- … 324 more in judge.json

## Bonus: AI-generated risk (lower bound)

**Verdict:** 242 of 5365 commits after A are AI-marked (4.5%; 95 of them Copilot Autofix). 2 of the top 5 findings are in files that AI-marked commits changed after A (file level, not line level). AI-touched production source files vs other files of the same size, churn and age: findings born or worsened 1.12x the expected rate (95% CI 0.83–1.54, no clear difference); rework fixes within 90 days 1.08x the expected rate (95% CI 0.69–1.62, no clear difference). Lower bound, signal not proof.

- AI-marked commits: 1 from 2024-02-01 up to A (12 full months before A's month, plus A's month up to A), 242 after A (95 Copilot Autofix); bots 520, unknown automation 0.
- Production source files changed after A: 387 AI-touched, 3125 other (387 / 2951 in comparable size x churn x age strata); 56 bulk commits left out.
- AI-instruction files: `.github/copilot-instructions.md` 2026-07-14 (#50090), `.claude/skills` 2026-09-18, `AGENTS.md` 2026-09-25, `CLAUDE.md` 2026-11-19

| Outcome | AI-touched per kLOC | expected per kLOC | other per kLOC | adjusted lift | 95% CI | events AI / other | files AI / other | strata | note |
|---|---|---|---|---|---|---|---|---|---|
| Judge findings born or worsened since A (primary file), per kLOC | 0.808 | 0.723 | 0.546 | 1.116 | 0.827-1.537 | 98 / 238 | 387 / 2951 | 66 |  |
| Fix commits within 90 days after the defining change, per kLOC | 0.574 | 0.53 | 0.504 | 1.083 | 0.693-1.617 | 34 / 180 | 171 / 2202 | 56 | 522 files censored |

Caveats:
- Lower bound (unmarked AI use is invisible): 'other' files can contain AI-written code.
- Signal, not proof: an association after size, churn and age control, not a causal effect.
- AI may be used on newer or different features (new modules, other kinds of work); feature type is not controlled.
- A module about AI features is not the same as code written by AI.
- Copilot Autofix security commits (95) count as AI-marked and are also reported apart.
- Unknown automation (none; 0 commits) is counted in neither group; 0 of its commits carry AI co-author trailers and are not counted as AI-marked.
- Bulk commits (> 60 files: renames, formatting, lint fixes) are left out of exposure, churn and rework for every class: 56 after A, 1 of them AI-marked. Monthly shares still include them.
- Rework starts at each file's first AI-marked change (AI-touched) or first change (other); files whose 90-day window does not fit before B are left out.
- Findings count once, on their primary file; only production source files (code the judge parses) are compared.
- The fix label is a keyword in the commit subject (fix, bug, hotfix, regression), not an issue-tracker label.

### Fair comparison: same developer (twins)

**Insufficient data.** In keycloak, raw counts (all AI-marked vs all unmarked commits after A): fix follow-ups +11.2 pts, rework +1.5 pts. Compared with the same developer's similar unmarked commits (25 twin pairs, 13 developers): rework +3.7 pts (95% CI −5.6 pts to +11.8 pts, grouped by developer). Insufficient data: 25 twin pairs (needs at least 100); smallest detectable gap 12.4 pts (needs at most 10). Signal, not proof: unmarked AI use among the twins would hide a difference.

- No agreement check: the same-developer comparison has too little data here.
- Match rate: 45 of 138 eligible AI-marked commits (33%); 25 pairs with a full 30-day window, 13 developers; top 5 developers hold 68% of pairs.

| Outcome | naive: AI-marked vs unmarked [95% CI] | twins: AI-marked vs twin [95% CI, by developer] | twins, not grouped [95% CI] | pairs / developers |
|---|---|---|---|---|
| Rework of added lines within 30 days (primary) | +1.5 pts [−3.0 to +6.7] | +3.7 pts [−5.6 to +11.8] | +3.7 pts [−4.5 to +14.6] | 25 / 13 |
| Fix follow-up within 30 days (secondary) | +11.2 pts [+1.1 to +21.3] | −12.0 pts [−33.3 to +18.8] | −12.0 pts [−36.0 to +12.0] | 25 / 13 |
| Tests changed alongside (secondary) | +3.0 pts [−6.3 to +12.0] | +8.0 pts [−12.9 to +38.9] | +8.0 pts [−12.0 to +28.0] | 25 / 13 |
| Added source lines (secondary) | -43 lines [-90, +7] | -26 lines [-83, +41] | -26 lines [-70, +24] | 25 / 13 |

Sensitivity (rework, grouped by developer):
- Only months where under 10% of commits are AI-marked (less hidden AI among twins): −7.7 pts [−14.6 to −0.1], 9 pairs, 5 developers; too few pairs to read
- Top 5 developers (by pairs) left out: +7.8 pts [−0.5 to +20.4], 8 pairs, 8 developers; too few pairs to read
- Loose twins: same developer within 180 days, any area and size (seeded sample of up to 500 pairs): +9.8 pts [+1.0 to +13.2], 86 pairs, 19 developers

Caveats:
- Marked vs unmarked, not proof of who wrote the code: only commits that say so (AI co-author trailers, 'Generated with' lines, AI author names) count as AI-marked. Markers undercount AI use, so some twins are probably AI-assisted too; that pulls the gap towards 0.
- Matched 45 of 138 eligible AI-marked commits (33%); unmatched commits (often big or in areas the developer rarely works in without AI) are not compared.
- Matching holds developer, area and size fixed; commit type and other unmeasured differences remain (the balance table shows the feat/fix shares of both groups).
- In neither group: Copilot Autofix (59), bots and automation such as n8n-cat-bot (521), and commits authored by an AI tool (9).
- Counts here are first-parent commits of B (a merged pull request counts once) with the pre-registered markers; the file-level comparison above counts every non-merge commit with its own markers, so its AI-marked count differs.
- Fix follow-ups and tests changed alongside are secondary outcomes: when most commits of both groups have them (marked saturated) they can hardly differ.
- The naive rework row compares seeded samples of 300 commits per group (git blame is slow), so it moves by a few points when the groups change; the twin rows use every pair.
- Pre-registered: groups, outcomes, matching rule, seeds and decision rule were frozen in git before the out-of-sample run on Artemis; n8n was the development run.
- Differences from the pre-registered script: areas are the nearest package folder in the commit's own tree + language (the script hand-wrote areas for n8n, Keycloak and Artemis); an exploratory gate, added after the pre-registration: fewer than 10 developers in the pairs means insufficient data; A and the history start come from A's commit (the UTC midnight after it; history from the first of the month 7 months earlier) where the script hard-coded 2025-03-01 and 2024-08-01, the same days for --a 2025-03-01; history is read from 00:00 UTC that day while the script's --since=2024-08-01 is read by git at the time of day of the run, so the number of commits read can differ by a few (no pair changes); distinct twins count only pairs with a full 30-day window; additions the script did not have (sensitivity lines, loose-tier rework sample, balance table, example pairs, agreement line); the script's top-file and title-prefix printouts are left out. Run with the script's rules (judge/ai_twin_rules.build_frozen_rules, scripts/ai_twin_check_dev_run.py), this code reproduces its n8n and Artemis numbers exactly.

### Heating up since A (2025-02-28)

Production source files; left out: 5 translation files, 0 tool config files, 0 re-export-only files. Months before A: 12.93, after A: 20.94.

**Old files heating up (existed at A)**

- `services/src/main/java/org/keycloak/protocol/oid4vc/issuance/OID4VCIssuerEndpoint.java`: 1.0 -> 4.5 changes/month · 7% of added lines reworked in 30 d (12 changes sampled) · 90 of 94 changes touched tests · 4% AI-marked · busiest developer 22% -> Start with judge finding #18 on this file: its card says what to change (and offers a guardrail when one fits).
- `services/src/main/java/org/keycloak/broker/oidc/OIDCIdentityProvider.java`: 0.5 -> 2.1 changes/month · 12% of added lines reworked in 30 d (12 changes sampled) · 39 of 44 changes touched tests · 2% AI-marked · busiest developer 25% -> Watch: changes per month rose, no other warning sign here.
- `test-framework/builders/src/main/java/org/keycloak/testframework/realm/RealmBuilder.java`: 0.9 -> 2.3 changes/month · 0% of added lines reworked in 30 d (12 changes sampled) · 48 of 48 changes touched tests · 4% AI-marked · busiest developer 19% -> Watch: changes per month rose, no other warning sign here.
- `quarkus/runtime/src/main/java/org/keycloak/quarkus/runtime/configuration/mappers/DatabasePropertyMappers.java`: 0.5 -> 1.7 changes/month · 24% of added lines reworked in 30 d (12 changes sampled) · 33 of 35 changes touched tests · 0% AI-marked · busiest developer 31% -> Watch: changes per month rose, no other warning sign here.
- `services/src/main/java/org/keycloak/broker/oidc/AbstractOAuth2IdentityProvider.java`: 0.3 -> 1.5 changes/month · 3% of added lines reworked in 30 d (12 changes sampled) · 21 of 31 changes touched tests · 6% AI-marked · busiest developer 13% -> Watch: changes per month rose, no other warning sign here.
- `quarkus/config-api/src/main/java/org/keycloak/config/DatabaseOptions.java`: 0.1 -> 1.1 changes/month · 21% of added lines reworked in 30 d (12 changes sampled) · 24 of 24 changes touched tests · 0% AI-marked · busiest developer 33% -> Watch: changes per month rose, no other warning sign here.
- `model/jpa/src/main/java/org/keycloak/models/jpa/JpaUserProvider.java`: 0.7 -> 1.5 changes/month · 32% of added lines reworked in 30 d (12 changes sampled) · 27 of 32 changes touched tests · 6% AI-marked · busiest developer 19% -> Review before more changes: 32% of the sampled added lines were reworked within 30 days.
- `js/apps/admin-ui/src/client-scopes/details/ScopeForm.tsx`: 0.4 -> 1.2 changes/month · 0% of added lines reworked in 30 d (12 changes sampled) · 24 of 25 changes touched tests · 4% AI-marked · busiest developer 32% -> Watch: changes per month rose, no other warning sign here.
- `services/src/main/java/org/keycloak/protocol/oid4vc/OID4VCLoginProtocolFactory.java`: 0.3 -> 1.1 changes/month · 5% of added lines reworked in 30 d (12 changes sampled) · 22 of 23 changes touched tests · 13% AI-marked · busiest developer 35% -> Start with judge finding #77 on this file: its card says what to change (and offers a guardrail when one fits).
- `services/src/main/java/org/keycloak/services/resources/admin/ClientResource.java`: 0.7 -> 1.5 changes/month · 0% of added lines reworked in 30 d (12 changes sampled) · 28 of 31 changes touched tests · 3% AI-marked · busiest developer 13% -> Watch: changes per month rose, no other warning sign here.

**New since A (fastest-changing)**

- `ssf/transmitter/src/main/java/org/keycloak/ssf/transmitter/subject/PurgedUserSnapshot.java`: 7.5 changes/month since its first change · 33% of added lines reworked in 30 d (12 changes sampled) · 10 of 16 changes touched tests · 94% AI-marked · busiest developer 94% -> Start with judge finding #34 on this file: its card says what to change (and offers a guardrail when one fits).
- `scim/model/src/main/java/org/keycloak/scim/model/user/UserResourceTypeProvider.java`: 3.7 changes/month since its first change · 24% of added lines reworked in 30 d (12 changes sampled) · 30 of 33 changes touched tests · 0% AI-marked · busiest developer 48% -> Start with judge finding #33 on this file: its card says what to change (and offers a guardrail when one fits).
- `scim/model/src/main/java/org/keycloak/scim/model/group/GroupResourceTypeProvider.java`: 3.2 changes/month since its first change · 14% of added lines reworked in 30 d (12 changes sampled) · 25 of 29 changes touched tests · 0% AI-marked · busiest developer 45% -> Start with judge finding #158 on this file: its card says what to change (and offers a guardrail when one fits).
- `ssf/transmitter/src/main/java/org/keycloak/ssf/transmitter/event/SecurityEventTokenMapper.java`: 3.1 changes/month since its first change · 5% of added lines reworked in 30 d (12 changes sampled) · 13 of 18 changes touched tests · 61% AI-marked · busiest developer 67% -> Share knowledge: one developer made 67% of the changes since A.
- `scim/model/src/main/java/org/keycloak/scim/model/group/GroupCoreModelSchema.java`: 2.1 changes/month since its first change · 4% of added lines reworked in 30 d (12 changes sampled) · 19 of 19 changes touched tests · 5% AI-marked · busiest developer 53% -> Start with judge finding #3 on this file: its card says what to change (and offers a guardrail when one fits).

## Token usage (this analysis)

- Status: on; model gpt-6-luna; calls 44 (+0 cache hits, 7 errors); tokens in 34601, out 17950; cost USD 0.014743; budget USD 2.0. LLM only on the top findings (flagged hotspots), never the whole repo.
- Cost preview (no calls): 15 calls, ~10212 in / ~2250 out tokens; claude-haiku-5-5 USD 0.002553, gpt-5-mini USD 0.007053, claude-sonnet-5-5 USD 0.042924 (input = ceil(chars / 4); output = 150 per call). Prompts: `llm_plan.json`.
- Citations: 2281/2365 cited file:line ranges verified at B (84 dropped).
- Line-1 citations (usually a file header): top 20 findings 0/136 (crossing 0, modularity_violation 0, rule_divergence 0, unstable_interface 0); all findings and appeals 0/2281.

## Robustness

- Result hash `e33133f299ec42c4`; seeds fixed (SMAA 7, bootstrap 11); input order invariant: True.
- Drop one ranking criterion, and this many of today's top 10 stay in the top 10: without independent sources 2 of 10, without change cost 0 of 10, without trend 1 of 10, without blast radius 3 of 10, without effort 3 of 10 (rank-biased overlap, 1 = same order: witnesses 0.0882, interest 0.0, trend 0.0387, blast 0.2417, neg_effort 0.1941).
