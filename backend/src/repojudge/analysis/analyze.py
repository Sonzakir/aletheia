"""Stage 5 - Analyze (deterministic): metrics -> ranked, traceable findings + scores.

Every finding carries evidence = list of {file, start, end, why} and a `rank_reason` string.

Ranking (all constants below, nothing fitted per repo, see SEVERITY_DOC / WEIGHT_DOC):
    severity  = kind-specific, continuous, log-scaled, NOT capped: 1.0 ~ "at the detection
                threshold", +1 per doubling beyond it. Common currency across kinds.
    score     = severity * change_weight * role_weight
    change_weight = 0.5 + 0.5 * percentile(commits touching the involved files)   (Tornhill:
                bad code that changes often costs more)
    role_weight   = 1.0 production, 0.3 auxiliary (docs/templates/scripts), 0.2 test
Order: the first TOP_N slots are filled greedily by score under diversity caps (production only,
max TOP_PER_KIND per kind, TOP_PER_MODULE per module, 1 per file); the rest follow by score.
"""
from __future__ import annotations

import hashlib
import math
import re
from bisect import bisect_right
from collections import Counter, defaultdict

import networkx as nx

from repojudge.core.history import History
from repojudge.core.model import Model
from repojudge.core.rules import RuleSet, classify_edges, summarize

SEVERITY_DOC = {
    "cycle": "SCC: 1 + log2(#modules); 2-module cycle inside a bigger SCC: 1 + 0.5*log2(1 + heavy/light imports)",
    "complex_function": "1 + log2(CCN / 15)",
    "hotspot_file": "sqrt(log2(1 + commits/10) * log2(1 + decisions/25)); decisions = sum(CCN-1) over functions; "
                    "only files in the top 10% of production files by commits with >= 50 decisions",
    "hub_file": "(1 + log2(prod fan-in / 10)) * volatility; volatility = mean(fo/(fo+20), dec/(dec+50), "
                "commits/(commits+50)) for fan-out fo, decisions dec",
    "hidden_coupling": "confidence * (1 + log2(co-commits / 3)); confidence = co-commits / min(commits a, b)",
    "large_file": "1 + log2(LOC / 1000)",
    "quick_win": "(1 + log2(1 + modules freed from the cycle)) * (1 + 1/sqrt(imports to change)); "
                 "greedy untangle plan, max gain/effort per step",
    "rule_violation": "declared (repo's own architecture test) 2.0, declared but name used only in comments 1.0, "
                      "convention (Spring layer) 1.0; x (1 + 0.25*log2(#imports)) per (source file, target module)",
}
WEIGHT_DOC = {
    "score": "severity * change_weight * role_weight (rounded to 4 decimals, ties by id)",
    "change_weight": "0.5 + 0.5 * percentile of commits (max over evidence files) among all files",
    "role_weight": "production 1.0, auxiliary (docs/templates/scripts/examples) 0.3, test 0.2",
    "top10": "greedy by score: production only, <=3 per kind, <=2 per module, <=1 per file",
    "hub_filter": "hub only if prod fan-in>=10 and not data-like (decisions<10, or constants/enum/dto/model/types name)",
    "cycle_cut": "weighted Eades-Lin-Smyth order; back edges = cut set; cut first = max span/imports",
}
CCN_LIMIT = 15
HUB_MIN_FANIN = 10
LARGE_LOC = 1000
COCHANGE_MIN = 3
COCHANGE_CONF = 0.5
HOTSPOT_TOP_SHARE = 0.10   # top 10% of production files by commits (relative: history length differs per repo)
HOTSPOT_MIN_COMMITS = 5
HOTSPOT_MIN_DECISIONS = 50
HUB_MIN_DECISIONS = 10
TOP_N, TOP_PER_KIND, TOP_PER_MODULE = 10, 3, 2
PAIRS_PER_SCC = 5  # 2-module cycles reported separately inside a bigger tangle
QUICK_WINS_PER_SCC = 5  # untangle-plan steps per big cycle
ROLE_WEIGHT = {"prod": 1.0, "aux": 0.3, "test": 0.2}
# score constants: score = 100 * exp(-density / K). Fixed a priori (not fitted per repo).
K_MAINT = 3.0     # severity points of complex functions + large files per production kLOC
K_CYC = 0.5       # share of modules inside a module-level cycle
K_HUB = 0.25      # severity points of unstable hubs per production kLOC
K_CHANGE = 0.5    # severity points of hotspots + hidden coupling per production kLOC

AUX_PARTS = {"documentation", "docs", "doc", "examples", "example", "samples", "scripts", "supporting_scripts",
             "templates", "fixtures", ".storybook", "stories", "migrations", "generated", "benchmarks"}
DATA_NAME_HINTS = ("constant", "enum", "dto", ".model.", "types.", "type.", "config.")


TEST_DIRS = {"test", "tests", "__tests__", "testing", "spec", "specs", "e2e", "playwright", "cypress", "testutil",
             "test-utils", "testdata", "fixtures-test"}


def is_test(path: str) -> bool:
    """Directory segment named like a test dir, or a test-file naming convention. NOT any '/test' substring:
    src/main/.../TestCaseFeedback.java is production code."""
    p = path.lower()
    parts = p.split("/")
    name = parts[-1]
    if any(d in TEST_DIRS for d in parts[:-1]):
        return True
    return (".spec." in name or ".test." in name or "_test." in name or name.startswith("test_")
            or (name.endswith(("test.java", "tests.java", "it.java")) and "/src/main/" not in "/" + p))


# build / lint / test-runner configuration files are tooling, not production code. An explicit tool list,
# because `<x>.config.ts` alone also names production code (Angular `app.config.ts`, n8n `@n8n/config` classes).
TOOLING_CONFIG = re.compile(
    r"^(eslint|oxlint|vite|vitest|jest|tsup|tsdown|rollup|webpack|playwright|cypress|babel|postcss|tailwind|prettier"
    r"|stylelint|karma|lint-staged|commitlint|knip|turbo|stryker|docusaurus|nuxt|next|svelte|astro|vue)"
    r"(\.[\w-]+)?\.config\.[cm]?[jt]s$"
    r"|^vitest\.workspace\.[cm]?[jt]s$|^proxy\.conf\.[cm]?[jt]s$|^\.eslintrc(\.[cm]?js)?$")


def role(path: str, tooling: bool = True) -> str:
    """'test', 'aux' (docs, exercise templates, scripts, generated, tooling configs) or 'prod'.
    tooling=False: without the tooling-config rule (for callers that count tool configs themselves)."""
    if is_test(path):
        return "test"
    parts = path.lower().split("/")
    if any(p in AUX_PARTS for p in parts[:-1]) or ".stories." in parts[-1] or ".generated." in parts[-1]:
        return "aux"
    if tooling and TOOLING_CONFIG.match(parts[-1]):
        return "aux"
    return "prod"


def _fid(kind: str, key: str) -> str:
    return kind + ":" + hashlib.sha1(key.encode()).hexdigest()[:8]


def _pct(sorted_vals: list, v) -> float:
    return bisect_right(sorted_vals, v) / len(sorted_vals) if sorted_vals else 0.0


def _decisions(sf) -> int:
    return sum(max(0, f.ccn - 1) for f in sf.functions)


def short_names(mods) -> dict[str, str]:
    """Shortest unique path suffix per module ('.../artemis/exercise' -> 'exercise')."""
    mods = sorted(mods)
    out = {}
    for m in mods:
        parts = m.split("/")
        for k in range(1, len(parts) + 1):
            s = "/".join(parts[-k:])
            if sum(1 for o in mods if o == s or o.endswith("/" + s)) == 1:
                out[m] = s
                break
        else:
            out[m] = m
    return out


# ---------------------------------------------------------------- cycles
def _els_order(g: nx.DiGraph) -> list:
    """Weighted Eades-Lin-Smyth vertex order (deterministic). Back edges of it = feedback arc set."""
    g = g.copy()
    left, right = [], []
    while g.number_of_nodes():
        changed = True
        while changed:
            changed = False
            for n in sorted(g.nodes):
                if g.out_degree(n) == 0:
                    right.append(n)
                    g.remove_node(n)
                    changed = True
            for n in sorted(g.nodes):
                if g.in_degree(n) == 0:
                    left.append(n)
                    g.remove_node(n)
                    changed = True
        if g.number_of_nodes():
            def delta(n):
                return (sum(d["weight"] for *_, d in g.out_edges(n, data=True))
                        - sum(d["weight"] for *_, d in g.in_edges(n, data=True)))
            n = sorted(g.nodes, key=lambda x: (-delta(x), x))[0]
            left.append(n)
            g.remove_node(n)
    return left + right[::-1]


def cycle_cuts(g: nx.DiGraph) -> list[tuple[str, str, int, int]]:
    """Module edges whose removal makes the SCC `g` acyclic, best cut first.

    g edges carry weight = #import lines. Returns (src, dst, imports, span). A back edge u->v that
    spans many positions of the order closes a long loop; cheap (few imports) + long span = first.
    Redundant cuts (graph stays acyclic without them) are re-added, heaviest first.
    """
    order = _els_order(g)
    pos = {n: i for i, n in enumerate(order)}
    back = [(u, v) for u, v in g.edges if pos[u] > pos[v]]
    keep = nx.DiGraph()
    keep.add_nodes_from(g.nodes)
    keep.add_edges_from(e for e in g.edges if pos[e[0]] < pos[e[1]])
    cuts = []
    for u, v in sorted(back, key=lambda e: (-g.edges[e]["weight"], e)):
        if not nx.has_path(keep, v, u):  # re-adding u->v creates no cycle -> not needed
            keep.add_edge(u, v)
        else:
            cuts.append((u, v, g.edges[u, v]["weight"], pos[u] - pos[v]))
    return sorted(cuts, key=lambda c: (-c[3] / c[2], c[2], c[0], c[1]))


# ---------------------------------------------------------------- analyze
def _largest_scc(g: nx.DiGraph) -> int:
    return max((len(c) for c in nx.strongly_connected_components(g)), default=0)


def untangle_steps(sub: nx.DiGraph, cuts, max_steps: int = QUICK_WINS_PER_SCC):
    """Greedy, deterministic plan: each step removes all cut edges leaving (or entering) one module.

    Effort = import lines removed. Gain = modules that leave the largest cycle. Pick max gain/effort,
    ties: fewer imports, then name. Steps are cumulative; stop when no action frees a module.
    Returns [(direction, module, [(src, dst, imports)], effort, freed, tangle_before, tangle_after)].
    """
    g = sub.copy()
    left = {(u, v): w for u, v, w, _ in cuts}
    steps = []
    for _ in range(max_steps):
        before = _largest_scc(g)
        if before <= 1:
            break
        best = None
        for m in sorted(g.nodes):
            for direction in ("out", "in"):
                es = sorted((u, v, w) for (u, v), w in left.items() if (u if direction == "out" else v) == m)
                if not es:
                    continue
                h = g.copy()
                h.remove_edges_from((u, v) for u, v, _ in es)
                after = _largest_scc(h)
                freed, effort = before - after, sum(w for *_, w in es)
                if freed <= 0:
                    continue
                key = (-freed / effort, effort, m, direction)
                if best is None or key < best[0]:
                    best = (key, direction, m, es, effort, freed, before, after)
        if best is None:
            break
        _, direction, m, es, effort, freed, b, a = best
        g.remove_edges_from((u, v) for u, v, _ in es)
        for u, v, _ in es:
            left.pop((u, v), None)
        steps.append((direction, m, es, effort, freed, b, a))
    return steps


def _untangle_plan(sub, cuts, pairs, short, scc, add, rs=lambda a, b: "unconstrained", prefix=""):
    for i, (direction, m, es, effort, freed, b, a) in enumerate(untangle_steps(sub, cuts), 1):
        what = (f"stop {short[m]} importing {', '.join(short[v] for _, v, _ in es[:3])}" if direction == "out"
                else f"stop {', '.join(short[u] for u, _, _ in es[:3])} importing {short[m]}")
        if len(es) > 3:
            what += f" (+{len(es) - 3} more)"
        ev = []
        for u, v, w in es:
            for x, y, ln in sorted(pairs[(u, v)])[:4]:
                ev.append(dict(file=x, start=ln, end=ln, rule_status=rs(x, y),
                               why=f"step {i}: cut {short[u]}->{short[v]} ({w} imports): imports {y}"))
        add("quick_win", f"{prefix}{','.join(scc)}|{i}|{direction}|{m}",
            f"Quick win {i}: {what}; {effort} import(s) to change frees {freed} module(s) from the {b}-module cycle",
            (1 + math.log2(1 + freed)) * (1 + 1 / math.sqrt(effort)), ev[:20],
            dict(step=i, direction=direction, module=m, effort_imports=effort, modules_freed=freed,
                 tangle_before=b, tangle_after=a, edges=[dict(src=u, dst=v, imports=w) for u, v, w in es]),
            f"(1+log2(1+{freed} freed)) x (1+1/sqrt({effort} imports))")


def analyze(model: Model, hist: History, rules: RuleSet | None = None, blobs: dict | None = None) -> dict:
    files = model.files
    roles = {p: role(p) for p in files}
    prod = sorted(p for p in files if roles[p] == "prod")
    commits_sorted = sorted(hist.commits.get(p, 0) for p in files)
    short = short_names(model.module_graph.nodes)
    findings = []

    def add(kind, key, title, severity, evidence, facts, sev_reason):
        paths = sorted({e["file"] for e in evidence})
        pct = max(_pct(commits_sorted, hist.commits.get(p, 0)) for p in paths)
        cw = 0.5 + 0.5 * pct
        r = "prod" if any(roles.get(p) == "prod" for p in paths) else (
            "aux" if any(roles.get(p) == "aux" for p in paths) else "test")
        rw = ROLE_WEIGHT[r]
        score = severity * cw * rw
        findings.append(dict(
            id=_fid(kind, key), kind=kind, title=title, severity=round(severity, 4), score=round(score, 4),
            modules=sorted({model.module_of[p] for p in paths}), evidence=evidence, facts=facts, role=r,
            primary_module=model.module_of[evidence[0]["file"]], primary_file=evidence[0]["file"],
            rank_reason=(f"score {score:.2f} = severity {severity:.2f} [{sev_reason}] x change {cw:.2f} "
                         f"(commits p{round(pct * 100)}) x {r} {rw}")))

    rules = rules or RuleSet("convention")
    ce = classify_edges(model, rules, roles, blobs)
    _cycles(model, roles, short, add, ce, "all")
    _cycles(model, roles, short, add, ce, "violation")
    _rule_violations(model, short, ce, add)

    # complex functions
    for p in sorted(files):
        for fn in files[p].functions:
            if fn.ccn >= CCN_LIMIT:
                base = p.rsplit("/", 1)[-1]
                add("complex_function", f"{p}:{fn.name}:{fn.start}",
                    f"Complex function {fn.name} in {base} (CCN {fn.ccn}, {fn.nloc} NLOC)",
                    1 + math.log2(fn.ccn / CCN_LIMIT),
                    [dict(file=p, start=fn.start, end=fn.end, why=f"CCN {fn.ccn}, {fn.nloc} NLOC")],
                    dict(ccn=fn.ccn, nloc=fn.nloc, file_commits=hist.commits.get(p, 0)),
                    f"1+log2(CCN {fn.ccn}/{CCN_LIMIT})")

    # hotspots: frequently changed (relative to repo) x many decision points (absolute)
    prod_commits = sorted((hist.commits.get(p, 0) for p in prod), reverse=True)
    k = max(1, int(len(prod_commits) * HOTSPOT_TOP_SHARE))
    min_c = max(HOTSPOT_MIN_COMMITS, prod_commits[k - 1] if prod_commits else 0)
    for p in prod:
        dec, c = _decisions(files[p]), hist.commits.get(p, 0)
        if c >= min_c and dec >= HOTSPOT_MIN_DECISIONS and files[p].functions:
            worst = max(files[p].functions, key=lambda f: (f.ccn, -f.start))
            sev = math.sqrt(math.log2(1 + c / 10) * math.log2(1 + dec / 25))
            add("hotspot_file", p, f"Hotspot: {p.rsplit('/', 1)[-1]} changed in {c} commits, {dec} decision points",
                sev, [dict(file=p, start=worst.start, end=worst.end,
                           why=f"most complex function {worst.name} (CCN {worst.ccn}); file changed in {c} commits")],
                dict(churn_lines=hist.churn.get(p, 0), commits=c, authors=len(hist.authors.get(p, ())),
                     decisions=dec, total_ccn=sum(f.ccn for f in files[p].functions)),
                f"sqrt(log2(1+{c}/10)*log2(1+{dec}/25))")

    _hubs(model, hist, roles, prod, add)
    _hidden_coupling(model, hist, roles, add)

    # large files
    for p in sorted(files):
        loc = files[p].loc
        if loc >= LARGE_LOC:
            add("large_file", p, f"Large file: {p.rsplit('/', 1)[-1]} ({loc} LOC, {len(files[p].functions)} functions)",
                1 + math.log2(loc / LARGE_LOC),
                [dict(file=p, start=1, end=loc, why=f"{loc} LOC, {len(files[p].functions)} functions")],
                dict(loc=loc, n_functions=len(files[p].functions)), f"1+log2(LOC {loc}/{LARGE_LOC})")

    findings = rank(findings)
    metrics = _metrics(model, hist, roles)
    rinfo = dict(rules.to_json(), **summarize(model, ce),
                 statuses="violation: forbidden by the rule; frozen: explicitly excepted by the repo (ArchUnit "
                          "ignore list); sanctioned: allowed; unconstrained: no rule covers the edge")
    return dict(findings=findings, metrics=metrics, scores=_scores(findings, metrics), rules=rinfo,
                severity_doc=SEVERITY_DOC, weight_doc=WEIGHT_DOC)


def rank(findings: list[dict]) -> list[dict]:
    """Score order, but the first TOP_N slots are diverse (see WEIGHT_DOC['top10']).

    Caps relax in passes only if slots stay empty (small repos): first drop the module cap, then the
    kind cap, then the file cap, finally allow non-production findings.
    """
    order = sorted(findings, key=lambda f: (-f["score"], f["id"]))
    top, taken = [], set()
    passes = [(TOP_PER_KIND, TOP_PER_MODULE, True, True), (TOP_PER_KIND, None, True, True),
              (None, None, True, True), (None, None, False, True), (None, None, False, False)]
    for kcap, mcap, one_per_file, prod_only in passes:
        kinds = Counter(f["kind"] for f in top)
        mods = Counter(f["primary_module"] for f in top)
        fls = {f["primary_file"] for f in top}
        for f in order:
            if len(top) >= TOP_N:
                break
            if (f["id"] in taken or (prod_only and f["role"] != "prod")
                    or (kcap is not None and kinds[f["kind"]] >= kcap)
                    or (mcap is not None and mods[f["primary_module"]] >= mcap)
                    or (one_per_file and f["primary_file"] in fls)):
                continue
            top.append(f)
            taken.add(f["id"])
            kinds[f["kind"]] += 1
            mods[f["primary_module"]] += 1
            fls.add(f["primary_file"])
    top.sort(key=lambda f: (-f["score"], f["id"]))
    out = top + [f for f in order if f["id"] not in taken]
    for i, f in enumerate(out, 1):
        f["rank"] = i
    return out

def _rule_violations(model: Model, short, ce, add):
    """One finding per (source file, target module) with >=1 import the rules forbid."""
    groups = defaultdict(list)
    for (a, b), (st, src, d) in sorted(ce.items()):
        if st == "violation":
            groups[(a, d.get("target_module") or model.module_of[b])].append((b, src, d))
    for (a, tm), lst in sorted(groups.items()):
        src = lst[0][1]
        doc = src == "declared" and all(d.get("doc_only") for _, _, d in lst)
        n = sum(len(model.edge_lines[(a, b)]) for b, _, _ in lst)
        base_sev = 1.0 if src == "convention" or doc else 2.0
        ev, viol = [], []
        for b, _, d in lst:
            for ln in model.edge_lines[(a, b)]:
                why = (f"imports {b}: {d['target_package']} is not in an allowed package ({', '.join(d['allowed'])}) "
                       f"of module {d['target_module']}" if src == "declared" else
                       f"layer {d['src_layer']} imports higher layer {d['dst_layer']}: {b}")
                if d.get("doc_only"):
                    why += " (name used only in comments: no bytecode dependency, ArchUnit cannot see it)"
                ev.append(dict(file=a, start=ln, end=ln, why=why, rule_status="violation", rule_source=src))
                viol.append(dict(file=a, line=ln, target_file=b, source_module=model.module_of[a],
                                 target_module=d.get("target_module") or model.module_of[b],
                                 target_package=d.get("target_package") or model.files[b].package or None,
                                 doc_only=bool(d.get("doc_only"))))
        tshort = tm.rsplit(".", 1)[-1] if src == "declared" else short.get(tm, tm)
        add("rule_violation", f"{a}|{tm}",
            f"Rule break ({src}): {a.rsplit('/', 1)[-1]} imports {tshort} internals ({n} import(s))"
            if src == "declared" else
            f"Layer break: {a.rsplit('/', 1)[-1]} imports a higher layer in {tshort} ({n} import(s))",
            base_sev * (1 + 0.25 * math.log2(n)), ev[:20],
            dict(rule_source=src, violations=viol, n_imports=n, doc_only=doc),
            f"{src} base {base_sev} x (1+0.25*log2({n} imports))")


def _cycles(model: Model, roles, short, add, ce=None, edge_set="all"):
    """Module-level SCCs over production imports; each becomes one finding with an ordered cut list.
    edge_set 'all': every import; 'violation': only imports the rules forbid (see rules.py)."""
    ce = ce or {}
    pairs = defaultdict(list)  # (module a, module b) -> [(src file, dst file, line)]
    for (a, b), lines in model.edge_lines.items():
        ma, mb = model.module_of[a], model.module_of[b]
        if ma != mb and roles[a] == "prod" and roles[b] == "prod":
            if edge_set == "violation" and ce.get((a, b), ("",))[0] != "violation":
                continue
            for ln in lines:
                pairs[(ma, mb)].append((a, b, ln))

    def rs(a, b):
        return ce.get((a, b), ("unconstrained",))[0]
    prefix = "" if edge_set == "all" else edge_set + ":"
    mg = nx.DiGraph()
    for (ma, mb), lst in sorted(pairs.items()):
        mg.add_edge(ma, mb, weight=len(lst))
    for scc in sorted((sorted(c) for c in nx.strongly_connected_components(mg) if len(c) > 1)):
        sub = mg.subgraph(scc)
        cuts = cycle_cuts(sub)
        n_imp = sum(d["weight"] for *_, d in sub.edges(data=True))
        u, v, w, _ = cuts[0]
        cut_imp = sum(c[2] for c in cuts)
        by_src = Counter()
        for c in cuts:
            by_src[c[0]] += c[2]
        off, off_imp = sorted(by_src.items(), key=lambda x: (-x[1], x[0]))[0]
        if len(scc) == 2:
            title = f"Cycle: {short[scc[0]]} <-> {short[scc[1]]} via {n_imp} imports; cut {short[u]}->{short[v]} ({w} imports) first"
        else:
            title = (f"Cycle across {len(scc)} modules ({n_imp} imports); cut {short[u]}->{short[v]} ({w} imports) first; "
                     f"{len(cuts)} cuts ({cut_imp} imports) make it acyclic, most from {short[off]} ({off_imp})")
        ev = []
        for i, (cu, cv, cw, _span) in enumerate(cuts[:6], 1):
            for a, b, ln in sorted(pairs[(cu, cv)])[:3]:
                ev.append(dict(file=a, start=ln, end=ln, rule_status=rs(a, b),
                               why=f"cut #{i} {short[cu]}->{short[cv]} ({cw} imports): imports {b}"))
        if len(scc) == 2:  # show the other direction too: the cycle needs both
            for a, b, ln in sorted(pairs[(v, u)])[:3]:
                ev.append(dict(file=a, start=ln, end=ln, rule_status=rs(a, b), why=f"main direction {short[v]}->{short[u]} "
                                                              f"({sub.edges[v, u]['weight']} imports): imports {b}"))
        for cu, cv, cw, _span in [c for c in cuts if c[0] == off and len(scc) > 2][:4]:
            a, b, ln = sorted(pairs[(cu, cv)])[0]
            ev.append(dict(file=a, start=ln, end=ln, rule_status=rs(a, b), why=f"top offender {short[off]}: {short[cu]}->{short[cv]} "
                                                          f"({cw} imports) imports {b}"))
        mutual = sorted((a, b) for a, b in sub.edges if a < b and sub.has_edge(b, a))
        status_imports = Counter()
        for mu, mv in sub.edges:
            for a, b, _ln in pairs[(mu, mv)]:
                status_imports[rs(a, b)] += 1
        if edge_set != "all":
            title = f"[{edge_set} imports only] " + title
        add("cycle", prefix + ",".join(scc), title, 1 + math.log2(len(scc)), ev[:30],
            dict(edge_set=edge_set, rule_status_imports=dict(sorted(status_imports.items())),
                 modules=scc, n_import_edges=n_imp, module_edges=sub.number_of_edges(), cut_imports=cut_imp,
                 cuts=[dict(src=a, dst=b, imports=c, span=s) for a, b, c, s in cuts],
                 top_offender=dict(module=off, cut_imports=off_imp),
                 mutual_pairs=[[short[a], short[b]] for a, b in mutual[:20]], n_mutual_pairs=len(mutual)),
            f"1+log2({len(scc)} modules)")
        if len(scc) == 2:
            continue
        _untangle_plan(sub, cuts, pairs, short, scc, add, rs, prefix)
        # direct 2-module cycles inside a big tangle: the clearest "wrong direction" imports
        cands = []
        for a, b in mutual:
            wa, wb = sub.edges[a, b]["weight"], sub.edges[b, a]["weight"]
            light, heavy = ((a, b), (b, a)) if (wa, a) < (wb, b) else ((b, a), (a, b))
            lw, hw = min(wa, wb), max(wa, wb)
            cands.append((1 + 0.5 * math.log2(1 + hw / lw), light, heavy, lw, hw))
        for sev, (lu, lv), (hu, hv), lw, hw in sorted(cands, key=lambda c: (-c[0], c[1]))[:PAIRS_PER_SCC]:
            ev = [dict(file=x, start=ln, end=ln, rule_status=rs(x, y),
                       why=f"cut {short[lu]}->{short[lv]} ({lw} imports): imports {y}")
                  for x, y, ln in sorted(pairs[(lu, lv)])[:10]]
            ev += [dict(file=x, start=ln, end=ln, rule_status=rs(x, y),
                        why=f"main direction {short[hu]}->{short[hv]} ({hw} imports): imports {y}")
                   for x, y, ln in sorted(pairs[(hu, hv)])[:2]]
            add("cycle", f"{prefix}pair:{min(lu, lv)}|{max(lu, lv)}",
                f"Cycle: {short[hu]} <-> {short[hv]} via {lw + hw} imports; cut {short[lu]}->{short[lv]} ({lw} imports) first",
                sev, ev, dict(edge_set=edge_set, modules=sorted([lu, lv]), n_import_edges=lw + hw, module_edges=2, cut_imports=lw,
                              cuts=[dict(src=lu, dst=lv, imports=lw, span=1)], part_of_cycle=len(scc)),
                f"1+0.5*log2(1+{hw}/{lw}) direction asymmetry")


def _hubs(model: Model, hist: History, roles, prod, add):
    """Unstable hubs: many production dependents AND reasons to change (fan-out, logic, churn)."""
    g, files = model.file_graph, model.files
    for p in prod:
        importers = sorted(i for i in g.predecessors(p) if roles[i] == "prod")
        fi = len(importers)
        if fi < HUB_MIN_FANIN:
            continue
        fo, dec, com = g.out_degree(p), _decisions(files[p]), hist.commits.get(p, 0)
        base = p.rsplit("/", 1)[-1]
        if dec < HUB_MIN_DECISIONS or any(h in base.lower() for h in DATA_NAME_HINTS):
            continue  # stable data/constant/entity file: widely used is fine (stable dependencies principle)
        vol = (fo / (fo + 20) + dec / (dec + 50) + com / (com + 50)) / 3
        sev = (1 + math.log2(fi / HUB_MIN_FANIN)) * vol
        dep_mods = sorted({model.module_of[i] for i in importers})
        worst = max(files[p].functions, key=lambda f: (f.ccn, -f.start)) if files[p].functions else None
        ev = [dict(file=p, start=worst.start if worst else 1, end=worst.end if worst else min(files[p].loc, 40),
                   why=f"imported by {fi} production files in {len(dep_mods)} modules; imports {fo} files"
                       + (f"; most complex function {worst.name} (CCN {worst.ccn})" if worst else ""))]
        seen = set()
        for i in sorted(importers, key=lambda x: (model.module_of[x] == model.module_of[p], model.module_of[x], x)):
            if model.module_of[i] in seen:
                continue
            seen.add(model.module_of[i])
            ln = model.edge_lines[(i, p)][0]
            ev.append(dict(file=i, start=ln, end=ln, why=f"imports {base}"))
            if len(ev) >= 6:
                break
        add("hub_file", p, f"Unstable hub: {base} has {fi} dependents in {len(dep_mods)} modules, "
                           f"imports {fo} files, {dec} decision points, {com} commits", sev, ev,
            dict(fan_in=g.in_degree(p), fan_in_prod=fi, fan_out=fo, dependent_modules=len(dep_mods),
                 decisions=dec, commits=com, volatility=round(vol, 3)),
            f"(1+log2(fan-in {fi}/{HUB_MIN_FANIN})) x volatility {vol:.2f}")


def _hidden_coupling(model: Model, hist: History, roles, add):
    files, g = model.files, model.file_graph
    for (a, b), n in sorted(hist.cochange.items()):
        if n < COCHANGE_MIN or a not in files or b not in files:
            continue
        if roles[a] != "prod" or roles[b] != "prod" or model.module_of[a] == model.module_of[b]:
            continue  # tests co-change with their subject by design; same-module co-change is expected
        conf = n / min(hist.commits[a], hist.commits[b])
        if conf < COCHANGE_CONF or g.has_edge(a, b) or g.has_edge(b, a):
            continue
        ba, bb = a.rsplit("/", 1)[-1], b.rsplit("/", 1)[-1]
        add("hidden_coupling", f"{a}|{b}",
            f"Hidden coupling: {ba} and {bb} change together ({n}x, {conf:.0%}) without importing each other",
            conf * (1 + math.log2(n / COCHANGE_MIN)),
            [dict(file=a, start=1, end=min(files[a].loc, 60) or 1, why=f"co-changed with {bb} in {n} commits"),
             dict(file=b, start=1, end=min(files[b].loc, 60) or 1, why=f"co-changed with {ba} in {n} commits")],
            dict(co_commits=n, confidence=round(conf, 3)), f"conf {conf:.2f} x (1+log2({n}/{COCHANGE_MIN}))")


def _scores(findings: list[dict], metrics: dict) -> dict:
    """Fixed, documented functions of finding density -> 0..100 (comparable across repos)."""
    prod = [f for f in findings if f["role"] == "prod"]

    def pick(kinds):
        fs = [f for f in prod if f["kind"] in kinds]
        return fs, round(sum(f["severity"] for f in fs), 3), [f["id"] for f in sorted(
            fs, key=lambda f: (-f["score"], f["id"]))[:20]]

    def sc(density, k):
        return int(round(100 * math.exp(-density / k)))

    kloc = max(metrics["prod_loc"], 1) / 1000
    nmod = max(metrics["n_modules"], 1)
    dims = {}
    fs, s, ids = pick({"complex_function", "large_file"})
    d = s / kloc
    dims["maintainability"] = dict(score=sc(d, K_MAINT), formula=f"100*exp(-density/{K_MAINT}); density = "
                                   "sum severity(complex_function, large_file) / production kLOC",
                                   inputs=dict(n_complex_functions=sum(f["kind"] == "complex_function" for f in fs),
                                               n_large_files=sum(f["kind"] == "large_file" for f in fs),
                                               severity_sum=s, prod_kloc=round(kloc, 1), density=round(d, 4)),
                                   finding_ids=ids)
    fs, _, ids = pick({"cycle", "hub_file"})
    in_cyc = sorted({m for f in fs if f["kind"] == "cycle" and "part_of_cycle" not in f["facts"]
                     and f["facts"].get("edge_set", "all") == "all"
                     for m in f["facts"]["modules"]})
    hub_sev = round(sum(f["severity"] for f in fs if f["kind"] == "hub_file"), 3)
    share, hub_d = len(in_cyc) / nmod, hub_sev / kloc
    dims["modularity"] = dict(score=int(round(100 * math.exp(-(share / K_CYC + hub_d / K_HUB)))),
                              formula=f"100*exp(-(cycle_share/{K_CYC} + hub_density/{K_HUB})); cycle_share = modules "
                                      "in a module-level cycle / #modules; hub_density = sum severity(unstable hub_file) "
                                      "/ production kLOC",
                              inputs=dict(n_cycles=sum(1 for f in fs if f["kind"] == "cycle" and "part_of_cycle" not in f["facts"]
                                                         and f["facts"].get("edge_set", "all") == "all"),
                                          modules_in_cycles=len(in_cyc), n_modules=nmod, cycle_share=round(share, 4),
                                          n_unstable_hubs=sum(f["kind"] == "hub_file" for f in fs),
                                          hub_severity_sum=hub_sev, hub_density=round(hub_d, 4)),
                              finding_ids=ids)
    fs, s, ids = pick({"hotspot_file", "hidden_coupling"})
    d = s / kloc
    dims["change_risk"] = dict(score=sc(d, K_CHANGE), formula=f"100*exp(-density/{K_CHANGE}); density = "
                               "sum severity(hotspot_file, hidden_coupling) / production kLOC",
                               inputs=dict(n_hotspots=sum(f["kind"] == "hotspot_file" for f in fs),
                                           n_hidden_coupling=sum(f["kind"] == "hidden_coupling" for f in fs),
                                           severity_sum=s, prod_kloc=round(kloc, 1), density=round(d, 4)),
                               finding_ids=ids)
    dims["security"] = dict(score=None, formula="not measured (no semgrep/osv-scanner run)", inputs={},
                            finding_ids=[])
    vals = [v["score"] for v in dims.values() if v["score"] is not None]
    return dict(overall=int(round(sum(vals) / len(vals))) if vals else 0,
                formula="mean of non-None dimension scores", dimensions=dims)


def _metrics(model: Model, hist: History, roles) -> dict:
    mg = model.module_graph
    mods = {}
    commits_by_mod = Counter()
    for p, m in model.module_of.items():
        commits_by_mod[m] += hist.commits.get(p, 0)
    for m in sorted(mg.nodes):
        ca, ce = mg.in_degree(m), mg.out_degree(m)
        mods[m] = dict(loc=mg.nodes[m]["loc"], n_files=mg.nodes[m]["n_files"], fan_in=ca, fan_out=ce,
                       instability=round(ce / (ca + ce), 3) if ca + ce else None, commits=commits_by_mod[m])
    total = model.resolved + model.unresolved
    internal = model.resolved + model.unresolved_internal_like
    rc = Counter(roles.values())
    return dict(n_files=len(model.files), loc=sum(f.loc for f in model.files.values()),
                prod_files=rc["prod"], test_files=rc["test"], aux_files=rc["aux"],
                prod_loc=sum(f.loc for p, f in model.files.items() if roles[p] == "prod"),
                n_functions=sum(len(f.functions) for f in model.files.values()),
                n_modules=mg.number_of_nodes(), module_depth=model.depth,
                internal_import_edges=model.file_graph.number_of_edges(),
                imports_resolved_internal=model.resolved, imports_unresolved=model.unresolved,
                internal_import_share=round(model.resolved / total, 3) if total else None,
                imports_unresolved_internal_like=model.unresolved_internal_like,
                internal_resolution_rate=round(model.resolved / internal, 4) if internal else None,
                same_package_edges=model.same_package_edges, unresolved_by_root=model.unresolved_by_root,
                parse_quality=getattr(model, "stats", {}) or {},
                n_commits=hist.n_commits, head=hist.head, modules=mods)
