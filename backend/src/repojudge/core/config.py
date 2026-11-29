"""Run settings: the Fix-first size and the LLM model / provider, from the CLI, the environment and an optional
`repojudge.toml` (precedence CLI > environment > toml > defaults).

repojudge.toml (in the working directory, or `--config PATH`):
    [judge]
    top_n = 5                 # Fix first = the judge's greedy non-overlapping top N (judge/ranking.py)
    [llm]
    model = "claude-haiku-5-5"   # = REPOJUDGE_LLM_MODEL when that is not set
    provider = "anthropic"       # = REPOJUDGE_LLM_PROVIDER when that is not set
The LLM settings reach every LLM caller through the environment (llm/client.py reads it), so `apply_llm_env` writes
the resolved model / provider there. May import: nothing (core).
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

CONFIG_FILE = "repojudge.toml"
DEFAULT_TOP_N = 5
TOP_ENV, MODEL_ENV, PROVIDER_ENV = "REPOJUDGE_TOP_N", "REPOJUDGE_LLM_MODEL", "REPOJUDGE_LLM_PROVIDER"


def read_toml(path: str | None = None, cwd: Path | None = None) -> tuple[dict, str | None]:
    """(settings, file read): --config PATH (must exist), else <cwd>/repojudge.toml when present, else ({}, None)."""
    p = Path(path) if path else Path(cwd or Path.cwd()) / CONFIG_FILE
    if not path and not p.is_file():
        return {}, None
    with open(p, "rb") as fh:
        return tomllib.load(fh), str(p)


def resolve(cli_top: int | None, cli_model: str | None, env: dict, toml: dict) -> dict:
    """top_n, llm_model, llm_provider (None = not set anywhere: the LLM client picks its default) and where each came from."""
    judge, llm = toml.get("judge") or {}, toml.get("llm") or {}
    top, top_src = _first((cli_top, "cli"), (env.get(TOP_ENV) or None, "env"), (judge.get("top_n"), "toml"),
                          (DEFAULT_TOP_N, "default"))
    model, model_src = _first((cli_model or None, "cli"), (env.get(MODEL_ENV) or None, "env"), (llm.get("model") or None, "toml"),
                              (None, "default"))
    provider, provider_src = _first((env.get(PROVIDER_ENV) or None, "env"), (llm.get("provider") or None, "toml"), (None, "default"))
    return dict(top_n=parse_top_n(top), llm_model=model, llm_provider=provider,
                sources=dict(top_n=top_src, llm_model=model_src, llm_provider=provider_src))


def _first(*pairs):
    return next((v, src) for v, src in pairs if v is not None or src == "default")


def parse_top_n(v) -> int:
    """A positive whole number (int or numeric string); anything else is a usage error."""
    try:
        n = int(v)
    except (TypeError, ValueError):
        n = 0
    if isinstance(v, bool) or n < 1 or str(n) != str(v).strip():
        raise ValueError(f"Fix-first size (--top / [judge] top_n / {TOP_ENV}) must be a whole number >= 1, got {v!r}")
    return n


def apply_llm_env(settings: dict, env=os.environ) -> None:
    """Write the resolved model / provider into the environment the LLM client reads (no-op for unset values)."""
    if settings.get("llm_model"):
        env[MODEL_ENV] = settings["llm_model"]
    if settings.get("llm_provider"):
        env[PROVIDER_ENV] = settings["llm_provider"]
