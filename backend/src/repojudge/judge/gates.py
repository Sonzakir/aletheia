"""Step 4 - three witnesses (DEC-002) + attack gates -> FIX / DECISION NEEDED / SUPPRESSED (Appeals).

Witnesses (a finding needs >= 2):
    team     the repo's own declared intent: ArchUnit rule, or a documented rule matched to this kind (file:line)
    science  a published definition matched (every detector here has one; tool agreement is added as detail)
    history  measurable cost between A and B: change count on its files >= repo median of changed files, or
             self-admitted debt comments in its files, or bug-fix commits touching it (size-controlled lift is
             reported, never used as proof: C10)
Gates (first failure suppresses, reason goes to Appeals):
    1 contract        allowed by the repo's own rules (sanctioned api/domain/dto, ignore list, doc-only reference)
    2 lineage         moved / inherited between A and B and not growing -> not a new problem
    3 counterfactual  for tangles: does removing ONE unsanctioned edge shrink it? if no edge does -> structural, no cheap cut
    4 cost            no change since A -> nothing to pay, park it
    5 witnesses       fewer than 2 witnesses
RefactoringMiner (precise mode, integrations/external_tools.py) refines lineage: a 'born' import in a commit that moved
code INTO that file from another one (Move Method, Extract Class, ...) counts as moved, and a moved / renamed class is
compared with its A path for the genealogy.
    6 team prior      the team demonstrably accepts this kind (Kim & Ernst FSE 2007): >= PRIOR_MIN_AT_A instances at A,
                      fewer than PRIOR_MAX_RATE of them fixed by B, over >= PRIOR_MIN_MONTHS of history. Never suppresses
                      a finding with a team-rule witness (the team's own rule outranks its habit). Runs last, so it only
                      removes findings that passed every evidence gate.
Verdict gate (never suppresses):
    7 deliberate      the PR text, a code comment or a commit message documents the choice (deliberate.py)
                      -> "DECISION (deliberate)" with the quote and its cite, never FIX
User appeals (appeals.py) run after the per-file merge, on the findings users were shown.
Annotations (never suppress): genealogy vs A (born / persisting / worsened / improved), the repo's own better example,
LLM verdict (optional).
"""
from __future__ import annotations

import statistics
from collections import Counter

from repojudge.judge.antipatterns import best_cut, largest_scc, module_graph

SMALL_EFFORT_FILES = 10
PRIOR_MIN_AT_A = 10      # instances at A: enough to call it the team's habit, not chance
PRIOR_MAX_RATE = 0.05    # fewer than 1 in 20 fixed since A = the team accepts this kind
PRIOR_MIN_MONTHS = 6     # A..B must give the team time to fix things (a one-commit window says nothing)


def team_prior_rule() -> dict:
    return dict(min_at_a=PRIOR_MIN_AT_A, max_rate=PRIOR_MAX_RATE, min_months=PRIOR_MIN_MONTHS,
                source="Kim & Ernst, FSE 2007 (history-based warning prioritisation)")


def history_stats(hist, snap) -> dict:
    """Cost bar = top quartile (Q3) of change counts among production files changed between A and B
    (hotspot idea, Tornhill): 'above-normal cost', not 'changed at all'."""
    chg = hist.change_count()
    prod_changed = sorted(chg[p] for p in snap.prod() if chg.get(p))
    q3 = statistics.quantiles(prod_changed, n=4, method="inclusive")[2] if len(prod_changed) >= 4 else 1
    return dict(changes=chg, fixes=hist.fix_count(), median=q3, months=hist.months())


def _shared_type(p: str, sb) -> bool:
    c = sb.classes.get(p)
    name = p.rsplit("/", 1)[-1]
    return bool((c and c.kind in ("entity", "dto")) or "/domain/" in p or "/dto/" in p or name.startswith(("Constants", "Enum"))
                or name.endswith((".model.ts", "Constants.java", ".constants.ts", "Type.java", "Status.java")))


GENERIC_SEGMENTS = {"src", "lib", "main", "java", "app", "packages", "test", "tests", "dto", "dtos", "types", "schemas", "schema",
                    "modules", "module", "services", "service", "utils", "common", "core", "api", "server", "client", "web",
                    "model", "models", "domain", "shared", "frontend", "backend", "webapp", "components", "de", "tum", "cit", "aet",
                    "org", "com", "io", "n8n", "@n8n", "keycloak", "artemis", "resources", "spi", "impl", "internal"}
CONTRACT_NAME = (".dto.ts", "types.ts", ".schema.ts", ".types.ts", "DTO.java", "Dto.java")


def shared_feature_segment(a: str, b: str) -> str | None:
    """A distinctive directory name both paths share (e.g. 'instance-ai' in api-types/dto/instance-ai/ and @n8n/instance-ai/)."""
    seg = lambda p: {x.lower() for x in p.split("/")[:-1]} - GENERIC_SEGMENTS
    common = sorted(seg(a) & seg(b), key=lambda x: (-len(x), x))
    return common[0] if common else None


def is_feature_slice_pair(files: list[str], sb) -> str | None:
    """Contract (DTO / types / schema) + implementation of ONE feature in two modules: they change together by design."""
    if len(files) < 2:
        return None
    a, b = files[:2]
    is_contract = lambda p: _shared_type(p, sb) or p.endswith(CONTRACT_NAME)
    return shared_feature_segment(a, b) if (is_contract(a) or is_contract(b)) else None


def team_witness(f: dict, doc_rules) -> dict | None:
    if f["kind"] == "rule_divergence":
        return dict(type=f["facts"].get("rule_type", "declared rule"), source=f["facts"].get("rule") or f["facts"].get("target_module"),
                    cite=f["facts"].get("rule_cite") or f["evidence"][0])
    for r in doc_rules:
        if f["kind"] in r.kinds or (f["kind"] == "spreading_module" and "module_access" in r.kinds):
            return dict(type="documented rule" + (" (enforced)" if r.enforced else " (not enforced)"),
                        source=r.text, cite=dict(file=r.file, start=r.line, end=r.line))
    return None


def history_witness(f: dict, hs: dict, satd_hits: list) -> dict | None:
    files = f["files"] or []
    ch = max((hs["changes"].get(p, 0) for p in files), default=0)
    fx = sum(hs["fixes"].get(p, 0) for p in files)
    why = []
    if ch >= hs["median"] and ch > 0:
        why.append(history_change_text(files, hs["changes"], ch, hs["median"]))
    if satd_hits:
        why.append(f"{len(satd_hits)} TODO/FIXME/HACK comment(s) by the team")
    if fx >= 2:
        why.append(f"{fx} bug-fix commit touches (extra evidence only)")
    return (dict(type="history", why="; ".join(why), changes=ch, fixes=fx, satd=satd_hits[:3], **per_file_changes(files, hs["changes"]))
            if why else None)


def per_file_changes(files: list[str], changes: dict) -> dict:
    """The card's own file (files[0]) and its change count, and the busiest of its files (the witness number `changes`
    is the busiest one: a card's fact about ITS file must use file_changes, never the max over the finding's files)."""
    if not files:
        return {}
    peak = max(files, key=lambda p: (changes.get(p, 0), p == files[0]))
    return dict(file=files[0], file_changes=changes.get(files[0], 0), peak_file=peak, peak_changes=changes.get(peak, 0))


def history_change_text(files: list[str], changes: dict, ch: int, bar: float) -> str:
    """'N changes since A (top quarter starts at Q)' when N is the card's own file; else name the file N belongs to."""
    pf = per_file_changes(files, changes)
    if not pf or pf["peak_file"] == pf["file"] or pf["peak_changes"] != ch:
        return f"{ch} changes since A (top quarter starts at {bar:.0f})"
    return (f"{ch} changes since A to {pf['peak_file'].rsplit('/', 1)[-1]}, one of its {len(files)} files "
            f"(top quarter starts at {bar:.0f}); {pf['file_changes']} to {pf['file'].rsplit('/', 1)[-1]} itself")


def genealogy(f: dict, prev: dict, class_origins: dict | None = None) -> str:
    """born / persisting / worsened / improved vs the same detector at A (same key, the A path of a class that
    RefactoringMiner saw moved / renamed, or same basename+kind)."""
    origin = (class_origins or {}).get(f["key"])
    p = prev.get((f["kind"], f["key"])) or (origin and prev.get((f["kind"], origin))) \
        or prev.get((f["kind"], f["key"].rsplit("/", 1)[-1]))
    if not p:
        return "born"
    num = lambda d: sum(v for v in d["facts"].values() if isinstance(v, (int, float)) and not isinstance(v, bool))
    a, b = num(p), num(f)
    return "worsened" if b > a * 1.1 else "improved" if b < a * 0.9 else "persisting"


def lineage_gate(f: dict, sb, hist, parent: dict, moved_into: dict | None = None) -> tuple[bool, str]:
    """Spreading modules / rule divergences: are the imports behind it moved, or truly new?
    moved_into (RefactoringMiner): commit -> file -> refactorings that moved code into that file."""
    if f["kind"] not in ("spreading_module", "rule_divergence"):
        return True, ""
    files = set(f["files"])
    mod = f["module"].split("/", 1)[-1]
    ev = [e for e in hist.events if e.file in files and (("." + mod + ".") in e.target or mod in e.target.split("/"))]
    moved_by_refactoring = [e for e in ev if e.kind == "born" and is_moved_by_refactoring(e, moved_into)]
    born = [e for e in ev if e.kind == "born" and e not in moved_by_refactoring]
    if ev and not born:
        how = f"; RefactoringMiner: {_refactoring_names(moved_by_refactoring, moved_into)}" if moved_by_refactoring else ""
        return False, f"all {len(ev)} import changes behind it are MOVES (e.g. PR #{ev[0].pr}), not new dependencies{how}"
    return True, f"{len(born)} new import(s), first in PR #{born[0].pr} ({born[0].date[:10]})" if born else ""


def is_moved_by_refactoring(e, moved_into: dict | None) -> bool:
    return bool(moved_into) and e.file in moved_into.get(e.sha, {})


def _refactoring_names(events: list, moved_into: dict) -> str:
    return ", ".join(sorted({t for e in events for t in moved_into[e.sha][e.file]}))


def counterfactual_gate(f: dict, sb) -> tuple[bool, str, dict]:
    if f["kind"] != "package_cycle":
        return True, "", {}
    g = module_graph(sb)
    base = len(largest_scc(g))
    best = best_cut(g)
    if best is None:
        return False, f"no single unsanctioned edge shrinks the {base}-module tangle: structural, no cheap cut", dict(largest=base)
    a, b, frees, lines = best
    return True, f"cutting {a} -> {b} ({lines} import lines) frees {frees} module(s)", dict(
        cut=[a, b], lines=lines, frees=frees, largest=base)


def better_example(f: dict, sb, bars: dict) -> dict | None:
    """The repo's own correct pattern, to copy (actionability)."""
    if f["kind"] == "spreading_module" and f["facts"].get("api_users"):
        return dict(text=f"{', '.join(m.split('/', 1)[-1] for m in f['facts']['api_users'])} already use(s) its api package", files=[])
    if f["kind"] in ("promiscuous_controller", "brain_controller"):
        cands = [c for c in sb.classes.values() if c.kind == "controller" and c.module == f["module"]
                 and len(c.services) <= 3 and c.wmc <= bars["controller_wmc"] and c.routes >= 3 and not c.repositories]
        if cands:
            c = min(cands, key=lambda c: (-c.routes, c.path))
            return dict(text=f"{c.path.rsplit('/', 1)[-1]} in the same module delegates to {len(c.services)} service(s) only", files=[c.path])
    if f["kind"] in ("meddling_service", "layer_leak"):
        cands = [c for c in sb.classes.values() if c.kind == "service" and c.module == f["module"]
                 and not c.persistence_api and not c.http_types and c.repositories]
        if cands:
            c = min(cands, key=lambda c: (c.loc, c.path))
            return dict(text=f"{c.path.rsplit('/', 1)[-1]} in the same module goes through repositories only", files=[c.path])
    return None


def fix_prior(prev_list: list[dict], cur_list: list[dict], sb) -> dict:
    """Per kind: share of A-instances gone at B while their file still exists (Kim & Ernst FSE 2007, history only)."""
    cur = {(f["kind"], f["key"]) for f in cur_list}
    n, gone = Counter(), Counter()
    for f in prev_list:
        if not all(p in sb.files for p in f["files"][:1]):
            continue
        n[f["kind"]] += 1
        gone[f["kind"]] += (f["kind"], f["key"]) not in cur
    return {k: dict(at_a=n[k], resolved=gone[k], rate=round(gone[k] / n[k], 3)) for k in sorted(n)}


def team_prior_gate(f: dict, prior: dict, months: float) -> tuple[bool, str]:
    """(passed, note). Fails only for a kind the team demonstrably leaves alone, and never against a team rule."""
    p = (prior or {}).get(f["kind"])
    if not p or p["at_a"] < PRIOR_MIN_AT_A:
        return True, f"no team-fix prior: {p['at_a'] if p else 0} instance(s) of this kind at A (needs {PRIOR_MIN_AT_A})"
    numbers = f"{p['resolved']} of {p['at_a']} {f['kind']} instances present at A ({p['rate']:.0%})"
    if months < PRIOR_MIN_MONTHS:
        return True, f"team fixed {numbers}, but A..B spans only {months:.0f} month(s) (needs {PRIOR_MIN_MONTHS})"
    if p["rate"] >= PRIOR_MAX_RATE:
        return True, f"team fixed {numbers} by B: this kind does get fixed"
    if f["witnesses"].get("team"):
        return True, f"team fixed only {numbers}, but a team rule backs this finding ({f['witnesses']['team']['type']}): kept"
    return False, (f"team-fix prior: the team fixed {numbers} by B in {months:.0f} months while their files stayed "
                   f"(threshold: >= {PRIOR_MIN_AT_A} at A and < {PRIOR_MAX_RATE:.0%} fixed): the team accepts this kind "
                   "(Kim & Ernst FSE 2007)")


def deliberate_gate(f: dict, deliberate_of) -> tuple[bool, str, dict | None]:
    """(passed, note, rationale): passed = no documented trade-off found."""
    d = deliberate_of(f) if deliberate_of else None
    if not d:
        return True, "no documented trade-off (PR text, code comment, commit message)", None
    return False, f"deliberate ({d['source']}): \u201c{d['quote']}\u201d ({d['cite']})", d


def judge_all(cands: list[dict], prev: list[dict], sb, hist, hs, doc_rules, satd_of, parent, bars, prs=None,
              prior: dict | None = None, deliberate_of=None, lineage: dict | None = None) -> list[dict]:
    """prior: fix_prior() of prev vs cands (team-prior gate); deliberate_of: f -> documented trade-off or None.
    Without deliberate_of the PR rationale in prs is still used (as before).
    lineage: RefactoringMiner facts (moved_into, class_origins) in precise mode, else {}."""
    prs, lineage = prs or {}, lineage or {}
    if deliberate_of is None:
        deliberate_of = lambda f: (dict(prs[f["key"]], source="PR text", cite=f"PR #{prs[f['key']]['number']}")
                                   if prs.get(f["key"], {}).get("deliberate") else None)
    prev_idx = {}
    for p in prev:
        prev_idx[(p["kind"], p["key"])] = p
        prev_idx.setdefault((p["kind"], p["key"].rsplit("/", 1)[-1]), p)
    out = []
    for f in cands:
        f = dict(f)
        f["genealogy"] = genealogy(f, prev_idx, lineage.get("class_origins"))
        sat = satd_of(f["files"][:5])
        w = dict(team=team_witness(f, doc_rules), science=dict(type="published definition", source=f["paper"]),
                 history=history_witness(f, hs, sat))
        f["witnesses"] = w
        f["n_witnesses"] = sum(1 for v in w.values() if v)
        gates = []
        verdict, reason = None, ""
        # 1 contract
        if f["kind"] == "spreading_module" and set(f["facts"].get("lifted_consumers_b", [])) <= set(f["facts"].get("api_users", [])):
            verdict, reason = "SUPPRESSED", "every consumer already goes through the module's api package (allowed)"
        elif f["kind"] in ("unstable_interface", "crossing") and _shared_type(f["files"][0], sb):
            verdict, reason = "SUPPRESSED", ("shared data type (entity / DTO / constants / model): crossing modules through "
                                             "domain and dto types is allowed by the repo's module rule" if sb.rules.source == "declared"
                                             else "shared data type (entity / DTO / constants / model): co-change with users is expected")
        elif f["kind"] == "modularity_violation" and f["facts"].get("declared_dependency"):
            dd = f["facts"]["declared_dependency"]
            verdict, reason = "SUPPRESSED", (f"not hidden: {dd['user']} declares {dd['used']} in {dd['manifest']} and imports it through "
                                             "the package index, so the co-change is an explicit, declared coupling")
        elif f["kind"] == "modularity_violation" and is_feature_slice_pair(f["files"], sb):
            verdict, reason = "SUPPRESSED", (f"contract and implementation of one feature ('{is_feature_slice_pair(f['files'], sb)}') "
                                             "change together by design: co-change is expected, not hidden coupling")
        elif f["kind"] == "rule_divergence" and f["facts"].get("doc_only"):
            verdict, reason = "SUPPRESSED", "imported name is only used in comments / Javadoc: no real dependency"
        elif f["kind"] == "rule_divergence" and f["facts"].get("frozen"):
            verdict, reason = "SUPPRESSED", "frozen by the team's own baseline ratchet (.boundaries-baseline.json): known debt they already track"
        gates.append(dict(gate="contract", passed=verdict is None, note=reason or "not allowed by any repo rule"))
        # 2 lineage
        if verdict is None:
            ok, note = lineage_gate(f, sb, hist, parent, lineage.get("moved_into"))
            if not ok and f["genealogy"] != "worsened":
                verdict, reason = "SUPPRESSED", note
            gates.append(dict(gate="lineage", passed=ok, note=note or f"genealogy vs A: {f['genealogy']}"))
        # 3 counterfactual
        if verdict is None:
            ok, note, cf = counterfactual_gate(f, sb)
            f["counterfactual"] = cf
            if not ok:
                verdict, reason = "SUPPRESSED", note
            gates.append(dict(gate="counterfactual", passed=ok, note=note or "not a tangle finding"))
        # 4 cost
        if verdict is None:
            ch = max((hs["changes"].get(p, 0) for p in f["files"]), default=0) if f["files"] else 1
            if ch == 0:
                verdict, reason = "SUPPRESSED", "no change since A: nothing is being paid on it right now"
            gates.append(dict(gate="cost", passed=ch > 0, note=f"{ch} changes since A on its files"))
        # 5 witnesses
        if verdict is None:
            if f["n_witnesses"] < 2:
                verdict, reason = "SUPPRESSED", f"only {f['n_witnesses']} witness (needs 2 of 3: team, science, history)"
            gates.append(dict(gate="witnesses", passed=f["n_witnesses"] >= 2, note=f"{f['n_witnesses']} of 3"))
        # 6 team prior
        if verdict is None:
            ok, note = team_prior_gate(f, prior, hist.months())
            if not ok:
                verdict, reason = "SUPPRESSED", note
            gates.append(dict(gate="team prior", passed=ok, note=note))
        f["better_example"] = better_example(f, sb, bars)
        # 7 deliberate (verdict only)
        if verdict is None:
            ok, note, rationale = deliberate_gate(f, deliberate_of)
            gates.append(dict(gate="deliberate", passed=ok, note=note))
            if rationale:
                f["deliberate"], reason = rationale, note
        f["gates"] = gates
        if verdict is None:
            if f.get("deliberate"):
                verdict = "DECISION (deliberate)"
            elif f["kind"] in ("spreading_module", "package_cycle"):
                verdict = "DECISION NEEDED"
            elif w["team"] and len(f["files"]) <= SMALL_EFFORT_FILES:
                verdict = "FIX"
            else:
                verdict = "DECISION NEEDED"
        f["verdict"], f["reason"] = verdict, reason
        out.append(f)
    return out
