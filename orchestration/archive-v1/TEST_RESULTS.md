# Test results
- 02:50 baseline `uv run pytest -q`: 46 passed (from judge pointer note; re-verify at merge).
- 09:05 feat-llm-proxy: 60 passed (46 + 14 new fake-proxy tests). Artemis --no-gh hash 56aec24679ee84f6 = integration baseline.
- 08:57 keycloak judge OK 62 s; n8n judge OK 3 min 38 s (integration branch, no code change).
