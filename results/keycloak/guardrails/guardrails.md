# Guardrails: lock in each fix

One ready-to-merge rule per top-ranked FIX finding (and per finishing, unlocked migration), in the repo's own enforcement mechanism. Generated from deterministic templates; findings without a fitting template get none.

| Finding | Mechanism | Rule | File |
|---|---|---|---|
| Breaks the declared dependencies: keycloak-scim-model -> keycloak-server-spi-private (transitive-only, 6 file(s)) | pom.xml | pom.xml: declare org.keycloak:keycloak-server-spi-private in scim/model/pom.xml | [rule_divergence-78c40afd.xml](rule_divergence-78c40afd.xml) |
| ServiceProviderConfigResourceTypeProvider.java: breaks the declared dependencies | pom.xml | pom.xml: declare org.keycloak:keycloak-server-spi in scim/model/pom.xml | [file-2c774252.xml](file-2c774252.xml) |
| Attribute.java: breaks the declared dependencies, crossing, unstable interface | pom.xml | pom.xml: declare org.keycloak:keycloak-common in scim/core/pom.xml | [file-264d6e0e.xml](file-264d6e0e.xml) |
| ClientResourceTypeProvider.java: breaks the declared dependencies, hidden coupling | pom.xml | pom.xml: declare org.keycloak:keycloak-model-jpa in rest/admin-v2/services/pom.xml | [file-d322626b.xml](file-d322626b.xml) |
| KeycloakProcessor.java: breaks the declared dependencies | pom.xml | pom.xml: declare org.keycloak:keycloak-server-spi in quarkus/deployment/pom.xml | [file-d89f108a.xml](file-d89f108a.xml) |
| DefaultSsfTransmitterProviderFactory.java: breaks the declared dependencies | pom.xml | pom.xml: declare org.keycloak:keycloak-common in ssf/transmitter/pom.xml | [file-06ce2cff.xml](file-06ce2cff.xml) |
