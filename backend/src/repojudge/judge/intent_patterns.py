"""Said vs. Did, tier (a): structural claims in PR text found by patterns (deterministic, always on, no LLM).

Four claim kinds over the repo's OWN module names (the fixed list from the module model):
    forbids       "`X` cannot / must not / should not depend on `Y`", "X gains no dependency on Y"
    removes       "removes the dependency of X on Y", "X no longer depends on / imports Y"
    breaks_cycle  "break / resolve the `X` <-> `Y` cycle", "cycle between X and Y"
    moves_to      "move(d) T from `X` to `Y`", "extract the `Y` module from `X`", "into its own module `Y`"
Every claim keeps its sentence VERBATIM (a substring of the PR text) as the quote. A module mention counts only
when it is written like a module: in backticks, next to the word module/package, as a dotted package or a path.
Bare English words ("the course overview") never make a claim on their own.
"""
from __future__ import annotations

import re
from functools import lru_cache

MAX_QUOTE = 420
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z*`(\[#])")
FORBIDS = re.compile(r"\b(cannot|can\s*not|can't|must\s+not|mustn't|may\s+not|should\s+not|shouldn't|is\s+not\s+allowed\s+to|"
                     r"are\s+not\s+allowed\s+to|never|gains?\s+no|adds?\s+no|introduces?\s+no|without\s+adding)\b"
                     r"[^.;]{0,40}?\b(depend\w*|import\w*|reference\w*|coupl\w*|dependenc\w*|used\s+by)", re.I)
REMOVES = re.compile(r"\b(remov\w*|drop\w*|eliminat\w*|get\s+rid\s+of|cut\w*|no\s+longer)\b"
                     r"[^.;]{0,60}?\b(depend\w*|import\w*|reference\w*|coupl\w*|dependenc\w*|used\s+by)", re.I)
BREAKS = re.compile(r"\b(break\w*|broke|resolv\w*|remov\w*|eliminat\w*|fix\w*|untangl\w*)\b[^.;]{0,80}?"
                    r"\b(cycle|cycles|cyclic|circular)\b", re.I)
MOVES = re.compile(r"\b(mov(?:e|es|ed|ing)|relocat\w*|extract\w*|carv\w*|split\w*|migrat\w*|port(?:s|ed)?)\b", re.I)
TO_WORD = re.compile(r"\binto\b|\bto\b|\bits\s+own\b", re.I)
FROM_WORD = re.compile(r"\bfrom\b|\bout\s+of\b", re.I)
PASSIVE_TAIL = re.compile(r"(?:\s+on)?\s+by\b", re.I)          # "imported by", "depended on by": the object depends on the subject
OF_TAIL = re.compile(r"\s*of\b", re.I)                           # "the dependency of `X` on `Y`"


# ---------------------------------------------------------------- sentences and module mentions

def split_sentences(text: str) -> list[str]:
    """Verbatim sentences: one per line piece, split after . ! ? when the next sentence starts."""
    out = []
    for line in (text or "").replace("\r", "").split("\n"):
        for piece in SENTENCE_END.split(line):
            piece = piece.strip()
            if piece:
                out.append(piece)
    return out


def module_aliases(modules) -> list[str]:
    """Short module names of the repo ("server/course" and "client/course" -> "course"), longest first."""
    shorts = {m.split("/", 1)[-1].lower() for m in modules}
    return sorted((s for s in shorts if len(s) >= 3 and re.fullmatch(r"[a-z@][\w@/.-]*", s)), key=lambda s: (-len(s), s))


@lru_cache(maxsize=4096)
def mention_pattern(short: str) -> re.Pattern:
    """Ways a module name is written like a module: `x`, `x/...`, x module, module `x`, x.pkg.Class, app/x/,
    x/service, `a.b.x`. A bare word after from / to / into / on ("from the assessment") is prose, not a module."""
    name = re.escape(short)
    forms = (rf"`{name}`", rf"`{name}[./][\w./*-]*`", rf"(?<![\w/.-]){name}(?:\s+(?:server|client))?\s+(?:module|package)s?\b",
             rf"\b(?:module|package)s?\s+`{name}`", rf"(?<![\w/.-]){name}\.[a-z]\w*\.[A-Z]\w*",
             rf"\b(?:app|artemis)/{name}/", rf"(?<![\w/.-]){name}/(?:service|domain|web|repository|api|dto|manage|shared)\b",
             rf"`[\w.]*\.{name}`")
    return re.compile("|".join(f"(?:{f})" for f in forms), re.I)


def find_mentions(sentence: str, shorts: list[str]) -> list[tuple[int, str]]:
    """(position, short module name) for every module written like a module; a longer name wins at the same place."""
    lower = sentence.lower()
    taken: list[tuple[int, int]] = []
    found = set()
    for short in shorts:
        if short not in lower:
            continue
        for m in mention_pattern(short).finditer(sentence):
            pos = lower.find(short, m.start())
            if pos < 0 or any(a <= pos < b and (a, b) != (pos, pos + len(short)) for a, b in taken):
                continue
            found.add((pos, short))
            taken.append((pos, pos + len(short)))
    return sorted(found)


# ---------------------------------------------------------------- claims

def extract_pattern_claims(text: str, modules) -> list[dict]:
    """All claims in a PR text (title + intent sections). Each: kind, from, to (short module names), quote, tier."""
    shorts = module_aliases(modules)
    claims = []
    for sentence in split_sentences(text):
        mentions = find_mentions(sentence, shorts)
        for claim in claims_of_sentence(sentence, mentions) if mentions else []:
            claims.append(dict(claim, quote=clip_quote(sentence, claim), tier="pattern"))
    return dedupe_claims(claims)


def claims_of_sentence(sentence: str, mentions: list[tuple[int, str]]) -> list[dict]:
    """Every kind that names its modules ("`Org` moved to `core` to break the `a` <-> `b` cycle" = a move AND a
    broken cycle); forbids and removes exclude each other (one dependency statement per sentence)."""
    out = []
    for builder in (cycle_claim, forbids_claim, removes_claim, move_claim):
        claim = builder(sentence, mentions)
        if claim and not (claim["kind"] == "removes" and any(c["kind"] == "forbids" for c in out)):
            out.append(claim)
    return out


def cycle_claim(sentence: str, mentions: list[tuple[int, str]]) -> dict | None:
    m = BREAKS.search(sentence)
    if not m or len(distinct(mentions)) < 2:
        return None
    arrow = re.search(r"<->|<=>|↔|⇄|\bbetween\b", sentence)
    if arrow:
        left = [s for p, s in mentions if p < arrow.start()]
        right = [s for p, s in mentions if p > arrow.start()]
        if arrow.group(0) == "between" and len(distinct([(0, s) for s in right])) >= 2:
            r = distinct([(0, s) for s in right])
            return dict(kind="breaks_cycle", **{"from": r[0], "to": r[1]}, at=m.start())
        if left and right and left[-1] != right[0]:
            return dict(kind="breaks_cycle", **{"from": left[-1], "to": right[0]}, at=m.start())
    near = distinct([(p, s) for p, s in mentions if abs(p - m.end()) < 120])
    return dict(kind="breaks_cycle", **{"from": near[0], "to": near[1]}, at=m.start()) if len(near) >= 2 else None


def forbids_claim(sentence: str, mentions: list[tuple[int, str]]) -> dict | None:
    """"cannot depend" = no dependency at all; "gains no dependency" = this PR adds none (mode no_new)."""
    m = FORBIDS.search(sentence)
    claim = directed_claim("forbids", m, mentions)
    if claim and re.match(r"gains?|adds?|introduces?|without", m.group(1), re.I):
        claim["mode"] = "no_new"
    return claim


def removes_claim(sentence: str, mentions: list[tuple[int, str]]) -> dict | None:
    return directed_claim("removes", REMOVES.search(sentence), mentions)


def directed_claim(kind: str, m, mentions: list[tuple[int, str]]) -> dict | None:
    """Subject = last module before the keyword, object = first module after the dependency word; "... between X and
    Y" after the keyword; "the dependency of X on Y" with no module before the keyword = the first two after it, in
    order. Passive forms ("imported by", "used by", "depended on by") swap subject and object."""
    if not m:
        return None
    before = [s for p, s in mentions if p < m.start()]
    after = distinct([(p, s) for p, s in mentions if p >= m.end()])
    tail = m.string[m.end():]
    if len(after) >= 2 and re.match(r"\s*(?:\w+\s+){0,2}between\b", tail, re.I):
        return dict(kind=kind, **{"from": after[0], "to": after[1]}, at=m.start())
    if not before and len(after) >= 2 and OF_TAIL.match(tail):
        return dict(kind=kind, **{"from": after[0], "to": after[1]}, at=m.start())
    if before and after and before[-1] != after[0]:
        src, dst = (after[0], before[-1]) if is_passive(m, tail) else (before[-1], after[0])
        return dict(kind=kind, **{"from": src, "to": dst}, at=m.start())
    return None


def is_passive(m, tail: str) -> bool:
    return bool(re.match(r"used", m.group(2), re.I) or PASSIVE_TAIL.match(tail))


def move_claim(sentence: str, mentions: list[tuple[int, str]]) -> dict | None:
    """moves_to: target = module after to/into/its own (else the module an extract/carve/split verb names), source =
    module after from/out of; the moved thing = the words between the verb and the first preposition."""
    m = MOVES.search(sentence)
    if not m:
        return None
    rest = sentence[m.end():]
    to, frm = TO_WORD.search(rest), FROM_WORD.search(rest)
    after = lambda off: [s for p, s in mentions if p >= m.end() + off]
    target = next(iter(after(to.start())), None) if to else None
    source = next(iter(after(frm.start())), None) if frm else None
    if re.match(r"extract|carv|split", m.group(1), re.I) and (target is None or (to and frm and frm.start() < to.start())):
        named = [s for p, s in mentions if m.end() <= p and (not frm or p < m.end() + frm.start())]
        target = named[0] if named else target
    thing = moved_thing(rest, to, frm)
    if source is None:
        source = module_named_as_thing(thing, mentions)
    if target is None or target == source:
        return None
    return dict(kind="moves_to", **{"from": source, "to": target}, thing=thing, at=m.start())


def module_named_as_thing(thing: str, mentions: list[tuple[int, str]]) -> str | None:
    """"move the course module to core": the moved thing is itself a module, so it is the source."""
    m = re.fullmatch(r"(\S+)\s+(?:server\s+|client\s+)?module", thing.strip(), re.I)
    return m.group(1).lower() if m and m.group(1).lower() in {s for _, s in mentions} else None


def moved_thing(rest: str, to, frm) -> str:
    stops = [x.start() for x in (to, frm) if x]
    words = re.sub(r"[`*]", "", rest[:min(stops) if stops else 60]).strip(" :,")
    return re.sub(r"^(the|a|an|all|its|our|new)\s+", "", words, flags=re.I).strip()[:80]


def distinct(mentions: list[tuple[int, str]]) -> list[str]:
    return list(dict.fromkeys(s for _, s in mentions))


def clip_quote(sentence: str, claim: dict) -> str:
    """The sentence; when very long, the verbatim window around the claim keyword."""
    if len(sentence) <= MAX_QUOTE:
        return sentence
    start = max(0, claim.get("at", 0) - MAX_QUOTE // 3)
    return sentence[start:start + MAX_QUOTE].strip()


def dedupe_claims(claims: list[dict]) -> list[dict]:
    out = {}
    for c in claims:
        c = {k: v for k, v in c.items() if k != "at"}
        out.setdefault((c["kind"], c["from"] or "", c["to"], c["quote"]), c)
    return [out[k] for k in sorted(out)]
