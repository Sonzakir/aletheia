# Guardrails: lock in each fix

One ready-to-merge rule per top-ranked FIX finding (and per finishing, unlocked migration), in the repo's own enforcement mechanism. Generated from deterministic templates; findings without a fitting template get none.

| Finding | Mechanism | Rule | File |
|---|---|---|---|
| FileUploadSubmissionResource.java: promiscuous controller, hidden coupling | ArchUnit | ArchUnit test: FileUploadSubmissionResource has no repository access and at most 3 injected services | [file-4354d112.java](file-4354d112.java) |
| TeamResource.java: brain controller, promiscuous controller, god class, hidden coupling | ArchUnit | ArchUnit test: TeamResource has no repository access and at most 3 injected services | [file-0dc58104.java](file-0dc58104.java) |
| AdminCourseResource.java: promiscuous controller, hidden coupling | ArchUnit | ArchUnit test: AdminCourseResource has no repository access and at most 3 injected services | [file-6f4670d4.java](file-6f4670d4.java) |
| AccountResource.java: promiscuous controller, hidden coupling | ArchUnit | ArchUnit test: AccountResource has no repository access and at most 3 injected services | [file-ad44dc23.java](file-ad44dc23.java) |
| FileResource.java: brain controller, promiscuous controller, god class, hidden coupling | ArchUnit | ArchUnit test: FileResource has no repository access and at most 3 injected services | [file-d7384177.java](file-d7384177.java) |
| ParticipationTeamWebsocketService.java: brain controller, god class, hidden coupling | ArchUnit | ArchUnit test: ParticipationTeamWebsocketService has no repository access | [file-cc224f59.java](file-cc224f59.java) |
| Spring RestTemplate -> RestClient | ArchUnit | ArchUnit: ban RestTemplate (use RestClient); passes today | [migration-resttemplate-restclient.java](migration-resttemplate-restclient.java) |
