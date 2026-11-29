"""Module-passport purposes: an evidence ladder with an optional, quote-locked LLM sentence on top.

Plain dictionaries in and out (passports built by judge/module_passport.py); imports nothing from judge/.
Rung 1: the manifest description. Rung 2: the best sentence in the repo's docs that defines the module, else the
governance feature name. Rung 3: the LLM condenses the doc sentences and identifiers into one plain sentence, only when
no single sentence defines the module. An LLM sentence is kept only when it carries a verbatim run of >= 6 words from a
packet doc sentence (file:line then come from that sentence, never from the LLM) or names >= 2 identifiers that exist
in the packet (then nothing is clickable); otherwise the rung-2 purpose stays and the drop is counted.
No sampling parameters (current Claude models reject `temperature`); replies are cached by packet hash + prompt
version + model, and every call is a row in the shared ledger (llm_usage.json).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections import Counter
from pathlib import Path

from repojudge.llm import client
from repojudge.llm.usage import Usage

PROMPT_VERSION = "module-purpose-v2"
LEDGER_PREFIX = "module-purpose:"   # ledger rows of this feature: finding = "module-purpose:<module>"
MAX_PURPOSE_CALLS = 33        # own cap, so passports never eat the shared budget of the top-5 paragraphs / LLM4SZZ
MIN_QUOTE_WORDS = 6
MIN_IDENTIFIERS = 2
MAX_PURPOSE_WORDS = 40        # a longer LLM purpose is no plain one-sentence purpose; it is dropped
LLM_OFF_HEADER = "LLM off: purpose quoted, not summarised"
LLM_BUDGET_HEADER = "LLM budget used up: purpose quoted, not summarised"
LLM_ON_HEADER = "Purpose quoted from the repo; LLM summaries only where no sentence defines the module, quote-locked"
SYSTEM = (
    "You tell a newcomer what one software module is for, in one plain sentence of at most 30 words. "
    "Use only the supplied doc sentences and identifiers; never guess. "
    'Reply as JSON: {"purpose": str, "quote": str, "quote_file": str, "quote_line": int}. '
    "quote must copy at least six consecutive words exactly from one supplied doc sentence, and quote_file and "
    "quote_line must be that sentence's file and line. If no doc sentence supports the purpose, set quote to an empty "
    "string and name at least two of the supplied identifiers in the purpose."
)
DEFINING_VERBS = frozenset({"is", "are", "provides", "handles", "enables", "allows", "manages", "supports", "offers",
                            "lets", "contains", "implements", "extends", "uses", "builds", "shows",
                            "generates", "computes", "detects"})
NOT_A_DEFINITION = frozenset({"not", "also", "off", "on", "disabled", "enabled", "deprecated", "optional", "required", "configured", "needed",
                              "available", "installed", "activated", "deactivated", "turned", "set"})  # "X is enabled"
SUBJECT_WORDS = 3             # the module name must start within a sentence's first 3 words, after lead words only
SUBJECT_LEAD_WORDS = frozenset({"the", "a", "an", "artemis", "s", "our", "this"})   # "The Deimos module", "Artemis' X"
PREFERRED_WORDS = (8, 40)     # a defining sentence of 8-40 words beats a fragment or a run-on
VERB_GAP = 4                  # ... and a defining verb must follow it within 4 words ("The Deimos module is ...")
MIN_DEFINING_WORDS = 5
QUOTE_EDGES = " \t\n\"'`“”‘’«».…"
_QUOTE_WORD = re.compile(r"[A-Za-z0-9_./{}@:-]+")
_TOKEN = re.compile(r"[a-z0-9][a-z0-9_-]*")
_HANDLE = re.compile(r"(?<![\w.])@[a-z0-9][A-Za-z0-9-]+")   # @maintainer handles never reach a prompt or a quote;
# an uppercase start is a Java annotation (@EntityGraph, @Query), not a person
NO_PURPOSE = dict(purpose=None, rung="none", quote=None, basis=None)
BUDGET_USED_UP = object()     # read_cached_or_request_reply: no cached reply and the budget forbids a real call


def attach_purposes(passports: list[dict], cache_dir: Path, usage: Usage, call=None,
                    max_calls: int = MAX_PURPOSE_CALLS) -> dict:
    """Set purpose, rung, quote and basis on every passport in place; returns the receipt for judge.json."""
    ledger_start = len(usage.rows)
    for passport in passports:
        apply_deterministic_purpose(passport)
    outcomes = apply_llm_purposes_where_undefined(passports, cache_dir, usage, call, max_calls)
    return build_purpose_stats(passports, outcomes, usage, ledger_start, max_calls)


# ---------------------------------------------------------------- rungs 1-2 (deterministic)

def apply_deterministic_purpose(passport: dict) -> None:
    passport.update(build_deterministic_purpose(passport["packet"]))


def build_deterministic_purpose(packet: dict) -> dict:
    """Manifest description, else the best defining doc sentence, else the governance feature name, else none."""
    return (build_manifest_purpose(packet) or build_defining_sentence_purpose(packet)
            or build_governance_purpose(packet) or dict(NO_PURPOSE))


def build_manifest_purpose(packet: dict) -> dict | None:
    manifest = packet.get("manifest_description")
    if not isinstance(manifest, dict) or not str(manifest.get("text") or "").strip():
        return None
    text = str(manifest["text"]).strip()
    return dict(purpose=text, rung="manifest", quote=dict(text=text, file=manifest.get("file"), line=manifest.get("line")),
                basis="manifest")


def build_defining_sentence_purpose(packet: dict) -> dict | None:
    sentence = pick_defining_sentence(packet)
    if sentence is None:
        return None
    return dict(purpose=sentence["text"], rung="quoted", quote=copy_quote(sentence), basis="doc sentence")


def build_governance_purpose(packet: dict) -> dict | None:
    """The feature name of the module's governance row (never the maintainer cell), labelled with its file."""
    feature = read_governance_feature(packet)
    governance = packet.get("governance")
    if not feature or not governance.get("file"):
        return None
    source = str(governance["file"]).rsplit("/", 1)[-1]
    return dict(purpose=f"{feature} (feature name in {source})", rung="quoted",
                quote=dict(text=feature, file=governance["file"], line=governance.get("line")), basis="governance")


def read_governance_feature(packet: dict) -> str | None:
    governance = packet.get("governance")
    if not isinstance(governance, dict):
        return None
    feature = str(governance.get("feature") or governance.get("alias") or "").strip()
    return feature if feature and not _HANDLE.search(feature) else None


def pick_defining_sentence(packet: dict) -> dict | None:
    """The doc sentence whose grammatical subject is the module, followed by a defining verb. Ranked: the module's own
    doc page first (hyperion.mdx for hyperion), then 8-40 words, then earliest (file, line); never shorter-wins."""
    names = build_module_names(packet)
    defining = [s for s in list_quotable_sentences(packet) if is_defining_sentence(s, names)]
    return min(defining, key=lambda s: rank_defining_sentence(s, names)) if defining else None


def build_module_names(packet: dict) -> list[tuple[str, ...]]:
    """Word sequences that name the module: its folder or package name (also with '-' as a space), and its governance
    feature name."""
    name = str(packet.get("module") or "").rsplit("/", 1)[-1].lower()
    variants = [name, name.replace("-", " ").replace("_", " "), (read_governance_feature(packet) or "").lower()]
    names = {tuple(_TOKEN.findall(v)) for v in variants}
    return sorted((n for n in names if n), key=lambda n: (-len(n), n))


def is_defining_sentence(sentence: dict, names: list[tuple[str, ...]]) -> bool:
    """The module opens the sentence as its subject ("Deimos is", "The Deimos module provides"), a defining verb
    follows, and it is no hedge or side remark ("X is also", "X is off by default", a question)."""
    text = sentence["text"].rstrip()
    words = _TOKEN.findall(text.lower())
    subject_end = find_subject_end(words, names)
    if len(words) < MIN_DEFINING_WORDS or text.endswith("?"):
        return False
    if is_name_colon_definition(text, names):
        return True
    return subject_end is not None and has_defining_verb_after(words, subject_end)


def is_name_colon_definition(text: str, names: list[tuple[str, ...]]) -> bool:
    """A glossary line: the module name, then a colon, then what it is ("**Calendar:** See all deadlines ...")."""
    label, colon, _ = text.partition(":")
    words = _TOKEN.findall(label.lower())
    return bool(colon) and len(words) <= SUBJECT_WORDS + 1 and find_subject_end(words, names) == len(words) > 0


def rank_defining_sentence(sentence: dict, names: list[tuple[str, ...]]) -> tuple:
    words = len(_TOKEN.findall(sentence["text"].lower()))
    is_plain_length = PREFERRED_WORDS[0] <= words <= PREFERRED_WORDS[1]
    return (rank_own_doc_page(sentence, names), not is_plain_length, str(sentence.get("file") or ""),
            int_or_zero(sentence.get("line")))


def rank_own_doc_page(sentence: dict, names: list[tuple[str, ...]]) -> int:
    """0: the file is named after the module (deimos.mdx), 1: its name contains the module (atlas-agent.mdx), 2: other."""
    stem = str(sentence.get("file") or "").rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
    stem_words = tuple(_TOKEN.findall(stem.replace("_", " ").replace("-", " ")))
    if stem_words in names:
        return 0
    return 1 if any(is_word_run_inside(name, stem_words) for name in names) else 2


def is_word_run_inside(run: tuple[str, ...], words: tuple[str, ...]) -> bool:
    return any(words[i:i + len(run)] == run for i in range(len(words) - len(run) + 1))


def find_subject_end(words: list[str], names: list[tuple[str, ...]]) -> int | None:
    """Where the module name ends when it opens the sentence, after at most two lead words ("The", "Artemis'")."""
    for start in range(min(SUBJECT_WORDS, len(words))):
        if start > 0 and words[start - 1] not in SUBJECT_LEAD_WORDS:
            return None
        for name in names:
            if tuple(words[start:start + len(name)]) == name:
                return start + len(name)
    return None


def has_defining_verb_after(words: list[str], end: int) -> bool:
    for i in range(end, min(end + VERB_GAP, len(words))):
        if words[i] in DEFINING_VERBS:
            return not (i + 1 < len(words) and words[i + 1] in NOT_A_DEFINITION)
    return False


def list_quotable_sentences(packet: dict) -> list[dict]:
    """Doc sentences that may be quoted or sent: real text, no table row, no @handle."""
    return [s for s in packet.get("doc_sentences") or [] if is_quotable_sentence(s)]


def is_quotable_sentence(sentence) -> bool:
    if not isinstance(sentence, dict) or not isinstance(sentence.get("text"), str):
        return False
    text = sentence["text"].strip()
    return bool(text) and not text.startswith("|") and not _HANDLE.search(text)


def copy_quote(sentence: dict) -> dict:
    return dict(text=sentence["text"], file=sentence.get("file"), line=sentence.get("line"))


def int_or_zero(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------------- rung 3 (LLM, quote-locked)

def is_summary_needed(packet: dict) -> bool:
    """Only when no single sentence defines the module and there is something to condense."""
    if build_manifest_purpose(packet) or pick_defining_sentence(packet):
        return False
    return bool(list_quotable_sentences(packet) or collect_packet_identifiers(packet))


def apply_llm_purposes_where_undefined(passports: list[dict], cache_dir: Path, usage: Usage, call,
                                       max_calls: int) -> Counter:
    """Biggest modules first, at most max_calls of them; returns outcome counts (kept / dropped / error / skipped).
    Cached replies cost nothing, so the budget is checked only before a real call."""
    outcomes = Counter()
    if not usage.is_calling_enabled():
        return outcomes
    cache_dir.mkdir(parents=True, exist_ok=True)
    for passport in pick_llm_candidates(passports, max_calls):
        outcomes[request_llm_purpose_and_keep_if_verified(passport, cache_dir, usage, call)] += 1
    return outcomes


def pick_llm_candidates(passports: list[dict], max_calls: int) -> list[dict]:
    size = lambda p: int_or_zero((p.get("size") or {}).get("files"))
    needed = [p for p in passports if is_summary_needed(p["packet"])]
    return sorted(needed, key=lambda p: (-size(p), str(p.get("module"))))[:max_calls]


def request_llm_purpose_and_keep_if_verified(passport: dict, cache_dir: Path, usage: Usage, call) -> str:
    """'kept' (passport updated), 'dropped' (reply failed the quote lock; rung 2 stays), 'error' (no reply) or
    'skipped' (budget used up and nothing cached)."""
    reply = read_cached_or_request_reply(passport["module"], passport["packet"], cache_dir, usage, call)
    if reply is BUDGET_USED_UP:
        return "skipped"
    if reply is None:
        return "error"
    verified = build_verified_purpose(reply, passport["packet"])
    if verified is None:
        return "dropped"
    passport.update(verified)
    return "kept"


def build_verified_purpose(reply, packet: dict) -> dict | None:
    """The quote lock: the quote must be verbatim in a packet sentence AND the purpose must carry it. Never raises on a
    malformed reply; the LLM's quote_file / quote_line are ignored."""
    purpose = read_reply_purpose(reply)
    if purpose is None:
        return None
    source = find_quoted_sentence(reply.get("quote"), list_quotable_sentences(packet))
    if source is not None and is_quote_carried_by_purpose(purpose, reply.get("quote"), source):
        return dict(purpose=purpose, rung="llm", quote=copy_quote(source), basis="llm quote")
    if has_known_identifiers(purpose, packet):
        return dict(purpose=purpose, rung="llm", quote=None, basis="llm identifiers")
    return None


def read_reply_purpose(reply) -> str | None:
    if not isinstance(reply, dict) or not isinstance(reply.get("purpose"), str):
        return None
    purpose = " ".join(reply["purpose"].split())
    return purpose if purpose and len(purpose.split()) <= MAX_PURPOSE_WORDS else None


def find_quoted_sentence(quote, sentences: list[dict]) -> dict | None:
    """The first packet sentence that contains the quote verbatim (whitespace-normalised), if it has >= 6 words."""
    run = normalise_quote(quote)
    if len(_QUOTE_WORD.findall(run)) < MIN_QUOTE_WORDS:
        return None
    return next((s for s in sentences if run in " ".join(s["text"].split())), None)


def is_quote_carried_by_purpose(purpose: str, quote, source: dict) -> bool:
    """The purpose contains the quote itself, or a >= 6-word run that is verbatim in the quoted sentence
    (case and edge punctuation ignored)."""
    if normalise_quote(quote).lower() in purpose.lower():
        return True
    source_runs = set(list_word_runs(source["text"]))
    return any(run in source_runs for run in list_word_runs(purpose))


def list_word_runs(text: str) -> list[tuple[str, ...]]:
    words = [w for w in (w.strip(".:-") for w in _QUOTE_WORD.findall(text.lower())) if w]
    return [tuple(words[i:i + MIN_QUOTE_WORDS]) for i in range(len(words) - MIN_QUOTE_WORDS + 1)]


def normalise_quote(quote) -> str:
    return " ".join(quote.split()).strip(QUOTE_EDGES) if isinstance(quote, str) else ""


def has_known_identifiers(purpose: str, packet: dict) -> bool:
    """>= 2 distinct packet identifiers in the purpose; longest first, and a matched span cannot count twice
    (api/deimos inside api/deimos/runs)."""
    text, found = purpose, 0
    for ident in sorted(collect_packet_identifiers(packet), key=lambda x: (-len(x), x)):
        m = re.search(rf"(?<![\w-]){re.escape(ident)}(?![\w-])", text)
        if m:
            found += 1
            text = text[:m.start()] + " " * len(m.group(0)) + text[m.end():]
    return found >= MIN_IDENTIFIERS


def collect_packet_identifiers(packet: dict) -> set[str]:
    """Class names, controllers, endpoint paths and file basenames of the module (>= 3 characters)."""
    classes = packet.get("classes") or {}
    rows = [x for x in (classes.get("entities") or []) + (classes.get("top_fan_in") or []) if isinstance(x, dict)]
    doors = [x for x in packet.get("front_doors") or [] if isinstance(x, dict)]
    found = [x.get("name") for x in rows] + [x.get("controller") for x in doors] + [x.get("path") for x in doors]
    found += [basename_without_suffix(x.get("file")) for x in rows + doors]
    return {str(x).strip("/") for x in found if x and len(str(x).strip("/")) >= 3}


def basename_without_suffix(path) -> str | None:
    return str(path).rsplit("/", 1)[-1].rsplit(".", 1)[0] if path else None


def build_request(packet: dict) -> dict:
    """What the model sees: whitelisted fields only, so a maintainer name or handle is never sent."""
    doors = [x for x in packet.get("front_doors") or [] if isinstance(x, dict)]
    return dict(version=PROMPT_VERSION, module=packet.get("module"), feature=read_governance_feature(packet),
                doc_sentences=[{k: s.get(k) for k in ("file", "line", "text")} for s in list_quotable_sentences(packet)],
                endpoints=[f"{d.get('method')} {d.get('path')}" for d in doors][:25],
                identifiers=sorted(collect_packet_identifiers(packet))[:60])


def build_cache_key(packet: dict, model: str | None) -> str:
    packet_hash = hashlib.sha256(json.dumps(packet, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                                            default=str).encode()).hexdigest()
    key = dict(packet_hash=packet_hash, prompt_version=PROMPT_VERSION, model=model)
    return hashlib.sha256(json.dumps(key, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def build_prompt_sha(request: dict) -> str:
    return hashlib.sha256((SYSTEM + json.dumps(request, sort_keys=True)).encode()).hexdigest()[:16]


def read_cached_or_request_reply(module: str, packet: dict, cache_dir: Path, usage: Usage, call=None):
    """The cached reply (ledger: cache row), else one call if the budget allows (ledger: ok or error row);
    None when no reply came, BUDGET_USED_UP when the budget forbids the call."""
    request = build_request(packet)
    sha = build_prompt_sha(request)
    path = cache_dir / f"{build_cache_key(packet, usage.model)}.json"
    cached = read_cached_reply(path)
    if cached is not None:
        usage.add_cache_hit(LEDGER_PREFIX + module, 0, sha)
        return cached
    if not usage.can_spend():
        return BUDGET_USED_UP
    reply = request_reply_and_record_usage(module, request, sha, usage, call)
    if isinstance(reply, dict):
        write_cached_reply(path, reply)
    return reply


def read_cached_reply(path: Path) -> dict | None:
    try:
        reply = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return reply if isinstance(reply, dict) else None


def write_cached_reply(path: Path, reply: dict) -> None:
    try:
        path.write_text(json.dumps(reply, sort_keys=True))
    except (OSError, TypeError, ValueError):
        pass   # an unwritable cache costs a repeat call, never the passport


def request_reply_and_record_usage(module: str, request: dict, sha: str, usage: Usage, call=None):
    fn = call or call_model
    t0 = time.time()
    try:
        reply, tokens = fn(request, usage.cfg)
    except Exception as exc:  # network errors and malformed replies never break the deterministic passport
        usage.add_error(LEDGER_PREFIX + module, 0, sha, str(exc), getattr(exc, "usage", None))
        return None
    usage.add(tokens if isinstance(tokens, dict) else None, LEDGER_PREFIX + module, 0, sha, int((time.time() - t0) * 1000))
    return reply


def call_model(request: dict, cfg) -> tuple[dict, dict]:
    if cfg is None:
        raise client.LLMError("LLM off (no key)")
    return client.complete_json(cfg, SYSTEM, json.dumps(request, sort_keys=True))


# ---------------------------------------------------------------- receipt

def build_purpose_stats(passports: list[dict], outcomes: Counter, usage: Usage, ledger_start: int, max_calls: int) -> dict:
    """quoted = rungs manifest + quoted; quotes_checked = LLM replies checked by the quote lock, quotes_kept of them."""
    rungs = Counter(p.get("rung") for p in passports)
    rows = [r for r in usage.rows[ledger_start:] if str(r.get("finding") or "").startswith(LEDGER_PREFIX)]
    llm_off = is_llm_off(usage, outcomes)
    return dict(total=len(passports), quoted=rungs["manifest"] + rungs["quoted"], llm=rungs["llm"], none=rungs["none"],
                quotes_checked=outcomes["kept"] + outcomes["dropped"], quotes_kept=outcomes["kept"],
                dropped=outcomes["dropped"], errors=outcomes["error"], llm_off=llm_off,
                header=pick_purpose_header(usage, outcomes),
                calls=sum(r.get("status") == "ok" for r in rows), cache_hits=sum(r.get("status") == "cache" for r in rows),
                tokens_in=sum(int(r.get("tokens_in") or 0) for r in rows),
                tokens_out=sum(int(r.get("tokens_out") or 0) for r in rows),
                usd=round(sum(r.get("usd") or 0.0 for r in rows), 6), max_calls=max_calls,
                prompt_version=PROMPT_VERSION, model=usage.model)


def is_llm_off(usage: Usage, outcomes: Counter) -> bool:
    """No key, dry run, or the shared budget ran out before any passport got a reply."""
    return not usage.is_calling_enabled() or is_budget_used_up_before_any_reply(usage, outcomes)


def is_budget_used_up_before_any_reply(usage: Usage, outcomes: Counter) -> bool:
    has_reply = outcomes["kept"] + outcomes["dropped"] + outcomes["error"] > 0
    return usage.is_calling_enabled() and usage.budget_stopped and not has_reply


def pick_purpose_header(usage: Usage, outcomes: Counter) -> str:
    if not usage.is_calling_enabled():
        return LLM_OFF_HEADER
    return LLM_BUDGET_HEADER if is_budget_used_up_before_any_reply(usage, outcomes) else LLM_ON_HEADER
