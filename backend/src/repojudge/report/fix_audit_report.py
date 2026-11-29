"""fix_audit.md: the Fix Audit (judge/fix_audit.py) as a short readable page: numbers first, then one row per case."""
from __future__ import annotations

LABEL_TEXT = {
    "real_fix": "Real fix: the metric fell under the bar and the code did not land in a new finding",
    "cosmetic": "Cosmetic: the detector went quiet, the problem is still there",
    "smell_moved": "Smell moved: the code went into another file that became a finding",
    "code_deleted": "Code deleted: the commit mostly removes code (no fix credit)",
    "file_deleted": "File deleted: no rename, no fix credit",
    "unresolved": "Unresolved: the one-file re-analysis disagrees with the full snapshot",
    "measurement_effect": "Measurement effect: co-change finding, the history window moved (no fix credit)",
}
CASE_LABELS = ("real_fix", "cosmetic", "smell_moved", "code_deleted", "file_deleted", "unresolved")


def render_fix_audit_md(r: dict) -> str:
    return "\n".join([*render_header(r), *render_numbers(r), *render_ai_table(r),
                      *[line for lb in CASE_LABELS for line in render_label_section(r, lb)],
                      *render_measurement_effects(r), *render_approximations(r)]) + "\n"


def render_header(r: dict) -> list[str]:
    return [f"# Fix Audit: {r['repo']}", "",
            f"A = {r['a']['spec']} ({r['a']['sha'][:10]}, {r['a']['date']}), B = {r['b']['spec']} "
            f"({r['b']['sha'][:10]}, {r['b']['date']}). Bars frozen on A. No LLM. {r['seconds']} s.", ""]


def render_numbers(r: dict) -> list[str]:
    c, lb, cons = r["counts"], r["summary"]["by_label"], r["consistency_at_a"]
    rows = [("File-level findings at A", c["file_level_at_a"]),
            ("Gone at B (file-level)", c["file_level_vanished"]),
            ("Only renamed (still there at B)", c["renamed_persisting"]),
            *[(LABEL_TEXT[k].split(":")[0], lb[k]) for k in CASE_LABELS],
            ("History-based findings at A / gone (measurement effect)", f"{c['history_based_at_a']} / {lb['measurement_effect']}"),
            ("One-file re-analysis reproduces A findings", f"{cons['reproduced']} / {cons['of']}"),
            ("First-parent commits A..B", r["first_parent_commits"])]
    return ["| Measure | Value |", "|---|---|", *[f"| {k} | {v} |" for k, v in rows], ""]


def render_ai_table(r: dict) -> list[str]:
    ai = r["summary"]["ai"]
    rows = [("All first-parent commits A..B (base rate)", ai["base_rate"])] + \
        [(LABEL_TEXT[k].split(":")[0], ai[k]) for k in ("real_fix", "cosmetic", "smell_moved", "code_deleted", "file_deleted")]
    return ["## AI-marked removing commits (lower bound: only marked commits count)", "",
            "| Group | AI-marked | Of | Share |", "|---|---|---|---|",
            *[f"| {k} | {v['ai']} | {v['of']} | {share(v)} |" for k, v in rows], ""]


def share(v: dict) -> str:
    return f"{100 * v['ai'] / v['of']:.1f}%" if v["of"] else "-"


def render_label_section(r: dict, lb: str) -> list[str]:
    cases = [c for c in r["cases"] if c["label"] == lb]
    if not cases:
        return []
    return [f"## {LABEL_TEXT[lb]} ({len(cases)})", "", "| Finding | File at A | Commit | AI | Why | Evidence |",
            "|---|---|---|---|---|---|", *[render_case_row(c) for c in cases], ""]


def render_case_row(c: dict) -> str:
    cm = c.get("commit") or {}
    pr = f" (#{cm['pr']})" if cm.get("pr") else ""
    commit = f"`{cm['short']}`{pr} {cm['date']}" if cm else "-"
    ai = "yes" if cm.get("is_ai") else ("no" if cm else "-")
    ev = "; ".join(f"`{e['file'].rsplit('/', 1)[-1]}:{e['line']}`@{e['rev']}" for e in c["evidence"])
    return f"| {c['kind']} | `{c['file_at_a'].rsplit('/', 1)[-1]}` | {commit} | {ai} | {c['reason']} | {ev} |"


def render_measurement_effects(r: dict) -> list[str]:
    by = r["summary"]["by_kind"]
    rows = [f"| {k} | {v.get('measurement_effect', 0)} |" for k, v in sorted(by.items()) if v.get("measurement_effect")]
    if not rows:
        return []
    return ["## Measurement effects (not credited)", "", "| Kind | Gone at B |", "|---|---|", *rows, ""]


def render_approximations(r: dict) -> list[str]:
    return ["## Limits", "", *[f"- {a}" for a in r["approximations"]], ""]
