"""Delta DSM (dependency structure matrix) for the "before vs after March 2025" question.

One module x module matrix: row imports column, each cell = production import lines at A and at B, marked
new / removed / changed / same (delta DSM, Smaling & de Weck 2007). Matrices stay readable above ~20 nodes
where node-link diagrams do not (Ghoniem et al. 2004), so at most MAX_MODULES declared modules are shown and
the rest fold into OTHER. Order = the dependency structure at B: modules come after the modules they import
(topological order of the strongly connected components), each cycle is one contiguous block, so every mark
above the diagonal is an upward (cycle-closing) dependency. Deterministic: no set or dict order leaks out.
"""
from __future__ import annotations

from collections import Counter

import networkx as nx

MAX_MODULES = 40
MAX_FILES_PER_CELL = 10
OTHER = "(other modules)"


def build_delta_dsm(ea: Counter, eb: Counter, files_a: dict, files_b: dict, modules_a: set, modules_b: set) -> dict:
    """ea/eb: (module, module) -> import lines at A/B; files_a/files_b: same pair -> Counter(importing file -> lines)."""
    sizes = count_lines_per_module(ea, eb)
    cycles = find_cycles_at_b(eb)
    kept = select_modules_cycles_first_then_by_size(sizes, cycles)
    order = order_modules_by_dependency_structure(kept, eb, sizes)
    hidden = len(sizes) - len(kept)
    if hidden:
        order.append(OTHER)
    files, cells = build_cells_with_files(ea, eb, files_a, files_b, {m: i for i, m in enumerate(order)})
    return dict(modules=describe_modules(order, sizes, cycles, modules_a, modules_b), cells=cells, files=files,
                counts=dict(Counter(c["s"] for c in cells)), total_modules=len(sizes), hidden_modules=hidden,
                max_modules=MAX_MODULES, convention="row imports column; order = dependency structure at B (cycles as blocks)")


def count_lines_per_module(ea: Counter, eb: Counter) -> Counter:
    sizes = Counter()
    for a, b in set(ea) | set(eb):
        n = max(ea.get((a, b), 0), eb.get((a, b), 0))
        sizes[a] += n
        sizes[b] += n
    return sizes


def find_cycles_at_b(eb: Counter) -> list[list[str]]:
    """Module cycles (SCCs with > 1 member) at B, largest first."""
    g = nx.DiGraph(sorted(eb))
    comps = [sorted(c) for c in nx.strongly_connected_components(g) if len(c) > 1]
    return sorted(comps, key=lambda c: (-len(c), c))


def select_modules_cycles_first_then_by_size(sizes: Counter, cycles: list[list[str]]) -> list[str]:
    in_cycle = {m for c in cycles for m in c}
    ranked = sorted(sizes, key=lambda m: (m not in in_cycle, -sizes[m], m))
    return ranked[:MAX_MODULES]


def order_modules_by_dependency_structure(kept: list[str], eb: Counter, sizes: Counter) -> list[str]:
    """Providers first: topological order of the SCC condensation of B restricted to `kept`; ties by size, name."""
    ks = set(kept)
    g = nx.DiGraph()
    g.add_nodes_from(sorted(kept))
    g.add_edges_from(sorted(p for p in eb if p[0] in ks and p[1] in ks))
    cond = nx.condensation(g)
    members = {n: sorted(cond.nodes[n]["members"], key=lambda m: (-sizes[m], m)) for n in cond.nodes}
    weight = {n: (-sum(sizes[m] for m in members[n]), members[n][0]) for n in cond.nodes}
    order = []
    for n in nx.lexicographical_topological_sort(cond.reverse(copy=True), key=lambda n: weight[n]):
        order += members[n]
    return order


def build_cells_with_files(ea: Counter, eb: Counter, files_a: dict, files_b: dict, index: dict) -> tuple[list, list]:
    lift = lambda m: m if m in index else OTHER
    agg_a, agg_b, fa, fb = Counter(), Counter(), {}, {}
    for (a, b) in sorted(set(ea) | set(eb)):
        key = (lift(a), lift(b))
        if key[0] == key[1]:
            continue                                   # pairs between two hidden modules
        agg_a[key] += ea.get((a, b), 0)
        agg_b[key] += eb.get((a, b), 0)
        fa.setdefault(key, Counter()).update(files_a.get((a, b), {}))
        fb.setdefault(key, Counter()).update(files_b.get((a, b), {}))
    files, file_ix, cells = [], {}, []
    for key in sorted(set(agg_a) | set(agg_b), key=lambda k: (index[k[0]], index[k[1]])):
        la, lb = agg_a[key], agg_b[key]
        src = fb[key] if lb else fa[key]
        top = sorted(src, key=lambda f: (-src[f], f))[:MAX_FILES_PER_CELL]
        cells.append(dict(r=index[key[0]], c=index[key[1]], a=la, b=lb, s=classify_cell(la, lb),
                          f=[file_ix.setdefault(f, len(file_ix)) for f in top], nf=len(src)))
    files = sorted(file_ix, key=file_ix.get)
    return files, cells


def classify_cell(la: int, lb: int) -> str:
    if not la:
        return "new"
    if not lb:
        return "removed"
    return "changed" if la != lb else "same"


def describe_modules(order: list[str], sizes: Counter, cycles: list[list[str]], modules_a: set, modules_b: set) -> list[dict]:
    cycle_of = {m: i for i, c in enumerate(cycles) for m in c}
    shown = set(order)
    hidden_lines = sum(n for m, n in sizes.items() if m not in shown)
    out = []
    for m in order:
        state = "other" if m == OTHER else "new" if m not in modules_a else "gone" if m not in modules_b else "kept"
        out.append(dict(id=m, lines=hidden_lines if m == OTHER else sizes[m], state=state, cycle=cycle_of.get(m)))
    return out
