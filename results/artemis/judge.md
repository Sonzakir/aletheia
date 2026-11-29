# Judge: Artemis

**Verdict:** Artemis is mixed since March 2025.

- 12 module rules were added; import lines breaking them fell 201 → 1 (−99.5%); 73 frozen import lines remain.
- Largest service-level tangle rose 6 → 11 modules (+83.3%).
- Self-admitted debt density fell 0.922 → 0.297 comments per kLOC (−67.8%).

A = last commit before 2025-03-01 (`93eba08f05`, 2025-02-28) · B = analysed commit (`d8fc451956`, 2026-11-27).

Precision: fast (impact zone 11336 files). Result hash `fcf9b103a05205f1`.

Funnel: 1,456 candidates -> 338 rejected with a reason (Appeals) -> 607 merged into same-file cards -> 511 survived the checks (81 FIX, 430 DECISION) -> top 5 below (1,456 − 338 − 607 = 511).

## Top 5: 4 fix + 1 decide

### Fix (4)

#### 1. FileUploadSubmissionResource.java: promiscuous controller, hidden coupling  — FIX
- **Claim:** Modularization (one class serves too many concerns); Information hiding (a change in one silently needs the other) (Aniche et al., EMSE 2018 (>10 routes or >3 services); Mo et al., TSE 2021 (Modularity Violation); Wong et al., ICSE 2011).
- **Grounds:** `src/main/java/de/tum/cit/aet/artemis/fileupload/web/FileUploadSubmissionResource.java:98` 7 routes, 4 injected service types; constructor injects AuthorizationCheckService, FileUploadSubmissionService, SingleUserNotificationService; imported, not injected here: ExerciseDateService; `src/main/java/de/tum/cit/aet/artemis/fileupload/web/FileUploadSubmissionResource.java:121` endpoint: @PostMapping("exercises/{exerciseId}/file-upload-submissions"); `src/main/java/de/tum/cit/aet/artemis/fileupload/web/FileUploadSubmissionResource.java:223` endpoint: @GetMapping("file-upload-submissions/{submissionId}")
- **Backed by 3 of 3 independent sources (witnesses):** team · science · history
  - team: documented rule (not enforced): “RestControllers should not execute business logic but rely on delegation to `@Service` classes”
  - history: 7 changes since A (top quarter starts at 3); 2 later fix(es) trace back to PR #10983 (2025-06-23) that introduced this code; 6 fix(es) since A changed lines first written in 7 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #13840, #14060, #14277, #14514, #14558, #14708 touch this code.
- **Review with care:** open PR #14558 is among the riskiest 4% of 79 open PRs (94 code files, 12 modules; files-only JIT model, AUC 0.761; suspected).
- **What if (computed by the tool, not the LLM):** split FileUploadSubmissionResource.java into 2 controllers by route group, each with <= 10 routes and <= 3 injected services -> 7 routes / 4 services -> about 4 / 2 per controller: every part is under the Aniche et al. bar (> 10 routes or > 3 services); the card keeps modularity_violation and moves from #1 to #68.
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: worsened) · counterfactual ok (not a tangle finding) · cost ok (7 changes since A on its files) · witnesses ok (3 of 3) · team prior ok (team fixed 4 of 35 promiscuous_controller instances present at A (11%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 69 of 100 random weightings of the 5 criteria, #1 in 35; rank range 1–39 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #2 on: more changes per month (interest), changes speeding up (trend); in the top 5 in 69 vs 49 of 100 weightings.
- **LLM judgment (2/3 samples agree, citations checked):** The 463-line resource handles 7 routes and injects 4 service types, while static analysis reports 5 co-changes between server/fileupload and server/text, indicating a large controller with hidden cross-module coupling that can make changes ripple across boundaries. Fix first by splitting the controller’s responsibilities and moving cross-module coordination behind a module-owned service.
- **Lock it in:** ArchUnit test: FileUploadSubmissionResource has no repository access and at most 3 injected services (`guardrails/file-4354d112.java`).
- **Since A (genealogy):** already there at A, worse now.
- **Caused by:** [PR #14370](https://github.com/ls1intum/Artemis/pull/14370) (2026-10-30): +2 routes
- **Changed together in:** [PR #10618](https://github.com/ls1intum/Artemis/pull/10618) (2025-04-03): changed together with a partner file; [PR #10662](https://github.com/ls1intum/Artemis/pull/10662) (2025-04-16): changed together with a partner file; [PR #10549](https://github.com/ls1intum/Artemis/pull/10549) (2025-05-30): changed together with a partner file
- **Improved by:** [PR #10618](https://github.com/ls1intum/Artemis/pull/10618) (2025-04-03): -2 injected services
- **Existed before A:** routes 5 -> 7, injected services 6 -> 4
- **AI fix plan:** not shown (no answer: budget reached or API error).

#### 2. TeamResource.java: brain controller, promiscuous controller, god class, hidden coupling  — FIX
- **Claim:** Abstraction (business logic in the web layer); Modularization (one class serves too many concerns); Modularization (multifaceted abstraction); Information hiding (a change in one silently needs the other) (Aniche et al., EMSE 2018 (Brain Controller; WMC role bar); Aniche et al., EMSE 2018 (>10 routes or >3 services); Lanza & Marinescu 2006 (God Class, approximated: WMC>=47, fan-out>5); Mo et al., TSE 2021 (Modularity Violation); Wong et al., ICSE 2011).
- **Grounds:** `src/main/java/de/tum/cit/aet/artemis/exercise/web/TeamResource.java:238` WMC 57 > repo bar 46; method updateTeam (CCN 15); `src/main/java/de/tum/cit/aet/artemis/exercise/web/TeamResource.java:152` 11 routes, 4 injected service types; endpoint: @PostMapping("exercises/{exerciseId}/teams"); `src/main/java/de/tum/cit/aet/artemis/exercise/web/TeamResource.java:154` method createTeam (CCN 7)
- **Backed by 3 of 3 independent sources (witnesses):** team · science · history
  - team: documented rule (not enforced): “RestControllers should not execute business logic but rely on delegation to `@Service` classes”
  - history: 3 changes since A (top quarter starts at 3); 2 later fix(es) trace back to PR #10549 (2025-05-30) that introduced this code; 6 fix(es) since A changed lines first written in 12 PR(s)/commit(s) (SZZ, suspected)
- **Fix like the repo already does:** ExerciseReviewResource.java in the same module delegates to 2 service(s) only
- **Fix it while you're there:** open PR(s) #14514, #14620 touch this code.
- **What if (computed by the tool, not the LLM):** move the 6 repository call site(s) (UserRepository, TeamScoreRepository, CourseRepository and 3 more) and the logic around them from TeamResource.java into TeamService -> WMC 57 -> 42 (moving updateTeam() = 15 complexity points) is under the role bar 46 frozen on A: no longer a brain controller, and under the god-class bar 47; the card keeps promiscuous_controller, modularity_violation and stays #2: its witnesses, change cost and blast radius do not change.
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: born) · counterfactual ok (not a tangle finding) · cost ok (3 changes since A on its files) · witnesses ok (3 of 3) · team prior ok (team fixed 1 of 10 brain_controller instances present at A (10%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 49 of 100 random weightings of the 5 criteria, #1 in 16; rank range 1–6 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #3 on: more changes per month (interest), more code depends on it (blast radius); in the top 5 in 49 vs 46 of 100 weightings.
- **Lock it in:** ArchUnit test: TeamResource has no repository access and at most 3 injected services (`guardrails/file-0dc58104.java`).
- **Since A (genealogy):** new since A.
- **Caused by:** [PR #14574](https://github.com/ls1intum/Artemis/pull/14574) (2026-11-10): +5 complexity (WMC), +48 lines; [PR #14370](https://github.com/ls1intum/Artemis/pull/14370) (2026-10-30): +4 complexity (WMC), +1 routes, +16 lines; [PR #12317](https://github.com/ls1intum/Artemis/pull/12317) (2026-03-25): +4 complexity (WMC), +41 lines (+8 more)
- **Changed together in:** [PR #10382](https://github.com/ls1intum/Artemis/pull/10382) (2025-03-17): changed together with a partner file; [PR #10838](https://github.com/ls1intum/Artemis/pull/10838) (2025-05-11): changed together with a partner file; [PR #10549](https://github.com/ls1intum/Artemis/pull/10549) (2025-05-30): changed together with a partner file
- **Improved by:** [PR #10382](https://github.com/ls1intum/Artemis/pull/10382) (2025-03-17): -1 complexity (WMC), -6 lines; [PR #13685](https://github.com/ls1intum/Artemis/pull/13685) (2026-09-16): -2 complexity (WMC), -3 lines
- **AI fix plan:** not shown (no answer: budget reached or API error).

#### 3. AdminCourseResource.java: promiscuous controller, hidden coupling  — FIX
- **Claim:** Modularization (one class serves too many concerns); Information hiding (a change in one silently needs the other) (Aniche et al., EMSE 2018 (>10 routes or >3 services); Mo et al., TSE 2021 (Modularity Violation); Wong et al., ICSE 2011).
- **Grounds:** `src/main/java/de/tum/cit/aet/artemis/admin/web/AdminCourseResource.java:119` 6 routes, 6 injected service types; constructor injects ChannelService, CourseAdminService, CourseDeletionService, CourseOperationProgressService, CourseResetService, SearchableEntityWeaviateService; `src/main/java/de/tum/cit/aet/artemis/admin/web/AdminCourseResource.java:155` endpoint: @PostMapping(value = "courses", consumes = MediaType.MULTIPART_FORM_DATA_VALUE); `src/main/java/de/tum/cit/aet/artemis/admin/web/AdminCourseResource.java:210` endpoint: @GetMapping("courses/for-role-assignment")
- **Backed by 3 of 3 independent sources (witnesses):** team · science · history
  - team: documented rule (not enforced): “RestControllers should not execute business logic but rely on delegation to `@Service` classes”
  - history: 7 changes since A (top quarter starts at 3); 1 later fix(es) trace back to PR #14373 (2026-11-20) that introduced this code; 1 fix(es) since A changed lines first written in 1 PR(s)/commit(s) (SZZ, suspected)
- **Fix like the repo already does:** AdminCleanupResource.java in the same module delegates to 1 service(s) only
- **Fix it while you're there:** open PR(s) #14604, #14610 touch this code.
- **Review with care:** open PR #14604 is among the riskiest 19% of 79 open PRs (43 code files, 6 modules; files-only JIT model, AUC 0.761; suspected).
- **What if (computed by the tool, not the LLM):** split AdminCourseResource.java into 2 controllers by route group, each with <= 10 routes and <= 3 injected services -> 6 routes / 6 services -> about 3 / 3 per controller: every part is under the Aniche et al. bar (> 10 routes or > 3 services); the card keeps modularity_violation and moves from #3 to #74.
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: worsened) · counterfactual ok (not a tangle finding) · cost ok (7 changes since A on its files) · witnesses ok (3 of 3) · team prior ok (team fixed 4 of 35 promiscuous_controller instances present at A (11%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 46 of 100 random weightings of the 5 criteria, #1 in 10; rank range 1–56 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #4 on: changes speeding up (trend); in the top 5 in 46 vs 37 of 100 weightings.
- **LLM judgment (3/3 samples agree, citations checked):** AdminCourseResource is a promiscuous controller, with 6 routes and 6 injected service types spanning course, communication, and global search concerns, indicating hidden coupling that can make changes harder to isolate; split it first into focused controllers around those responsibilities. The constructor’s broad dependency set is visible at lines 119–121.
- **Lock it in:** ArchUnit test: AdminCourseResource has no repository access and at most 3 injected services (`guardrails/file-6f4670d4.java`).
- **Since A (genealogy):** already there at A, worse now.
- **Caused by:** [PR #11885](https://github.com/ls1intum/Artemis/pull/11885) (2025-12-28): +2 routes, +2 injected services; [PR #14070](https://github.com/ls1intum/Artemis/pull/14070) (2026-10-06): +1 routes; [PR #10942](https://github.com/ls1intum/Artemis/pull/10942) (2025-06-02): +3 injected services
- **Changed together in:** [PR #10942](https://github.com/ls1intum/Artemis/pull/10942) (2025-06-02): changed together with a partner file; [PR #10962](https://github.com/ls1intum/Artemis/pull/10962) (2025-06-15): changed together with a partner file; [PR #12720](https://github.com/ls1intum/Artemis/pull/12720) (2026-05-22): changed together with a partner file
- **Improved by:** [PR #12788](https://github.com/ls1intum/Artemis/pull/12788) (2026-08-01): -1 routes, -1 injected services; [PR #10616](https://github.com/ls1intum/Artemis/pull/10616) (2025-04-02): -1 injected services
- **Existed before A:** routes 4 -> 6, injected services 5 -> 6
- **AI fix plan:** not shown (no answer: budget reached or API error).

#### 4. FileResource.java: brain controller, promiscuous controller, god class, hidden coupling  — FIX
- **Claim:** Abstraction (business logic in the web layer); Modularization (one class serves too many concerns); Modularization (multifaceted abstraction); Information hiding (a change in one silently needs the other) (Aniche et al., EMSE 2018 (Brain Controller; WMC role bar); Aniche et al., EMSE 2018 (>10 routes or >3 services); Lanza & Marinescu 2006 (God Class, approximated: WMC>=47, fan-out>5); Mo et al., TSE 2021 (Modularity Violation); Wong et al., ICSE 2011).
- **Grounds:** `src/main/java/de/tum/cit/aet/artemis/core/web/FileResource.java:773` WMC 92 > repo bar 46; method buildAttachmentFileResponse (CCN 11); `src/main/java/de/tum/cit/aet/artemis/core/web/FileResource.java:184` 18 routes, 4 injected service types; endpoint: @PostMapping(value = "markdown-file-upload", produces = MediaType.APPLICATION_JS; `src/main/java/de/tum/cit/aet/artemis/core/web/FileResource.java:517` method getLecturePdfAttachmentsMerged (CCN 9)
- **Backed by 3 of 3 independent sources (witnesses):** team · science · history
  - team: documented rule (not enforced): “RestControllers should not execute business logic but rely on delegation to `@Service` classes”
  - history: 28 changes since A (top quarter starts at 3); 6 bug-fix commit touches (extra evidence only); 2 later fix(es) trace back to PR #10533 (2025-04-14) that introduced this code; 9 fix(es) since A changed lines first written in 30 PR(s)/commit(s) (SZZ, suspected)
- **Fix like the repo already does:** PublicUserJwtResource.java in the same module delegates to 3 service(s) only
- **Fix it while you're there:** open PR(s) #14757 touch this code.
- **Review with care:** open PR #14757 is among the riskiest 1% of 79 open PRs (98 code files, 7 modules; files-only JIT model, AUC 0.761; suspected).
- **What if (computed by the tool, not the LLM):** move the 3 repository call site(s) (UserRepository, CourseRepository, QuizQuestionRepository) and the logic around them from FileResource.java into FileService -> WMC 92 -> 45 (moving buildAttachmentFileResponse(), getLecturePdfAttachmentsMerged(), buildFileResponse() and 6 more = 47 complexity points) is under the role bar 46 frozen on A: no longer a brain controller, and under the god-class bar 47; the card keeps promiscuous_controller, modularity_violation and stays #5: its witnesses, change cost and blast radius do not change.
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: worsened) · counterfactual ok (not a tangle finding) · cost ok (28 changes since A on its files) · witnesses ok (3 of 3) · team prior ok (team fixed 1 of 10 brain_controller instances present at A (10%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 37 of 100 random weightings of the 5 criteria, #1 in 5; rank range 1–8 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **Why above the next:** ranks above #5 on: more independent sources (witnesses), cheaper to fix (effort); in the top 5 in 37 vs 37 of 100 weightings.
- **LLM judgment (2/3 samples agree, citations checked):** FileResource is a highly coupled, multi-responsibility controller (WMC 92, fan-out 51, 18 routes, and 3 co-changes across server/core and server/lecture), mixing file-download response handling with lecture-specific authorization and PDF merging; this makes changes more likely to affect unrelated responsibilities. First separate lecture attachment endpoints and logic from core file handling, then simplify the download response construction.
- **Lock it in:** ArchUnit test: FileResource has no repository access and at most 3 injected services (`guardrails/file-d7384177.java`).
- **Since A (genealogy):** already there at A, worse now.
- **Caused by:** [PR #13242](https://github.com/ls1intum/Artemis/pull/13242) (2026-07-15): +10 complexity (WMC), +40 lines; [PR #14574](https://github.com/ls1intum/Artemis/pull/14574) (2026-11-10): +8 complexity (WMC), +53 lines; commit cc38515e (2025-12-19): +4 complexity (WMC), +36 lines (+20 more)
- **Changed together in:** [PR #10900](https://github.com/ls1intum/Artemis/pull/10900) (2025-05-23): changed together with a partner file; [PR #10893](https://github.com/ls1intum/Artemis/pull/10893) (2025-05-23): changed together with a partner file; [PR #10575](https://github.com/ls1intum/Artemis/pull/10575) (2025-05-25): changed together with a partner file
- **Improved by:** [PR #14370](https://github.com/ls1intum/Artemis/pull/14370) (2026-10-30): -8 complexity (WMC), -2 routes, -1 injected services, -77 lines; [PR #13686](https://github.com/ls1intum/Artemis/pull/13686) (2026-09-07): -3 complexity (WMC), -1 routes, -29 lines
- **Existed before A:** complexity (WMC) 60 -> 92, routes 19 -> 18, injected services 6 -> 4, lines 751 -> 998
- **AI fix plan:** not shown (no answer: budget reached or API error).

### Decide (1)

#### 5. LocalCITriggerService.java: god class, hidden coupling  — DECISION NEEDED
- **Claim:** Modularization (multifaceted abstraction); Information hiding (a change in one silently needs the other) (Lanza & Marinescu 2006 (God Class, approximated: WMC>=47, fan-out>5); Mo et al., TSE 2021 (Modularity Violation); Wong et al., ICSE 2011).
- **Grounds:** `src/main/java/de/tum/cit/aet/artemis/localci/service/LocalCITriggerService.java:264` WMC 61, fan-out 46; method triggerBuild (CCN 13); `src/main/java/de/tum/cit/aet/artemis/localci/service/LocalCITriggerService.java:375` method getRepositoryInfo (CCN 9); `src/main/java/de/tum/cit/aet/artemis/localci/service/LocalCITriggerService.java:67` changed together 3x, no import either way
- **Backed by 2 of 3 independent sources (witnesses):** science · history
  - history: 3 changes since A (top quarter starts at 3); 2 later fix(es) trace back to PR #10549 (2025-05-30) that introduced this code; 16 fix(es) since A changed lines first written in 41 PR(s)/commit(s) (SZZ, suspected)
- **Fix it while you're there:** open PR(s) #13560, #13840, #14170, #14514, #14821 touch this code.
- **Review with care:** open PR #13840 is among the riskiest 10% of 79 open PRs (78 code files, 15 modules; files-only JIT model, AUC 0.761; suspected).
- **What if (computed by the tool, not the LLM):** split LocalCITriggerService.java: extract triggerBuild(), determinePriority() (2 method(s), 22 complexity points) into a new class -> WMC 61 -> 39 (< 47, Lanza-Marinescu bar): no longer a god class; the card keeps modularity_violation and stays #6: its witnesses, change cost and blast radius do not change.
- **Gates:** contract ok (not allowed by any repo rule) · lineage ok (genealogy vs A: born) · counterfactual ok (not a tangle finding) · cost ok (3 changes since A on its files) · witnesses ok (2 of 3) · team prior ok (team fixed 4 of 48 god_class instances present at A (8%) by B: this kind does get fixed) · deliberate ok (no documented trade-off (PR text, code comment, commit message))
- **Certainty:** top 5 in 37 of 100 random weightings of the 5 criteria, #1 in 10; rank range 2–31 when the change history is resampled (wide: rank uncertain); Pareto tier 1 (1 = nothing beats it on every criterion).
- **LLM judgment (3/3 samples agree, citations checked):** LocalCITriggerService is a high-complexity, high-fan-out class (fan-out 46, 566 LOC, 21 methods, WMC 61) whose build-trigger flow handles commit selection, build-data assembly, persistence, and queueing, while 3 co-changes across localci and localvc indicate hidden coupling. This increases change impact and maintenance risk; first extract focused collaborators for build-job preparation and repository-info resolution, then address the cross-module coupling.
- **Decision:** Split LocalCITriggerService (WMC 61) into cohesive services, or declare it a core service?
  - **Split into services:** the tool will move the finding to Fix and track the split until the measured complexity falls.
  - **Declare a core service:** the tool will move the finding to Appeals as a deliberate trade-off.
- **Since A (genealogy):** new since A.
- **Caused by:** [PR #13828](https://github.com/ls1intum/Artemis/pull/13828) (2026-10-16): +6 complexity (WMC), +22 lines; [PR #12265](https://github.com/ls1intum/Artemis/pull/12265) (2026-03-30): +5 complexity (WMC), +56 lines; [PR #13561](https://github.com/ls1intum/Artemis/pull/13561) (2026-08-25): +5 complexity (WMC), +31 lines (+12 more)
- **Changed together in:** [PR #10603](https://github.com/ls1intum/Artemis/pull/10603) (2025-04-02): changed together with a partner file; [PR #10954](https://github.com/ls1intum/Artemis/pull/10954) (2025-06-03): changed together with a partner file; [PR #10962](https://github.com/ls1intum/Artemis/pull/10962) (2025-06-15): changed together with a partner file
- **Improved by:** [PR #10395](https://github.com/ls1intum/Artemis/pull/10395) (2025-03-11): -1 complexity (WMC), -17 lines; [PR #12911](https://github.com/ls1intum/Artemis/pull/12911) (2026-06-28): -5 complexity (WMC), -10 lines
- **AI fix plan:** not shown (no answer: budget reached or API error).

## Modules at a glance

Purpose quoted from the repo; LLM summaries only where no sentence defines the module, quote-locked

33 passports: quoted 26, LLM 6, no purpose 1; quotes checked 6/10, dropped 4.

| Module | Purpose | Rung | Born / extracted | In / out | Rule breaks |
|---|---|---|---|---:|---:|
| `server/core` | The server/core module serves the Model Context Protocol at `/api/core/agent/mcp`. (`documentation/docs/admin/agent-access.mdx:81`) | summarised by LLM | existed at A, files 337 → 530 | 33 / 25 | 0 |
| `server/hyperion` | Hyperion extends Artemis with AI-assisted authoring features. (`documentation/docs/admin/hyperion.mdx:11`) | quoted | born after A (PR #11284), files 0 → 411 | 4 / 19 | 0 |
| `server/programming` | Programming submissions are built, tested, and analyzed automatically; quizzes are evaluated on submission; text and modeling exercises combine manual assessment with feedback suggestions. (`documentation/docs/about/intro.mdx:41`) | quoted | existed at A, files 333 → 267 | 22 / 21 | 2 |
| `server/iris` | Iris is Artemis's AI tutor, powered by [Pyris](https://github.com/ls1intum/edutelligence) (subdirectory `iris/`), a separate microservice living in a separate repository (`ls1intum/edutelligence`). (`documentation/docs/developer/e2e-testing-iris.mdx:17`) | quoted | existed at A, files 165 → 261 | 12 / 16 | 1 |
| `server/exercise` | Exercises that exist already are checked the next time they are saved. (`documentation/docs/admin/production-setup/localci-build-environment.mdx:209`) | quoted | existed at A, files 81 → 248 | 27 / 24 | 1 |
| `server/assessment` | Assessment shows instructors how far marking has progressed across every manually assessed exercise in a course. (`documentation/docs/instructor/assessment-grading/assessment.mdx:56`) | summarised by LLM | existed at A, files 119 → 216 | 22 / 17 | 0 |
| `server/atlas` | The Atlas agent uses a language model to build the competency network of your course and to keep it current. (`documentation/docs/instructor/analytics/atlas-agent.mdx:11`) | quoted | existed at A, files 116 → 215 | 17 / 15 | 0 |
| `server/quiz` | Quiz Generation builds structured prompts, calls the LLM provider through its service, and parses and validates the responses into valid Artemis questions. (`documentation/docs/developer/hyperion/quiz-generation.mdx:23`) | quoted | existed at A, files 85 → 215 | 13 / 13 | 0 |
| `server/exam` | Exam mode (feature name in governance.mdx) (`documentation/docs/about/governance.mdx:76`) | quoted | existed at A, files 57 → 201 | 19 / 18 | 0 |
| `server/notification` | Notification (feature name in governance.mdx) (`documentation/docs/about/governance.mdx:92`) | quoted | extracted from server/communication after A, files 0 → 164 | 20 / 13 | 0 |
| `server/communication` | Communication: a welcome announcement, threads with replies and, if the plagiarism module is enabled, reactions in the course channels, direct messages between `demo_student` and `demo_tutor`, and FAQs. (`documentation/docs/developer/setup.mdx:510`) | quoted | existed at A, files 176 → 152 | 23 / 12 | 0 |
| `server/account` | The Account Information page shows Email change waiting for confirmation, which of the two addresses is confirmed and which is not confirmed yet, and until when the links are valid. (`documentation/docs/student/getting-started/account.mdx:35`) | quoted | extracted from server/core after A, files 0 → 150 | 27 / 16 | 7 |
| `server/lecture` | Lectures: the past lectures `Software Architecture`, `Algorithms and Complexity` and `Object-Oriented Modeling`, each with a text unit, a link to further reading and its exercises, and slides for `Software Architecture`. (`documentation/docs/developer/setup.mdx:507`) | quoted | existed at A, files 41 → 149 | 19 / 11 | 0 |
| `server/course` | The Course Reset operation allows administrators to clear all student data from a course while preserving the course structure. (`documentation/docs/admin/course-management.mdx:12`) | quoted | extracted from server/core after A, files 0 → 148 | 28 / 23 | 0 |
| `server/admin` | ADMIN: can administer the server, manage non-admin accounts, and create courses; the additional security privileges of Super Admin remain separate (`documentation/docs/admin/access-rights.mdx:22`) | quoted | extracted from server/core after A, files 0 → 144 | 12 / 22 | 0 |
| `server/globalsearch` | Artemis's keyword and semantic search feature (global search) uses Weaviate independently of Iris. (`documentation/docs/admin/extension-services.mdx:78`) | summarised by LLM | born after A (PR #12127), files 0 → 103 | 9 / 13 | 0 |
| `server/localci` | LocalCI supports every language that Jenkins supports and more. (`documentation/docs/admin/jenkins-to-localci-migration.mdx:48`) | quoted | extracted from server/programming after A, files 0 → 101 | 11 / 12 | 1 |
| `server/localvc` | LocalVC stays: it is the version control system of both the Integrated Code Lifecycle and the Jenkins setup, and only Jenkins as a build system goes away. (`documentation/docs/about/roadmap.mdx:74`) | quoted | extracted from server/programming after A, files 0 → 78 | 14 / 10 | 7 |
| `server/plagiarism` | Plagiarism checks (feature name in governance.mdx) (`documentation/docs/about/governance.mdx:85`) | quoted | existed at A, files 42 → 71 | 12 / 10 | 0 |
| `server/buildagent` | Build agents are excluded when they are registered with an address. (`documentation/docs/admin/scaling.mdx:241`) | quoted | existed at A, files 31 → 55 | 6 / 7 | 0 |
| `server/text` | Text exercises: Consider only submissions that have at least as many words as the specified value. (`documentation/docs/instructor/assessment-grading/plagiarism-check.mdx:66`) | quoted | existed at A, files 24 → 55 | 13 / 13 | 2 |
| `server/tutorialgroup` | Tutorial groups are a learning strategy where students teach and learn from each other in small groups (20-30). (`documentation/docs/instructor/communication-support/tutorial-groups.mdx:24`) | quoted | existed at A, files 35 → 54 | 9 / 6 | 0 |
| `server/modeling` | Modeling exercises: Consider only submissions that have at least as many modeling elements as the specified value. (`documentation/docs/instructor/assessment-grading/plagiarism-check.mdx:64`) | quoted | existed at A, files 130 → 49 | 12 / 12 | 1 |
| `server/lti` | LTI (Learning Tools Interoperability) is a standard developed by 1EdTech , allowing different learning platforms and tools to work together seamlessly. (`documentation/docs/instructor/integrations/lti-configuration.mdx:46`) | quoted | existed at A, files 32 → 46 | 8 / 10 | 0 |
| `server/aiworker` | The AI Worker module loads AI Worker services and the selected workload. (`documentation/docs/developer/hyperion/worker-modules.mdx:29`) | summarised by LLM | born after A (PR #13826), files 0 → 45 | 3 / 3 | 0 |
| `server/fileupload` | File Upload Exercises: Submit files such as documents, images, or other content (`documentation/docs/student/exercises/intro.mdx:26`) | quoted | existed at A, files 19 → 39 | 10 / 12 | 0 |
| `server/deimos` | Deimos is an instructor-facing tool that screens programming exercise participations for signs of malicious intent against the CI infrastructure, such as code execution exploits, resource abuse, data exfiltration, sandbox escape, and shell injection. (`documentation/docs/admin/deimos.mdx:11`) | quoted | born after A (PR #13140), files 0 → 38 | 2 / 7 | 0 |
| `server/videosource` | The supplied docs do not specify this module’s purpose; they only name GocastCourseBinding and VideoSourceResolverService. | summarised by LLM | born after A (PR #12543), files 0 → 32 | 3 / 3 | 0 |
| `server/athena` | Athena is an EduTelligence assessment service that Artemis uses for configured feedback-suggestion modules and related assessment workflows. (`documentation/docs/admin/extension-services.mdx:82`) | quoted | existed at A, files 25 → 31 | 7 / 11 | 0 |
| `server/jenkins` | Jenkins is then reachable under http://localhost:8082/, and you can log in using the credentials specified in `jenkins-casc-config-localvc.yml` (defaults to `artemis_admin` as both username and password). (`documentation/docs/admin/jenkins-localvc.mdx:161`) | quoted | extracted from server/programming after A, files 0 → 18 | 2 / 4 | 0 |
| `server/calendar` | `CALENDAR`: Month, week and day views of course events, and the calendar subscription. (`documentation/docs/developer/feature-usage-catalogue.mdx:68`) | quoted | born after A (PR #12681), files 0 → 10 | 5 / 12 | 0 |
| `server/demo` | It creates whatever is missing of the demo course and leaves everything that already exists untouched. (`documentation/docs/developer/setup.mdx:493`) | summarised by LLM | born after A (PR #13416), files 0 → 4 | 0 / 15 | 0 |
| `server/config` | No purpose found | no purpose found | born after A, files 0 → 1 | 1 / 1 | 0 |

## Guardrails: lock in each fix

7 ready-to-merge rule(s) in the repo's own mechanism; index: `guardrails/guardrails.md`.

- **FileUploadSubmissionResource.java: promiscuous controller, hidden coupling** (ArchUnit): ArchUnit test: FileUploadSubmissionResource has no repository access and at most 3 injected services — `guardrails/file-4354d112.java`
- **TeamResource.java: brain controller, promiscuous controller, god class, hidden coupling** (ArchUnit): ArchUnit test: TeamResource has no repository access and at most 3 injected services — `guardrails/file-0dc58104.java`
- **AdminCourseResource.java: promiscuous controller, hidden coupling** (ArchUnit): ArchUnit test: AdminCourseResource has no repository access and at most 3 injected services — `guardrails/file-6f4670d4.java`
- **AccountResource.java: promiscuous controller, hidden coupling** (ArchUnit): ArchUnit test: AccountResource has no repository access and at most 3 injected services — `guardrails/file-ad44dc23.java`
- **FileResource.java: brain controller, promiscuous controller, god class, hidden coupling** (ArchUnit): ArchUnit test: FileResource has no repository access and at most 3 injected services — `guardrails/file-d7384177.java`
- **ParticipationTeamWebsocketService.java: brain controller, god class, hidden coupling** (ArchUnit): ArchUnit test: ParticipationTeamWebsocketService has no repository access — `guardrails/file-cc224f59.java`
- **Spring RestTemplate -> RestClient** (ArchUnit): ArchUnit: ban RestTemplate (use RestClient); passes today — `guardrails/migration-resttemplate-restclient.java`

## Bug archaeology (SZZ, suspected)

- B-SZZ (blame -w at the fix's parent) + R-SZZ (most recent candidate) + PR-SZZ (squash title). suspected (plain SZZ is right about half the time on Java).
- 500 fix commits analysed (cap 500, most recent first; 590 found by title); 349 changed production Java/TS lines, 6113 lines blamed (461 skipped: merge, bulk/reformat or root commits).
- 999 candidate introducing commits (B-SZZ); 285 most-recent introducers (R-SZZ), 217 of them between A and B; 272 mapped to a PR (95%, PR-SZZ).
- Bugs stay extra evidence (DEC-002): SZZ never creates, removes or ranks a finding.
- PRs whose code later fixes changed most: #10549 (7 fixes) Development: Remove direct relationship between participation and resu; #12317 (5 fixes) Development: Convert multiple controllers to use DTOs and upgrade Hibe; #12335 (5 fixes) General: Improve participation user experience (#12335); #10951 (4 fixes) Development: Defer eager bean initialization and refactor services to ; #8571 (3 fixes) Development: Convert classes into records (#8571)
- Top finding **FileUploadSubmissionResource.java: promiscuous controller, hidden coup**: 2 later fix(es) trace back to PR #10983 (2025-06-23) that introduced this code; 6 fix(es) since A changed lines first written in 7 PR(s)/commit(s) (SZZ, suspected).
- Top finding **TeamResource.java: brain controller, promiscuous controller, god class**: 2 later fix(es) trace back to PR #10549 (2025-05-30) that introduced this code; 6 fix(es) since A changed lines first written in 12 PR(s)/commit(s) (SZZ, suspected).
- Top finding **AdminCourseResource.java: promiscuous controller, hidden coupling**: 1 later fix(es) trace back to PR #14373 (2026-11-20) that introduced this code; 1 fix(es) since A changed lines first written in 1 PR(s)/commit(s) (SZZ, suspected).
- Top finding **FileResource.java: brain controller, promiscuous controller, god class**: 2 later fix(es) trace back to PR #10533 (2025-04-14) that introduced this code; 9 fix(es) since A changed lines first written in 30 PR(s)/commit(s) (SZZ, suspected).
- Top finding **LocalCITriggerService.java: god class, hidden coupling**: 2 later fix(es) trace back to PR #10549 (2025-05-30) that introduced this code; 16 fix(es) since A changed lines first written in 41 PR(s)/commit(s) (SZZ, suspected).
- LLM4SZZ re-rank: on; 9 fix(es) with 2+ candidates in the top findings; cost preview 9 calls, ~12536 in / ~1350 out tokens (claude-haiku-5-5 USD 0.002301, gpt-5-mini USD 0.005834, claude-sonnet-5-5 USD 0.038572). Prompts: `llm4szz_plan.json`. 7 answers passed the citation check, 2 rejected.

## Change risk per commit (JIT, Kamei et al. TSE 2013)

- Kamei et al. TSE 2013 change metrics, L2 logistic regression (numpy), SZZ labels; suspected: labels come from SZZ (about half right on Java); risk is a ranking aid, not a verdict.
- 2265 commits A..B; trained on the oldest 1585 (295 SZZ-blamed), tested on the 680 after 2026-08-26 (56 blamed).
- Test AUC 0.797 (all features), 0.761 (files only), 0.784 (added lines only, LApredict baseline); train AUC 0.779. 0.5 = coin flip. Caveat: test commits near B had less time to be blamed by a later fix, so test labels are incomplete; and big commits have more lines a later fix can blame, so size predicts SZZ labels partly by construction.
- Strongest risk factors (standardised weights): la +0.78, ld +0.42, ndev +0.36, age +0.21.
- Riskiest open PRs (files-only (nf, nd, ns, nuc, ndev, age): the gh cache has file lists, not line counts or authors): #14757 `Development`: Migrate exam mode to generated clie (risk 0.878); #14618 `Development`: Use generated transport for Iris ch (risk 0.876); #14558 `Development`: Use generated transport for file up (risk 0.858); #14640 `Development`: Fix assessment schemas for the gene (risk 0.858); #14403 `Development`: Migrate the notification module to  (risk 0.855)
- Riskiest of the latest commits: #14360 Development: Harden the Deimos malicious participa (risk 0.881, top 1%); #14168 General: Improve the course members page (#14168) (risk 0.845, top 3%); #14778 Development: Fix recurring errors in quiz submissi (risk 0.738, top 12%).

## PR X-ray (Java call graph)

- Not run: not installed.

## External tools (triangulation)

Skipped: precision fast (run with `--precision precise`; install with `scripts/install_tools.sh`).

## Security: known vulnerabilities in libraries (OSV.dev)

- **A:** 213 vulnerable of 2079 libraries (24 critical, 113 high, 64 moderate, 12 low); 154 ship to users.
- **B:** 52 vulnerable of 1648 libraries (6 critical, 31 high, 12 moderate, 3 low); 52 ship to users.
- **Change:** 36 new, 139 fixed, 55 upgraded but still vulnerable, 3 not verifiable.

- **CRITICAL** `io.netty:netty-handler@4.1.92.Final`: CVE-2026-75595, CVE-2026-44249, CVE-2025-24970 — Netty: SNI Routing Bypass via Fragmented TLS ClientHello Causing Fallback to Default SslContext; EPSS 0.02. Fixed in 4.1.118.Final, 4.1.135.Final, 4.1.137.Final, 4.1.94.Final. pulled in via com.bucket4j:bucket4j_jdk17-redisson@8.22.0 -> org.redisson:redisson@3.21.0; brought in by [PR #14534](https://github.com/ls1intum/Artemis/pull/14534) (2026-11-07); exposed 20 days. (`build.gradle:720`)
- **CRITICAL** `org.springframework.security:spring-security-web@6.3.2`: CVE-2024-38821, CVE-2026-22732, CVE-2026-47838 — Spring Security vulnerable to Authorization Bypass of Static Resources in WebFlux Applications; EPSS 0.02. Fixed in 5.7.13, 5.8.15, 6.0.13, 6.1.11. used by 39 file(s) in server/account, server/admin, server/core, server/exam (heuristic match); present before A; exposed 637 days. (`build.gradle:529`)
- **CRITICAL** `org.redisson:redisson@3.21.0`: CVE-2023-42809 — Redisson vulnerable to Deserialization of Untrusted Data; EPSS 0.01. Fixed in 3.22.0. used by 12 file(s) in server/config, server/core (heuristic match); brought in by [PR #14534](https://github.com/ls1intum/Artemis/pull/14534) (2026-11-07); exposed 20 days. (`build.gradle:720`)
- **CRITICAL** `org.bouncycastle:bcprov-jdk18on@1.82`: CVE-2025-14813, CVE-2026-8763, CVE-2026-5598 — Bouncy Castle for Java GOST 28147 CTR mode reuses keystream after 255 blocks; EPSS 0.01. Fixed in 1.80.2, 1.81.1, 1.84, 1.85. pulled in via com.github.docker-java:docker-java-core@3.7.1 -> org.bouncycastle:bcpkix-jdk18on@1.82 -> org.bouncycastle:bcutil-jdk18on@1.82; brought in by [PR #12344](https://github.com/ls1intum/Artemis/pull/12344) (2026-03-21); exposed 224 days. (`build.gradle:579`)
- **CRITICAL** `io.netty:netty-handler@4.2.15.Final`: CVE-2026-75595, CVE-2026-75596 — Netty: SNI Routing Bypass via Fragmented TLS ClientHello Causing Fallback to Default SslContext; EPSS 0.01. Fixed in 4.1.137.Final, 4.2.17.Final. pulled in via org.redisson:redisson-spring-boot-starter@4.8.0 -> org.redisson:redisson@4.8.0; org.redisson:redisson-spring-boot-starter is used by 2 file(s); brought in by [PR #14124](https://github.com/ls1intum/Artemis/pull/14124) (2026-10-12); exposed 46 days. (`build.gradle:632`)
- **CRITICAL** `org.springframework.security:spring-security-web@7.0.2`: CVE-2026-22732, CVE-2026-22747, CVE-2026-41706 — Spring Security HTTP Headers Are not Written Under Some Conditions; EPSS 0.00. Fixed in 6.5.11, 6.5.9, 7.0.4, 7.0.5. used by 39 file(s) in server/account, server/admin, server/core, server/exam (heuristic match); brought in by commit 64ebfa18 (2026-03-02); exposed 252 days. (`build.gradle:701`)
- **HIGH** `com.fasterxml.jackson.core:jackson-databind@2.12.7.1`: CVE-2026-91777, CVE-2026-54512, CVE-2026-54513 — jackson-databind quadratic forward-reference completion; EPSS 0.01. Fixed in 2.14.0, 2.18.10, 2.18.11, 2.18.8. pulled in via io.jsonwebtoken:jjwt-jackson@0.13.0; present before A; exposed 157 days. (`build.gradle:764`)
- **HIGH** `com.fasterxml.jackson.core:jackson-databind@2.14.1`: CVE-2026-91777, CVE-2026-54512, CVE-2026-68497 — jackson-databind quadratic forward-reference completion; EPSS 0.01. Fixed in 2.18.10, 2.18.11, 2.18.8, 2.18.9. pulled in via org.codeability:SharingPluginPlatformAPI@1.2.1 -> org.gitlab4j:gitlab4j-api@5.8.0 -> org.glassfish.jersey.media:jersey-media-json-jackson@2.39.1; present before A; exposed 157 days. (`build.gradle:413`)
- **HIGH** `com.fasterxml.jackson.core:jackson-databind@2.14.2`: CVE-2026-91777, CVE-2026-54512, CVE-2026-68497 — jackson-databind quadratic forward-reference completion; EPSS 0.01. Fixed in 2.18.10, 2.18.11, 2.18.8, 2.18.9. pulled in via com.bucket4j:bucket4j_jdk17-redisson@8.22.0 -> org.redisson:redisson@3.21.0; brought in by [PR #14534](https://github.com/ls1intum/Artemis/pull/14534) (2026-11-07); exposed 20 days. (`build.gradle:720`)
- **HIGH** `com.fasterxml.jackson.core:jackson-databind@2.20.1`: CVE-2026-91777, CVE-2026-54512, CVE-2026-68497 — jackson-databind quadratic forward-reference completion; EPSS 0.01. Fixed in 2.18.10, 2.18.11, 2.18.8, 2.18.9. pulled in via com.github.docker-java:docker-java-core@3.7.1; brought in by [PR #12344](https://github.com/ls1intum/Artemis/pull/12344) (2026-03-21); exposed 157 days. (`build.gradle:579`)

Fixed or changed since A: `com.hazelcast:hazelcast@5.4.0` (critical) upgraded by commit bbcbc986 (2025-03-09) before the advisory was public; `com.hazelcast:hazelcast@5.5.0` (critical) upgraded by [PR #12051](https://github.com/ls1intum/Artemis/pull/12051) (2026-02-03) before the advisory was public; `org.apache.tomcat.embed:tomcat-embed-core@10.1.36` (critical) removed by commit bbcbc986 (2025-03-09) before the advisory was public; `org.springframework:spring-webmvc@6.0.2` (critical) upgraded by commit bbcbc986 (2025-03-09), after 9 days exposed; `org.springframework:spring-webmvc@6.2.3` (critical) upgraded by commit 12c3db83 (2025-03-15) before the advisory was public; `org.thymeleaf:thymeleaf@3.1.3.RELEASE` (critical) removed by commit bbcbc986 (2025-03-09) before the advisory was public; `org.thymeleaf:thymeleaf-spring6@3.1.3.RELEASE` (critical) removed by commit bbcbc986 (2025-03-09) before the advisory was public; `websocket-driver@0.7.4` (critical) removed by commit 02e856ed (2026-06-19) before the advisory was public

_Java: libraries pulled in by your direct ones come from deps.dev, resolved per library (approximate: your BOM/overrides are not applied)._
_0 of 52 vulnerable libraries are dev/build-only (tests, tooling): they do not ship to users (Pashchenko et al., ESEM 2018)._
_A known-vulnerable library is not automatically exploitable here; 'used by' shows where it is imported. KEV = exploited in the wild (CISA); EPSS = modelled chance of exploitation in 30 days (FIRST)._

- AI fix plans: on; 5 top finding(s); cost preview 5 calls, ~17439 in / ~3500 out tokens (claude-haiku-5-5 USD 0.004158, gpt-5-mini USD 0.01136, claude-sonnet-5-5 USD 0.069878). Prompts: `fix_plan_plan.json`. 0 ok, 0 partial, 0 rejected, 5 without answer.

## Gates that use the team's own behaviour

- **Team-fix prior** (threshold: >= 10 instances at A, < 5% fixed by B, >= 6 months; never against a team-rule witness): 21 finding(s) to Appeals: brain_repository 21 (team fixed 0 of 11 at A).
- **Deliberate trade-off** (PR text, code comment, commit message): 0 finding(s) became DECISION (deliberate).
- **User appeals** ("not useful"): 0 of 511 shown findings (0.0%; Google's Tricorder keeps this under 10%).

## What if: the fix and its effect, first 15 ranked findings (computed by the tool, not the LLM)

- #1 FileUploadSubmissionResource.java: promiscuous controller, hidden coupling: split FileUploadSubmissionResource.java into 2 controllers by route group, each with <= 10 routes and <= 3 injected services -> 7 routes / 4 services -> about 4 / 2 per controller: every part is under the Aniche et al. bar (> 10 routes or > 3 services); the card keeps modularity_violation and moves from #1 to #68.
- #2 TeamResource.java: brain controller, promiscuous controller, god class, hidden coupling: move the 6 repository call site(s) (UserRepository, TeamScoreRepository, CourseRepository and 3 more) and the logic around them from TeamResource.java into TeamService -> WMC 57 -> 42 (moving updateTeam() = 15 complexity points) is under the role bar 46 frozen on A: no longer a brain controller, and under the god-class bar 47; the card keeps promiscuous_controller, modularity_violation and stays #2: its witnesses, change cost and blast radius do not change.
- #3 AdminCourseResource.java: promiscuous controller, hidden coupling: split AdminCourseResource.java into 2 controllers by route group, each with <= 10 routes and <= 3 injected services -> 6 routes / 6 services -> about 3 / 3 per controller: every part is under the Aniche et al. bar (> 10 routes or > 3 services); the card keeps modularity_violation and moves from #3 to #74.
- #4 AccountResource.java: promiscuous controller, hidden coupling: split AccountResource.java into 3 controllers by route group, each with <= 10 routes and <= 3 injected services -> 11 routes / 9 services -> about 4 / 3 per controller: every part is under the Aniche et al. bar (> 10 routes or > 3 services); the card keeps modularity_violation and moves from #4 to #84.
- #5 FileResource.java: brain controller, promiscuous controller, god class, hidden coupling: move the 3 repository call site(s) (UserRepository, CourseRepository, QuizQuestionRepository) and the logic around them from FileResource.java into FileService -> WMC 92 -> 45 (moving buildAttachmentFileResponse(), getLecturePdfAttachmentsMerged(), buildFileResponse() and 6 more = 47 complexity points) is under the role bar 46 frozen on A: no longer a brain controller, and under the god-class bar 47; the card keeps promiscuous_controller, modularity_violation and stays #5: its witnesses, change cost and blast radius do not change.
- #6 LocalCITriggerService.java: god class, hidden coupling: split LocalCITriggerService.java: extract triggerBuild(), determinePriority() (2 method(s), 22 complexity points) into a new class -> WMC 61 -> 39 (< 47, Lanza-Marinescu bar): no longer a god class; the card keeps modularity_violation and stays #6: its witnesses, change cost and blast radius do not change.
- #7 ParticipationTeamWebsocketService.java: brain controller, god class, hidden coupling: move the 3 repository call site(s) (UserRepository, ExerciseRepository, StudentParticipationRepository) and the logic around them from ParticipationTeamWebsocketService.java into a separate service class -> WMC 48 -> 38 (moving updateSubmission() = 10 complexity points) is under the role bar 46 frozen on A: no longer a brain controller, and under the god-class bar 47; the card keeps modularity_violation and moves from #7 to #88.
- #8 UserRepository.java: crossing, fat repository, hidden coupling, unstable interface: put a stable interface in front of UserRepository.java and point its 33 co-changing dependents (SAML2Service.java, ArtemisPasskeyWebAuthnConfigurer.java, ArtemisWebAuthnConfigurer.java and 5 more) at it -> co-changing dependents 33 -> 0 (bar 5): no longer an unstable interface; its 284 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; the card keeps fat_repository, modularity_violation and moves from #8 to #7.
- #9 ExerciseMappingToolsService.java: god class, hidden coupling: split ExerciseMappingToolsService.java: extract previewExerciseCompetencyMapping() (1 method(s), 12 complexity points) into a new class -> WMC 48 -> 36 (< 47, Lanza-Marinescu bar): no longer a god class; the card keeps modularity_violation and stays #9: its witnesses, change cost and blast radius do not change.
- #10 result.utils.ts: god class, unstable interface: split result.utils.ts (34 methods, WMC 173) into 4 classes along its method groups -> WMC about 44 per class (< 47, Lanza-Marinescu bar): no longer a god class; the card keeps unstable_interface and stays #10: its witnesses, change cost and blast radius do not change.
- #11 CourseRepository.java: crossing, fat repository, hidden coupling, unstable interface: put a stable interface in front of CourseRepository.java and point its 14 co-changing dependents (AdminCourseResource.java, MetricsBean.java, CourseArchiveService.java and 5 more) at it -> co-changing dependents 14 -> 0 (bar 5): no longer an unstable interface; its 128 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; the card keeps fat_repository, modularity_violation and moves from #11 to #19.
- #12 Constants.java: hidden coupling: make the coupling explicit: add an interface or an import between Constants.java (server/core) and RepositoryResource.java (server/programming), or move the shared logic into one module -> the 5 co-changes get a visible dependency: no longer hidden coupling; the card keeps modularity_violation and moves from #12 to #92.
- #13 AuthorizationCheckService.java: god class, web types in service layer, unstable interface: split AuthorizationCheckService.java (92 methods, WMC 227) into 5 classes along its method groups -> WMC about 46 per class (< 47, Lanza-Marinescu bar): no longer a god class; the card keeps layer_leak, unstable_interface and stays #13: its witnesses, change cost and blast radius do not change.
- #14 Unstable interface: programming-exercise-build.config.ts: put a stable interface in front of programming-exercise-build.config.ts and point its 8 co-changing dependents (exercise-import-from-file.component.ts, exercise-metadata-conflict-modal.component.ts, exercise-metadata-snapshot-programming.mapper.ts and 5 more) at it -> co-changing dependents 8 -> 0 (bar 5): no longer an unstable interface; its 14 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; it leaves the ranking (#14 -> out).
- #15 ExerciseDateService.java: crossing, god class, unstable interface: put a stable interface in front of ExerciseDateService.java and point its 20 co-changing dependents (AssessmentService.java, ResultService.java, AuthorizationCheckService.java and 5 more) at it -> co-changing dependents 20 -> 0 (bar 5): no longer an unstable interface; its 40 dependents no longer recompile and retest with every change to it; the crossing (if any) goes too; the card keeps god_class and moves from #15 to #34.

## Decisions between A and B (drift is not automatically bad)

- **Angular decorators -> signal APIs**: finishing — old 2193 -> 1 uses, new 577 -> 4474; locked by Legacy Angular decorators (`@Input`, `@Output`, `@ViewChild`, `@ViewChildren`, `@ContentChild`, `@ContentChildren`) must not be used in client code. Use Angular's signal-based APIs instead. → finish it
- **Spring RestTemplate -> RestClient**: finishing — old 106 -> 1 uses, new 6 -> 151 → finish it
- **Boundaries locked:** 12 new module-access rule(s): athena, atlas, exam, fileupload, hyperion, iris, lecture, lti, modeling, plagiarism, text, tutorialgroup
- **Modules:** 17 new declared modules (14 features: calendar, hyperion, videosource each have a server and a client module, shown once in the Judge tab), 20 extracted from existing ones (lineage, not drift).
- **Decision needed:** New, ungoverned integration surface: globalsearch is used by 9 modules.
- **Decision needed:** New, ungoverned integration surface: videosource is used by 3 modules.
- **Decision needed:** New, ungoverned integration surface: calendar is used by 5 modules.
- **Decision needed:** New, ungoverned integration surface: aiworker is used by 3 modules.
- **Self-admitted debt (TODO/FIXME/HACK):** 363 -> 247 comments.
- **Written rules in docs:** 745 rule-like sentences, 80 name an enforcement mechanism.

## Bonus: today's rules applied to March 2025

12 module-access rules exist at B (12 added after A). Import lines breaking them: **201 at A → 1 at B**. States: cleaned, then locked 8, locked with debt left 1, preventive lock 3.

| Rule (module) | Added after A | Breaking import lines A → B | Frozen import lines at B | State |
|---|---|---|---|---|
| exam | yes (2025-04-03, PR #10618) | 52 → 1 | 31 | locked with debt left |
| lecture | yes (2025-04-28, PR #10642) | 34 → 0 | 10 | cleaned, then locked |
| plagiarism | yes (2025-04-02, PR #10617) | 26 → 0 | 6 | cleaned, then locked |
| text | yes (2025-03-11, PR #10257) | 20 → 0 | 10 | cleaned, then locked |
| modeling | yes (2026-01-04, PR #11899) | 19 → 0 | 7 | cleaned, then locked |
| iris | yes (2025-04-01, PR #10619) | 18 → 0 | 4 | cleaned, then locked |
| athena | yes (2025-03-11, PR #10294) | 15 → 0 | 2 | cleaned, then locked |
| lti | yes (2025-04-02, PR #10616) | 10 → 0 | 2 | cleaned, then locked |
| fileupload | yes (2025-04-02, PR #10258) | 7 → 0 | 0 | cleaned, then locked |
| atlas | yes (2025-04-02, PR #10376) | 0 → 0 | 1 | preventive lock |
| hyperion | yes (2026-10-16, PR #13828) | 0 → 0 | 0 | preventive lock |
| tutorialgroup | yes (2025-04-18, PR #10641) | 0 → 0 | 0 | preventive lock |


- **Declared-dependency rule applied to March 2025:** none for this repo: no import line breaks a dependency declared in its npm build files, at A or at B.


## Said vs. Did: what PRs said about structure vs what the graph shows

> LLM on: claims proposed by the LLM (1 answer + verbatim check), checked by git

- **Funnel:** 653 new module dependencies → 158 relocated (moved code or module extraction) → 277 with impact (new direct 2-cycle or rule break) → 224 PRs read (patterns; 30 by the LLM, $0.010983) → top 3.
- **Claims:** 41 found · 7 checkable · 4 hold · 1 contradicted · 0 reversed later · 2 trivially true (never violated) · 34 not checkable.
- **Provenance:** 651/653 new dependencies have a birth commit (99.7%); replayed counts equal B for 848/848 pairs (100.0%, needs ≥ 99%).
- **PR text:** PR text: 224 fetched in 8 GraphQL calls (1.8 s), 0 cached.

### 1. CONTRADICTED: server/programming → server/jenkins ([PR #13739](https://github.com/ls1intum/Artemis/pull/13739))

> “It sits in `core` because the `programming` module cannot depend on `jenkins`, where the equivalent document-builder helper already lives, and because the correct set of properties is not evident from the API: a factory missing one still transforms every well-formed document without complaint.”

- **Measured:** 1 before the PR, 1 import line server/programming → server/jenkins at the merge, 1 at B.
- **At merge** (`f22c7b97`): `src/main/java/de/tum/cit/aet/artemis/programming/service/ProgrammingExerciseExportService.java:4` `import static de.tum.cit.aet.artemis.jenkins.service.JenkinsXmlFileUtils.getDocumentBuilderFactory;`
- **At B** (`d8fc4519`): `src/main/java/de/tum/cit/aet/artemis/programming/service/ProgrammingExerciseExportService.java:4` `import static de.tum.cit.aet.artemis.jenkins.service.JenkinsXmlFileUtils.getDocumentBuilderFactory;`
- **Introduced or moved by** [PR #12810](https://github.com/ls1intum/Artemis/pull/12810) (2026-05-28, module extraction)
- **Documentation:** CONTRADICTS CLAIM · **Impact:** NEW 2-CYCLE
- **Action:** Decide: make the believed boundary real (rule below; it fails today on 1 import line, remove them first), or drop the belief.

### 2. RULE BREAK · NEW 2-CYCLE · GROWTH: server/account → server/core ([PR #12712](https://github.com/ls1intum/Artemis/pull/12712))

- **Measured:** 350 import lines server/account → server/core at B; none at A.
- **At merge** (`845756b0`): `src/main/java/de/tum/cit/aet/artemis/account/config/AccountConfiguration.java:3`
- **At B** (`d8fc4519`): `src/main/java/de/tum/cit/aet/artemis/account/config/AccountConfiguration.java:3` `import static de.tum.cit.aet.artemis.core.config.Constants.PROFILE_CORE;`
- **Introduced or moved by** [PR #12712](https://github.com/ls1intum/Artemis/pull/12712) (2026-05-25, new import); expanded by #12822, #12816, #13169, #12788, #13281
- **Documentation:** UNDOCUMENTED · **Impact:** RULE BREAK, NEW 2-CYCLE, GROWTH
- **Action:** Remove the dependency: 350 import lines break the repo's own module rule.

### 3. RULE BREAK · NEW 2-CYCLE · GROWTH: server/localci → server/programming ([PR #12813](https://github.com/ls1intum/Artemis/pull/12813))

- **Measured:** 215 import lines server/localci → server/programming at B; none at A.
- **At merge** (`60eb59d8`): `src/main/java/de/tum/cit/aet/artemis/localci/domain/BuildJob.java:20`
- **At B** (`d8fc4519`): `src/main/java/de/tum/cit/aet/artemis/localci/domain/BuildJob.java:23` `import de.tum.cit.aet.artemis.programming.domain.RepositoryType;`
- **Introduced or moved by** [PR #12813](https://github.com/ls1intum/Artemis/pull/12813) (2026-05-29, new import); expanded by #12816, #12725, #12911, #13312, #13561
- **Documentation:** UNDOCUMENTED · **Impact:** RULE BREAK, NEW 2-CYCLE, GROWTH
- **Action:** Remove the dependency: 215 import lines break the repo's own module rule.


## Before / after bars (each with its own denominator, no composite score)

- Module rules: 0/18 -> 12/33 server modules
- Largest service-level tangle: 6 modules (35%) -> 11 (41%)
- Change locality: 2.106 -> 2.12 modules per feature commit
- AI-marked commits: see 'Bonus: AI-generated risk (lower bound)'

## Change A -> B

385 -> 851 module dependency pairs: 371 explained by extraction, 244 involve new modules, 38 new between old modules; 187 removed.

## Appeals (rejected candidates and why)

- Crossing: Course.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: QuizExercise.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: Submission.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: DragAndDropQuestion.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: MultipleChoiceQuestion.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: ExerciseSnapshotDTO.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: ProgrammingExercise.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: StudentExam.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: IrisRateLimitService.java — no change since A: nothing is being paid on it right now
- Crossing: Feedback.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: ProgrammingExerciseResponseDTO.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: StudentParticipationDTO.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: SubmittedAnswerFromStudentDTO.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: IrisChatSession.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: ProgrammingExerciseSnapshotDTO.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: PlagiarismDetectionConfigHelper.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: ShortAnswerQuestion.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: QuizQuestion.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: SubmittedAnswer.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: plagiarism-cases.service.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: BuildLogEntryService.java — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: TutorialGroup.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: Result.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: TextExerciseResponseDTO.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: IrisSession.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: UserDTO.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: review-comment-utils.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: exercise-metadata-snapshot.dto.ts — only 1 witness (needs 2 of 3: team, science, history)
- Crossing: Participation.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: Exercise.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Crossing: ProgrammingExerciseRequestDTO.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Hidden coupling: exam-scores-average-scores-graph.component.ts <-> drag-and-drop-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: sca-category-distribution-chart.component.ts <-> short-answer-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: participant-scores-distribution.component.ts <-> drag-and-drop-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: statistics-score-distribution-graph.component.ts <-> drag-and-drop-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: exam-scores-average-scores-graph.component.ts <-> doughnut-chart.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: participant-scores-distribution.component.ts <-> short-answer-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: BuildAgentGitPasswordValidator.java <-> LocalVCBuildAgentCredentialsValidator.java — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: participant-scores-distribution.component.ts <-> statistics-score-distribution-graph.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: quiz-question-pool.types.ts <-> hyperion-quiz-question-pool-api.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: participant-scores-distribution.component.ts <-> multiple-choice-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: sca-category-distribution-chart.component.ts <-> drag-and-drop-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: participant-scores-distribution.component.ts <-> exam-scores-average-scores-graph.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: exam-scores-average-scores-graph.component.ts <-> statistics-score-distribution-graph.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: statistics-score-distribution-graph.component.ts <-> sca-category-distribution-chart.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: quiz-question-pool.component.ts <-> hyperion-quiz-question-pool-api.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: statistics-score-distribution-graph.component.ts <-> short-answer-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: sca-category-distribution-chart.component.ts <-> multiple-choice-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: exam-scores-average-scores-graph.component.ts <-> short-answer-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: PyrisLectureUnitEligibility.java <-> ProcessingStateRecoveryApi.java — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: participant-scores-distribution.component.ts <-> sca-category-distribution-chart.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: exam-scores-average-scores-graph.component.ts <-> multiple-choice-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: programming-exercise-instructor-trigger-build-button.component.ts <-> programming-diff-report-detail.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: PyrisLectureUnitEligibility.java <-> ProcessingStateRecoveryService.java — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: exam-scores-average-scores-graph.component.ts <-> sca-category-distribution-chart.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: doughnut-chart.component.ts <-> sca-category-distribution-chart.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Hidden coupling: statistics-score-distribution-graph.component.ts <-> multiple-choice-question-statistic.component.ts — only 1 witness (needs 2 of 3: team, science, history)
- Breaks the repo's own module rule: ExerciseRepository.java -> exam — imported name is only used in comments / Javadoc: no real dependency
- Unstable interface: LectureUnitProcessingState.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- Unstable interface: Course.java — shared data type (entity / DTO / constants / model): crossing modules through domain and dto types is allowed by the repo's module rule
- … 278 more in judge.json

## Bonus: AI-generated risk (lower bound)

**Verdict:** 96 of 3202 commits after A are AI-marked (3.0%; 0 of them Copilot Autofix). 0 of the top 5 findings are in files that AI-marked commits changed after A (file level, not line level). Too little signal to compare outcomes (needs >= 100 AI-marked commits after A and >= 50 AI-touched production source files in comparable strata; here 96 and 304). Counts only. Lower bound.

- AI-marked commits: 0 from 2024-02-01 up to A (12 full months before A's month, plus A's month up to A), 96 after A (0 Copilot Autofix); bots 0, unknown automation 0.
- Production source files changed after A: 306 AI-touched, 3596 other (304 / 3428 in comparable size x churn x age strata); 303 bulk commits left out.
- AI-instruction files: `AGENTS.md` 2025-12-12 (#11811), `CLAUDE.md` 2026-02-11

Caveats:
- Lower bound (unmarked AI use is invisible): 'other' files can contain AI-written code.
- Signal, not proof: an association after size, churn and age control, not a causal effect.
- AI may be used on newer or different features (new modules, other kinds of work); feature type is not controlled.
- A module about AI features is not the same as code written by AI.
- Copilot Autofix security commits (0) count as AI-marked and are also reported apart.
- Unknown automation (none; 0 commits) is counted in neither group; 0 of its commits carry AI co-author trailers and are not counted as AI-marked.
- Bulk commits (> 60 files: renames, formatting, lint fixes) are left out of exposure, churn and rework for every class: 303 after A, 15 of them AI-marked. Monthly shares still include them.
- Rework starts at each file's first AI-marked change (AI-touched) or first change (other); files whose 90-day window does not fit before B are left out.
- Findings count once, on their primary file; only production source files (code the judge parses) are compared.
- The fix label is a keyword in the commit subject (fix, bug, hotfix, regression), not an issue-tracker label.

### Fair comparison: same developer (twins)

**Insufficient data.** In Artemis, raw counts (all AI-marked vs all unmarked commits after A): fix follow-ups +14.5 pts, rework −3.1 pts. Compared with the same developer's similar unmarked commits (37 twin pairs, 11 developers): rework −3.7 pts (95% CI −7.5 pts to +4.9 pts, grouped by developer). Insufficient data: 37 twin pairs (needs at least 100). The smallest gap this sample could detect is about 8.9 pts. Signal, not proof: unmarked AI use among the twins would hide a difference.

- No agreement check: the same-developer comparison has too little data here.
- Match rate: 41 of 86 eligible AI-marked commits (48%); 37 pairs with a full 30-day window, 11 developers; top 5 developers hold 84% of pairs.

| Outcome | naive: AI-marked vs unmarked [95% CI] | twins: AI-marked vs twin [95% CI, by developer] | twins, not grouped [95% CI] | pairs / developers |
|---|---|---|---|---|
| Rework of added lines within 30 days (primary) | −3.1 pts [−6.9 to +1.2] | −3.7 pts [−7.5 to +4.9] | −3.7 pts [−10.3 to +1.1] | 37 / 11 |
| Fix follow-up within 30 days (secondary) | +14.5 pts [+3.5 to +24.9] | +27.0 pts [+14.9 to +44.1] | +27.0 pts [+8.1 to +43.2] | 37 / 11 |
| Tests changed alongside (secondary) | +9.1 pts [+0.0 to +18.0] | −5.4 pts [−20.0 to +7.1] | −5.4 pts [−16.2 to +5.4] | 37 / 11 |
| Added source lines (secondary) | +1856 lines [+462, +3668] | -142 lines [-511, +2] | -142 lines [-374, +9] | 37 / 11 |

Sensitivity (rework, grouped by developer):
- Only months where under 10% of commits are AI-marked (less hidden AI among twins): −0.9 pts [−4.3 to +7.2], 18 pairs, 9 developers; too few pairs to read
- Top 5 developers (by pairs) left out: +8.9 pts [+1.5 to +17.9], 6 pairs, 6 developers; too few pairs to read
- Loose twins: same developer within 180 days, any area and size (seeded sample of up to 500 pairs): −2.7 pts [−5.5 to +2.5], 73 pairs, 16 developers

Caveats:
- Marked vs unmarked, not proof of who wrote the code: only commits that say so (AI co-author trailers, 'Generated with' lines, AI author names) count as AI-marked. Markers undercount AI use, so some twins are probably AI-assisted too; that pulls the gap towards 0.
- Matched 41 of 86 eligible AI-marked commits (48%); unmatched commits (often big or in areas the developer rarely works in without AI) are not compared.
- Matching holds developer, area and size fixed; commit type and other unmeasured differences remain (the balance table shows the feat/fix shares of both groups).
- In neither group: Copilot Autofix (0), bots and automation such as n8n-cat-bot (0), and commits authored by an AI tool (0).
- Counts here are first-parent commits of B (a merged pull request counts once) with the pre-registered markers; the file-level comparison above counts every non-merge commit with its own markers, so its AI-marked count differs.
- Fix follow-ups and tests changed alongside are secondary outcomes: when most commits of both groups have them (marked saturated) they can hardly differ.
- The naive rework row compares seeded samples of 300 commits per group (git blame is slow), so it moves by a few points when the groups change; the twin rows use every pair.
- Pre-registered: groups, outcomes, matching rule, seeds and decision rule were frozen in git before the out-of-sample run on Artemis; n8n was the development run.
- Differences from the pre-registered script: areas are the nearest package folder in the commit's own tree + language (the script hand-wrote areas for n8n, Keycloak and Artemis); an exploratory gate, added after the pre-registration: fewer than 10 developers in the pairs means insufficient data; A and the history start come from A's commit (the UTC midnight after it; history from the first of the month 7 months earlier) where the script hard-coded 2025-03-01 and 2024-08-01, the same days for --a 2025-03-01; history is read from 00:00 UTC that day while the script's --since=2024-08-01 is read by git at the time of day of the run, so the number of commits read can differ by a few (no pair changes); distinct twins count only pairs with a full 30-day window; additions the script did not have (sensitivity lines, loose-tier rework sample, balance table, example pairs, agreement line); the script's top-file and title-prefix printouts are left out. Run with the script's rules (judge/ai_twin_rules.build_frozen_rules, scripts/ai_twin_check_dev_run.py), this code reproduces its n8n and Artemis numbers exactly.

### Heating up since A (2025-02-28)

Production source files; left out: 1 translation files, 0 tool config files, 0 re-export-only files. Months before A: 12.93, after A: 20.93.

**Old files heating up (existed at A)**

- `src/main/webapp/app/iris/overview/base-chatbot/iris-base-chatbot.component.ts`: 0.4 -> 2.1 changes/month · 20% of added lines reworked in 30 d (12 changes sampled) · 43 of 44 changes touched tests · 5% AI-marked · busiest developer 23% -> Watch: changes per month rose, no other warning sign here.
- `src/main/webapp/app/iris/overview/services/iris-chat.service.ts`: 0.4 -> 1.7 changes/month · 11% of added lines reworked in 30 d (12 changes sampled) · 35 of 36 changes touched tests · 6% AI-marked · busiest developer 19% -> Watch: changes per month rose, no other warning sign here.
- `src/main/java/de/tum/cit/aet/artemis/iris/service/pyris/PyrisPipelineService.java`: 0.2 -> 1.2 changes/month · 10% of added lines reworked in 30 d (12 changes sampled) · 23 of 25 changes touched tests · 12% AI-marked · busiest developer 24% -> Start with judge finding #204 on this file: its card says what to change (and offers a guardrail when one fits).
- `src/main/java/de/tum/cit/aet/artemis/iris/service/pyris/PyrisConnectorService.java`: 0.2 -> 1.1 changes/month · 7% of added lines reworked in 30 d (12 changes sampled) · 23 of 23 changes touched tests · 17% AI-marked · busiest developer 30% -> Watch: changes per month rose, no other warning sign here.
- `src/main/java/de/tum/cit/aet/artemis/exam/service/StudentExamService.java`: 0.2 -> 1.1 changes/month · 20% of added lines reworked in 30 d (12 changes sampled) · 20 of 22 changes touched tests · 5% AI-marked · busiest developer 32% -> Watch: changes per month rose, no other warning sign here.
- `src/main/webapp/app/quiz/overview/participation/quiz-participation.component.ts`: 0.2 -> 1.1 changes/month · 2% of added lines reworked in 30 d (12 changes sampled) · 18 of 22 changes touched tests · 0% AI-marked · busiest developer 23% -> Watch: changes per month rose, no other warning sign here.
- `src/main/java/de/tum/cit/aet/artemis/exam/service/ExamService.java`: 0.7 -> 1.5 changes/month · 20% of added lines reworked in 30 d (12 changes sampled) · 25 of 31 changes touched tests · 3% AI-marked · busiest developer 39% -> Watch: changes per month rose, no other warning sign here.
- `src/main/webapp/app/admin/features/admin-feature-toggle.component.ts`: 0.0 -> 0.8 changes/month · 27% of added lines reworked in 30 d (12 changes sampled) · 13 of 16 changes touched tests · 0% AI-marked · busiest developer 44% -> Review before more changes: 27% of the sampled added lines were reworked within 30 days.
- `src/main/java/de/tum/cit/aet/artemis/iris/service/pyris/PyrisWebhookService.java`: 0.2 -> 1.0 changes/month · 14% of added lines reworked in 30 d (12 changes sampled) · 20 of 20 changes touched tests · 0% AI-marked · busiest developer 50% -> Watch: changes per month rose, no other warning sign here.
- `src/main/java/de/tum/cit/aet/artemis/account/service/user/UserCreationService.java`: 0.1 -> 0.8 changes/month · 14% of added lines reworked in 30 d (12 changes sampled) · 13 of 16 changes touched tests · 0% AI-marked · busiest developer 69% -> Share knowledge: one developer made 69% of the changes since A.

**New since A (fastest-changing)**

- `packages/tum-aet-ui/src/lib/date-picker/tumaet-ui-date-picker.component.ts`: 2.6 changes/month since its first change · 0% of added lines reworked in 30 d (6 changes sampled) · 7 of 7 changes touched tests · 14% AI-marked · busiest developer 71% -> Share knowledge: one developer made 71% of the changes since A.
- `src/main/webapp/app/core/navbar/global-search/components/modal/global-search-modal.component.ts`: 2.3 changes/month since its first change · 12% of added lines reworked in 30 d (12 changes sampled) · 20 of 20 changes touched tests · 15% AI-marked · busiest developer 50% -> Watch: a new file that changes often, no other warning sign here.
- `src/main/java/de/tum/cit/aet/artemis/core/service/distributed/redisson/RedissonDistributedDataMigrator.java`: 2.2 changes/month since its first change · 0% of added lines reworked in 30 d (1 changes sampled) · 4 of 6 changes touched tests · 0% AI-marked · busiest developer 83% -> Share knowledge: one developer made 83% of the changes since A.
- `src/main/java/de/tum/cit/aet/artemis/iris/web/IrisGlobalSearchResource.java`: 2.0 changes/month since its first change · 22% of added lines reworked in 30 d (10 changes sampled) · 12 of 12 changes touched tests · 25% AI-marked · busiest developer 58% -> Start with judge finding #173 on this file: its card says what to change (and offers a guardrail when one fits).
- `src/main/webapp/app/core/navbar/global-search/components/views/navigation-view/global-search-navigation-view.component.ts`: 1.9 changes/month since its first change · 9% of added lines reworked in 30 d (12 changes sampled) · 16 of 16 changes touched tests · 19% AI-marked · busiest developer 50% -> Watch: a new file that changes often, no other warning sign here.

## Token usage (this analysis)

- Status: on; model gpt-6-luna; calls 58 (+0 cache hits, 11 errors); tokens in 115027, out 28324; cost USD 0.030514; budget USD 2.0. LLM only on the top findings (flagged hotspots), never the whole repo.
- Cost preview (no calls): 15 calls, ~28905 in / ~2250 out tokens; claude-haiku-5-5 USD 0.004796, gpt-5-mini USD 0.011726, claude-sonnet-5-5 USD 0.08031 (input = ceil(chars / 4); output = 150 per call). Prompts: `llm_plan.json`.
- Citations: 3544/3544 cited file:line ranges verified at B (0 dropped).
- Line-1 citations (usually a file header): top 20 findings 0/142 (brain_controller 0, crossing 0, fat_repository 0, god_class 0, modularity_violation 0, promiscuous_controller 0, spreading_module 0, unstable_interface 0); all findings and appeals 5/3544.

## Robustness

- Result hash `fcf9b103a05205f1`; seeds fixed (SMAA 7, bootstrap 11); input order invariant: True.
- Drop one ranking criterion, and this many of today's top 10 stay in the top 10: without independent sources 2 of 10, without change cost 3 of 10, without trend 2 of 10, without blast radius 1 of 10, without effort 3 of 10 (rank-biased overlap, 1 = same order: witnesses 0.2138, interest 0.2807, trend 0.2138, blast 0.0571, neg_effort 0.2939).
