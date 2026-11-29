"""Said vs. Did, tier (b): the LLM PROPOSES structural claims from PR text; it never decides a verdict.

Plain dicts in, plain dicts out (llm imports nothing outside llm/). Used only when a key exists and only on the PRs
the deterministic graph picked (impact first). Guards, in order:
    prefilter      architecture words AND a module name of the repo, else the PR is not sent
    schema         {"claims": [{"kind", "from", "to", "quote"}]}, kind in the 4 kinds, modules from the FIXED list
    verbatim       the quote must be an exact substring of the PR text, else the claim is dropped
    samples        only when samples can differ (temperature > 0 on our request) a claim needs >= 2 of 3 samples;
                   at temperature 0 / no sampling parameter (today: every path) it is 1 answer + the verbatim check
    cache          by packet hash (prompt version + model + text + module list + sample), so re-runs cost nothing
    ledger         every call, cache hit and error goes into the shared Usage ledger (llm_usage.json)
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections import Counter
from pathlib import Path

from repojudge.llm import client as llm_client

PROMPT_VERSION = "said-vs-did-claims-v2"
SAMPLES = 3
MIN_AGREE = 2
VOTE_PLAN = dict(samples=SAMPLES, min_agree=MIN_AGREE, label="2 of 3 samples + verbatim check")
ONE_ANSWER_PLAN = dict(samples=1, min_agree=1, label="1 answer + verbatim check")
KINDS = ("forbids", "removes", "breaks_cycle", "moves_to")
LEDGER_PREFIX = "said-vs-did:pr-"
SYSTEM = (
    "You read the text of one pull request and list the explicit claims it makes about the dependency structure "
    "between the repository's modules. Kinds: forbids (module A must not / cannot depend on module B), removes (the PR "
    "removes a dependency of A on B), breaks_cycle (the PR breaks a dependency cycle between A and B), moves_to (code "
    "moves from module A to module B; A may be null). Use ONLY module names from the given list. The quote must be "
    "copied exactly, character for character, from the text. Never infer a claim that the text does not state. "
    'Return JSON only: {"claims":[{"kind":"...","from":"...","to":"...","quote":"..."}]} (empty list if none).')
PREFILTER = re.compile(r"\b(depend\w*|import\w*|modul\w*|cycl\w*|circular|extract\w*|mov(?:e|ed|es|ing)|relocat\w*|"
                       r"decoupl\w*|coupl\w*|api|boundar\w*|layer\w*|package\w*)\b", re.I)


def is_worth_sending(text: str, modules: list[str]) -> bool:
    """Cheap prefilter: architecture words and at least one module name of the repo."""
    if not text or not PREFILTER.search(text):
        return False
    lower = text.lower()
    return any(re.search(rf"(?<![\w-]){re.escape(m.lower())}(?![\w-])", lower) for m in modules)


def can_samples_differ(cfg) -> bool:
    """Only a request that sets temperature > 0 can give different samples; our requests set 0 or none."""
    if cfg is None:
        return False
    return (llm_client.build_request_body(cfg, "", "").get("temperature") or 0) > 0


def sample_plan(cfg) -> dict:
    return dict(VOTE_PLAN) if can_samples_differ(cfg) else dict(ONE_ANSWER_PLAN)


def build_packet(pr: dict, modules: list[str], model: str | None) -> dict:
    return dict(version=PROMPT_VERSION, model=model, number=pr.get("number"), title=pr.get("title", ""),
                text=pr.get("intent_text", ""), modules=sorted(set(modules)))


def packet_hash(packet: dict, sample: int) -> str:
    raw = json.dumps(dict(system=SYSTEM, packet=packet, sample=sample), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def extract_llm_claims(pr: dict, modules: list[str], cache_dir: Path, usage, call=None, plan: dict | None = None) -> dict:
    """Claims for one PR: {"sent": bool, "claims": [...], "samples_valid": n, "dropped": n}. No call when LLM is off."""
    if not usage.is_calling_enabled():
        return dict(sent=False, claims=[], reason="LLM off (no key)")
    text = (pr.get("title", "") + "\n" + pr.get("intent_text", "")).strip()
    if not is_worth_sending(text, modules):
        return dict(sent=False, claims=[], reason="prefilter: no architecture words with a module name")
    plan = plan or sample_plan(usage.cfg)
    packet = build_packet(pr, modules, usage.model)
    samples = [read_cached_or_request_sample(packet, i, cache_dir, usage, call) for i in range(plan["samples"])]
    return vote_on_samples(samples, text, set(modules), plan)


def vote_on_samples(samples: list, text: str, modules: set[str], plan: dict = VOTE_PLAN) -> dict:
    valid_sets, dropped = [], 0
    for sample in samples:
        raw = claims_of(sample)
        good = [c for c in raw if is_valid_claim(c, text, modules)]
        dropped += len(raw) - len(good)
        if sample is not None:
            valid_sets.append({claim_key(c): c for c in good})
    votes = Counter(k for s in valid_sets for k in s)
    kept = []
    for key, n in sorted(votes.items(), key=lambda kv: (kv[0][0], kv[0][1] or "", kv[0][2])):
        if n >= plan["min_agree"]:
            first = next(s[key] for s in valid_sets if key in s)
            kept.append(dict(kind=key[0], **{"from": key[1], "to": key[2]}, quote=first["quote"], tier="llm",
                             agreement=f"{n}/{plan['samples']}"))
    return dict(sent=True, claims=kept, samples_valid=len(valid_sets), dropped=dropped, check=plan["label"])


def read_cached_or_request_sample(packet: dict, sample: int, cache_dir: Path, usage, call):
    """The sample from the cache, else one call (None when the budget is spent or the call failed)."""
    sha = packet_hash(packet, sample)
    path = cache_dir / f"{sha[:24]}.json"
    row_id = f"{LEDGER_PREFIX}{packet.get('number')}"
    if path.exists():
        usage.add_cache_hit(row_id, sample, sha[:16])
        return json.loads(path.read_text())
    if not usage.can_spend():
        return None
    t0 = time.time()
    try:
        reply, tokens = (call or complete_claims)(dict(packet, sample=sample), usage.cfg)
    except Exception as exc:  # noqa: BLE001 - one failed proposal must not break the deterministic analysis
        usage.add_error(row_id, sample, sha[:16], str(exc), getattr(exc, "usage", None))
        return None
    usage.add(tokens, row_id, sample, sha[:16], int((time.time() - t0) * 1000))
    cache_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reply, sort_keys=True))
    return reply


def complete_claims(packet: dict, cfg) -> tuple[dict, dict]:
    if cfg is None:
        raise llm_client.LLMError("LLM off (no key)")
    return llm_client.complete_json(cfg, SYSTEM, json.dumps(packet, sort_keys=True))


def claims_of(sample) -> list[dict]:
    if not isinstance(sample, dict) or not isinstance(sample.get("claims"), list):
        return []
    return [c for c in sample["claims"] if isinstance(c, dict)]


def is_valid_claim(claim: dict, text: str, modules: set[str]) -> bool:
    """Known kind, both modules from the fixed list (source may be null for moves_to), exact verbatim quote."""
    src, dst, quote = claim.get("from"), claim.get("to"), claim.get("quote")
    has_source = src in modules or (src is None and claim.get("kind") == "moves_to")
    return (claim.get("kind") in KINDS and dst in modules and has_source and src != dst
            and isinstance(quote, str) and len(quote.strip()) >= 8 and quote in text)


def claim_key(claim: dict) -> tuple:
    return claim["kind"], claim.get("from"), claim["to"]
