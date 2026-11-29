"""AI fix plan, step 1: the evidence packet the LLM may use for one top finding (facts only, never the repo).

A packet holds what a developer would look at before refactoring:
    facts          what the detectors measured (routes, services, WMC, rule broken, cycle, ...)
    what_if        the deterministic fix the tool already computed (judge/whatif.py) and its measured effect
    evidence       the cited ranges WITH their numbered code lines (same snippets the LLM judge gets)
    members        the subject file's functions/methods (name, lines, complexity): what could be moved or split
    imports        the subject file's imports (which services/repositories it depends on)
    caused_by      the PRs that pushed the finding's numbers up (judge/origin.py), if known
The plan the LLM writes is checked against exactly this packet (llm/fix_plan.py): anything it names that is not in
here is dropped, so the packet is also the "allowed vocabulary" of the plan.
"""
from __future__ import annotations

from repojudge.llm.fix_plan import markdown_lines, summary_lines  # re-exported: report may import judge, not llm

__all__ = ["build_packet", "attach", "markdown_lines", "summary_lines"]

MAX_EVIDENCE = 4
MAX_MEMBERS = 40
MAX_IMPORTS = 40


def subject_file(f: dict) -> str | None:
    files = f.get("files") or []
    return files[0] if files else None


def member_list(path: str | None, snap) -> list[dict]:
    """Functions/methods of the subject file at B, largest complexity first (ties by line), capped."""
    sf = snap.files.get(path) if path else None
    if not sf:
        return []
    fns = sorted(sf.functions, key=lambda fn: (-fn.ccn, fn.start, fn.name))[:MAX_MEMBERS]
    return [dict(name=fn.name, start=fn.start, end=fn.end, cc=fn.ccn) for fn in sorted(fns, key=lambda fn: fn.start)]


def import_list(path: str | None, snap) -> list[str]:
    sf = snap.files.get(path) if path else None
    return sorted({raw for raw, _line in sf.imports})[:MAX_IMPORTS] if sf else []


def evidence_items(f: dict, snippets: dict) -> list[dict]:
    out = []
    for e in (f.get("evidence") or [])[:MAX_EVIDENCE]:
        key = f'{e["file"]}:{e["start"]}:{e["end"]}'      # same key as report/render.snippets_for
        out.append(dict(file=e["file"], start=int(e["start"]), end=int(e["end"]), why=e.get("why", ""),
                        code=snippets.get(key, "")))
    return out


def caused_by(f: dict) -> list[dict]:
    o = f.get("origin") or {}
    return [dict(pr=c.get("pr"), what=c.get("what", "")) for c in (o.get("caused_by") or [])[:3]]


def build_packet(f: dict, snippets: dict, snap) -> dict:
    path = subject_file(f)
    wi = f.get("what_if") or {}
    return dict(
        finding_id=f["id"], title=f.get("title", ""), kind=f.get("kind", ""), verdict=f.get("verdict", ""),
        detectors=f.get("detectors") or [f.get("kind")], principle=f.get("principle", ""), subject_file=path,
        files=(f.get("files") or [])[:8], facts=f.get("facts") or {},
        what_if=dict(action=wi.get("action", ""), effect=wi.get("effect", "")) if wi.get("action") else None,
        evidence=evidence_items(f, snippets), members=member_list(path, snap), imports=import_list(path, snap),
        caused_by=caused_by(f))


def attach(findings: list[dict], results: dict[str, dict]) -> int:
    """Adds f['fix_plan'] from the checked LLM results (keyed by finding id). Returns how many got one."""
    n = 0
    for f in findings:
        if f["id"] in results:
            f["fix_plan"] = results[f["id"]]
            n += 1
    return n
