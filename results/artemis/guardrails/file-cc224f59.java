/*
 * Guardrail for finding file:cc224f59: ParticipationTeamWebsocketService.java: brain controller, god class, hidden coupling
 * Locks in: team rule, documented rule (not enforced): "RestControllers should not execute business logic but rely on delegation to `@Service` classes" (documentation/docs/developer/guidelines/rest-api.mdx:460)
 * Where: new test src/test/java/de/tum/cit/aet/artemis/exercise/architecture/ParticipationTeamWebsocketServiceGuardrailArchitectureTest.java (scoped to the class: 11 other controller(s) in de.tum.cit.aet.artemis.exercise.web still use repositories); merge it with the fix (it fails until ParticipationTeamWebsocketService delegates to services)
 * Summary: ArchUnit test: ParticipationTeamWebsocketService has no repository access
 */
package de.tum.cit.aet.artemis.exercise.architecture;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

import org.junit.jupiter.api.Test;

import de.tum.cit.aet.artemis.shared.architecture.AbstractArchitectureTest;

class ParticipationTeamWebsocketServiceGuardrailArchitectureTest extends AbstractArchitectureTest {

    @Test
    void participationTeamWebsocketServiceShouldDelegateToServicesNotRepositories() {
        noClasses().that().haveFullyQualifiedName("de.tum.cit.aet.artemis.exercise.web.ParticipationTeamWebsocketService").should().dependOnClassesThat().resideInAPackage("..repository..")
                .because("REST controllers delegate to @Service classes (3 repositories imported at the analysed commit)")
                .check(productionClasses);
    }
}
