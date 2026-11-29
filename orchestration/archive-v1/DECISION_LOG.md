# Orchestrator decision log (append-only)
- 02:50 Repos: Artemis + Keycloak (Java/TS, Maven modules) + n8n (TS monorepo, eslint boundaries). Parser supports Java/TS, not Go → Gitea dropped (C5). 
- 02:50 Orchestration state lives in the code branch (`orchestration/`), vault gets one summary note (vault rule: agents write only to 06-Agents/runs).
- 02:50 Feature branches stay local; only `soner/counterproof-code` and vault `main` are pushed (CLAUDE.local.md).
- 08:55 Codex wave failed (stalled 6 h, no commits). Switched to orchestrator coding directly + Claude subagents (memory rule: Codex trouble → Claude, don't wait).
- 09:05 F2 merged: same Artemis hash with --no-gh (56aec24679ee84f6) before and after → LLM layer does not change results.
