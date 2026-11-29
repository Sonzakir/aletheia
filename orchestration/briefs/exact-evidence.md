# Feature: exact evidence lines (branch soner/feat-exact-evidence)
Why: two independent reviews (reports/assess-judge-panel.md #2, reports/codex-competitor.md #2) found that top findings cite `File.java:1` or `:1-41` (package + import lines) for whole-file claims. Artemis: 1,484 evidence citations point at line 1. Clicking the #1 finding (FileUploadSubmissionResource) shows imports, not the 8 routes or 4 injected services. The LLM prompt (`llm_plan.json`) sends the same import lines as "the exact code lines", so even the LLM could only cite imports. Traceability is a judging criterion: "click any finding and land on the lines of code behind it".

Goal: every cited range points at the lines that CAUSE the claim, still verified at commit B.
- Dependency/coupling/rule-break findings: cite the exact import (or require/`import ... from`) lines that create each offending edge (one citation per edge, grouped per file).
- Controller/service smells ("promiscuous/brain controller", "too many services", "fat repository", god class): cite constructor-injection or `@Autowired` field lines (services), the `@*Mapping` / route lines, repository-access lines; for complexity (WMC) cite the line range of the largest method(s).
- TypeScript/JS findings: same idea (import lines; exported class/function ranges).
- Fallback only when nothing better exists: the class declaration line, never line 1 of the file.
- The LLM prompt for each top finding must contain these lines (with a few lines of context), not the file header.
- Keep the existing citation verification (path + line range exist at B) and its counters; report before/after: share of citations at line 1 (target: ~0 for top 20), verified count.

Acceptance:
1. On Artemis (fresh run, --no-gh): no top-20 finding cites line 1 unless the claim is about line 1; #1 finding cites its route + injection lines. Report 3 before/after examples (finding, old cite, new cite).
2. `llm_plan.json` prompts contain the new lines; estimated tokens before/after reported.
3. Keycloak quick run OK (judge exits 0, citations verified count reported).
4. pytest green incl. architecture test; new unit tests for the line pickers (Java + TS fixtures).
5. Hash changes are expected (evidence is part of the result): report old/new hash and confirm a second run reproduces the new hash.
Modules: judge (evidence building), possibly core (parse helpers for import/member line numbers — core must stay import-free of other modules), llm (prompt text only if it is built there). Do not touch frontend unless the code panel needs multi-range support (then only frontend/js/judge/).
