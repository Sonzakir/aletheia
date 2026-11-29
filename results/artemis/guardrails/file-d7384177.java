/*
 * Guardrail for finding file:d7384177: FileResource.java: brain controller, promiscuous controller, god class, hidden coupling
 * Locks in: team rule, documented rule (not enforced): "RestControllers should not execute business logic but rely on delegation to `@Service` classes" (documentation/docs/developer/guidelines/rest-api.mdx:460)
 * Where: new test src/test/java/de/tum/cit/aet/artemis/core/architecture/FileResourceGuardrailArchitectureTest.java (scoped to the class: 2 other controller(s) in de.tum.cit.aet.artemis.core.web still use repositories); merge it with the fix (it fails until FileResource delegates to services)
 * Summary: ArchUnit test: FileResource has no repository access and at most 3 injected services
 */
package de.tum.cit.aet.artemis.core.architecture;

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

class FileResourceGuardrailArchitectureTest extends AbstractArchitectureTest {

    @Test
    void fileResourceShouldDelegateToServicesNotRepositories() {
        noClasses().that().haveFullyQualifiedName("de.tum.cit.aet.artemis.core.web.FileResource").should().dependOnClassesThat().resideInAPackage("..repository..")
                .because("REST controllers delegate to @Service classes (3 repositories imported at the analysed commit)")
                .check(productionClasses);
    }

    @Test
    void fileResourceShouldInjectAtMostThreeServices() {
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
        classes().that().haveFullyQualifiedName("de.tum.cit.aet.artemis.core.web.FileResource").should(injectFewServices).check(productionClasses);
    }
}
