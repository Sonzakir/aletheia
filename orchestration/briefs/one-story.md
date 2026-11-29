# Feature: one story, no contradictions, no broken edges (branch soner/feat-one-story)
Why (reports/assess-judge-panel.md #3, #10, funnel note): the same index.html shows two products. The Architecture tab shows "Overall 47/100", "Modularity 12/100" and its own "Fix first #1: Cycle across 34 modules"; the header says "Findings 998" while the Judge says 519; our pitch says "not a made-up 0-100 score". Plus visible polish bugs that a judge will notice.

Goal (minimal, respectful of the Architecture tab owner Samet: relabel and fold, do not delete his analysis):
1. Architecture tab: rename to "Map (raw signals)"; move the 0-100 scores into a collapsed "Raw metrics (repojudge analysis, not the verdict)" section; replace its "Fix first" list with a link "The judged short list is in the Judge tab"; header counts explained once: "998 raw signals -> 519 judged findings (Judge tab)". Judge tab opens first (keep).
2. Funnel arithmetic adds up on screen and in judge.md: candidates -> merged into same-file findings (n) -> rejected with reason (Appeals, n) -> survived (n) -> top 5. Artemis today: 1,463 - 519 - 317 = 627 unexplained; find the real step that removes them in the code and name it.
3. Strip raw MDX/JSX from quoted PR/commit text (e.g. `<Callout variant={CalloutVariant.danger}>`).
4. Hide empty sections instead of showing 0 -> 0 tables or "Boundaries locked: 0 new module-access rule(s): " (Keycloak, n8n); show one line "none for this repo" with the reason.
5. Deduplicate timeline items (hyperion, calendar, videosource appear twice on Artemis).
6. "PR says:" quotes: only show a quote if that PR touched one of the finding's files or modules; drop unrelated ones (e.g. weaviate-cli, "malicious-looking participation" on Artemis).
7. Define A and B on screen once (e.g. "A = last commit before 2025-03-01 (sha, date) · B = analysed commit (sha, date)") in the Judge header.
Acceptance: Artemis fresh run + headless-browser check: none of the issues above visible, no console errors, screenshot path in report; Keycloak + n8n pages render (n8n may reuse results/n8n to save time; say so). pytest green; ranking hash unchanged (presentation only) — confirm.
Modules: report (render.py, judge_report.py, judge_view.py), frontend (js/, js/judge/, style.css), judge only for the funnel counter if it is missing from the data.
Other sessions edit frontend/js/judge/judge.js and style.css right now (demo hero strip, AI-risk panel): keep changes small and local.
