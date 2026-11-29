# Judge the judge: artemis (seed 7)

Base B `d8fc451956`, mutated commit `bf1f0012a6` (throwaway clone; source repo untouched).

**artemis: planted 4 known design defects and 4 harmless decoys; the judge caught 4/4 (2 as FIX, 3 in top 5) and raised 0 false alarm(s) on decoys.**

Judge on the mutated commit: 4 surviving findings, 545 in Appeals. Runtime 132.0 s (judge 91.9 s). Hash `5b5b70f740233976`.

## Planted defects

| Operator | File | Expected | Caught | Verdict | Rank | Why missed |
|---|---|---|---|---|---|---|
| controller_repository | `CourseRequestResource.java` (server/course) | promiscuous_controller | yes | FIX | 4 (top 5) | - |
| module_rule_break | `AssessmentUploadService.java` (server/assessment) | rule_divergence | yes | FIX | 2 | - |
| god_class_growth | `SearchableEntityDriftSweep.java` (server/globalsearch) | god_class | yes | DECISION NEEDED | 3 (top 5) | - |
| cycle_edge | `OneToOneChatService.java` (server/communication) | package_cycle | yes | DECISION NEEDED | 1 (top 5) | - |

## Decoys (must raise nothing)

| Decoy | File | False alarm | Raised |
|---|---|---|---|
| test_import | `CreatorToolsServiceTest.java` (server/atlas) | no | - |
| comment_only | `ConfigurationValidator.java` (server/core) | no | - |
| file_move | `ExecutableEvidenceLedger.java` (server/hyperion) | no | - |
| api_import | `ExamDateService.java` (server/exam) | no | - |

## What was planted

- **controller_repository#1** `src/main/java/de/tum/cit/aet/artemis/course/web/CourseRequestResource.java`: controller now injects CourseAdoptionRepository and 3 more services and serves a route straight from the repository
- **module_rule_break#1** `src/main/java/de/tum/cit/aet/artemis/assessment/service/AssessmentUploadService.java`: imports de.tum.cit.aet.artemis.modeling.repository.ModelingExerciseRepository (not in the module's api/domain/dto packages)
- **god_class_growth#1** `src/main/java/de/tum/cit/aet/artemis/globalsearch/service/reconcile/SearchableEntityDriftSweep.java`: service grows by 10 branchy methods (+50 WMC) and 3 new dependencies
- **cycle_edge#1** `src/main/java/de/tum/cit/aet/artemis/communication/service/conversation/OneToOneChatService.java`: imports de.tum.cit.aet.artemis.account.web.AccountResource; server/account already reaches server/communication, so server/communication joins the 11-module tangle
- **test_import#1** `src/test/java/de/tum/cit/aet/artemis/atlas/service/CreatorToolsServiceTest.java`: test file imports de.tum.cit.aet.artemis.lti.service.Lti13Service (the module rule covers production code only)
- **comment_only#1** `src/main/java/de/tum/cit/aet/artemis/core/config/ConfigurationValidator.java`: one comment line added; file already has god_class at B
- **file_move#1** `src/main/java/de/tum/cit/aet/artemis/hyperion/service/worker/toolchain/javagradle/orchestration/relocated/ExecutableEvidenceLedger.java`: moved from src/main/java/de/tum/cit/aet/artemis/hyperion/service/worker/toolchain/javagradle/orchestration/ to src/main/java/de/tum/cit/aet/artemis/hyperion/service/worker/toolchain/javagradle/orchestration/relocated/, content unchanged; file has god_class at B
- **api_import#1** `src/main/java/de/tum/cit/aet/artemis/exam/service/ExamDateService.java`: imports de.tum.cit.aet.artemis.tutorialgroup.api.TutorialGroupApi through the module's sanctioned api package
