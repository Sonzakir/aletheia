"""Step 3 (architecture level) - published architecture anti-patterns + rule divergences (deterministic).

Mo, Cai, Kazman, Xiao, Feng, "Architecture Anti-Patterns", TSE 47(5) 2021 (structure + revision history):
    unstable_interface    many dependents AND changes together with them        (fan-in >= 10, >= 5 co-changing dependents)
    crossing              high fan-in and fan-out, co-changes with both sides   (>= 5 / >= 5, >= 2 co-changing each side)
    modularity_violation  files that change together but have no import between them, in different declared
                          modules, SAME language (Java DTO <-> TS model mirror pairs are excluded: conflict C12)
Plus:
    rule_divergence       an import the repo's OWN rules forbid (reflexion model: Murphy, Notkin, Sullivan TSE 2001)
    package_cycle         declared-module cycle on service/repository/web imports (counterfactual gate decides)
    spreading_module      a module whose consumer modules grew by >= 3 since A and that has no access rule
Co-change comes from the A..B history only; commits touching > MAX_FILES files are bulk changes and ignored.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations

import networkx as nx

from repojudge.core.rules import classify_edge, doc_only
from repojudge.judge.archaeology import MAX_FILES
from repojudge.judge.evidence import declaration_evidence

UI_FANIN, UI_CO = 10, 5
CR_FAN, CR_CO = 5, 2
CROSS_EV = 3    # crossing evidence: up to 3 co-changing dependents' imports + 3 of its own imports
MV_MIN = 3
MV_CONF = 0.5   # co-changes / min(commits of a, commits of b) - as repojudge's hidden_coupling
CO_MIN = 2
SPREAD_MIN = 3
CODE_KINDS = {"service", "repository", "controller"}


def cochange(hist, files: set[str]) -> Counter:
    c = Counter()
    for cm in hist.commits:
        fs = sorted({f for f in cm.files if f in files})
        if 1 < len(fs) <= MAX_FILES:
            c.update(combinations(fs, 2))
    return c


def _lang(p: str) -> str:
    return p.rsplit(".", 1)[-1]


def mo_antipatterns(snap, hist) -> list[dict]:
    prod = {p for p in snap.prod() if snap.files[p].lang in ("java", "typescript", "tsx")}
    g = snap.model.file_graph
    co = cochange(hist, prod)
    cc = lambda a, b: co[(a, b) if a < b else (b, a)]
    nchg = hist.change_count()
    out = []
    for p in sorted(prod):
        fi = [q for q in g.predecessors(p) if q in prod]
        fo = [q for q in g.successors(p) if q in prod]
        co_in = [q for q in fi if cc(p, q) >= CO_MIN]
        co_out = [q for q in fo if cc(p, q) >= CO_MIN]
        name = p.rsplit("/", 1)[-1]
        if len(fi) >= UI_FANIN and len(co_in) >= UI_CO:
            out.append(dict(level="architecture", kind="unstable_interface", key=p, files=[p] + sorted(co_in)[:10],
                            module=snap.declared[p], title=f"Unstable interface: {name}",
                            principle="Stable dependencies (dependents keep changing with it)",
                            paper="Mo et al., TSE 2021 (Unstable Interface)", dev_severity=4,
                            facts=dict(fan_in=len(fi), co_changing_dependents=len(co_in), examples=sorted(co_in)[:8]),
                            evidence=[declaration_evidence(snap, p, f"{len(fi)} dependents, {len(co_in)} change with it")]
                            + [_edge_ev(snap, q, p, f"imports {name}, co-changed {cc(p, q)}x") for q in sorted(co_in)[:5]]))
        if len(fi) >= CR_FAN and len(fo) >= CR_FAN and len(co_in) >= CR_CO and len(co_out) >= CR_CO:
            out.append(dict(level="architecture", kind="crossing", key=p, files=[p], module=snap.declared[p],
                            title=f"Crossing: {name}", principle="Modularity (change propagates through this file both ways)",
                            paper="Mo et al., TSE 2021 (Crossing)", dev_severity=4,
                            facts=dict(fan_in=len(fi), fan_out=len(fo), co_in=len(co_in), co_out=len(co_out)),
                            evidence=[declaration_evidence(snap, p, f"fan-in {len(fi)}, fan-out {len(fo)}, co-changes both ways")]
                            + [_edge_ev(snap, q, p, f"imports {name}, co-changed {cc(p, q)}x") for q in sorted(co_in)[:CROSS_EV]]
                            + [_edge_ev(snap, p, q, f"imports {q.rsplit('/', 1)[-1]}, co-changed {cc(p, q)}x")
                               for q in sorted(co_out)[:CROSS_EV]]))
    for (a, b), n in sorted(co.items()):
        if n < MV_MIN or _lang(a) != _lang(b) or snap.declared[a] == snap.declared[b]:
            continue
        if n / max(1, min(nchg.get(a, 0), nchg.get(b, 0))) < MV_CONF:
            continue
        if g.has_edge(a, b) or g.has_edge(b, a):
            continue
        out.append(dict(level="architecture", kind="modularity_violation", key=f"{a}|{b}", files=[a, b],
                        module=snap.declared[a], title=f"Hidden coupling: {a.rsplit('/', 1)[-1]} <-> {b.rsplit('/', 1)[-1]}",
                        principle="Information hiding (a change in one silently needs the other)",
                        paper="Mo et al., TSE 2021 (Modularity Violation); Wong et al., ICSE 2011", dev_severity=3,
                        facts=dict(co_changes=n, modules=[snap.declared[a], snap.declared[b]]),
                        evidence=[declaration_evidence(snap, a, f"changed together {n}x, no import either way"),
                                  declaration_evidence(snap, b, "the other side")]))
    return out


def _edge_ev(snap, src: str, dst: str, why: str) -> dict:
    """The first import line in src that creates the edge src -> dst."""
    ln = min(snap.model.edge_lines.get((src, dst), [1]))
    return dict(file=src, start=ln, end=ln, why=why)


def rule_divergences(snap) -> list[dict]:
    """Imports that the repo's own declared rules forbid (status 'violation', rule_source 'declared')."""
    groups = defaultdict(list)
    for (a, b), lines in sorted(snap.model.edge_lines.items()):
        if snap.roles.get(a) != "prod" or snap.roles.get(b) != "prod":
            continue
        st, src, det = classify_edge(snap.rules, snap.files[a], snap.files[b])
        if st == "violation" and src == "declared":
            groups[(a, det.get("target_module", "?"))].append((b, lines))
    out = []
    for (a, tm), targets in sorted(groups.items()):
        ln = min(min(ls) for _, ls in targets)
        text = snap.blobs.get(a, b"").decode("utf-8", "replace")
        only_doc = all(doc_only(text, b.rsplit("/", 1)[-1].rsplit(".", 1)[0]) for b, _ in targets)
        out.append(dict(level="architecture", kind="rule_divergence", key=f"{a}|{tm}", files=[a] + [b for b, _ in targets],
                        module=snap.declared[a], title=f"Breaks the repo's own module rule: {a.rsplit('/', 1)[-1]} -> {tm.rsplit('.', 1)[-1]}",
                        principle="Declared architecture (module access only via api/domain/dto)",
                        paper="Reflexion model (Murphy, Notkin, Sullivan TSE 2001) over the repo's ArchUnit rules", dev_severity=5,
                        facts=dict(target_module=tm, targets=[b for b, _ in targets], import_lines=sum(len(ls) for _, ls in targets),
                                   doc_only=only_doc),
                        evidence=[dict(file=a, start=ln, end=ln, why=f"imports {len(targets)} class(es) outside {tm}'s allowed packages")]))
    return out


def module_edge_imports(snap, kinds=CODE_KINDS, drop_sanctioned=True):
    """(src_file, dst_file, src_module, dst_module, lines) for every production import that crosses two server
    modules into a service/repository/controller class (domain/dto/api imports are the sanctioned way to cross
    modules in Artemis and would make everything one big cycle)."""
    for (a, b), lines in sorted(snap.model.edge_lines.items()):
        if snap.roles.get(a) != "prod" or snap.roles.get(b) != "prod":
            continue
        ma, mb = snap.declared[a], snap.declared[b]
        if ma == mb or not ma.startswith("server/") or not mb.startswith("server/"):
            continue
        cb = snap.classes.get(b)
        if cb is None or cb.kind not in kinds:
            continue
        if drop_sanctioned and classify_edge(snap.rules, snap.files[a], snap.files[b])[0] in ("sanctioned", "frozen"):
            continue
        yield a, b, ma, mb, lines


def module_graph(snap, kinds=CODE_KINDS, drop_sanctioned=True) -> nx.DiGraph:
    """Declared-module graph on the imports of module_edge_imports, weighted by import lines."""
    g = nx.DiGraph()
    for _, _, ma, mb, lines in module_edge_imports(snap, kinds, drop_sanctioned):
        w = g.edges[ma, mb]["weight"] + len(lines) if g.has_edge(ma, mb) else len(lines)
        g.add_edge(ma, mb, weight=w)
    return g


def largest_scc(g: nx.DiGraph) -> list[str]:
    comps = [sorted(c) for c in nx.strongly_connected_components(g) if len(c) > 1]
    return max(comps, key=lambda c: (len(c), c)) if comps else []


def cut_edges(g: nx.DiGraph) -> list[tuple]:
    """Module edges whose single removal shrinks the largest tangle: (src, dst, frees, lines), sorted by src, dst."""
    base = len(largest_scc(g))
    out = []
    for a, b, d in sorted(g.edges(data=True)):
        h = g.copy()
        h.remove_edge(a, b)
        frees = base - len(largest_scc(h))
        if frees > 0:
            out.append((a, b, frees, d["weight"]))
    return out


def best_cut(g: nx.DiGraph) -> tuple | None:
    """The cut edge that frees the most modules per import line (ties: first by src, dst)."""
    best = None
    for a, b, frees, lines in cut_edges(g):
        if best is None or frees / lines > best[2] / best[3]:
            best = (a, b, frees, lines)
    return best


def files_closing_tangle(snap, cuts: list[tuple]) -> tuple[list[str], list[dict]]:
    """Files whose imports create the cut edges (so history cost can be measured on them) + one cite per file."""
    cut = {(a, b) for a, b, _, _ in cuts}
    files, evidence = [], []
    for a, b, ma, mb, lines in module_edge_imports(snap):
        if (ma, mb) in cut and a not in files:
            files.append(a)
            evidence.append(dict(file=a, start=lines[0], end=lines[0],
                                 why=f"imports {b.rsplit('/', 1)[-1]}: closes the tangle edge {ma} -> {mb}"))
    return files, evidence


def package_cycle(snap) -> list[dict]:
    g = module_graph(snap)
    scc = largest_scc(g)
    if not scc:
        return []
    sub = g.subgraph(scc)
    files, evidence = files_closing_tangle(snap, cut_edges(g))
    return [dict(level="architecture", kind="package_cycle", key=",".join(scc), files=files, module=scc[0],
                 title=f"Module tangle: {len(scc)} modules depend on each other via services/repositories",
                 principle="Acyclic dependencies", paper="Mo et al., TSE 2021 (Package Cycle)", dev_severity=3,
                 facts=dict(modules=scc, edges=sub.number_of_edges(), share=round(len(scc) / max(1, g.number_of_nodes()), 3)),
                 evidence=evidence[:10])]


def consumers(snap, module: str) -> dict[str, list[str]]:
    """consumer module -> files importing something in `module` (production, cross-module)."""
    out = defaultdict(set)
    for (a, b) in snap.model.edge_lines:
        if snap.roles.get(a) == "prod" and snap.roles.get(b) == "prod" and snap.declared[b] == module and snap.declared[a] != module:
            out[snap.declared[a]].add(a)
    return {k: sorted(v) for k, v in sorted(out.items())}


def spreading_modules(sa, sb, parent: dict | None = None, new_modules: set | None = None) -> list[dict]:
    """Modules whose set of consumer modules grew by >= SPREAD_MIN since A and that have no module-access rule.
    Lineage (parent = extracted module -> module it came from): an extracted module is not itself 'spreading'
    (its consumers were the parent's), and consumers are lifted to their parent before counting growth."""
    parent = parent or {}
    guarded = {m.package for m in sb.rules.modules}
    root_of = lambda mod: mod.split("/", 1)[1] if "/" in mod else mod
    lift = lambda mod: parent.get(mod, mod)
    out = []
    mods_b = sorted({m for m in sb.declared.values() if m.startswith("server/")})
    for m in mods_b:
        if m in parent:
            continue
        cb, ca = consumers(sb, m), consumers(sa, lift(m))
        new = sorted({lift(c) for c in cb} - {lift(c) for c in ca} - {lift(m)})
        mods_a = set(sa.declared.values())
        # a brand-new module that many modules start using = new integration surface; an OLD module only counts
        # consumers that already existed at A (new feature modules depending on old ones is normal growth)
        counted = new if (new_modules and m in new_modules) else [c for c in new if c in mods_a]
        if len(counted) < SPREAD_MIN:
            continue
        if any(pkg.endswith("." + root_of(m)) for pkg in guarded):
            continue
        api_users = sorted({c for c, fs in cb.items() for f in fs
                            if any(".api." in raw and "." + root_of(m) + ".api" in raw for raw, _ in sb.files[f].imports)})
        out.append(dict(level="architecture", kind="spreading_module", key=m, files=sorted({f for fs in cb.values() for f in fs})[:40],
                        module=m, title=(f"New, ungoverned integration surface: {root_of(m)} is used by {len(cb)} modules"
                                         if new_modules and m in new_modules else
                                         f"Ungoverned growth: {len(counted)} existing modules newly depend on {root_of(m)}"),
                        principle="Declared architecture (no access rule for a fast-growing dependency)",
                        paper="RecovAr-style decision recovery (Shahbazian et al., ICSA 2018) + reflexion model", dev_severity=3,
                        facts=dict(consumers_a=len(ca), consumers_b=len(cb), new_consumers=new, counted_new=counted,
                                   is_new_module=bool(new_modules and m in new_modules), api_users=api_users,
                                   lifted_consumers_b=sorted({lift(c) for c in cb}),
                                   consumer_files={k: v[:5] for k, v in cb.items()}),
                        evidence=[_import_ev(sb, fs[0], m, f"{c} uses {root_of(m)}") for c, fs in list(cb.items())[:8]]))
    return out


def _import_ev(snap, f: str, module: str, why: str) -> dict:
    lines = sorted(ln for (a, b), ls in snap.model.edge_lines.items() if a == f and snap.declared.get(b) == module for ln in ls)
    ln = lines[0] if lines else 1
    return dict(file=f, start=ln, end=ln, why=why)
