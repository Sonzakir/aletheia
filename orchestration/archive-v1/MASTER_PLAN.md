# Master plan (overnight 2026-11-28)
Integration branch: `soner/counterproof-code` (pushed). Feature branches local, merged when tests pass.
Repos (durable clones): `~/hackatum-repos/{artemis,keycloak,n8n}`.

## Story for the judges
"Most tools list 500 warnings. Counterproof **attacks every finding before you see it**: 3 witnesses (team rule, published principle, history cost), falsification gates, weight-free ranking with honest uncertainty ('top 5 in 66 of 100 weightings'), every cited line verified, same hash on every run. And we **measure our own judge** on planted defects."

## Wave 1 (02:50–)
| ID | Branch | What | Agent |
|---|---|---|---|
| F1 | soner/feat-multirepo | Keycloak + n8n runs: declared modules (Maven modules / pnpm packages), their own rules (n8n eslint boundaries), results | Codex |
| F2 | soner/feat-llm-proxy | CHECK24 proxy client (anthropic+openai), price table, token/USD per analysis, `--llm-dry-run` cost preview, mock-server tests, `.env.example` | Codex |
| F3 | soner/feat-judge-ux | Home "first 60 s" (verdict, declared-vs-actual module map, 5-step tour), in-app traceability (card → code lines + graph), polish | Codex |
| F4 | soner/feat-selftest | `repojudge selftest`: planted defects + decoys → judge recall/precision per repo | Codex |
## Wave 2 (after merge)
README + docs, e2e test (synthetic repo + headless browser), adversarial review panel, results/ for 3 repos, demo script + Devpost draft.
