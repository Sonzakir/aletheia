Implemented exact, commit-pinned evidence selection for Java and TypeScript.

- Core changes: [evidence.py](/Users/fazlisonerkiraz/Vaults/HackaTUM-wt/exact-evidence/backend/src/repojudge/judge/evidence.py), judge orchestration/hash, LLM prompts/counters, contextual snippets, and network-free tests.
- Tests: `167 passed in 12.32s`, including architecture and frontend.
- Artemis: top-20 line-1 citations `109/145 → 0/209`; `6,106/6,106` verified.
- Hash: `9696039bdc989b09 → 64ca5f1312c02b91`; second fresh run reproduced it.
- LLM plan: `33,075 → 49,170` estimated input tokens; exact evidence and context confirmed.
- Keycloak exited 0: `5,019/5,087` citations verified; top-20 line-1 citations `0/160`.
- Full handoff: [exact-evidence.md](/Users/fazlisonerkiraz/Vaults/HackaTUM-wt/exact-evidence/docs/reports/exact-evidence.md).
- Not run: real LLM calls and n8n; neither was required.