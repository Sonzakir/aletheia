# Own Anthropic key (anthropic-direct) + CHECK24 proxy fix (2026-11-28, branch soner/feat-anthropic-key)

- **Use it:** in `.env` set `ANTHROPIC_API_KEY=...` (only key) -> provider `anthropic-direct`, model `claude-opus-5-5`.
  Cheaper: `REPOJUDGE_LLM_MODEL=claude-sonnet-5-5` or `claude-haiku-5-5`. Both keys set -> CHECK24 proxy wins
  (challenge budget) unless `REPOJUDGE_LLM_PROVIDER=anthropic-direct`.
- **Direct path** (`judge/llm_client.py`): official `anthropic` SDK (2.14, `uv add anthropic`), SDK's own retries
  (3 retries = 4 attempts), typed SDK errors -> `LLMError` with the key redacted and the SDK exception dropped.
- **Request:** no `temperature`, no `thinking`, `max_tokens=4096`, `output_config={"effort": "low"}`. Opus 5.5 and
  Sonnet 5.5 go through `client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default")`;
  Haiku 5.5 does not (no server fallback). `REPOJUDGE_LLM_FALLBACKS=off` opts out.
- **Invalid samples:** `stop_reason` `refusal` -> ledger row `error: refused (<category>)`; `max_tokens` -> invalid;
  both keep their billed tokens in the ledger, are never cached, and the judge abstains below 2 valid samples.
- **Prices:** `judge/prices_anthropic.json` (first-party), separate from `prices.json`; ledger rows record `provider`
  and `price_table`; cost preview adds `est_usd_direct` (report + Judge view) when anthropic-direct is active.
- **Proxy fix:** Anthropic-format body no longer sends `temperature=0` / `max_tokens=400`; now `max_tokens=4096` +
  `effort: low`, and refusal / max_tokens are checked there too. OpenAI-format body unchanged.
- **Safety:** `tests/conftest.py` blanks all LLM keys for every test, so a shell key or `.env` can never trigger calls.
- **Tests:** `uv run pytest -q` -> 115 passed (was 95). New `tests/test_anthropic_direct.py` (fake SDK client and the
  real SDK on `httpx2.MockTransport`; no network). No real API call was made.
