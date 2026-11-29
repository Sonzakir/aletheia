"""Bonus: today's rules applied to March 2025 (IDEA-002). For every module-access rule that exists at B, count the
import lines that break it at A and at B. This turns "the team added 12 rules" into "did those decisions deliver?":

  cleaned, then locked   rule added after A, violated at A, clean at B   (the decision paid off)
  locked with debt left  rule added after A, still violated at B
  preventive lock        rule added after A, already clean at A           (guards the future)
  kept clean / regressed rule existed at A: compare A and B
Frozen import lines (on the rule's own ignore list) are counted separately: the team accepted them on purpose.
"""
from __future__ import annotations

import re
import subprocess
from collections import defaultdict

from repojudge.core.rules import classify_edge


def count_rule_breaks(snap, rules) -> dict[str, dict]:
    """module package -> {violation: import lines, frozen: import lines, files: set of breaking files}."""
    per = defaultdict(lambda: dict(violation=0, frozen=0, files=set()))
    for (a, b), lines in sorted(snap.model.edge_lines.items()):
        if snap.roles.get(a) != "prod" or snap.roles.get(b) != "prod":
            continue
        status, source, detail = classify_edge(rules, snap.files[a], snap.files[b])
        if source == "declared" and status in ("violation", "frozen"):
            row = per[detail["target_module"]]
            row[status] += len(lines)
            if status == "violation":
                row["files"].add(a)
    return per


def apply_rules_of_b_to_a(sa, sb, guards: list[dict]) -> dict:
    added = {g["module"]: g for g in guards}
    at_a, at_b = count_rule_breaks(sa, sb.rules), count_rule_breaks(sb, sb.rules)
    rows = [_build_row(m.package, m.file, m.line, added.get(m.package), at_a.get(m.package), at_b.get(m.package))
            for m in sorted(sb.rules.modules, key=lambda m: m.package)]
    return dict(rules=len(rows), added_after_a=len(added), violations_a=sum(r["violations_a"] for r in rows),
                violations_b=sum(r["violations_b"] for r in rows), states=_count_states(rows), rows=rows)


def _build_row(module: str, test: str, line: int, guard: dict | None, a: dict | None, b: dict | None) -> dict:
    va, vb = (a or {}).get("violation", 0), (b or {}).get("violation", 0)
    return dict(module=module, short=module.rsplit(".", 1)[-1], test=test, line=line, added_after_a=guard is not None,
                pr=(guard or {}).get("facts", {}).get("pr"), date=(guard or {}).get("facts", {}).get("date"),
                violations_a=va, violations_b=vb, frozen_b=(b or {}).get("frozen", 0),
                files_a=len((a or {}).get("files", ())), files_b=len((b or {}).get("files", ())),
                state=_classify_state(guard is not None, va, vb))


def _classify_state(is_added: bool, va: int, vb: int) -> str:
    if is_added:
        if va and not vb:
            return "cleaned, then locked"
        if vb:
            return "locked with debt left"
        return "preventive lock"
    if vb > va:
        return "regressed"
    return "kept clean" if not vb else "debt shrinking" if vb < va else "debt unchanged"


def _count_states(rows: list[dict]) -> dict:
    out = defaultdict(int)
    for r in rows:
        out[r["state"]] += 1
    return dict(sorted(out.items()))


PR_NUMBER = re.compile(r"\(#(\d+)\)")


def apply_manifest_rules_to_a(repo: str, b_sha: str, prev: list[dict], cands: list[dict], man_a, man_b) -> dict | None:
    """The same question for repos whose rules live in build manifests (n8n turbo boundaries, Keycloak pom.xml):
    import lines breaking the declared dependencies at A vs B, per rule, plus when the team started enforcing it."""
    if not man_b.is_usable():
        return None
    at_a, at_b = count_manifest_breaks(prev), count_manifest_breaks(cands)
    rows = [dict(rule=r, lines_a=at_a.get(r, {}).get("lines", 0), lines_b=at_b.get(r, {}).get("lines", 0),
                 pairs_a=at_a.get(r, {}).get("pairs", 0), pairs_b=at_b.get(r, {}).get("pairs", 0),
                 frozen_pairs_b=at_b.get(r, {}).get("frozen", 0)) for r in sorted(set(at_a) | set(at_b))]
    guard_added = find_guard_introduction(repo, b_sha, man_b.guard) if man_b.guard else None
    return dict(kind=man_b.kind, guard=man_b.guard, guard_added=guard_added, baseline_a=len(man_a.baseline),
                baseline_b=len(man_b.baseline), lines_a=sum(r["lines_a"] for r in rows), lines_b=sum(r["lines_b"] for r in rows),
                rows=rows)


def count_manifest_breaks(cands: list[dict]) -> dict[str, dict]:
    """rule -> {lines, pairs (module pairs), frozen (pairs fully in the team's baseline)}; manifest candidates only."""
    out = defaultdict(lambda: dict(lines=0, pairs=0, frozen=0))
    for f in cands:
        facts = f.get("facts") or {}
        if f["kind"] != "rule_divergence" or not facts.get("from_unit"):
            continue
        row = out[facts["rule"].split(":", 1)[0]]
        row["lines"] += facts.get("import_lines", 0)
        row["pairs"] += 1
        row["frozen"] += bool(facts.get("frozen"))
    return dict(out)


def find_guard_introduction(repo: str, b_sha: str, guard: dict) -> dict | None:
    """First commit (up to B) that added the guard line, e.g. n8n's '"boundaries": "turbo boundaries"' in package.json."""
    log = subprocess.run(["git", "-C", repo, "log", "--reverse", "-S" + guard["text"], "--format=%h%x09%cs%x09%s", b_sha,
                          "--", guard["file"]], capture_output=True, encoding="utf-8", errors="replace").stdout.splitlines()
    if not log:
        return None
    sha, date, subject = log[0].split("\t", 2)
    pr = PR_NUMBER.search(subject)
    return dict(sha=sha, date=date, pr=int(pr.group(1)) if pr else None, subject=subject[:160])


def is_manifest_rule_empty(m: dict) -> bool:
    """No import line breaks a declared dependency at A or B and nothing is frozen: a 0 -> 0 table says nothing."""
    return not m.get("rows") and not m.get("lines_a") and not m.get("lines_b") and not m.get("baseline_a") and not m.get("baseline_b")


def explain_empty_manifest_rule(m: dict) -> str:
    return (f"none for this repo: no import line breaks a dependency declared in its {m.get('kind')} build files, "
            "at A or at B")


def manifest_markdown_lines(m: dict | None) -> list[str]:
    if not m:
        return []
    if is_manifest_rule_empty(m):
        return ["", f"- **Declared-dependency rule applied to March 2025:** {explain_empty_manifest_rule(m)}.", ""]
    g = m.get("guard_added")
    enforced = (f"enforced since {g['date']} (PR #{g['pr']}, `{m['guard']['file']}:{m['guard']['line']}`)" if g and g.get("pr")
                else f"enforced at B (`{m['guard']['file']}:{m['guard']['line']}`)" if m.get("guard") else "declared in build files, not enforced by a check")
    L = ["", "## Bonus: the declared-dependency rule applied to March 2025", "",
         f"Rule source: {m['kind']} manifests, {enforced}. Import lines breaking the declared dependencies: "
         f"**{m['lines_a']} at A → {m['lines_b']} at B**; baseline of frozen known issues {m['baseline_a']} → {m['baseline_b']}.", "",
         "| Rule | Import lines A → B | Module pairs A → B | Pairs frozen in the team's baseline at B |", "|---|---|---|---|"]
    L += [f"| {r['rule']} | {r['lines_a']} → {r['lines_b']} | {r['pairs_a']} → {r['pairs_b']} | {r['frozen_pairs_b']} |" for r in m["rows"]]
    return L + [""]


def markdown_lines(roa: dict | None) -> list[str]:
    if not roa:
        return []
    if not roa["rules"]:
        return manifest_markdown_lines(roa.get("manifest"))
    L = ["", "## Bonus: today's rules applied to March 2025", "",
         f"{roa['rules']} module-access rules exist at B ({roa['added_after_a']} added after A). Import lines breaking them: "
         f"**{roa['violations_a']} at A → {roa['violations_b']} at B**. States: "
         + ", ".join(f"{k} {v}" for k, v in roa["states"].items()) + ".", "",
         "| Rule (module) | Added after A | Breaking import lines A → B | Frozen import lines at B | State |", "|---|---|---|---|---|"]
    for r in sorted(roa["rows"], key=lambda r: (-r["violations_a"], r["module"])):
        added = f"yes ({r['date']}, PR #{r['pr']})" if r["added_after_a"] and r["pr"] else "yes" if r["added_after_a"] else "no"
        L.append(f"| {r['short']} | {added} | {r['violations_a']} → {r['violations_b']} | {r['frozen_b']} | {r['state']} |")
    return L + [""] + manifest_markdown_lines(roa.get("manifest"))
