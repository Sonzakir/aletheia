# Quality report: keycloak

Commit `94ec569eb1fb` · 9894 source files · 1452928 LOC · 85550 functions · 71 modules (adaptive) · 1846 commits analysed

Import resolution: 67484 internal, 50828 external/unresolved.

## Scores: overall 61 — provisional (team decision pending)

Fixed 0–100 formulas; whether to show a composite score at all is open (conflict C6).

`mean of non-None dimension scores`

- **maintainability**: 80 — `100*exp(-density/3.0); density = sum severity(complex_function, large_file) / production kLOC` (20 findings)
- **modularity**: 26 — `100*exp(-(cycle_share/0.5 + hub_density/0.25)); cycle_share = modules in a module-level cycle / #modules; hub_density = sum severity(unstable hub_file) / production kLOC` (20 findings)
- **change_risk**: 77 — `100*exp(-density/0.5); density = sum severity(hotspot_file, hidden_coupling) / production kLOC` (20 findings)
- **security**: not measured — `not measured (no semgrep/osv-scanner run)` (0 findings)

## Fix first

_Fix first lists the judge's top 5 in its DEC-003 rank order (Pareto tiers, then how often a finding lands in the top 5 over random criterion weightings; weight-free, no score), and without a judge run the first open rule violation, then the best-ranked production issue of each other kind by score = severity × change weight × role weight._

- AuthenticationManager.java: crossing, unstable interface — rank 11 of 755, judge #1 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 42 of 100 weightings; weight-free, no score); effort basis: 11 files to touch — effort: L — services/src/main/java/org/keycloak/services/managers/AuthenticationManager.java:414
- KeycloakModelUtils.java: crossing, unstable interface — rank 12 of 755, judge #2 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 42 of 100 weightings; weight-free, no score); effort basis: 11 files to touch — effort: L — server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java:451
- Breaks the declared dependencies: keycloak-scim-model -> keycloak-server-spi-private (transitive-only, 6 file(s)) — rank 13 of 755, judge #3 of 5 (FIX, 3/3 witnesses, top 5 in 40 of 100 weightings; weight-free, no score); effort basis: 6 files to touch — effort: M — scim/model/src/main/java/org/keycloak/scim/model/group/GroupCoreModelSchema.java:14
- AdminPermissionsSchema.java: crossing, unstable interface — rank 14 of 755, judge #4 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 40 of 100 weightings; weight-free, no score); effort basis: 11 files to touch — effort: L — server-spi-private/src/main/java/org/keycloak/authorization/fgap/AdminPermissionsSchema.java:500
- Unstable interface: UserConsentModel.java — rank 15 of 755, judge #5 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 37 of 100 weightings; weight-free, no score); effort basis: 11 files to touch — effort: L — server-spi/src/main/java/org/keycloak/models/UserConsentModel.java:79

## Top 25 findings (analysis order)

### 1. Quick win 1: stop server-spi-private importing truststore; 1 import(s) to change frees 6 module(s) from the 32-module cycle
`quick_win` · score 6.9867 · severity 7.6147 · modules: server-spi-private

Facts: step=1, direction=out, module=server-spi-private, effort_imports=1, modules_freed=6, tangle_before=32, tangle_after=26, edges=[{'src': 'server-spi-private', 'dst': 'services/src/main/java/org/keycloak/truststore', 'imports': 1}]

Why ranked here: score 6.99 = severity 7.61 [(1+log2(1+6 freed)) x (1+1/sqrt(1 imports))] x change 0.92 (commits p84) x prod 1.0
- [server-spi-private/src/main/java/org/keycloak/truststore/TruststoreProvider.java:37-37](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/server-spi-private/src/main/java/org/keycloak/truststore/TruststoreProvider.java#L37-L37) step 1: cut server-spi-private->truststore (1 imports): imports services/src/main/java/org/keycloak/truststore/SSLSocketFactory.java

### 2. Cycle across 32 modules (6402 imports); cut encoding->services (1 imports) first; 56 cuts (833 imports) make it acyclic, most from services (246)
`cycle` · score 5.8972 · severity 6.0 · modules: services/src/main/java/org/keycloak/email, services/src/main/java/org/keycloak/encoding, services/src/main/java/org/keycloak/organization, services/src/main/java/org/keycloak/services, services/src/main/java/org/keycloak/userprofile, services/src/main/java/org/keycloak/utils

Facts: edge_set=all, rule_status_imports={'sanctioned': 1766, 'unconstrained': 4636}, n_import_edges=6402, module_edges=168, cut_imports=833, cuts=[{'src': 'services/src/main/java/org/keycloak/encoding', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 1, 'span': 27}, {'src': 'services/src/main/java/org/keycloak/utils', 'dst': 'model', 'imports': 1, 'span': 26}, {'src': 'services/src/main/java/org/keycloak/organization', 'dst': 'model', 'imports': 1, 'span': 23}, {'src': 'services/src/main/java/org/keycloak/email', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 1, 'span': 22}, {'src': 'services/src/main/java/org/keycloak/email', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 1, 'span': 21}, {'src': 'services/src/main/java/org/keycloak/userprofile', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 1, 'span': 19}, {'src': 'services/src/main/java/org/keycloak/provider', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 1, 'span': 15}, {'src': 'services/src/main/java/org/keycloak/keys', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 1, 'span': 12}, {'src': 'services/src/main/java/org/keycloak/credential', 'dst': 'quarkus', 'imports': 1, 'span': 11}, {'src': 'services/src/main/java/org/keycloak/social', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 1, 'span': 10}, {'src': 'services/src/main/java/org/keycloak/userprofile', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 2, 'span': 18}, {'src': 'services/src/main/java/org/keycloak/transaction', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 2, 'span': 16}, {'src': 'services/src/main/java/org/keycloak/theme', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 3, 'span': 24}, {'src': 'services/src/main/java/org/keycloak/forms', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 3, 'span': 23}, {'src': 'quarkus', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 2, 'span': 14}, {'src': 'services/src/main/java/org/keycloak/email', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 3, 'span': 20}, {'src': 'services/src/main/java/org/keycloak/truststore', 'dst': 'quarkus', 'imports': 2, 'span': 13}, {'src': 'services/src/main/java/org/keycloak/partialimport', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 1, 'span': 6}, {'src': 'services/src/main/java/org/keycloak/keys', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 2, 'span': 11}, {'src': 'services/src/main/java/org/keycloak/keys', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 3, 'span': 13}, {'src': 'services/src/main/java/org/keycloak/utils', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 6, 'span': 22}, {'src': 'services/src/main/java/org/keycloak/credential', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 7, 'span': 24}, {'src': 'services/src/main/java/org/keycloak/encoding', 'dst': 'services/src/main/java/org/keycloak/theme', 'imports': 1, 'span': 3}, {'src': 'services/src/main/java/org/keycloak/validation', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 2, 'span': 6}, {'src': 'services/src/main/java/org/keycloak/forms', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 8, 'span': 21}, {'src': 'quarkus', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 5, 'span': 13}, {'src': 'services/src/main/java/org/keycloak/jose', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 1, 'span': 2}, {'src': 'services/src/main/java/org/keycloak/keys', 'dst': 'services/src/main/java/org/keycloak/broker', 'imports': 2, 'span': 4}, {'src': 'services/src/main/java/org/keycloak/validation', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 3, 'span': 5}, {'src': 'services/src/main/java/org/keycloak/services', 'dst': 'model', 'imports': 3, 'span': 4}, {'src': 'services/src/main/java/org/keycloak/organization', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 16, 'span': 20}, {'src': 'services/src/main/java/org/keycloak/forms', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 18, 'span': 22}, {'src': 'services/src/main/java/org/keycloak/social', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 7, 'span': 8}, {'src': 'server-spi-private', 'dst': 'services/src/main/java/org/keycloak/truststore', 'imports': 1, 'span': 1}, {'src': 'services/src/main/java/org/keycloak/email', 'dst': 'services/src/main/java/org/keycloak/organization', 'imports': 1, 'span': 1}, {'src': 'services/src/main/java/org/keycloak/forms', 'dst': 'services/src/main/java/org/keycloak/organization', 'imports': 2, 'span': 2}, {'src': 'services/src/main/java/org/keycloak/authentication', 'dst': 'model', 'imports': 3, 'span': 3}, {'src': 'services/src/main/java/org/keycloak/jose', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 4, 'span': 4}, {'src': 'services/src/main/java/org/keycloak/broker', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 8, 'span': 8}, {'src': 'services/src/main/java/org/keycloak/validation', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 8, 'span': 7}, {'src': 'services/src/main/java/org/keycloak/workflow', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 7, 'span': 6}, {'src': 'services/src/main/java/org/keycloak/userprofile', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 22, 'span': 17}, {'src': 'quarkus', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 20, 'span': 12}, {'src': 'services/src/main/java/org/keycloak/organization', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 41, 'span': 21}, {'src': 'services/src/main/java/org/keycloak/organization', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 42, 'span': 19}, {'src': 'quarkus', 'dst': 'model', 'imports': 40, 'span': 16}, {'src': 'services/src/main/java/org/keycloak/partialimport', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 11, 'span': 4}, {'src': 'services/src/main/java/org/keycloak/authorization', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 9, 'span': 3}, {'src': 'services/src/main/java/org/keycloak/broker', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 28, 'span': 7}, {'src': 'services/src/main/java/org/keycloak/broker', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 36, 'span': 9}, {'src': 'services/src/main/java/org/keycloak/authentication', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 32, 'span': 1}, {'src': 'services/src/main/java/org/keycloak/services', 'dst': 'services/src/main/java/org/keycloak/authentication', 'imports': 43, 'span': 1}, {'src': 'services/src/main/java/org/keycloak/social', 'dst': 'services/src/main/java/org/keycloak/broker', 'imports': 53, 'span': 1}, {'src': 'federation', 'dst': 'model', 'imports': 55, 'span': 1}, {'src': 'services/src/main/java/org/keycloak/authorization', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 55, 'span': 1}, {'src': 'services/src/main/java/org/keycloak/services', 'dst': 'services/src/main/java/org/keycloak/protocol', 'imports': 200, 'span': 2}], top_offender={'module': 'services/src/main/java/org/keycloak/services', 'cut_imports': 246}, mutual_pairs=[['federation', 'model'], ['model', 'quarkus'], ['model', 'organization'], ['model', 'services'], ['quarkus', 'authentication'], ['quarkus', 'services'], ['quarkus', 'truststore'], ['server-spi-private', 'truststore'], ['authentication', 'broker'], ['authentication', 'credential'], ['authentication', 'forms'], ['authentication', 'keys'], ['authentication', 'organization'], ['authentication', 'protocol'], ['authentication', 'services'], ['authentication', 'userprofile'], ['authorization', 'protocol'], ['authorization', 'services'], ['broker', 'keys'], ['broker', 'protocol']], n_mutual_pairs=42

Why ranked here: score 5.90 = severity 6.00 [1+log2(32 modules)] x change 0.98 (commits p97) x prod 1.0
- [services/src/main/java/org/keycloak/encoding/GzipResourceEncodingProviderFactory.java:17-17](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/encoding/GzipResourceEncodingProviderFactory.java#L17-L17) cut #1 encoding->services (1 imports): imports services/src/main/java/org/keycloak/services/resources/KeycloakApplication.java
- [services/src/main/java/org/keycloak/utils/ServicesUtils.java:39-39](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/utils/ServicesUtils.java#L39-L39) cut #2 utils->model (1 imports): imports model/storage/src/main/java/org/keycloak/utils/ServicesUtils.java
- [services/src/main/java/org/keycloak/organization/admin/resource/OrganizationInvitationResource.java:72-72](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/organization/admin/resource/OrganizationInvitationResource.java#L72-L72) cut #3 organization->model (1 imports): imports model/storage-private/src/main/java/org/keycloak/storage/adapter/InMemoryUserAdapter.java
- [services/src/main/java/org/keycloak/email/ActionTokenEmail.java:36-36](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/email/ActionTokenEmail.java#L36-L36) cut #4 email->protocol (1 imports): imports services/src/main/java/org/keycloak/protocol/oidc/utils/RedirectUtils.java
- [services/src/main/java/org/keycloak/email/ActionTokenEmail.java:28-28](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/email/ActionTokenEmail.java#L28-L28) cut #5 email->authentication (1 imports): imports services/src/main/java/org/keycloak/authentication/actiontoken/execactions/ExecuteActionsActionToken.java

### 3. Complex function DefaultExportImportManager::importRealm in DefaultExportImportManager.java (CCN 109, 275 NLOC)
`complex_function` · score 3.8576 · severity 3.8613 · modules: model

Facts: ccn=109, nloc=275, file_commits=13

Why ranked here: score 3.86 = severity 3.86 [1+log2(CCN 109/15)] x change 1.00 (commits p100) x prod 1.0
- [model/storage-private/src/main/java/org/keycloak/storage/datastore/DefaultExportImportManager.java:216-558](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/storage-private/src/main/java/org/keycloak/storage/datastore/DefaultExportImportManager.java#L216-L558) CCN 109, 275 NLOC

### 4. Quick win 4: stop truststore importing quarkus; 2 import(s) to change frees 1 module(s) from the 24-module cycle
`quick_win` · score 3.375 · severity 3.4142 · modules: services/src/main/java/org/keycloak/truststore

Facts: step=4, direction=out, module=services/src/main/java/org/keycloak/truststore, effort_imports=2, modules_freed=1, tangle_before=24, tangle_after=23, edges=[{'src': 'services/src/main/java/org/keycloak/truststore', 'dst': 'quarkus', 'imports': 2}]

Why ranked here: score 3.38 = severity 3.41 [(1+log2(1+1 freed)) x (1+1/sqrt(2 imports))] x change 0.99 (commits p98) x prod 1.0
- [services/src/main/java/org/keycloak/truststore/FileTruststoreProviderFactory.java:44-44](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/truststore/FileTruststoreProviderFactory.java#L44-L44) step 4: cut truststore->quarkus (2 imports): imports quarkus/config-api/src/main/java/org/keycloak/config/HttpOptions.java
- [services/src/main/java/org/keycloak/truststore/FileTruststoreProviderFactory.java:45-45](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/truststore/FileTruststoreProviderFactory.java#L45-L45) step 4: cut truststore->quarkus (2 imports): imports quarkus/config-api/src/main/java/org/keycloak/config/ProxyOptions.java

### 5. Cycle: federation <-> model via 57 imports; cut model->federation (2 imports) first
`cycle` · score 3.3229 · severity 3.4164 · modules: federation, model

Facts: edge_set=all, n_import_edges=57, module_edges=2, cut_imports=2, cuts=[{'src': 'model', 'dst': 'federation', 'imports': 2, 'span': 1}], part_of_cycle=32

Why ranked here: score 3.32 = severity 3.42 [1+0.5*log2(1+55/2) direction asymmetry] x change 0.97 (commits p95) x prod 1.0
- [model/storage-services/src/main/java/org/keycloak/services/resources/admin/UserStorageProviderResource.java:43-43](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/storage-services/src/main/java/org/keycloak/services/resources/admin/UserStorageProviderResource.java#L43-L43) cut model->federation (2 imports): imports federation/ldap/src/main/java/org/keycloak/services/managers/LDAPServerCapabilitiesManager.java
- [model/storage-services/src/main/java/org/keycloak/services/resources/admin/UserStorageProviderResource.java:48-48](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/storage-services/src/main/java/org/keycloak/services/resources/admin/UserStorageProviderResource.java#L48-L48) cut model->federation (2 imports): imports federation/ldap/src/main/java/org/keycloak/storage/ldap/mappers/LDAPStorageMapper.java
- [federation/ipatuura/src/main/java/org/keycloak/ipatuura_user_spi/IpatuuraUserStorageProvider.java:46-46](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/federation/ipatuura/src/main/java/org/keycloak/ipatuura_user_spi/IpatuuraUserStorageProvider.java#L46-L46) main direction federation->model (55 imports): imports model/storage-private/src/main/java/org/keycloak/storage/UserStoragePrivateUtil.java
- [federation/ipatuura/src/main/java/org/keycloak/ipatuura_user_spi/IpatuuraUserStorageProvider.java:33-33](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/federation/ipatuura/src/main/java/org/keycloak/ipatuura_user_spi/IpatuuraUserStorageProvider.java#L33-L33) main direction federation->model (55 imports): imports model/storage/src/main/java/org/keycloak/credential/UserCredentialManager.java

### 6. Quick win 3: stop transaction importing services; 2 import(s) to change frees 1 module(s) from the 25-module cycle
`quick_win` · score 3.2588 · severity 3.4142 · modules: services/src/main/java/org/keycloak/transaction

Facts: step=3, direction=out, module=services/src/main/java/org/keycloak/transaction, effort_imports=2, modules_freed=1, tangle_before=25, tangle_after=24, edges=[{'src': 'services/src/main/java/org/keycloak/transaction', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 2}]

Why ranked here: score 3.26 = severity 3.41 [(1+log2(1+1 freed)) x (1+1/sqrt(2 imports))] x change 0.95 (commits p91) x prod 1.0
- [services/src/main/java/org/keycloak/transaction/AsyncResponseTransaction.java:10-10](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/transaction/AsyncResponseTransaction.java#L10-L10) step 3: cut transaction->services (2 imports): imports services/src/main/java/org/keycloak/services/ErrorPage.java
- [services/src/main/java/org/keycloak/transaction/AsyncResponseTransaction.java:11-11](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/transaction/AsyncResponseTransaction.java#L11-L11) step 3: cut transaction->services (2 imports): imports services/src/main/java/org/keycloak/services/messages/Messages.java

### 7. Cycle: userprofile <-> services via 23 imports; cut services->userprofile (1 imports) first
`cycle` · score 3.2522 · severity 3.2618 · modules: services/src/main/java/org/keycloak/services, services/src/main/java/org/keycloak/userprofile

Facts: edge_set=all, n_import_edges=23, module_edges=2, cut_imports=1, cuts=[{'src': 'services/src/main/java/org/keycloak/services', 'dst': 'services/src/main/java/org/keycloak/userprofile', 'imports': 1, 'span': 1}], part_of_cycle=32

Why ranked here: score 3.25 = severity 3.26 [1+0.5*log2(1+22/1) direction asymmetry] x change 1.00 (commits p99) x prod 1.0
- [services/src/main/java/org/keycloak/services/resources/account/AccountRestService.java:85-85](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/resources/account/AccountRestService.java#L85-L85) cut services->userprofile (1 imports): imports services/src/main/java/org/keycloak/userprofile/EventAuditingAttributeChangeListener.java
- [services/src/main/java/org/keycloak/userprofile/DeclarativeUserProfileProvider.java:48-48](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/userprofile/DeclarativeUserProfileProvider.java#L48-L48) main direction userprofile->services (22 imports): imports services/src/main/java/org/keycloak/services/managers/AuthenticationManager.java
- [services/src/main/java/org/keycloak/userprofile/DeclarativeUserProfileProviderFactory.java:57-57](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/userprofile/DeclarativeUserProfileProviderFactory.java#L57-L57) main direction userprofile->services (22 imports): imports services/src/main/java/org/keycloak/services/messages/Messages.java

### 8. Unstable hub: KeycloakModelUtils.java has 228 dependents in 22 modules, imports 51 files, 165 decision points, 12 commits
`hub_file` · score 3.0811 · severity 3.0849 · modules: authz, federation, model, quarkus, rest, server-spi-private

Facts: fan_in=384, fan_in_prod=228, fan_out=51, dependent_modules=22, decisions=165, commits=12, volatility=0.56

Why ranked here: score 3.08 = severity 3.08 [(1+log2(fan-in 228/10)) x volatility 0.56] x change 1.00 (commits p100) x prod 1.0
- [server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java:451-502](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java#L451-L502) imported by 228 production files in 22 modules; imports 51 files; most complex function KeycloakModelUtils::cloneContextToSession (CCN 19)
- [authz/policy/common/src/main/java/org/keycloak/authorization/policy/provider/permission/UMAPolicyProviderFactory.java:39-39](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/authz/policy/common/src/main/java/org/keycloak/authorization/policy/provider/permission/UMAPolicyProviderFactory.java#L39-L39) imports KeycloakModelUtils.java
- [federation/ldap/src/main/java/org/keycloak/storage/ldap/LDAPStorageProviderFactory.java:52-52](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/federation/ldap/src/main/java/org/keycloak/storage/ldap/LDAPStorageProviderFactory.java#L52-L52) imports KeycloakModelUtils.java
- [model/infinispan/src/main/java/org/keycloak/cluster/infinispan/DatabaseAwareClusterProvider.java:36-36](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/infinispan/src/main/java/org/keycloak/cluster/infinispan/DatabaseAwareClusterProvider.java#L36-L36) imports KeycloakModelUtils.java
- [quarkus/runtime/src/main/java/org/keycloak/quarkus/runtime/cli/command/BootstrapAdminService.java:23-23](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/quarkus/runtime/src/main/java/org/keycloak/quarkus/runtime/cli/command/BootstrapAdminService.java#L23-L23) imports KeycloakModelUtils.java

### 9. Complex function ScopeForm in ScopeForm.tsx (CCN 55, 547 NLOC)
`complex_function` · score 2.8717 · severity 2.8745 · modules: js

Facts: ccn=55, nloc=547, file_commits=13

Why ranked here: score 2.87 = severity 2.87 [1+log2(CCN 55/15)] x change 1.00 (commits p100) x prod 1.0
- [js/apps/admin-ui/src/client-scopes/details/ScopeForm.tsx:97-1006](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/js/apps/admin-ui/src/client-scopes/details/ScopeForm.tsx#L97-L1006) CCN 55, 547 NLOC

### 10. Complex function Binding::handleLoginResponse in SAMLEndpoint.java (CCN 55, 166 NLOC)
`complex_function` · score 2.8671 · severity 2.8745 · modules: services/src/main/java/org/keycloak/broker

Facts: ccn=55, nloc=166, file_commits=10

Why ranked here: score 2.87 = severity 2.87 [1+log2(CCN 55/15)] x change 1.00 (commits p99) x prod 1.0
- [services/src/main/java/org/keycloak/broker/saml/SAMLEndpoint.java:551-753](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/broker/saml/SAMLEndpoint.java#L551-L753) CCN 55, 166 NLOC

### 11. AuthenticationManager.java: crossing, unstable interface
`crossing` · judge #1 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 42 of 100 weightings; weight-free, no score) · modules: services/src/main/java/org/keycloak/services, services/src/main/java/org/keycloak/authentication, services/src/main/java/org/keycloak/broker, services/src/main/java/org/keycloak/organization, services/src/main/java/org/keycloak/protocol

Facts: crossing={'co_in': 27, 'co_out': 16, 'fan_in': 80, 'fan_out': 92}, unstable_interface={'co_changing_dependents': 27, 'examples': ['services/src/main/java/org/keycloak/authentication/AuthenticationProcessor.java', 'services/src/main/java/org/keycloak/authentication/authenticators/browser/CookieAuthenticator.java', 'services/src/main/java/org/keycloak/authentication/forms/RegistrationUserCreation.java', 'services/src/main/java/org/keycloak/broker/saml/SAMLEndpoint.java', 'services/src/main/java/org/keycloak/organization/utils/Organizations.java', 'services/src/main/java/org/keycloak/protocol/oid4vc/issuance/OID4VCIssuerEndpoint.java', 'services/src/main/java/org/keycloak/protocol/oidc/OIDCLoginProtocol.java', 'services/src/main/java/org/keycloak/protocol/oidc/TokenManager.java'], 'fan_in': 80}

Why ranked here: Fix first #1 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 42 of 100 criterion weightings (SMAA); rank interval 1–15 over history resamples; 2/3 witnesses, verdict DECISION NEEDED
- [services/src/main/java/org/keycloak/services/managers/AuthenticationManager.java:414-443](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/managers/AuthenticationManager.java#L414-L443) fan-in 80, fan-out 92, co-changes both ways; most complex method createOrJoinLogoutSession (CCN 21)
- [services/src/main/java/org/keycloak/services/managers/AuthenticationManager.java:143-143](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/managers/AuthenticationManager.java#L143-L143) declaration
- [services/src/main/java/org/keycloak/authentication/AuthenticationProcessor.java:66-66](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/authentication/AuthenticationProcessor.java#L66-L66) imports AuthenticationManager.java, co-changed 2x
- [services/src/main/java/org/keycloak/authentication/authenticators/browser/CookieAuthenticator.java:37-37](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/authentication/authenticators/browser/CookieAuthenticator.java#L37-L37) imports AuthenticationManager.java, co-changed 2x
- [services/src/main/java/org/keycloak/authentication/forms/RegistrationUserCreation.java:63-63](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/authentication/forms/RegistrationUserCreation.java#L63-L63) imports AuthenticationManager.java, co-changed 2x

### 12. KeycloakModelUtils.java: crossing, unstable interface
`crossing` · judge #2 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 42 of 100 weightings; weight-free, no score) · modules: server-spi-private, federation, model, services/src/main/java/org/keycloak/broker, services/src/main/java/org/keycloak/organization

Facts: crossing={'co_in': 17, 'co_out': 3, 'fan_in': 228, 'fan_out': 51}, unstable_interface={'co_changing_dependents': 17, 'examples': ['federation/ldap/src/main/java/org/keycloak/storage/ldap/mappers/membership/group/GroupLDAPStorageMapper.java', 'model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java', 'model/jpa/src/main/java/org/keycloak/organization/jpa/JpaOrganizationProvider.java', 'model/storage-private/src/main/java/org/keycloak/storage/datastore/DefaultExportImportManager.java', 'server-spi-private/src/main/java/org/keycloak/models/utils/ModelToRepresentation.java', 'server-spi-private/src/main/java/org/keycloak/models/utils/RepresentationToModel.java', 'services/src/main/java/org/keycloak/broker/oidc/mappers/AbstractClaimToGroupMapper.java', 'services/src/main/java/org/keycloak/broker/saml/mappers/AbstractAttributeToGroupMapper.java'], 'fan_in': 228}

Why ranked here: Fix first #2 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 42 of 100 criterion weightings (SMAA); rank interval 1–16 over history resamples; 2/3 witnesses, verdict DECISION NEEDED
- [server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java:451-480](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java#L451-L480) fan-in 228, fan-out 51, co-changes both ways; most complex method cloneContextToSession (CCN 19)
- [server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java:112-112](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/server-spi-private/src/main/java/org/keycloak/models/utils/KeycloakModelUtils.java#L112-L112) declaration
- [federation/ldap/src/main/java/org/keycloak/storage/ldap/mappers/membership/group/GroupLDAPStorageMapper.java:40-40](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/federation/ldap/src/main/java/org/keycloak/storage/ldap/mappers/membership/group/GroupLDAPStorageMapper.java#L40-L40) imports KeycloakModelUtils.java, co-changed 2x
- [model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java:84-84](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java#L84-L84) imports KeycloakModelUtils.java, co-changed 4x
- [model/jpa/src/main/java/org/keycloak/organization/jpa/JpaOrganizationProvider.java:65-65](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/jpa/src/main/java/org/keycloak/organization/jpa/JpaOrganizationProvider.java#L65-L65) imports KeycloakModelUtils.java, co-changed 3x

### 13. Breaks the declared dependencies: keycloak-scim-model -> keycloak-server-spi-private (transitive-only, 6 file(s))
`rule_divergence` · judge #3 of 5 (FIX, 3/3 witnesses, top 5 in 40 of 100 weightings; weight-free, no score) · modules: scim

Facts: from_unit=keycloak-scim-model, frozen=False, import_lines=15, importers=6, manifest=scim/model/pom.xml, rule=transitive-only: a Maven module declares every in-repo module it imports (mvn dependency:analyze), rule_cite={'end': 18, 'file': 'scim/model/pom.xml', 'start': 18}, rule_type=declared rule (build manifest), specs=['scim/model/src/main/java/org/keycloak/scim/model/group/GroupCoreModelSchema.java -> org.keycloak.authorization.fgap.AdminPermissionsSchema', 'scim/model/src/main/java/org/keycloak/scim/model/group/GroupResourceTypeProvider.java -> org.keycloak.authorization.fgap.AdminPermissionsSchema', 'scim/model/src/main/java/org/keycloak/scim/model/group/GroupResourceTypeProvider.java -> org.keycloak.utils.StreamsUtil.closing', 'scim/model/src/main/java/org/keycloak/scim/model/user/AbstractUserModelSchema.java -> org.keycloak.authorization.fgap.AdminPermissionsSchema', 'scim/model/src/main/java/org/keycloak/scim/model/user/AbstractUserModelSchema.java -> org.keycloak.userprofile.UserProfile'], target_module=keycloak-server-spi-private, targets=['server-spi-private/src/main/java/org/keycloak/authorization/fgap/AdminPermissionsSchema.java', 'server-spi-private/src/main/java/org/keycloak/authorization/fgap/evaluation/partial/PartialEvaluationStorageProvider.java', 'server-spi-private/src/main/java/org/keycloak/userprofile/UserProfile.java', 'server-spi-private/src/main/java/org/keycloak/userprofile/UserProfileProvider.java', 'server-spi-private/src/main/java/org/keycloak/userprofile/UserProfileUtil.java', 'server-spi-private/src/main/java/org/keycloak/userprofile/ValidationException.java', 'server-spi-private/src/main/java/org/keycloak/utils/StreamsUtil.java']

Why ranked here: Fix first #3 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 40 of 100 criterion weightings (SMAA); rank interval 1–11 over history resamples; 3/3 witnesses, verdict FIX
- [scim/model/src/main/java/org/keycloak/scim/model/group/GroupCoreModelSchema.java:14-14](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/scim/model/src/main/java/org/keycloak/scim/model/group/GroupCoreModelSchema.java#L14-L14) imports keycloak-server-spi-private (transitive-only)
- [scim/model/src/main/java/org/keycloak/scim/model/group/GroupResourceTypeProvider.java:27-27](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/scim/model/src/main/java/org/keycloak/scim/model/group/GroupResourceTypeProvider.java#L27-L27) imports keycloak-server-spi-private (transitive-only)
- [scim/model/src/main/java/org/keycloak/scim/model/group/GroupResourceTypeProvider.java:50-50](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/scim/model/src/main/java/org/keycloak/scim/model/group/GroupResourceTypeProvider.java#L50-L50) imports keycloak-server-spi-private (transitive-only)
- [scim/model/src/main/java/org/keycloak/scim/model/user/AbstractUserModelSchema.java:8-8](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/scim/model/src/main/java/org/keycloak/scim/model/user/AbstractUserModelSchema.java#L8-L8) imports keycloak-server-spi-private (transitive-only)
- [scim/model/src/main/java/org/keycloak/scim/model/user/AbstractUserModelSchema.java:18-18](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/scim/model/src/main/java/org/keycloak/scim/model/user/AbstractUserModelSchema.java#L18-L18) imports keycloak-server-spi-private (transitive-only)

### 14. AdminPermissionsSchema.java: crossing, unstable interface
`crossing` · judge #4 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 40 of 100 weightings; weight-free, no score) · modules: server-spi-private, model, scim, services/src/main/java/org/keycloak/authorization

Facts: crossing={'co_in': 15, 'co_out': 4, 'fan_in': 80, 'fan_out': 39}, unstable_interface={'co_changing_dependents': 15, 'examples': ['model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java', 'model/storage-private/src/main/java/org/keycloak/migration/migrators/MigrateTo26_6_2.java', 'model/storage-private/src/main/java/org/keycloak/storage/UserStorageManager.java', 'model/storage-services/src/main/java/org/keycloak/services/resources/admin/UserStorageProviderResource.java', 'scim/model/src/main/java/org/keycloak/scim/model/user/UserResourceTypeProvider.java', 'server-spi-private/src/main/java/org/keycloak/authorization/AuthorizationProvider.java', 'server-spi-private/src/main/java/org/keycloak/authorization/fgap/evaluation/partial/PartialEvaluator.java', 'server-spi-private/src/main/java/org/keycloak/models/utils/ModelToRepresentation.java'], 'fan_in': 80}

Why ranked here: Fix first #4 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 40 of 100 criterion weightings (SMAA); rank interval 1–40 over history resamples; 2/3 witnesses, verdict DECISION NEEDED
- [server-spi-private/src/main/java/org/keycloak/authorization/fgap/AdminPermissionsSchema.java:500-529](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/server-spi-private/src/main/java/org/keycloak/authorization/fgap/AdminPermissionsSchema.java#L500-L529) fan-in 80, fan-out 39, co-changes both ways; most complex method removeResourceObject (CCN 11)
- [server-spi-private/src/main/java/org/keycloak/authorization/fgap/AdminPermissionsSchema.java:78-78](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/server-spi-private/src/main/java/org/keycloak/authorization/fgap/AdminPermissionsSchema.java#L78-L78) declaration
- [model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java:45-45](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/jpa/src/main/java/org/keycloak/models/jpa/JpaRealmProvider.java#L45-L45) imports AdminPermissionsSchema.java, co-changed 3x
- [model/storage-private/src/main/java/org/keycloak/migration/migrators/MigrateTo26_6_2.java:4-4](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/storage-private/src/main/java/org/keycloak/migration/migrators/MigrateTo26_6_2.java#L4-L4) imports AdminPermissionsSchema.java, co-changed 2x
- [model/storage-private/src/main/java/org/keycloak/storage/UserStorageManager.java:31-31](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/storage-private/src/main/java/org/keycloak/storage/UserStorageManager.java#L31-L31) imports AdminPermissionsSchema.java, co-changed 2x

### 15. Unstable interface: UserConsentModel.java
`unstable_interface` · judge #5 of 5 (DECISION NEEDED, 2/3 witnesses, top 5 in 37 of 100 weightings; weight-free, no score) · modules: server-spi, model, server-spi-private, services/src/main/java/org/keycloak/protocol

Facts: co_changing_dependents=13, examples=['model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/UserCacheSession.java', 'model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/entities/CachedUserConsent.java', 'model/jpa/src/main/java/org/keycloak/models/jpa/JpaUserProvider.java', 'model/jpa/src/main/java/org/keycloak/storage/jpa/JpaUserFederatedStorageProvider.java', 'server-spi-private/src/main/java/org/keycloak/models/light/LightweightConsentEntity.java', 'server-spi-private/src/main/java/org/keycloak/models/light/LightweightUserAdapter.java', 'server-spi-private/src/main/java/org/keycloak/models/utils/ModelToRepresentation.java', 'server-spi-private/src/main/java/org/keycloak/models/utils/RepresentationToModel.java'], fan_in=20

Why ranked here: Fix first #5 of 5 from the judge (DEC-003 order, weight-free); Pareto tier 1; in the top 5 in 37 of 100 criterion weightings (SMAA); rank interval 2–43 over history resamples; 2/3 witnesses, verdict DECISION NEEDED
- [server-spi/src/main/java/org/keycloak/models/UserConsentModel.java:79-90](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/server-spi/src/main/java/org/keycloak/models/UserConsentModel.java#L79-L90) 20 dependents, 13 change with it; most complex method isClientScopeGranted (CCN 6)
- [server-spi/src/main/java/org/keycloak/models/UserConsentModel.java:30-30](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/server-spi/src/main/java/org/keycloak/models/UserConsentModel.java#L30-L30) declaration
- [model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/UserCacheSession.java:48-48](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/UserCacheSession.java#L48-L48) imports UserConsentModel.java, co-changed 2x
- [model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/entities/CachedUserConsent.java:26-26](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/infinispan/src/main/java/org/keycloak/models/cache/infinispan/entities/CachedUserConsent.java#L26-L26) imports UserConsentModel.java, co-changed 2x
- [model/jpa/src/main/java/org/keycloak/models/jpa/JpaUserProvider.java:65-65](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/jpa/src/main/java/org/keycloak/models/jpa/JpaUserProvider.java#L65-L65) imports UserConsentModel.java, co-changed 2x

### 16. Complex function DefaultExportImportManager::updateRealm in DefaultExportImportManager.java (CCN 102, 190 NLOC)
`complex_function` · score 3.7619 · severity 3.7655 · modules: model

Facts: ccn=102, nloc=190, file_commits=13

Why ranked here: score 3.76 = severity 3.77 [1+log2(CCN 102/15)] x change 1.00 (commits p100) x prod 1.0
- [model/storage-private/src/main/java/org/keycloak/storage/datastore/DefaultExportImportManager.java:830-1043](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/storage-private/src/main/java/org/keycloak/storage/datastore/DefaultExportImportManager.java#L830-L1043) CCN 102, 190 NLOC

### 17. Quick win 2: stop encoding importing services, theme; 2 import(s) to change frees 1 module(s) from the 26-module cycle
`quick_win` · score 3.3557 · severity 3.4142 · modules: services/src/main/java/org/keycloak/encoding

Facts: step=2, direction=out, module=services/src/main/java/org/keycloak/encoding, effort_imports=2, modules_freed=1, tangle_before=26, tangle_after=25, edges=[{'src': 'services/src/main/java/org/keycloak/encoding', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 1}, {'src': 'services/src/main/java/org/keycloak/encoding', 'dst': 'services/src/main/java/org/keycloak/theme', 'imports': 1}]

Why ranked here: score 3.36 = severity 3.41 [(1+log2(1+1 freed)) x (1+1/sqrt(2 imports))] x change 0.98 (commits p97) x prod 1.0
- [services/src/main/java/org/keycloak/encoding/GzipResourceEncodingProviderFactory.java:17-17](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/encoding/GzipResourceEncodingProviderFactory.java#L17-L17) step 2: cut encoding->services (1 imports): imports services/src/main/java/org/keycloak/services/resources/KeycloakApplication.java
- [services/src/main/java/org/keycloak/encoding/GzipResourceEncodingProvider.java:12-12](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/encoding/GzipResourceEncodingProvider.java#L12-L12) step 2: cut encoding->theme (1 imports): imports services/src/main/java/org/keycloak/theme/ResourceLoader.java

### 18. Quick win 5: stop theme importing services; 3 import(s) to change frees 1 module(s) from the 23-module cycle
`quick_win` · score 3.0683 · severity 3.1547 · modules: services/src/main/java/org/keycloak/theme

Facts: step=5, direction=out, module=services/src/main/java/org/keycloak/theme, effort_imports=3, modules_freed=1, tangle_before=23, tangle_after=22, edges=[{'src': 'services/src/main/java/org/keycloak/theme', 'dst': 'services/src/main/java/org/keycloak/services', 'imports': 3}]

Why ranked here: score 3.07 = severity 3.15 [(1+log2(1+1 freed)) x (1+1/sqrt(3 imports))] x change 0.97 (commits p95) x prod 1.0
- [services/src/main/java/org/keycloak/theme/ClassLoaderTheme.java:29-29](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/theme/ClassLoaderTheme.java#L29-L29) step 5: cut theme->services (3 imports): imports services/src/main/java/org/keycloak/services/util/LocaleUtil.java
- [services/src/main/java/org/keycloak/theme/DefaultThemeManager.java:44-44](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/theme/DefaultThemeManager.java#L44-L44) step 5: cut theme->services (3 imports): imports services/src/main/java/org/keycloak/services/util/LocaleUtil.java
- [services/src/main/java/org/keycloak/theme/FolderTheme.java:32-32](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/theme/FolderTheme.java#L32-L32) step 5: cut theme->services (3 imports): imports services/src/main/java/org/keycloak/services/util/LocaleUtil.java

### 19. Cycle: model <-> services via 43 imports; cut services->model (3 imports) first
`cycle` · score 2.9084 · severity 2.9207 · modules: model, services/src/main/java/org/keycloak/services

Facts: edge_set=all, n_import_edges=43, module_edges=2, cut_imports=3, cuts=[{'src': 'services/src/main/java/org/keycloak/services', 'dst': 'model', 'imports': 3, 'span': 1}], part_of_cycle=32

Why ranked here: score 2.91 = severity 2.92 [1+0.5*log2(1+40/3) direction asymmetry] x change 1.00 (commits p99) x prod 1.0
- [services/src/main/java/org/keycloak/services/resources/KeycloakApplication.java:33-33](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/resources/KeycloakApplication.java#L33-L33) cut services->model (3 imports): imports model/storage-private/src/main/java/org/keycloak/models/dblock/DBLockManager.java
- [services/src/main/java/org/keycloak/services/resources/KeycloakApplication.java:34-34](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/resources/KeycloakApplication.java#L34-L34) cut services->model (3 imports): imports model/storage-private/src/main/java/org/keycloak/models/dblock/DBLockProvider.java
- [services/src/main/java/org/keycloak/services/resources/admin/fgap/MgmtPermissions.java:48-48](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/resources/admin/fgap/MgmtPermissions.java#L48-L48) cut services->model (3 imports): imports model/storage-private/src/main/java/org/keycloak/models/cache/CacheRealmProvider.java
- [model/infinispan/src/main/java/org/keycloak/connections/infinispan/DefaultInfinispanConnectionProviderFactory.java:63-63](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/infinispan/src/main/java/org/keycloak/connections/infinispan/DefaultInfinispanConnectionProviderFactory.java#L63-L63) main direction model->services (40 imports): imports services/src/main/java/org/keycloak/services/resources/ShutdownDelayInitiatedEvent.java
- [model/storage-services/src/main/java/org/keycloak/exportimport/dir/DirExportProvider.java:32-32](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/model/storage-services/src/main/java/org/keycloak/exportimport/dir/DirExportProvider.java#L32-L32) main direction model->services (40 imports): imports services/src/main/java/org/keycloak/services/resources/KeycloakApplication.java

### 20. Hotspot: TokenManager.java changed in 35 commits, 255 decision points
`hotspot_file` · score 2.7501 · severity 2.7501 · modules: services/src/main/java/org/keycloak/protocol

Facts: churn_lines=913, commits=35, authors=13, decisions=255, total_ccn=349

Why ranked here: score 2.75 = severity 2.75 [sqrt(log2(1+35/10)*log2(1+255/25))] x change 1.00 (commits p100) x prod 1.0
- [services/src/main/java/org/keycloak/protocol/oidc/TokenManager.java:730-851](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/protocol/oidc/TokenManager.java#L730-L851) most complex function TokenManager::isValidScope (CCN 28); file changed in 35 commits

### 21. Cycle: quarkus <-> services via 22 imports; cut services->quarkus (2 imports) first
`cycle` · score 2.7227 · severity 2.7297 · modules: quarkus, services/src/main/java/org/keycloak/services

Facts: edge_set=all, n_import_edges=22, module_edges=2, cut_imports=2, cuts=[{'src': 'services/src/main/java/org/keycloak/services', 'dst': 'quarkus', 'imports': 2, 'span': 1}], part_of_cycle=32

Why ranked here: score 2.72 = severity 2.73 [1+0.5*log2(1+20/2) direction asymmetry] x change 1.00 (commits p99) x prod 1.0
- [services/src/main/java/org/keycloak/services/managers/ApplianceBootstrap.java:22-22](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/managers/ApplianceBootstrap.java#L22-L22) cut services->quarkus (2 imports): imports quarkus/config-api/src/main/java/org/keycloak/config/BootstrapAdminOptions.java
- [services/src/main/java/org/keycloak/services/resources/WelcomeResource.java:54-54](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/resources/WelcomeResource.java#L54-L54) cut services->quarkus (2 imports): imports quarkus/config-api/src/main/java/org/keycloak/config/ProxyOptions.java
- [quarkus/deployment/src/main/java/org/keycloak/quarkus/deployment/KeycloakProcessor.java:108-108](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/quarkus/deployment/src/main/java/org/keycloak/quarkus/deployment/KeycloakProcessor.java#L108-L108) main direction quarkus->services (20 imports): imports services/src/main/java/org/keycloak/services/DefaultKeycloakSessionFactory.java
- [quarkus/deployment/src/main/java/org/keycloak/quarkus/deployment/KeycloakProcessor.java:109-109](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/quarkus/deployment/src/main/java/org/keycloak/quarkus/deployment/KeycloakProcessor.java#L109-L109) main direction quarkus->services (20 imports): imports services/src/main/java/org/keycloak/services/ServicesLogger.java

### 22. Complex function AbstractSamlAuthenticationHandler::handleLoginResponse in AbstractSamlAuthenticationHandler.java (CCN 51, 148 NLOC)
`complex_function` · score 2.6396 · severity 2.7655 · modules: adapters

Facts: ccn=51, nloc=148, file_commits=2

Why ranked here: score 2.64 = severity 2.77 [1+log2(CCN 51/15)] x change 0.95 (commits p91) x prod 1.0
- [adapters/saml/core/src/main/java/org/keycloak/adapters/saml/profile/AbstractSamlAuthenticationHandler.java:375-552](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/adapters/saml/core/src/main/java/org/keycloak/adapters/saml/profile/AbstractSamlAuthenticationHandler.java#L375-L552) CCN 51, 148 NLOC

### 23. Complex function RolePermissions::hasAdminPrivilege in RolePermissions.java (CCN 47, 140 NLOC)
`complex_function` · score 2.6272 · severity 2.6477 · modules: services/src/main/java/org/keycloak/services

Facts: ccn=47, nloc=140, file_commits=6

Why ranked here: score 2.63 = severity 2.65 [1+log2(CCN 47/15)] x change 0.99 (commits p98) x prod 1.0
- [services/src/main/java/org/keycloak/services/resources/admin/fgap/RolePermissions.java:182-334](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/resources/admin/fgap/RolePermissions.java#L182-L334) CCN 47, 140 NLOC

### 24. Hotspot: RepresentationToModel.java changed in 23 commits, 375 decision points
`hotspot_file` · score 2.6245 · severity 2.6249 · modules: server-spi-private

Facts: churn_lines=376, commits=23, authors=14, decisions=375, total_ccn=449

Why ranked here: score 2.62 = severity 2.62 [sqrt(log2(1+23/10)*log2(1+375/25))] x change 1.00 (commits p100) x prod 1.0
- [server-spi-private/src/main/java/org/keycloak/models/utils/RepresentationToModel.java:367-444](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/server-spi-private/src/main/java/org/keycloak/models/utils/RepresentationToModel.java#L367-L444) most complex function RepresentationToModel::createClient (CCN 22); file changed in 23 commits

### 25. Unstable hub: AuthenticationManager.java has 80 dependents in 12 modules, imports 92 files, 235 decision points, 21 commits
`hub_file` · score 2.5884 · severity 2.589 · modules: authzen, scim, services/src/main/java/org/keycloak/authentication, services/src/main/java/org/keycloak/authorization, services/src/main/java/org/keycloak/broker, services/src/main/java/org/keycloak/services

Facts: fan_in=88, fan_in_prod=80, fan_out=92, dependent_modules=12, decisions=235, commits=21, volatility=0.647

Why ranked here: score 2.59 = severity 2.59 [(1+log2(fan-in 80/10)) x volatility 0.65] x change 1.00 (commits p100) x prod 1.0
- [services/src/main/java/org/keycloak/services/managers/AuthenticationManager.java:414-482](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/services/managers/AuthenticationManager.java#L414-L482) imported by 80 production files in 12 modules; imports 92 files; most complex function AuthenticationManager::createOrJoinLogoutSession (CCN 21)
- [authzen/services/src/main/java/org/keycloak/authorization/authzen/AuthZenResource.java:59-59](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/authzen/services/src/main/java/org/keycloak/authorization/authzen/AuthZenResource.java#L59-L59) imports AuthenticationManager.java
- [scim/services/src/main/java/org/keycloak/scim/services/ScimRealmResourceFactory.java:23-23](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/scim/services/src/main/java/org/keycloak/scim/services/ScimRealmResourceFactory.java#L23-L23) imports AuthenticationManager.java
- [services/src/main/java/org/keycloak/authentication/AuthenticationProcessor.java:66-66](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/authentication/AuthenticationProcessor.java#L66-L66) imports AuthenticationManager.java
- [services/src/main/java/org/keycloak/authorization/admin/PolicyEvaluationService.java:79-79](https://github.com/keycloak/keycloak/blob/94ec569eb1fb59aa79f5a2dbd5d55621c9436717/services/src/main/java/org/keycloak/authorization/admin/PolicyEvaluationService.java#L79-L79) imports AuthenticationManager.java

_755 findings total; full list in results.json._
