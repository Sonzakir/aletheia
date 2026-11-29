"""Call-level coupling: how many real method calls stand behind the import edges a finding rests on (Java only).

An import edge says "file a names a type of file b". The call graph at B (integrations/callgraph.py, exact edges only:
the call binds to a method declared in b) says whether a also CALLS into b. A direction X -> Y with >= 1 import line,
0 call sites through those imports AND 0 call sites without import is `types_only`: a field / parameter type, an
annotation or a constant, so cutting it is cheaper than the import count suggests.

Per finding (fields only; ids, ranking and judge.json `hash` do not change), card["call_sites"]:
    status   "ran" or the call graph's status ("not installed", "skipped (no Java code)", "timed out", "failed: ...",
             "skipped (not Java: the call graph is Java only)")
    blocks   one per detector on the card that rests on imports (a merged per-file card can carry several):
             kind, key, totals (exact), directions [{from, to, import_lines, call_sites, call_sites_without_import,
             types_only, examples <= 3 {file, line, caller, callee}}] (<= MAX_DIRECTIONS, most import lines first;
             all tangle edges for package_cycle); blocks with no import and no call are only counted.
             Directions and examples only on the first DETAILED_TOP ranked findings and on tangles; the totals on all.
             package_cycle: one direction per tangle edge + `cheapest_cut` (fewest call sites, through imports plus
             without import, among the edges whose single removal shrinks the tangle; ties: import lines, then name)
             + the counterfactual cut's call sites.
Edges a finding rests on: unstable_interface = every production importer of the file; crossing = its importers and the
files it imports; rule_divergence = the forbidden imports; modularity_violation = the two files (0 imports by definition,
so only calls without import can show up); package_cycle = antipatterns.module_edge_imports per tangle edge.
`call_sites` counts calls over those file pairs; `call_sites_without_import` counts calls between the same two modules
(same target filter) from file pairs WITHOUT an import edge, e.g. `x.getService().run()` on a returned type.
Module summary (judge.json call_coupling): exact production call sites per declared-module pair next to import lines,
and the mutual pairs (imports both ways) where one direction is types-only.
"""
from __future__ import annotations

import time
from collections import defaultdict

from repojudge.core.rules import classify_edge
from repojudge.integrations.callgraph import CallGraph, Edge
from repojudge.judge.antipatterns import CODE_KINDS, cut_edges, largest_scc, module_edge_imports, module_graph
from repojudge.judge.gates import counterfactual_gate

KINDS = ("package_cycle", "crossing", "modularity_violation", "rule_divergence", "unstable_interface")
MAX_EXAMPLES = 3
MAX_MODULE_PAIRS = 40  # most call sites first; the counts above cover all pairs
DETAILED_TOP = 50      # directions + examples only on the first 50 ranked findings and on tangles; totals on all
MAX_DIRECTIONS = 5     # per non-tangle block, most import lines first; block totals stay exact
NOT_JAVA = "skipped (not Java: the call graph is Java only)"


class CallIndex:
    """Exact call sites between production files, grouped by (caller file, callee file), and by module pair."""

    def __init__(self, sb, graph: CallGraph):
        self.graph = graph
        self.by_pair: dict[tuple[str, str], list[Edge]] = defaultdict(list)
        self.callers_of_file: dict[str, set[str]] = defaultdict(set)
        self.callees_of_file: dict[str, set[str]] = defaultdict(set)
        for e in graph.edges:
            a, b = graph.methods[e.caller].file, graph.methods[e.callee].file
            if a != b and sb.roles.get(a) == "prod" and sb.roles.get(b) == "prod":
                self.by_pair[(a, b)].append(e)
                self.callers_of_file[b].add(a)
                self.callees_of_file[a].add(b)

    def calls(self, a: str, b: str) -> list[Edge]:
        return self.by_pair.get((a, b), [])

    def example(self, e: Edge) -> dict:
        caller, callee = self.graph.methods[e.caller], self.graph.methods[e.callee]
        return dict(file=caller.file, line=e.line, caller=caller.key, callee=callee.key)


# ---------------------------------------------------------------- per finding

def attach_call_sites(cards: list[dict], sb, graph: CallGraph) -> int:
    """card["call_sites"] for every card with a detector in KINDS. Returns the number of cards annotated."""
    index = CallIndex(sb, graph) if graph.is_ran() else None
    n = 0
    for card in cards:
        parts = [p for p in (card.get("_parts") or [card]) if p["kind"] in KINDS]
        if not parts:
            continue
        card["call_sites"] = build_call_sites_of_card(parts, sb, graph, index)
        if card["call_sites"]["status"] == "ran" and not is_detailed_card(card, parts):
            strip_directions(card["call_sites"])
        n += 1
    return n


def is_detailed_card(card: dict, parts: list[dict]) -> bool:
    return (card.get("position") or DETAILED_TOP + 1) <= DETAILED_TOP or any(p["kind"] == "package_cycle" for p in parts)


def strip_directions(cs: dict) -> None:
    """Keep kind, key and the exact totals; drop the per-direction lists (judge.json size)."""
    for b in cs.get("blocks", []):
        b.pop("directions", None)
    cs["detail"] = f"totals only (directions and examples on the first {DETAILED_TOP} ranked findings and on tangles)"


def build_call_sites_of_card(parts: list[dict], sb, graph: CallGraph, index: CallIndex | None) -> dict:
    if index is None:
        return dict(status=graph.status, blocks=[])
    if not any(p.endswith(".java") for part in parts for p in part.get("files") or []):
        return dict(status=NOT_JAVA, blocks=[])
    blocks = [build_block_of_finding(part, sb, index) for part in parts]
    kept = [b for b in blocks if b["directions"]]
    return dict(status="ran", blocks=kept, blocks_without_calls_or_imports=len(blocks) - len(kept))


def build_block_of_finding(f: dict, sb, index: CallIndex) -> dict:
    if f["kind"] == "package_cycle":
        return build_package_cycle_block(f, sb, index)
    pairs = import_pairs_of_finding(f, sb)
    extra = call_pairs_without_import_of_finding(f, sb, index)
    dirs = build_directions(pairs, extra, sb, index)
    shown = sorted(dirs, key=lambda d: (-d["import_lines"], -d["call_sites"], d["from"], d["to"]))[:MAX_DIRECTIONS]
    return dict(kind=f["kind"], key=f.get("key"), directions=shown, totals=sum_directions(dirs))


def sum_directions(dirs: list[dict]) -> dict:
    return dict(directions=len(dirs), types_only_directions=sum(d["types_only"] for d in dirs),
                import_lines=sum(d["import_lines"] for d in dirs), call_sites=sum(d["call_sites"] for d in dirs),
                call_sites_without_import=sum(d["call_sites_without_import"] for d in dirs))


def import_pairs_of_finding(f: dict, sb) -> list[tuple[str, str]]:
    """The (importer, imported) file pairs the finding rests on (modularity_violation: the two files, no import)."""
    g, kind, key = sb.model.file_graph, f["kind"], f.get("key") or ""
    prod = lambda q: sb.roles.get(q) == "prod"
    if kind == "unstable_interface":
        return sorted((q, key) for q in g.predecessors(key) if prod(q)) if key in g else []
    if kind == "crossing":
        if key not in g:
            return []
        return sorted({(q, key) for q in g.predecessors(key) if prod(q)} | {(key, q) for q in g.successors(key) if prod(q)})
    if kind == "modularity_violation":
        return []                                   # no import either way, by definition
    if kind == "rule_divergence":
        importers = [key.split("|", 1)[0]] if "from_unit" not in f["facts"] else list(f.get("files") or [])
        return sorted((a, b) for a in importers for b in f["facts"].get("targets") or [] if (a, b) in sb.model.edge_lines)
    return []


def call_pairs_without_import_of_finding(f: dict, sb, index: CallIndex) -> list[tuple[str, str]]:
    """File pairs that call each other WITHOUT an import edge, in the finding's scope: into / out of the flagged file
    (unstable_interface, crossing), between the two files (modularity_violation), from the importer into forbidden
    classes of the target module (rule_divergence)."""
    kind, key, edges = f["kind"], f.get("key") or "", sb.model.edge_lines
    if kind in ("unstable_interface", "crossing"):
        into = {(q, key) for q in index.callers_of_file.get(key, ())}
        out = {(key, q) for q in index.callees_of_file.get(key, ())} if kind == "crossing" else set()
        return sorted(p for p in into | out if p not in edges)
    if kind == "modularity_violation":
        a, b = key.split("|", 1)
        return [p for p in ((a, b), (b, a)) if index.calls(*p)]
    if kind == "rule_divergence":
        importers = [key.split("|", 1)[0]] if "from_unit" not in f["facts"] else list(f.get("files") or [])
        target_modules = {sb.declared.get(b) for b in f["facts"].get("targets") or []}
        return sorted((a, b) for a in importers for b in index.callees_of_file.get(a, ())
                      if (a, b) not in edges and sb.declared.get(b) in target_modules and is_forbidden_import(sb, a, b))
    return []


def is_forbidden_import(sb, a: str, b: str) -> bool:
    return a in sb.files and b in sb.files and classify_edge(sb.rules, sb.files[a], sb.files[b])[0] == "violation"


def build_directions(pairs: list[tuple[str, str]], extra: list[tuple[str, str]], sb, index: CallIndex) -> list[dict]:
    """Group file pairs by (declared module of the caller / importer, declared module of the callee / imported)."""
    groups = defaultdict(lambda: ([], []))
    for i, ps in enumerate((pairs, extra)):
        for a, b in ps:
            groups[(sb.declared.get(a, "undeclared"), sb.declared.get(b, "undeclared"))][i].append((a, b))
    return [build_direction(x, y, with_import, sb, index, [e for a, b in without for e in index.calls(a, b)])
            for (x, y), (with_import, without) in sorted(groups.items())]


def build_direction(x: str, y: str, pairs: list[tuple[str, str]], sb, index: CallIndex, without_import: list[Edge]) -> dict:
    lines = sum(len(sb.model.edge_lines.get(p, [])) for p in pairs)
    calls = sorted((e for a, b in pairs for e in index.calls(a, b)), key=lambda e: example_sort_key(index, e))
    return dict(**{"from": x, "to": y}, import_lines=lines, call_sites=len(calls), call_sites_without_import=len(without_import),
                types_only=lines > 0 and not calls and not without_import, examples=[index.example(e) for e in calls[:MAX_EXAMPLES]])


def example_sort_key(index: CallIndex, e: Edge) -> tuple:
    return index.graph.methods[e.caller].file, e.line, index.graph.methods[e.callee].key


# ---------------------------------------------------------------- package cycle (tangle) edges

def build_package_cycle_block(f: dict, sb, index: CallIndex) -> dict:
    g = module_graph(sb)
    scc = set(largest_scc(g))
    pairs_of = defaultdict(list)
    for a, b, ma, mb, _ in module_edge_imports(sb):
        pairs_of[(ma, mb)].append((a, b))
    calls_without = count_tangle_calls_without_import(sb, index, pairs_of)
    directions = [build_direction(x, y, pairs_of[(x, y)], sb, index, calls_without.get((x, y), []))
                  for x, y in sorted(g.subgraph(scc).edges())]
    by_dir = {(d["from"], d["to"]): d for d in directions}
    cf = counterfactual_gate(f, sb)[2]
    cut = cf.get("cut")
    return dict(kind="package_cycle", key=f.get("key"), directions=directions, totals=sum_directions(directions),
                cheapest_cut=build_cheapest_cut(g, by_dir),
                counterfactual_cut=dict(cut=cut, import_lines=cf.get("lines"),
                                        call_sites=by_dir[tuple(cut)]["call_sites"] if cut and tuple(cut) in by_dir else None))


def count_tangle_calls_without_import(sb, index: CallIndex, pairs_of: dict) -> dict[tuple[str, str], list[Edge]]:
    """Calls from module X into a service/repository/controller of module Y (unsanctioned) over file pairs that are
    NOT import edges of the tangle: they couple X to Y at run time but do not show up in the import graph."""
    with_import = {p for ps in pairs_of.values() for p in ps}
    out = defaultdict(list)
    for (a, b), calls in index.by_pair.items():
        if (a, b) in with_import or not is_tangle_target(sb, a, b):
            continue
        out[(sb.declared[a], sb.declared[b])].extend(calls)
    return out


def is_tangle_target(sb, a: str, b: str) -> bool:
    """Same filter as antipatterns.module_edge_imports, for a file pair that need not be an import edge."""
    ma, mb = sb.declared.get(a, ""), sb.declared.get(b, "")
    if ma == mb or not ma.startswith("server/") or not mb.startswith("server/"):
        return False
    cb = sb.classes.get(b)
    if cb is None or cb.kind not in CODE_KINDS or a not in sb.files or b not in sb.files:
        return False
    return classify_edge(sb.rules, sb.files[a], sb.files[b])[0] not in ("sanctioned", "frozen")


def build_cheapest_cut(g, by_dir: dict) -> dict | None:
    """Among the edges whose single removal shrinks the largest tangle: fewest call sites (through its imports plus
    without import), then import lines, then name."""
    best = None
    for a, b, frees, lines in cut_edges(g):
        d = by_dir.get((a, b))
        if d is None:
            continue
        cost = d["call_sites"] + d["call_sites_without_import"]
        rank = (cost, lines, a, b)
        if best is None or rank < best[0]:
            best = (rank, dict(cut=[a, b], call_sites=cost, call_sites_via_imports=d["call_sites"],
                               call_sites_without_import=d["call_sites_without_import"], import_lines=lines, frees=frees,
                               types_only=d["types_only"]))
    return best[1] if best else None


# ---------------------------------------------------------------- module summary

def summarize_module_coupling(sb, graph: CallGraph, seconds: float = 0.0) -> dict:
    """judge.json call_coupling: per declared-module pair (production Java code) exact call sites and import lines, and
    the mutual pairs where one direction has imports but no calls."""
    if not graph.is_ran():
        return dict(status=graph.status, graph=graph.summary(), seconds=round(seconds, 1))
    index = CallIndex(sb, graph)
    calls = defaultdict(int)
    for (a, b), es in index.by_pair.items():
        ma, mb = sb.declared.get(a, "undeclared"), sb.declared.get(b, "undeclared")
        if ma != mb:
            calls[(ma, mb)] += len(es)
    imports = count_java_import_lines_between_modules(sb)
    pairs = sorted(set(calls) | set(imports), key=lambda p: (-calls.get(p, 0), -imports.get(p, 0), p))
    mutual = sorted((x, y) for x, y in imports if x < y and (y, x) in imports)
    types_only = [build_mutual_pair(x, y, calls, imports) for x, y in mutual
                  if not calls.get((x, y)) or not calls.get((y, x))]
    return dict(status="ran", graph=graph.summary(), seconds=round(seconds, 1),
                production_call_sites=sum(len(es) for es in index.by_pair.values()),
                cross_module_call_sites=sum(calls.values()), module_pairs_with_calls=len(calls),
                module_pairs_with_calls_between_server_modules=sum(1 for x, y in calls if x.startswith("server/") and y.startswith("server/")),
                module_pairs_total=len(pairs),
                module_pairs=[{"from": x, "to": y, "call_sites": calls.get((x, y), 0), "import_lines": imports.get((x, y), 0)}
                              for x, y in pairs[:MAX_MODULE_PAIRS]],
                mutual_pairs=len(mutual), mutual_pairs_types_only=len(types_only), types_only_mutual_pairs=types_only,
                note="call sites = exact JDT-bound calls between production files; import lines = repojudge's import graph")


def count_java_import_lines_between_modules(sb) -> dict[tuple[str, str], int]:
    """(module a, module b) -> import lines between production JAVA files (the call graph is Java only)."""
    out = defaultdict(int)
    for (a, b), lines in sb.model.edge_lines.items():
        if a.endswith(".java") and b.endswith(".java") and sb.roles.get(a) == "prod" and sb.roles.get(b) == "prod":
            ma, mb = sb.declared.get(a, "undeclared"), sb.declared.get(b, "undeclared")
            if ma != mb:
                out[(ma, mb)] += len(lines)
    return dict(out)


def build_mutual_pair(x: str, y: str, calls: dict, imports: dict) -> dict:
    zero = [d for d in ((x, y), (y, x)) if not calls.get(d)]
    return dict(modules=[x, y], call_sites={f"{x}->{y}": calls.get((x, y), 0), f"{y}->{x}": calls.get((y, x), 0)},
                import_lines={f"{x}->{y}": imports.get((x, y), 0), f"{y}->{x}": imports.get((y, x), 0)},
                types_only=[f"{a}->{b}" for a, b in zero])


def build_call_coupling_and_time(cards: list[dict], sb, graph: CallGraph, t0: float) -> dict:
    """Annotate the cards, then the module summary with the seconds the call-graph part took (graph build included)."""
    n = attach_call_sites(cards, sb, graph)
    out = summarize_module_coupling(sb, graph, time.time() - t0)
    out["cards_annotated"] = n
    return out
