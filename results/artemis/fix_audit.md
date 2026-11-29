# Fix Audit: artemis

A = 2025-03-01 (93eba08f05, 2025-02-28), B = HEAD (d8fc451956, 2026-11-27). Bars frozen on A. No LLM. 168.5 s.

| Measure | Value |
|---|---|
| File-level findings at A | 251 |
| Gone at B (file-level) | 57 |
| Only renamed (still there at B) | 35 |
| Real fix | 11 |
| Cosmetic | 7 |
| Smell moved | 10 |
| Code deleted | 5 |
| File deleted | 24 |
| Unresolved | 0 |
| History-based findings at A / gone (measurement effect) | 133 / 126 |
| One-file re-analysis reproduces A findings | 251 / 251 |
| First-parent commits A..B | 3202 |

## AI-marked removing commits (lower bound: only marked commits count)

| Group | AI-marked | Of | Share |
|---|---|---|---|
| All first-parent commits A..B (base rate) | 96 | 3202 | 3.0% |
| Real fix | 0 | 11 | 0.0% |
| Cosmetic | 0 | 7 | 0.0% |
| Smell moved | 0 | 10 | 0.0% |
| Code deleted | 0 | 5 | 0.0% |
| File deleted | 0 | 24 | 0.0% |

## Real fix: the metric fell under the bar and the code did not land in a new finding (11)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| brain_controller | `QuizExerciseResource.java` | `b1a3f4f449` (#11426) 2025-10-03 | no | wmc 71->22; moved into QuizExerciseRetrievalResource.java, QuizExerciseImportDeletionResource.java, QuizExerciseBatchResource.java (none became a finding) | `QuizExerciseResource.java:6`@8164eb65c4 |
| fat_repository | `ResultCleanupRepository.java` | `1f329e8d50` (#11896) 2025-12-30 | no | entities 3->1; moved into ExerciseMetricsService.java, ExerciseTypeStudentGroupDTO.java (none became a finding) | `ResultCleanupRepository.java:5`@12e593fd95 |
| fat_repository | `CompetencyRepository.java` | `7be8cdfb70` (#11451) 2025-10-05 | no | entities 2->1 | `CompetencyRepository.java:16`@b19b68b70f |
| fat_repository | `PrerequisiteRepository.java` | `7be8cdfb70` (#11451) 2025-10-05 | no | entities 2->1 | `PrerequisiteRepository.java:15`@b19b68b70f |
| god_class | `ProgrammingExerciseService.java` | `402355b8a8` (#11028) 2025-06-22 | no | wmc 116->28, fan_out 61->22; moved into ProgrammingExerciseCreationUpdateService.java, ProgrammingExerciseValidationService.java, ProgrammingExerciseBuildPlanService.java (none became a finding) | `ProgrammingExerciseService.java:3`@8e1b3ffbc8 |
| god_class | `QuizExerciseResource.java` | `b1a3f4f449` (#11426) 2025-10-03 | no | wmc 71->22, fan_out 50->18; moved into QuizExerciseRetrievalResource.java, QuizExerciseImportDeletionResource.java, QuizExerciseBatchResource.java (none became a finding) | `QuizExerciseResource.java:6`@8164eb65c4 |
| layer_leak | `LectureUnitService.java` | `b1be594db5` (#11824) 2025-12-20 | no | http_types 2->0 | `LectureUnitService.java:28`@ad43aa3927 |
| layer_leak | `ContinuousIntegrationService.java` | `1511ca43a6` 2025-03-17 | no | http_types 1->0 | `ContinuousIntegrationService.java:6`@78080f19ac |
| layer_leak | `JenkinsService.java` | `1511ca43a6` 2025-03-17 | no | http_types 1->0 | `JenkinsService.java:6`@78080f19ac |
| layer_leak | `LocalCIService.java` | `1511ca43a6` 2025-03-17 | no | http_types 2->0 | `LocalCIService.java:5`@78080f19ac |
| promiscuous_controller | `AthenaResource.java` | `6c9200e245` (#11357) 2025-11-04 | no | routes 10->10, services 4->3 | `AthenaResource.java:34`@ae49507e8e |

## Cosmetic: the detector went quiet, the problem is still there (7)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| layer_leak | `PushNotificationService.java` | `2c07266dc7` (#14728) 2026-11-21 | no | still imports the web type MediaType | `PushNotificationService.java:26`@2c07266dc7 |
| layer_leak | `TelemetrySendingService.java` | `b7195478c5` (#14729) 2026-11-21 | no | still imports the web type MediaType | `TelemetrySendingService.java:21`@b7195478c5 |
| layer_leak | `JenkinsBuildPlanService.java` | `b7195478c5` (#14729) 2026-11-21 | no | still imports the web type HttpClientErrorException | `JenkinsBuildPlanService.java:18`@b7195478c5 |
| layer_leak | `JenkinsJobService.java` | `b7195478c5` (#14729) 2026-11-21 | no | still imports the web type MediaType | `JenkinsJobService.java:16`@b7195478c5 |
| promiscuous_controller | `BonusResource.java` | `954fed43d0` (#10618) 2025-04-03 | no | service ExamAccessService replaced by ExamAccessApi: same dependency, the detector counts only *Service | `BonusResource.java:45`@954fed43d0 |
| promiscuous_controller | `ExamUserResource.java` | `9512ed47fc` (#10900) 2025-05-23 | no | service FilePathService replaced by FilePathConverter: same dependency, the detector counts only *Service | `ExamUserResource.java:27`@9512ed47fc |
| promiscuous_controller | `QuizSubmissionResource.java` | `954fed43d0` (#10618) 2025-04-03 | no | service ExamSubmissionService replaced by ExamSubmissionApi: same dependency, the detector counts only *Service | `QuizSubmissionResource.java:35`@954fed43d0 |

## Smell moved: the code went into another file that became a finding (10)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| brain_controller | `ProgrammingExerciseResource.java` | `71620edf51` (#11401) 2025-09-27 | no | ProgrammingExerciseValidationService.java became a god_class in the same commit (+44 lines, 13 of them moved from this file; WMC 54, fan-out 19) | `ProgrammingExerciseValidationService.java:1`@71620edf51 |
| fat_repository | `IrisCourseChatSessionRepository.java` | `f501ab392e` (#12504) 2026-05-12 | no | IrisChatSessionRepository.java became a fat_repository in the same commit (+99 lines, 9 of them moved from this file; depends on 4 entity types) | `IrisChatSessionRepository.java:1`@f501ab392e |
| fat_repository | `IrisExerciseChatSessionRepository.java` | `f501ab392e` (#12504) 2026-05-12 | no | IrisChatSessionRepository.java became a fat_repository in the same commit (+99 lines, 4 of them moved from this file; depends on 4 entity types) | `IrisChatSessionRepository.java:1`@f501ab392e |
| fat_repository | `IrisLectureChatSessionRepository.java` | `f501ab392e` (#12504) 2026-05-12 | no | IrisChatSessionRepository.java became a fat_repository in the same commit (+99 lines, 4 of them moved from this file; depends on 4 entity types) | `IrisChatSessionRepository.java:1`@f501ab392e |
| fat_repository | `IrisTextExerciseChatSessionRepository.java` | `f501ab392e` (#12504) 2026-05-12 | no | IrisChatSessionRepository.java became a fat_repository in the same commit (+99 lines, 4 of them moved from this file; depends on 4 entity types) | `IrisChatSessionRepository.java:1`@f501ab392e |
| god_class | `FileService.java` | `bb2c2b8ba4` (#10913) 2025-05-25 | no | FileUtil.java became a god_class in the same commit (+898 lines, 234 of them moved from this file; WMC 120, fan-out 8) | `FileUtil.java:1`@bb2c2b8ba4 |
| god_class | `ProgrammingExerciseResource.java` | `71620edf51` (#11401) 2025-09-27 | no | ProgrammingExerciseValidationService.java became a god_class in the same commit (+44 lines, 13 of them moved from this file; WMC 54, fan-out 19) | `ProgrammingExerciseValidationService.java:1`@71620edf51 |
| layer_leak | `CourseService.java` | `e8762c4b54` (#10942) 2025-06-02 | no | CourseAccessService.java became a layer_leak in the same commit (+232 lines, 73 of them moved from this file; service imports HTTP/web types) | `CourseAccessService.java:20`@e8762c4b54 |
| promiscuous_controller | `CourseResource.java` | `bc96cd22fa` (#11402) 2025-09-27 | no | CourseManagementResource.java became a promiscuous_controller in the same commit (+353 lines, 118 of them moved from this file; 14 routes, 7 injected service types) | `CourseManagementResource.java:1`@bc96cd22fa |
| promiscuous_controller | `ProgrammingExerciseResource.java` | `71620edf51` (#11401) 2025-09-27 | no | ProgrammingExerciseRetrievalResource.java became a promiscuous_controller in the same commit (+397 lines, 135 of them moved from this file; 13 routes, 5 injected service types) | `ProgrammingExerciseRetrievalResource.java:1`@71620edf51 |

## Code deleted: the commit mostly removes code (no fix credit) (5)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| god_class | `GroupNotificationService.java` | `b6c36eb966` (#10662) 2025-04-16 | no | wmc 67->29, fan_out 22->6; the commit deletes 5718 production lines and adds only 307 | `GroupNotificationService.java:3`@764cb3713b |
| god_class | `MailService.java` | `b6c36eb966` (#10662) 2025-04-16 | no | wmc 65->12, fan_out 22->5; the commit deletes 5718 production lines and adds only 307 | `MailService.java:3`@764cb3713b |
| god_class | `SingleUserNotificationService.java` | `b6c36eb966` (#10662) 2025-04-16 | no | wmc 84->21, fan_out 33->16; the commit deletes 5718 production lines and adds only 307 | `SingleUserNotificationService.java:3`@764cb3713b |
| god_class | `IrisSettingsService.java` | `5bb9f7113e` (#11830) 2025-12-16 | no | wmc 96->29, fan_out 31->7; the commit deletes 3301 production lines and adds only 747 | `IrisSettingsService.java:3`@fdbd064208 |
| promiscuous_controller | `PublicProgrammingSubmissionResource.java` | `13a03a629e` (#10382) 2025-03-17 | no | routes 2->0, services 5->0; the commit deletes 4840 production lines and adds only 362 | `PublicProgrammingSubmissionResource.java:1`@c6730a5bbb |

## File deleted: no rename, no fix credit (24)

| Finding | File at A | Commit | AI | Why | Evidence |
|---|---|---|---|---|---|
| brain_controller | `CourseResource.java` | `bc96cd22fa` (#11402) 2025-09-27 | no | file deleted without rename, no other file became a finding | `CourseResource.java:1`@3a8ea9d53b |
| brain_repository | `ParticipantScoreCleanupRepository.java` | `1f329e8d50` (#11896) 2025-12-30 | no | file deleted without rename, no other file became a finding | `ParticipantScoreCleanupRepository.java:1`@12e593fd95 |
| fat_repository | `ParticipantScoreCleanupRepository.java` | `1f329e8d50` (#11896) 2025-12-30 | no | file deleted without rename, no other file became a finding | `ParticipantScoreCleanupRepository.java:1`@12e593fd95 |
| fat_repository | `NotificationRepository.java` | `b6c36eb966` (#10662) 2025-04-16 | no | file deleted without rename, no other file became a finding | `NotificationRepository.java:1`@764cb3713b |
| fat_repository | `NotificationSettingRepository.java` | `b6c36eb966` (#10662) 2025-04-16 | no | file deleted without rename, no other file became a finding | `NotificationSettingRepository.java:1`@764cb3713b |
| fat_repository | `IrisSettingsRepository.java` | `5bb9f7113e` (#11830) 2025-12-16 | no | file deleted without rename, no other file became a finding | `IrisSettingsRepository.java:1`@fdbd064208 |
| fat_repository | `BuildLogStatisticsEntryRepository.java` | `f3fa20bce8` (#10603) 2025-04-02 | no | file deleted without rename, no other file became a finding | `BuildLogStatisticsEntryRepository.java:1`@fbc1b02275 |
| god_class | `SingleUserNotificationFactory.java` | `b6c36eb966` (#10662) 2025-04-16 | no | file deleted without rename, no other file became a finding | `SingleUserNotificationFactory.java:1`@764cb3713b |
| god_class | `CourseService.java` | `e8762c4b54` (#10942) 2025-06-02 | no | file deleted without rename, no other file became a finding | `CourseService.java:1`@8d76e069cf |
| god_class | `CourseResource.java` | `bc96cd22fa` (#11402) 2025-09-27 | no | file deleted without rename, no other file became a finding | `CourseResource.java:1`@3a8ea9d53b |
| god_class | `IrisSubSettingsService.java` | `5bb9f7113e` (#11830) 2025-12-16 | no | file deleted without rename, no other file became a finding | `IrisSubSettingsService.java:1`@fdbd064208 |
| god_class | `GitLabService.java` | `13a03a629e` (#10382) 2025-03-17 | no | file deleted without rename, no other file became a finding | `GitLabService.java:1`@c6730a5bbb |
| god_class | `GitLabUserManagementService.java` | `13a03a629e` (#10382) 2025-03-17 | no | file deleted without rename, no other file became a finding | `GitLabUserManagementService.java:1`@c6730a5bbb |
| god_class | `GitLabCIService.java` | `13a03a629e` (#10382) 2025-03-17 | no | file deleted without rename, no other file became a finding | `GitLabCIService.java:1`@c6730a5bbb |
| layer_leak | `AeolusBuildPlanService.java` | `e93d04045d` (#12536) 2026-05-08 | no | file deleted without rename, no other file became a finding | `AeolusBuildPlanService.java:1`@3e1d28f8f9 |
| layer_leak | `GitLabPersonalAccessTokenManagementService.java` | `13a03a629e` (#10382) 2025-03-17 | no | file deleted without rename, no other file became a finding | `GitLabPersonalAccessTokenManagementService.java:1`@c6730a5bbb |
| layer_leak | `GitLabCIService.java` | `13a03a629e` (#10382) 2025-03-17 | no | file deleted without rename, no other file became a finding | `GitLabCIService.java:1`@c6730a5bbb |
| layer_leak | `JenkinsUserManagementService.java` | `bbf050ff09` (#11300) 2025-09-12 | no | file deleted without rename, no other file became a finding | `JenkinsUserManagementService.java:1`@aadc962326 |
| meddling_service | `TitleCacheEvictionService.java` | `d63a7aec45` (#13799) 2026-09-12 | no | file deleted without rename, no other file became a finding | `TitleCacheEvictionService.java:1`@92599422be |
| promiscuous_controller | `IrisCourseChatSessionResource.java` | `f501ab392e` (#12504) 2026-05-12 | no | file deleted without rename, no other file became a finding | `IrisCourseChatSessionResource.java:1`@8ecca07a07 |
| promiscuous_controller | `IrisExerciseChatSessionResource.java` | `f501ab392e` (#12504) 2026-05-12 | no | file deleted without rename, no other file became a finding | `IrisProgrammingExerciseChatSessionResource.java:1`@8ecca07a07 |
| promiscuous_controller | `IrisLectureChatSessionResource.java` | `f501ab392e` (#12504) 2026-05-12 | no | file deleted without rename, no other file became a finding | `IrisLectureChatSessionResource.java:1`@8ecca07a07 |
| promiscuous_controller | `AttachmentResource.java` | `7a5f999a71` (#13686) 2026-09-07 | no | file deleted without rename, no other file became a finding | `AttachmentResource.java:1`@efaed7890d |
| promiscuous_controller | `ProgrammingExerciseGitDiffReportResource.java` | `fc86637c77` (#10885) 2025-07-12 | no | file deleted without rename, no other file became a finding | `ProgrammingExerciseGitDiffReportResource.java:1`@a0d7908669 |

## Measurement effects (not credited)

| Kind | Gone at B |
|---|---|
| crossing | 31 |
| modularity_violation | 72 |
| unstable_interface | 23 |

## Limits

- Each file is re-analysed alone at each commit; imports resolve against the files at A and B (not the exact tree); TS barrel re-exports are not followed, so TS fan-out can differ from the full snapshot (see consistency_at_a).
- Fast mode only: God Class uses the WMC>=47 and fan-out>5 approximation (no DesigniteJava TCC/ATFD).
- First-parent commits only: a merge commit is credited as one change (the PR), its inner commits are not split.
- Cosmetic signals are textual (type names still used after the import is removed, @SuppressWarnings added).

