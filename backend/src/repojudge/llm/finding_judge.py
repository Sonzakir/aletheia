"""Stage 6 - LLM judge (optional). Sends only facts + the cited lines, never the repo.

Configured via env (see .env.example): CHECK24_LLM_API_KEY (CHECK24 proxy) or ANTHROPIC_API_KEY (api.anthropic.com,
provider anthropic-direct) + optional REPOJUDGE_LLM_MODEL / _PROVIDER / _BASE_URL,
or the legacy REPOJUDGE_LLM_URL + REPOJUDGE_LLM_KEY + REPOJUDGE_LLM_MODEL (OpenAI-style URL).
Guards: JSON output (temperature 0 only on the OpenAI wire format; current Claude models reject sampling params),
on-disk cache keyed by packet hash (re-runs are
identical and free), and a citation check: the judgment must cite line ranges inside
the evidence it was given, otherwise it is discarded.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

SYSTEM = (
    "You review software architecture. You get facts from static analysis and the exact code "
    "lines behind them (each code line starts with its line number). Write ONE judgment (max 2 sentences): "
    "what design problem these facts indicate, why it matters, and what to fix first. Use only the given "
    "facts and code. Copy numbers verbatim from the facts; never round them or compute new ones. "
    "Cite only line ranges that appear in the code you were given. "
    'Reply as JSON: {"judgment": str, "cited": [{"file": str, "start": int, "end": int}], '
    '"confidence": "low"|"medium"|"high"}'
)

MAX_EVIDENCE = 4
_LINE_NO = re.compile(r"^\s*(\d+)  ", re.M)
_NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
USAGE = dict(prompt_tokens=0, completion_tokens=0, cost=0.0)  # summed over real calls in this process


def packet(finding: dict, snippets: dict) -> dict:
    """Facts + the first MAX_EVIDENCE evidence items, each with its code from snippets (keyed by snippet_key)."""
    return dict(kind=finding["kind"], title=finding["title"], facts=finding["facts"],
                evidence=[dict(e, code=snippets.get(snippet_key(e), "")) for e in finding["evidence"][:MAX_EVIDENCE]])


def snippet_key(e: dict) -> str:
    """'file:start:end', the key report/render.snippets_for writes (same format; llm may not import report).
    file:start alone collides: a 1-line import and an 86-line method can share a start, and the first one written
    decided which code both were sent with."""
    return f'{e["file"]}:{e["start"]}:{e["end"]}'


HEADER_KINDS = {"large_file", "hidden_coupling"}  # their evidence is "the whole file": lines 1.. are imports/licence


def _citable(e: dict, kind: str) -> bool:
    """Evidence with code that says something: code was sent, and it is not a file header standing in for
    'the whole file' (large_file / hidden_coupling evidence from line 1)."""
    if not e.get("code") or not _LINE_NO.search(e["code"]):
        return False
    return not (kind in HEADER_KINDS and int(e["start"]) == 1)


def shown_ranges(pkt: dict) -> dict[str, list[tuple[int, int]]]:
    """file -> merged line ranges of citable code the model actually saw (adjacent ranges joined)."""
    raw: dict[str, list[tuple[int, int]]] = {}
    for e in pkt["evidence"]:
        if _citable(e, pkt.get("kind", "")):
            nos = [int(n) for n in _LINE_NO.findall(e["code"])]
            # clip to the evidence's own lines: a whole-file citation is sent as its first lines only
            a, b = max(nos[0], int(e["start"])), min(nos[-1], int(e["end"]))
            if a <= b:
                raw.setdefault(e["file"], []).append((a, b))
    out = {}
    for f, rs in raw.items():
        merged: list[list[int]] = []
        for s, t in sorted(rs):
            if merged and s <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], t)
            else:
                merged.append([s, t])
        out[f] = [(s, t) for s, t in merged]
    return out


def cited_ok(judg: dict, pkt: dict) -> bool:
    """Every citation must lie inside citable lines that were actually shown to the model."""
    shown = shown_ranges(pkt)
    cited = judg.get("cited") or []
    if not cited or not shown:
        return False
    for c in cited:
        try:
            s, t = int(c.get("start")), int(c.get("end"))
        except (TypeError, ValueError, AttributeError):
            return False
        if s > t or not any(a <= s and t <= b for a, b in shown.get(c.get("file"), [])):
            return False
    return True


_LINE_REF = re.compile(r"\b(?:[Ll]ines?\s*|L)(\d+)(?:\s*(?:-|–|to)\s*L?(\d+))?((?:\s*(?:,|and)\s*\d+)*)")


def bad_numbers(judg: dict, pkt: dict) -> list[str]:
    """Numbers in the judgment that are not supported.
    - line references ('line 120', 'lines 120-188', 'L120') must lie inside code lines shown to the model;
    - every other number must occur in the title, facts or evidence descriptions ('why').
    Code text and evidence line ranges are NOT sources for counts (else an invented '343 callers' passes).
    1-digit numbers are allowed (ordinals, 'two imports')."""
    text = str(judg.get("judgment", ""))
    shown = [r for rs in shown_ranges(pkt).values() for r in rs]
    bad = []
    for m in _LINE_REF.finditer(text):
        spans = [(int(m.group(1)), int(m.group(2) or m.group(1)))]
        spans += [(int(n), int(n)) for n in re.findall(r"\d+", m.group(3) or "")]  # 'lines 120, 130 and 150'
        if not all(any(x <= a <= b <= y for x, y in shown) for a, b in spans):
            bad.append(m.group(0).strip())
    rest = _LINE_REF.sub(" ", text)
    src = dict(title=pkt["title"], facts=pkt["facts"], why=[e.get("why") for e in pkt["evidence"]])
    hay = {n.replace(",", "") for n in _NUM.findall(json.dumps(src, sort_keys=True))}
    return bad + [n for n in _NUM.findall(rest) if len(n.replace(",", "")) > 1 and n.replace(",", "") not in hay]


def validate(j, pkt: dict) -> tuple[str, str]:
    """(status, reason). status: ok | rejected_bad_citation | rejected_unsupported_number | error."""
    if not isinstance(j, dict):
        return "error", f"expected JSON object, got {type(j).__name__}"
    try:
        if not cited_ok(j, pkt):
            rs = "; ".join(f"{f} {a}-{b}" for f, r in sorted(shown_ranges(pkt).items()) for a, b in r)
            return "rejected_bad_citation", f"cite only these shown lines: {rs}"
        bad = bad_numbers(j, pkt)
    except Exception as e:  # malformed fields inside the object
        return "error", f"bad reply shape: {str(e)[:150]}"
    if bad:
        return "rejected_unsupported_number", f"numbers not in the facts: {', '.join(bad)}; copy numbers verbatim"
    return "ok", ""


def _call(pkt: dict) -> dict:
    """Through llm/client.py: the CHECK24 proxy (Anthropic or OpenAI wire format) or anthropic-direct."""
    from repojudge.llm import client as llm_client
    cfg = llm_client.config_from_env()
    if cfg is None:
        raise llm_client.LLMError("LLM off (no key)")
    out, u = llm_client.complete_json(cfg, SYSTEM, json.dumps(pkt, sort_keys=True))
    USAGE["prompt_tokens"] += u["input_tokens"]
    USAGE["completion_tokens"] += u["output_tokens"]
    USAGE["cost"] += llm_client.cost_usd(cfg.model, u["input_tokens"], u["output_tokens"]) or 0.0
    return out


def enabled() -> bool:
    """True when a CHECK24 key, an ANTHROPIC_API_KEY, or the legacy REPOJUDGE_LLM_URL/KEY/MODEL trio is configured."""
    from repojudge.llm import client as llm_client
    return llm_client.config_from_env() is not None


def _read_cache(cp: Path) -> dict | None:
    """Cached final outcome {reply, attempts, cost}, or None (missing/corrupt/old format = cache miss)."""
    try:
        rec = json.loads(cp.read_text())
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) and isinstance(rec.get("reply"), dict) else None


def judge(findings: list[dict], snippets: dict, cache_dir: Path, top_k: int = 10, call=None) -> int:
    """Adds finding['judgment'] in place for the top_k findings. Returns #LLM calls made.

    No citable code -> no call (status 'skipped_no_code'; the deterministic facts stand alone).
    A rejected reply gets ONE retry that tells the model what failed (previous reply + reason in the packet).
    The cache stores the final outcome, so re-runs are identical and free."""
    call = call or _call
    cache_dir.mkdir(parents=True, exist_ok=True)
    n_calls = 0
    for f in findings[:top_k]:
        pkt = packet(f, snippets)
        if not shown_ranges(pkt):
            f["judgment"] = dict(status="skipped_no_code", reason="no citable code lines for this finding")
            continue
        key = dict(pkt=pkt, system=SYSTEM, model=os.environ.get("REPOJUDGE_LLM_MODEL", ""))
        h = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]
        cp = cache_dir / f"{h}.json"
        rec = _read_cache(cp)
        if rec is not None:
            j, attempts, cost = rec.get("reply"), rec.get("attempts", 1), rec.get("cost", 0.0)
        else:
            j, attempts, failed = None, 0, False
            before = USAGE["cost"]
            for retry in (False, True):
                p = pkt if not retry else dict(pkt, previous_reply=j, rejected_because=validate(j, pkt)[1])
                try:
                    reply = call(p)
                except Exception as e:  # network errors must not kill the deterministic report
                    if j is None:       # first attempt failed: nothing to show, nothing to cache
                        f["judgment"] = dict(status="error", error=str(e)[:200])
                        failed = True
                    break               # retry failed: keep (and cache) the first, paid-for reply
                n_calls += 1
                attempts += 1
                if retry and not isinstance(reply, dict):
                    break       # garbage retry: keep (and cache) the first dict reply with its rejection
                j = reply
                if validate(j, pkt)[0] in ("ok", "error"):
                    break
            if failed:
                continue
            cost = round(USAGE["cost"] - before, 6)
            if isinstance(j, dict):  # never cache non-objects; a later run may succeed
                cp.write_text(json.dumps(dict(reply=j, attempts=attempts, cost=cost), sort_keys=True))
        status, reason = validate(j, pkt)
        f["judgment"] = dict(j if isinstance(j, dict) else {}, status=status, attempts=attempts, cost=cost,
                             **({"reason": reason} if reason else {}))
    return n_calls
