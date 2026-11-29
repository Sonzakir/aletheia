"""Drift judgment: "better or worse after AI, and why" as one short LLM paragraph built ONLY on numbered facts.

    packet     build_packet(judge, drift): facts F1..Fn taken from judge.json (verdict, bars, rule breaks, AI risk) and
               drift.json (snapshot A = AI marker vs HEAD: size, modules, edges, cycles, emerging hotspots, new
               modules, issues per 1,000 lines), plus the file:line places the reply may point at
    one call   repojudge.llm.client.complete_json (proxy or anthropic-direct; model from REPOJUDGE_LLM_MODEL)
    validate   deterministic: cites are packet fact ids, every number in the text appears in a cited fact (1,877,378 /
               1.9M / 23% / 0.23 normalised), every `where` file:line is in the packet, <= 60 words; else one retry with
               the reason, else status 'rejected' (unvalidated text is never returned)
    cache      replies by packet hash + prompt version + model + attempt in <out>/.llm_cache/drift-judgment, so re-runs
               are identical and free
Imports: only repojudge.llm (this module's own client and ledger).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from repojudge.llm import client as llm_client

PROMPT_VERSION = "drift-judgment-v6"
MAX_WORDS = 60
MAX_ATTEMPTS = 2   # the first reply + one retry that is told why the first was rejected
HOTSPOTS = 5
NEW_MODULES_SHOWN = 6
RULE_ROWS = 3
LEDGER_ID = "drift-judgment"
CAVEATS_IN_PACKET = 3
CAVEAT_PRIORITY = ("signal, not proof", "lower bound", "feature type is not controlled", "not the same as code written")
LIMITS = (   # what the deterministic validator does NOT check (shown next to the judgment, stored in judge.json)
    "Validator: numbers and files are checked against the cited facts; the reasoning between them is not",
)

SYSTEM = (
    "You judge whether a codebase got better or worse after AI coding tools arrived (snapshot A = the AI marker date, "
    "B = today). You get numbered facts from static analysis. Write ONE judgment built only on them.\n"
    "Reply with one JSON object: {\"judgment\": \"2-3 short sentences, plain English, 45-60 words (hard limit 60)\", "
    "\"cites\": [\"F1\", ...], \"where\": [{\"file\": \"...\", \"line\": 123}]}.\n"
    "Rules: start with the answer (Better, Worse or Mixed) and why. Say where the drift is healthy growth and where "
    "it is risk: name the growth (lines, new modules) and say whether it stayed healthy per line; growth alone is not "
    "worse. Call findings 'issues', never 'defects' or 'bugs'. Do not repeat the verdict at the end. Put the fact id "
    "in square brackets right after the claim it backs, e.g. 'rule breaks fell from 201 to 1 [F2]'. Every number you "
    "write must appear in a fact you cite, written as digits, the same way or rounded (1.9M, 23%); never count facts "
    "yourself. Do not invent numbers, files or causes. No slogans, no rhetorical phrases. Caveat facts say what the "
    "data cannot prove: if AI-risk facts drive your answer, cite the caveat that limits them and say it is a signal, "
    "not proof. 'where' = 1-3 places copied exactly from the packet's `places` (file and line). No markdown."
)


# --- packet ------------------------------------------------------------------------------------------------------
# Each fact: text (what the LLM reads and the validator checks) + a card for the UI: `big` (the key figure),
# `label` (one line), `tone` better | worse | neutral | context (size or share, no direction); deterministic.

def build_packet(judge: dict, drift: dict) -> dict:
    """Numbered facts + the places a reply may cite. Pure: same inputs, same packet (and hash)."""
    facts, places = [], []
    facts += verdict_facts(judge)
    facts += bar_facts(judge.get("bars") or {})
    facts += rule_facts(((judge.get("decisions") or {}).get("rules_on_a")) or {}, places, len(facts))
    facts += ai_risk_facts(judge.get("ai_risk") or {})
    facts += issue_density_facts(drift)
    facts += structure_facts(drift)
    facts += hotspot_facts(marker_change(drift), places, len(facts))
    facts += caveat_facts(judge.get("ai_risk") or {})
    numbered = [dict(f, id=f"F{i}") for i, f in enumerate(facts, 1)]
    return dict(repo=judge.get("repo") or drift.get("repo"), marker=str(drift.get("ai_marker") or ""), facts=numbered,
                places=places, caveats=[f["id"] for f in numbered if f.get("kind") == "caveat"])


def fact(text: str, big: str | None = None, label: str | None = None, tone: str = "neutral") -> dict:
    return dict(text=text, big=big, label=label, tone=tone)


def tone_of(a, b, lower_is_better: bool = True, flat: float = 0.05) -> str:
    """worse / better / neutral for a measure where lower is better (rule breaks, debt, tangle); within 5% = neutral."""
    a, b = float(a or 0), float(b or 0)
    if abs(b - a) <= flat * max(abs(a), 1e-9):
        return "neutral"
    return "better" if (b < a) == lower_is_better else "worse"


def arrow(a: str, b: str) -> str:
    return f"{a} → {b}"


def verdict_facts(judge: dict) -> list[dict]:
    """The judge's own verdict and its fact sentences (cards only for the verdict word; the bars below carry numbers)."""
    out = []
    v = str(judge.get("verdict") or "")
    if v:
        word = next((w for w in ("worse", "better", "mixed") if f" {w} " in f" {v.lower()} "), None)
        out.append(fact(f"Deterministic verdict: {v}", word.capitalize() if word else None, "rule-based verdict",
                        {"worse": "worse", "better": "better"}.get(word, "neutral")))
    return out + [fact(str(t)) for t in judge.get("verdict_facts") or [] if t]


def bar_facts(bars: dict) -> list[dict]:
    out = []
    t = bars.get("tangle_share") or {}
    if t.get("a") is not None and t.get("b") is not None and (t.get("size_a") or t.get("size_b")):
        out.append(fact(f"Share of service modules inside the largest tangle: {pct(t['a'])} -> {pct(t['b'])} "
                        f"({t.get('size_a')} -> {t.get('size_b')} modules).",
                        arrow(str(t.get("size_a")), str(t.get("size_b"))), "modules in the largest tangle",
                        tone_of(t["a"], t["b"])))
    s = bars.get("self_admitted_debt") or {}
    if s.get("loc_a") and s.get("loc_b"):
        da, db = 1000 * s["a"] / s["loc_a"], 1000 * s["b"] / s["loc_b"]
        out.append(fact(f"Self-admitted debt comments (TODO/FIXME/HACK): {num(s['a'])} in {num(s['loc_a'])} lines at A -> "
                        f"{num(s['b'])} in {num(s['loc_b'])} lines at B ({da:.2f} -> {db:.2f} per 1,000 lines).",
                        arrow(f"{da:.2f}", f"{db:.2f}"), "TODO/FIXME comments per 1,000 lines", tone_of(da, db)))
    c = bars.get("change_locality") or {}
    a, b = (c.get("before_a") or {}).get("mean"), (c.get("a_to_b") or {}).get("mean")
    if c.get("clause") and a is not None and b is not None:
        out.append(fact(f"Commits: {c['clause']} (single-module commits {pct((c.get('before_a') or {}).get('single_module_share'))}"
                        f" -> {pct((c.get('a_to_b') or {}).get('single_module_share'))}).",
                        arrow(f"{a:.2f}", f"{b:.2f}"), "modules touched per commit",
                        "neutral" if c.get("change") == "same" else tone_of(a, b)))
    return out


def rule_facts(roa: dict, places: list, offset: int) -> list[dict]:
    out = []
    va, vb = roa.get("violations_a", 0), roa.get("violations_b", 0)
    if roa.get("rules"):
        out.append(fact(f"Team module rules (architecture tests): {roa.get('added_after_a', 0)} of {roa['rules']} added after A; "
                        f"import lines breaking them {num(va)} at A -> {num(vb)} at B.",
                        arrow(num(va), num(vb)), "imports breaking the team's module rules", tone_of(va, vb)))
    rows = sorted(roa.get("rows") or [], key=lambda r: -(r.get("violations_a") or 0))[:RULE_ROWS]
    for r in rows:
        if r.get("test") and r.get("line") and r.get("violations_a"):
            name = r.get("short") or r.get("module")
            out.append(fact(f"Rule for module {name} ({r.get('state')}): {num(r.get('violations_a', 0))} "
                            f"breaking imports at A -> {num(r.get('violations_b', 0))} at B; test {r['test']} line {r['line']}.",
                            arrow(num(r.get("violations_a", 0)), num(r.get("violations_b", 0))),
                            f"rule breaks in {name}", tone_of(r.get("violations_a"), r.get("violations_b"))))
            places.append(dict(file=r["test"], line=int(r["line"]), fact=f"F{offset + len(out)}"))
    m = roa.get("manifest") or {}
    if m.get("lines_a") or m.get("lines_b"):
        out.append(fact(f"Import lines that break declared {m.get('kind')} dependencies: {num(m.get('lines_a', 0))} at A -> "
                        f"{num(m.get('lines_b', 0))} at B.", arrow(num(m.get("lines_a", 0)), num(m.get("lines_b", 0))),
                        f"imports breaking declared {m.get('kind')} dependencies", tone_of(m.get("lines_a"), m.get("lines_b"))))
    return out


def ai_risk_facts(air: dict) -> list[dict]:
    n = air.get("counts") or {}
    if not air.get("status") or air.get("status") == "skipped":
        return []
    ai, total = n.get("ai_marked_after_a", 0), n.get("commits_after_a", 0)
    share = f"{100 * ai / total:.1f}%" if total else "n/a"
    out = [fact(f"AI-marked commits after A: {num(ai)} of {num(total)} ({share}, a lower bound); AI-touched production "
                f"files: {num(n.get('ai_touched_files', 0))}; AI-risk comparison status: {str(air['status']).replace('_', ' ')}.",
                share, "of commits since A are marked as AI-written", "context")]
    if air.get("status") != "ok":
        return out
    for o in air.get("outcomes") or []:
        if o.get("lift") is not None and o.get("ci95"):
            lo, hi = o["ci95"]
            tone = "worse" if lo > 1 else "better" if hi < 1 else "neutral"
            what = "new or worse findings" if o.get("metric") == "findings_born_or_worsened" else "fixes within 90 days"
            out.append(fact(f"{o.get('label')}: AI-touched files {o['lift']:.2f}x the expected rate for files of the same "
                            f"size, churn and age (95% CI {lo:.2f}-{hi:.2f}).", f"{o['lift']:.2f}×",
                            f"{what} in AI-touched files vs similar files", tone))
    return out


def issue_density_facts(drift: dict) -> list[dict]:
    """Issues per 1,000 lines at the marker snapshot vs the last one: the same count as the Before/after bonus line."""
    a, z = marker_and_last_snapshot(drift)
    if not a or not z or a is z:
        return []
    da, dz = 1000 * (a.get("findings") or 0) / a["loc"], 1000 * (z.get("findings") or 0) / z["loc"]
    ch = (dz - da) / da if da else 0.0
    return [fact(f"Issues per 1,000 lines (same detectors on both dates): {da:.2f} at {a['date']} ({num(a.get('findings') or 0)} "
                 f"in {num(a['loc'])} lines) -> {dz:.2f} at {z['date']} ({num(z.get('findings') or 0)} in {num(z['loc'])} lines), "
                 f"{'+' if ch >= 0 else ''}{round(ch * 100)}%.", arrow(f"{da:.2f}", f"{dz:.2f}"), "issues per 1,000 lines",
                 tone_of(da, dz))]


def structure_facts(drift: dict) -> list[dict]:
    a, z = marker_and_last_snapshot(drift)
    if not a or not z or a is z:
        return []
    ma, mz = len(a.get("modules") or {}), len(z.get("modules") or {})
    ca, cz = len(a.get("cycles") or []), len(z.get("cycles") or [])
    out = [fact(f"Size: {num(a['loc'])} lines at {a['date']} -> {num(z['loc'])} at {z['date']}; modules {ma} -> {mz}.",
                f"{z['loc'] / a['loc']:.1f}×", "lines of code since A (growth)", "context"),
           fact(f"Cross-module dependencies {num(len(a.get('edges') or []))} -> {num(len(z.get('edges') or []))}; "
                f"module cycles {ca} -> {cz}.", arrow(str(ca), str(cz)), "module cycles",
                tone_of(ca, cz, flat=0))]
    c = marker_change(drift)
    if c:
        new, grown, res = (len(c.get(k) or []) for k in ("new_cycles", "grown_cycles", "resolved_cycles"))
        out.append(fact(f"Cycles between A and B: {new} new, {grown} grown, {res} resolved.", f"{new + grown} / {res}",
                        "cycles new or grown / resolved", tone_of(res, new + grown, lower_is_better=True, flat=0)))
        nm = [m for m in c.get("new_modules") or [] if not m.startswith(".")]
        if nm:
            shown = ", ".join(short_module(m) for m in nm[:NEW_MODULES_SHOWN])
            out.append(fact(f"New modules since A: {len(nm)} (e.g. {shown}).", str(len(nm)), "new modules since A", "context"))
    return out


def hotspot_facts(change: dict | None, places: list, offset: int) -> list[dict]:
    out = []
    for h in ((change or {}).get("emerging_hotspots") or [])[:HOTSPOTS]:
        if h.get("file") and h.get("line"):
            fn = str(h.get("function") or "").split("::")[-1] or "(anonymous)"
            out.append(fact(f"Emerging hotspot (complex and heavily changed at B, not a hotspot at A): {h.get('function')} "
                            f"in {h['file']} line {h['line']}.", fn, f"new hotspot in {posix_base(h['file'])}", "worse"))
            places.append(dict(file=h["file"], line=int(h["line"]), fact=f"F{offset + len(out)}"))
    return out


def caveat_facts(air: dict) -> list[dict]:
    """The AI-risk panel's own caveats (judge.json ai_risk.caveats, verbatim), most relevant first (CAVEAT_PRIORITY),
    so the judgment can say what is signal and not proof."""
    if air.get("status") in (None, "skipped"):
        return []
    cav = [str(c) for c in air.get("caveats") or [] if c]
    rank = lambda c: next((i for i, k in enumerate(CAVEAT_PRIORITY) if k in c.lower()), len(CAVEAT_PRIORITY))
    return [dict(fact(f"Caveat: {c}"), kind="caveat") for c in sorted(cav, key=rank)[:CAVEATS_IN_PACKET]]


def marker_and_last_snapshot(drift: dict) -> tuple[dict | None, dict | None]:
    snaps = [s for s in drift.get("snapshots") or [] if s and s.get("loc")]
    mk = str(drift.get("ai_marker") or (drift.get("timeline") or {}).get("marker") or "")
    a = next((s for s in snaps if str(s.get("date")) >= mk), None)
    return a, (snaps[-1] if snaps else None)


def marker_change(drift: dict) -> dict | None:
    return next((c for c in drift.get("changes") or [] if c.get("kind") == "ai_marker_vs_latest"), None)


def short_module(m: str) -> str:
    return m.rstrip("/").split("/")[-1] or m


def posix_base(p: str) -> str:
    return p.rsplit("/", 1)[-1]


def num(v) -> str:
    return f"{v:,}" if isinstance(v, int) else f"{v:,.3g}" if isinstance(v, float) else str(v)


def pct(v) -> str:
    return "n/a" if v is None else f"{100 * float(v):.1f}%"


def packet_hash(packet: dict) -> str:
    """Hash of what the LLM sees (fact ids + texts, places, repo, marker): UI card fields do not change it."""
    return hashlib.sha256(user_message(packet, None).encode()).hexdigest()


# --- validation (deterministic) ------------------------------------------------------------------------------------

NUMBER = re.compile(r"(?<![A-Za-z_\d.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*([kKMB]\b|%)?")
WORDS = {w: i for i, w in enumerate("zero _ two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                     "fifteen sixteen seventeen eighteen nineteen twenty".split()) if w != "_"}
NUMBER_WORD = re.compile(r"\b(" + "|".join(WORDS) + r")\b", re.I)


def numbers_in(text: str) -> list[tuple[str, float, float]]:   # "one" is left out: too often a pronoun
    """(as written, value, tolerance) per number: '1,877,378' -> 1877378 ±0.5; '1.9M' -> 1.9e6 ±5e4; '23%' -> 23 ±0.5;
    number words two..twenty too ('five' -> 5), so a count written in words is checked like a digit."""
    out = []
    for m in NUMBER.finditer(text):
        whole, frac, suf = m.group(1).replace(",", ""), m.group(2) or "", m.group(3) or ""
        scale = {"k": 1e3, "K": 1e3, "M": 1e6, "B": 1e9}.get(suf, 1.0)
        out.append((m.group(0).strip(), float(f"{whole}.{frac}" if frac else whole) * scale, 0.5 * 10 ** -len(frac) * scale))
    for m in NUMBER_WORD.finditer(text):
        out.append((m.group(0), float(WORDS[m.group(1).lower()]), 0.0))
    return out


def fact_values(text: str) -> list[float]:
    """Every number of a fact, also as a percent (0.407 -> 40.7) and as a fraction (23 -> 0.23)."""
    vals = []
    for _, v, _ in numbers_in(text):
        vals += [v, v * 100, v / 100]
    return vals


def is_number_backed(value: float, tol: float, allowed: list[float]) -> bool:
    return any(abs(value - f) <= tol + 1e-9 for f in allowed)


MARKER = re.compile(r"\s*\[(F\d+(?:\s*,\s*F\d+)*)\]")


def validate_reply(reply: dict, packet: dict) -> tuple[dict | None, str | None]:
    """(clean judgment, None) or (None, reason). Checks shape, cites (list + inline [F#] markers), every number,
    every place, length. The returned text keeps the inline markers (the UI turns them into superscripts)."""
    text = " ".join(str(reply.get("judgment") or "").split())
    plain = MARKER.sub("", text)
    if not plain.strip():
        return None, "empty judgment"
    words = len(plain.split())
    if words > MAX_WORDS:
        return None, f"{words} words (max {MAX_WORDS})"
    facts = {f["id"]: f["text"] for f in packet["facts"]}
    inline = [c.strip() for m in MARKER.finditer(text) for c in m.group(1).split(",")]
    cites = list(dict.fromkeys([str(c).strip() for c in reply.get("cites") or []] + inline))
    if not cites:
        return None, "no fact cited"
    unknown = [c for c in cites if c not in facts]
    if unknown:
        return None, f"cites unknown fact ids {unknown}"
    allowed = [v for c in cites for v in fact_values(facts[c])]
    for shown, v, tol in numbers_in(plain):
        if not is_number_backed(v, tol, allowed):
            return None, f"number {shown!r} is in no cited fact"
    where, reason = validate_places(reply.get("where") or [], packet)
    if reason:
        return None, reason
    return dict(text=text, cites=sorted(cites, key=lambda c: int(c[1:])), where=where), None


def validate_places(where: list, packet: dict) -> tuple[list[dict], str | None]:
    known = {(p["file"], p["line"]): p for p in packet["places"]}
    files = {p["file"]: p for p in packet["places"]}
    out = []
    for w in where if isinstance(where, list) else []:
        f = str((w or {}).get("file") or "") if isinstance(w, dict) else ""
        if f not in files:
            return [], f"file {f!r} is not in the packet"
        line = (w or {}).get("line")
        p = known.get((f, int(line))) if str(line).isdigit() else None
        p = p or files[f]   # a wrong line falls back to the packet's line for that file (the file itself is checked)
        out.append(dict(file=p["file"], line=p["line"], fact=p["fact"]))
    return out, None


# --- call + cache -------------------------------------------------------------------------------------------------

def judge_drift(packet: dict, cache_dir: Path, usage, call=None) -> dict:
    """{status: ok|rejected|off|error, text, cites, where, model, tokens, hash, reason}. Text only when validated."""
    h = packet_hash(packet)
    base = dict(status="off", text=None, cites=[], where=[], model=usage.model, tokens=dict(input=0, output=0), hash=h[:16],
                facts=packet["facts"], caveats=packet.get("caveats") or [], limits=list(LIMITS),
                prompt_version=PROMPT_VERSION)
    if usage.cfg is None:
        return dict(base, reason="LLM off (no key)")
    reason, first_reason = None, None
    for attempt in range(MAX_ATTEMPTS):
        reply = read_cached_or_request(packet, h, attempt, reason, cache_dir, usage, call, base["tokens"])
        if reply is None:
            return dict(base, status="error", reason=reason or "LLM call failed")
        ok, reason = validate_reply(reply, packet)
        if ok:
            return dict(base, status="ok", attempts=attempt + 1, reason=None, retry_reason=first_reason, **ok)
        first_reason = first_reason or reason
    return dict(base, status="rejected", attempts=MAX_ATTEMPTS, reason=reason, retry_reason=first_reason)


def read_cached_or_request(packet: dict, h: str, attempt: int, prior_reason: str | None, cache_dir: Path, usage,
                           call, tokens: dict) -> dict | None:
    key = hashlib.sha256(f"{PROMPT_VERSION}|{usage.model}|{h}|{attempt}".encode()).hexdigest()[:24]
    path = cache_dir / f"{key}.json"
    try:
        cached = json.loads(path.read_text())
        usage.add_cache_hit(LEDGER_ID, attempt, key[:16])
        tokens["input"] += int(cached.get("_tokens_in") or 0)
        tokens["output"] += int(cached.get("_tokens_out") or 0)
        return cached
    except (OSError, ValueError):
        pass
    if not usage.can_spend():
        return None
    t0 = time.time()
    try:
        reply, u = (call or complete)(user_message(packet, prior_reason), usage.cfg)
    except Exception as exc:  # network errors and malformed replies never break the deterministic report
        usage.add_error(LEDGER_ID, attempt, key[:16], str(exc), getattr(exc, "usage", None))
        return None
    usage.add(u, LEDGER_ID, attempt, key[:16], int((time.time() - t0) * 1000))
    tin, tout = int((u or {}).get("input_tokens") or 0), int((u or {}).get("output_tokens") or 0)
    tokens["input"] += tin
    tokens["output"] += tout
    cache_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(reply, _tokens_in=tin, _tokens_out=tout), sort_keys=True))
    return reply


def user_message(packet: dict, prior_reason: str | None) -> str:
    facts = [dict(id=f["id"], text=f["text"]) for f in packet["facts"]]   # the LLM reads the text only, not the UI cards
    msg = json.dumps(dict(facts=facts, places=packet["places"], repo=packet["repo"], marker=packet["marker"]),
                     ensure_ascii=False)
    if prior_reason:
        msg += f"\n\nYour previous reply was rejected: {prior_reason}. Fix that. Stay under {MAX_WORDS} words, numbers only as digits and only from the facts you cite."
    return msg


def complete(user: str, cfg) -> tuple[dict, dict]:
    return llm_client.complete_json(cfg, SYSTEM, user)
