"""Token usage per analysis (CHECK24 deliverable), the LLM budget guard, the no-network cost preview, and
citation verification.

Every analysis writes `llm_usage.json` (what was actually spent, one row per call) and `llm_plan.json` (the exact
prompts that would be sent and their estimated cost for three models, plus the Anthropic first-party estimate when the
anthropic-direct provider is active), so the cost is known before any money is spent. Prices come from the active
provider's table: prices.json (CHECK24 proxy) or prices_anthropic.json (api.anthropic.com).
"""
from __future__ import annotations

import hashlib
import json
import math

from repojudge.llm import finding_judge as llm, client as llm_client

DEFAULT_BUDGET_USD = 2.0
PLAN_MODELS = ("claude-haiku-5-5", "gpt-5-mini", "claude-sonnet-5-5")
DIRECT_PLAN_MODELS = ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5")
SCOPE = "LLM only on the top findings (flagged hotspots), never the whole repo"
WHOLE_REPO_MODELS = ("claude-opus-5-5", "claude-haiku-5-5")
WHOLE_REPO_NOTE = "lower bound, input only: output tokens not counted, and a repo this size does not fit in one context window"


class Usage:
    """Ledger for one analysis. `cfg` None means LLM off (no key)."""

    def __init__(self, cfg: llm_client.Config | None = None, budget_usd: float | None = DEFAULT_BUDGET_USD,
                 dry_run: bool = False, read_env: bool = True):
        self.cfg = cfg if cfg is not None or not read_env else llm_client.config_from_env()
        self.dry_run = dry_run
        self.budget_usd = budget_usd
        self.model = self.cfg.model if self.cfg else None
        self.provider = self.cfg.provider if self.cfg else None
        self.calls = self.cache_hits = self.tokens_in = self.tokens_out = self.errors = self.repeats = 0
        self.budget_stopped = False
        self.rows: list[dict] = []
        self.answered: set[str] = set()   # prompt shas this run asked the API itself

    def is_calling_enabled(self) -> bool:
        return self.cfg is not None and not self.dry_run

    def status(self) -> str:
        if self.cfg is None:
            return "LLM off (no key)"
        return "dry run (no calls)" if self.dry_run else "on"

    def price(self):
        return llm_client.price_of(self.model, self.provider)

    def cost(self, tokens_in: int, tokens_out: int) -> float | None:
        return llm_client.cost_usd(self.model, tokens_in, tokens_out, self.provider)

    def spent_usd(self) -> float:
        return self.cost(self.tokens_in, self.tokens_out) or 0.0

    def can_spend(self) -> bool:
        if self.budget_usd is not None and self.spent_usd() >= self.budget_usd:
            self.budget_stopped = True
        return not self.budget_stopped

    def add(self, u: dict | None, finding_id: str | None = None, sample: int | None = None,
            prompt_sha: str | None = None, ms: int | None = None, status: str = "ok") -> None:
        """Record one real API call; `u` is the API's usage block (either wire format)."""
        self.calls += 1
        if prompt_sha:
            self.answered.add(prompt_sha)
        tin, tout = self._count_tokens(u)
        self.rows.append(dict(finding=finding_id, sample=sample, prompt_sha=prompt_sha, provider=self.provider,
                              tokens_in=tin, tokens_out=tout, usd=self.cost(tin, tout), ms=ms, status=status))

    def _count_tokens(self, u: dict | None) -> tuple[int, int]:
        """Adds the API's usage block (either wire format) to the totals and returns (in, out)."""
        tin = int((u or {}).get("input_tokens") or (u or {}).get("prompt_tokens") or 0)
        tout = int((u or {}).get("output_tokens") or (u or {}).get("completion_tokens") or 0)
        self.tokens_in += tin
        self.tokens_out += tout
        return tin, tout

    def add_cache_hit(self, finding_id: str | None = None, sample: int | None = None, prompt_sha: str | None = None) -> None:
        """A reply read from the cache. When this run itself asked that prompt earlier (two top findings share a
        bug-fix commit, so their LLM4SZZ packets are identical) it is a `repeat`, not a cache hit: cache_hits counts
        only answers this run did not make (run.json cold.judge: a cold judge run has none)."""
        repeat = bool(prompt_sha) and prompt_sha in self.answered
        if repeat:
            self.repeats += 1
        else:
            self.cache_hits += 1
        self.rows.append(dict(finding=finding_id, sample=sample, prompt_sha=prompt_sha, provider=self.provider,
                              tokens_in=0, tokens_out=0, usd=0.0, ms=0, status="repeat (asked earlier in this run)" if repeat else "cache"))

    def add_error(self, finding_id: str | None, sample: int | None, prompt_sha: str | None, error: str,
                  u: dict | None = None) -> None:
        """A failed or invalid sample. `u` is the billed usage when the API did answer (refusal, cut at max_tokens)."""
        self.errors += 1
        tin, tout = self._count_tokens(u)
        self.rows.append(dict(finding=finding_id, sample=sample, prompt_sha=prompt_sha, provider=self.provider,
                              tokens_in=tin, tokens_out=tout, usd=self.cost(tin, tout) if u else 0.0, ms=None,
                              status="error: " + error[:120]))

    def to_json(self) -> dict:
        """Summary for judge.json (no per-call rows, so the report stays small)."""
        p = self.price()
        return dict(enabled=self.cfg is not None, status=self.status(), model=self.model,
                    provider=self.cfg.provider if self.cfg else None, calls=self.calls, cache_hits=self.cache_hits,
                    repeats=self.repeats, errors=self.errors, tokens_in=self.tokens_in, tokens_out=self.tokens_out,
                    usd=self.cost(self.tokens_in, self.tokens_out) if self.cfg else None,
                    price_per_1m=dict(input=p[0], output=p[1]) if p else None, price_table=self.price_table(),
                    budget_usd=self.budget_usd, budget_stopped=self.budget_stopped, scope=SCOPE)

    def price_table(self) -> str | None:
        if self.cfg is None:
            return None
        return "prices_anthropic.json (Anthropic first-party)" if self.provider == llm_client.DIRECT else "prices.json (CHECK24 proxy)"

    def ledger_json(self) -> dict:
        return dict(self.to_json(), rows=self.rows)


def call(pkt: dict, cfg: llm_client.Config | None = None) -> tuple[dict, dict]:
    """One judgment call (CHECK24 proxy or anthropic-direct); returns (judgment JSON, usage block)."""
    cfg = cfg or llm_client.config_from_env()
    if cfg is None:
        raise llm_client.LLMError("LLM off (no key)")
    return llm_client.complete_json(cfg, llm.SYSTEM, user_message(pkt))


def user_message(pkt: dict) -> str:
    return json.dumps(pkt, sort_keys=True)


def prompt_sha(pkt: dict) -> str:
    return hashlib.sha256((llm.SYSTEM + user_message(pkt)).encode()).hexdigest()[:16]


def build_cost_plan(top: list[dict], snippets: dict, samples: int, cfg: llm_client.Config | None = None) -> dict:
    """The exact prompts the judge would send (top findings only) and their estimated cost. No network.
    With the anthropic-direct provider active, also the estimate at Anthropic's first-party prices."""
    prompts = []
    for f in top:
        pkt = llm.packet(f, snippets)
        tin = llm_client.estimate_tokens(llm.SYSTEM + user_message(pkt))
        prompts.append(dict(finding=f["id"], title=f.get("title"), prompt_sha=prompt_sha(pkt), est_tokens_in=tin,
                            est_tokens_out=llm_client.EST_OUTPUT_TOKENS, samples=samples, user=user_message(pkt)))
    tin = sum(p["est_tokens_in"] for p in prompts) * samples
    tout = llm_client.EST_OUTPUT_TOKENS * len(prompts) * samples
    plan = dict(calls=len(prompts) * samples, est_tokens_in=tin, est_tokens_out=tout,
                est_usd={m: llm_client.cost_usd(m, tin, tout) for m in PLAN_MODELS},
                heuristic=f"input = ceil(chars / {llm_client.CHARS_PER_TOKEN}); output = {llm_client.EST_OUTPUT_TOKENS} per call",
                system=llm.SYSTEM, prompts=prompts)
    if cfg is not None and cfg.provider == llm_client.DIRECT:
        plan.update(direct_model=cfg.model, est_usd_direct=build_direct_estimate(cfg.model, tin, tout))
    return plan


def build_direct_estimate(active_model: str, tin: int, tout: int) -> dict:
    """USD at api.anthropic.com prices; the active model first, None when it is not in prices_anthropic.json."""
    models = dict.fromkeys((active_model, *DIRECT_PLAN_MODELS))
    return {m: llm_client.cost_usd(m, tin, tout, llm_client.DIRECT) for m in models}


def summarize_cost_plan(plan: dict) -> dict:
    """judge.json keeps the totals; the full prompts live in llm_plan.json."""
    return {k: v for k, v in plan.items() if k not in ("prompts", "system")}


def estimate_whole_repo_cost(files: dict, prices: dict | None = None, models: tuple = WHOLE_REPO_MODELS) -> dict:
    """What pasting every analysed source file at B into one prompt would cost, for the receipt in the Judge tab.
    `files`: path -> bytes or str (the same blobs the parser read, so no assets). Tokens use the same
    ceil(chars / 4) heuristic as llm_plan; USD uses the input price only (prices.json). No network."""
    chars = count_source_chars(files)
    tokens = math.ceil(chars / llm_client.CHARS_PER_TOKEN)
    table = llm_client.load_prices() if prices is None else prices
    return dict(files=len(files), chars=chars, est_tokens_in=tokens,
                heuristic=f"input = ceil(chars / {llm_client.CHARS_PER_TOKEN}); input price only",
                usd={m: input_only_usd(table, m, tokens) for m in models}, note=WHOLE_REPO_NOTE)


def count_source_chars(files: dict) -> int:
    """Characters as the model would see them: bytes decoded as UTF-8 (invalid bytes count as one character)."""
    return sum(len(v.decode("utf-8", "replace") if isinstance(v, bytes) else v) for v in files.values())


def input_only_usd(prices: dict, model: str, tokens_in: int) -> float | None:
    """USD for `tokens_in` input tokens at the model's input price per 1M tokens; None when the model is unknown."""
    p = prices.get(model)
    return round(tokens_in / 1e6 * p["input"], 6) if p and p.get("input") is not None else None


def verify_citations(findings: list[dict], snap) -> dict:
    """Every cited file must exist at B and every cited line must be inside the file (site rule: 'check every
    cited file, line, symbol is real'). Bad citations are dropped from the finding and counted; the kept ones that
    start at line 1 (usually a licence header or the first import, not the code behind the finding) are counted per kind."""
    total = bad = 0
    for f in findings:
        keep = []
        for e in f.get("evidence") or []:
            total += 1
            blob = snap.blobs.get(e.get("file"))
            if blob is None or not (1 <= int(e.get("start", 1)) <= max(1, int(e.get("end", 1))) <= count_lines(blob)):
                bad += 1
                continue
            keep.append(e)
        f["evidence"] = keep
    return dict(citations=total, invalid_dropped=bad, verified=total - bad, **count_line_one_citations(findings))


def count_lines(blob: bytes) -> int:
    """Lines as the parser counts them (core.parse loc): a trailing newline ends the last line, it does not start a
    phantom empty one, so a citation of 'line n+1' of an n-line file is not verified."""
    return blob.count(b"\n") + (0 if not blob or blob.endswith(b"\n") else 1)


def count_line_one_citations(findings: list[dict]) -> dict:
    """at_line_1: citations starting at line 1; at_line_1_by_kind: the same per finding kind (every kind present, 0
    included, sorted by kind), so 'no line-1 citations left' is a number per kind, not a claim."""
    by_kind: dict[str, int] = {}
    for f in findings:
        by_kind[f["kind"]] = by_kind.get(f["kind"], 0) + sum(int(e.get("start", 0)) == 1 for e in f.get("evidence") or [])
    by_kind = dict(sorted(by_kind.items()))
    return dict(at_line_1=sum(by_kind.values()), at_line_1_by_kind=by_kind)


def summarize_top_citations(top: list[dict]) -> dict:
    """The top findings as judge.json shows them (rank order): how many there are, how many citations they show and
    how many of those start at line 1, overall and per kind."""
    return dict(findings=len(top), citations=sum(len(f.get("evidence") or []) for f in top), **count_line_one_citations(top))
