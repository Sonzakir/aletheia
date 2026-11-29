/*
 * Guardrail for finding migration:resttemplate-restclient: Spring RestTemplate -> RestClient
 * Locks in: decision: Spring RestTemplate -> RestClient is finishing (106 -> 1 old uses) and no rule locks it yet
 * Where: new test src/test/java/de/tum/cit/aet/artemis/shared/architecture/NoRestTemplateGuardrailArchitectureTest.java (passes today; remove an exception once that class is migrated)
 * Summary: ArchUnit: ban RestTemplate (use RestClient); passes today
 */
package de.tum.cit.aet.artemis.shared.architecture;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

import org.junit.jupiter.api.Test;

class NoRestTemplateGuardrailArchitectureTest extends AbstractArchitectureTest {

    @Test
    void shouldNotUseTheOldApiAgain() {
        noClasses().should().dependOnClassesThat().haveFullyQualifiedName("org.springframework.web.client.RestTemplate")
                .because("Spring RestTemplate -> RestClient is finishing (151 new uses)").check(productionClasses);
    }
}
