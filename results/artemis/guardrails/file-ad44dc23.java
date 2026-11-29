/*
 * Guardrail for finding file:ad44dc23: AccountResource.java: promiscuous controller, hidden coupling
 * Locks in: team rule, documented rule (not enforced): "RestControllers should not execute business logic but rely on delegation to `@Service` classes" (documentation/docs/developer/guidelines/rest-api.mdx:460)
 * Where: new test src/test/java/de/tum/cit/aet/artemis/account/architecture/AccountResourceGuardrailArchitectureTest.java (scoped to the class: 4 other controller(s) in de.tum.cit.aet.artemis.account.web still use repositories); merge it with the fix (it fails until AccountResource delegates to services)
 * Summary: ArchUnit test: AccountResource has no repository access and at most 3 injected services
 */
package de.tum.cit.aet.artemis.account.architecture;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

import java.util.Set;
import java.util.stream.Collectors;

import org.junit.jupiter.api.Test;

import com.tngtech.archunit.core.domain.JavaClass;
import com.tngtech.archunit.lang.ArchCondition;
import com.tngtech.archunit.lang.ConditionEvents;
import com.tngtech.archunit.lang.SimpleConditionEvent;

import de.tum.cit.aet.artemis.shared.architecture.AbstractArchitectureTest;

class AccountResourceGuardrailArchitectureTest extends AbstractArchitectureTest {

    @Test
    void accountResourceShouldDelegateToServicesNotRepositories() {
        noClasses().that().haveFullyQualifiedName("de.tum.cit.aet.artemis.account.web.AccountResource").should().dependOnClassesThat().resideInAPackage("..repository..")
                .because("REST controllers delegate to @Service classes (1 repositories imported at the analysed commit)")
                .check(productionClasses);
    }

    @Test
    void accountResourceShouldInjectAtMostThreeServices() {
        ArchCondition<JavaClass> injectFewServices = new ArchCondition<>("inject at most 3 services") {

            @Override
            public void check(JavaClass controller, ConditionEvents events) {
                Set<String> services = controller.getConstructors().stream().flatMap(constructor -> constructor.getRawParameterTypes().stream())
                        .filter(type -> type.getPackageName().contains(".service") && type.getSimpleName().endsWith("Service")).map(JavaClass::getName)
                        .collect(Collectors.toSet());
                if (services.size() > 3) {
                    events.add(SimpleConditionEvent.violated(controller, controller.getName() + " injects " + services.size() + " services: " + services));
                }
            }
        };
        classes().that().haveFullyQualifiedName("de.tum.cit.aet.artemis.account.web.AccountResource").should(injectFewServices).check(productionClasses);
    }
}
