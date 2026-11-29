"""Facts of the Fix-first cards, made exact for the card that shows them (runs in report/judge_report.write_judge, so
both a judge run and a judge re-render of an older judge.json get them; judge.json, its ranking and hash are untouched):

* history: the witness number `changes` is the busiest of the finding's files (n8n: index.ts, 346); a card's fact
  about ITS file needs that file's own count -> witnesses.history gets file / file_changes / peak_file / peak_changes,
  and its text names the file the busiest number belongs to (gates.per_file_changes, gates.history_change_text).
* controllers: design.py counts the service TYPES a controller uses (imported or injected); the constructor beside it
  may take many more parameters (repositories, Optional<Api>) -> ctor_params / ctor_services next to `services`.
* cited span: a file-level card that cites only its declaration line ('public class X {', the first exported constant)
  cites instead what the dependents use (TS: the export they import most, on the cited import lines) or the most
  complex method; the declaration line stays as the next item (fallback, and the LLM judgment may cite it).

May import: core, llm, analysis, integrations (judge rules, docs/ARCHITECTURE.md).
"""
from __future__ import annotations

import re
from collections import Counter

from repojudge.judge import archaeology
from repojudge.judge.evidence import _lines, constructor_facts, declaration_line
from repojudge.judge.gates import history_change_text, per_file_changes

SPAN_KINDS = ("crossing", "unstable_interface", "hub_file", "god_file")
MAX_SPAN = 30          # lines of the new cited span (judge_view embeds 40 per range, with context)
MIN_CCN = 3            # a method below this is not "where the complexity is"
_BAR = re.compile(r"^(\d+) changes since A \(top quarter starts at (\d+)\)")


def enrich_top_cards(r: dict, sb, repo: str | None, history=archaeology.read_history) -> dict:
    """In place on r's top cards. Returns what changed (counts), for logs and tests."""
    byid = {f["id"]: f for f in r.get("findings") or []}
    cards = [byid[i] for i in r.get("top") or [] if i in byid]
    done = dict(history=0, controllers=0, spans=0)
    need = [c for c in cards if (c.get("witnesses") or {}).get("history") and "file_changes" not in c["witnesses"]["history"]]
    if need and repo and (r.get("a") or {}).get("sha") and (r.get("b") or {}).get("sha"):
        counts = history(repo, r["a"]["sha"], r["b"]["sha"]).change_count()
        done["history"] = sum(add_file_changes(c, counts) for c in need)
    for c in cards:
        done["controllers"] += add_constructor_facts(c, sb)
        done["spans"] += cite_strongest_span(c, sb)
    return done


def add_file_changes(card: dict, counts) -> bool:
    h = card["witnesses"]["history"]
    files = card.get("files") or [e["file"] for e in card.get("evidence") or []]
    pf = per_file_changes(files, counts)
    if not pf:
        return False
    h.update(pf)
    m = _BAR.match(h.get("why") or "")
    if m and int(m.group(1)) == h.get("changes"):
        h["why"] = history_change_text(files, counts, int(m.group(1)), float(m.group(2))) + h["why"][m.end():]
    return True


def add_constructor_facts(card: dict, sb) -> bool:
    """promiscuous_controller facts (flat or nested in a merged card) + the constructor's real parameter count."""
    facts = card.get("facts") or {}
    parts = [facts["promiscuous_controller"]] if isinstance(facts.get("promiscuous_controller"), dict) else \
        [facts] if card.get("kind") == "promiscuous_controller" else []
    p = (card.get("files") or [None])[0]
    changed = False
    for x in parts:
        if "ctor_params" in x or not p:
            continue
        cf = constructor_facts(sb, p, x.get("service_types") or [])
        if cf:
            x.update(ctor_params=cf["ctor_params"], ctor_services=cf["ctor_services"])
            changed = True
    for e in card.get("evidence") or []:   # judge.json written before design.py said "used": the count is of types used
        e["why"] = re.sub(r"\b(\d+) injected service types\b", r"\1 service types used", e.get("why") or "")
    return changed


def cite_strongest_span(card: dict, sb) -> bool:
    ev = card.get("evidence") or []
    if card.get("kind") not in SPAN_KINDS or not ev:
        return False
    e0 = ev[0]
    p, s = e0["file"], int(e0["start"])
    if p not in sb.blobs or int(e0["end"]) != s or declaration_line(sb, p) != s:
        return False
    span = imported_export_span(card, sb, p) or complex_method_span(sb, p)
    if not span:
        return False
    a, b, what = span
    card["evidence"] = [dict(file=p, start=a, end=b, why=f"{e0.get('why') or ''}; {what}".lstrip("; ")),
                        dict(e0, why="declaration")] + ev[1:]
    return True


def complex_method_span(sb, p: str) -> tuple[int, int, str] | None:
    sf = sb.files.get(p)
    fns = sorted((fn for fn in (sf.functions if sf else []) if fn.ccn >= MIN_CCN and fn.name != "(anonymous)"),
                 key=lambda fn: (-fn.ccn, -fn.nloc, fn.start))
    if not fns:
        return None
    fn = fns[0]
    return fn.start, min(max(fn.start, fn.end), fn.start + MAX_SPAN - 1), f"most complex method {fn.name.rsplit('::', 1)[-1]} (CCN {fn.ccn})"


def imported_export_span(card: dict, sb, p: str) -> tuple[int, int, str] | None:
    """TS/JS: the name of p that the card's cited dependents import most often (their import lines are the card's
    other evidence items), and the lines of its exported declaration in p."""
    cited = {(e["file"], int(e["start"])) for e in card.get("evidence") or [] if e["file"] != p}
    names = Counter()
    for q, line in cited:
        sf = sb.files.get(q)
        for (raw, ln), ns in ((sf.import_names if sf else None) or {}).items():
            if ln == line and raw.rsplit("/", 1)[-1].split(".")[0] == p.rsplit("/", 1)[-1].split(".")[0]:
                names.update(n for n in ns if n != "default")
    if not names:
        return None
    lines = _lines(sb, p)
    for name, n in names.most_common():
        decl = re.compile(rf"^\s*export\s+(?:declare\s+)?(?:const|let|function\*?|interface|type|enum)\s+{re.escape(name)}\b")
        for i, ln in enumerate(lines):
            if decl.match(ln):
                return i + 1, statement_end(lines, i) + 1, f"export {name}, imported by {n} of the cited files"
    return None


def statement_end(lines: list[str], i: int) -> int:
    """0-based last line of the statement starting on line i: the first line where its brackets are balanced again
    (capped at MAX_SPAN lines)."""
    depth = 0
    for j in range(i, min(len(lines), i + MAX_SPAN)):
        t = re.sub(r"(['\"`])(?:\\.|(?!\1).)*\1", "", lines[j])
        depth += sum(t.count(c) for c in "([{") - sum(t.count(c) for c in ")]}")
        if depth <= 0 and not t.rstrip().endswith(("=", "=>", ",", "|", "&")):
            return j
    return min(len(lines), i + MAX_SPAN) - 1
