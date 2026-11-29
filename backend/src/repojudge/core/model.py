"""Stage 3 - Model: file graph -> module graph (networkx)."""
from __future__ import annotations

import posixpath
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import networkx as nx

from repojudge.core.parse import SourceFile
from repojudge.core.resolve import Resolver, is_asset, split_package

MIN_MODULES = 8
MAX_DEPTH = 10
MAX_REEXPORT_HOPS = 10  # barrel chains (index.ts -> index.ts -> file); deeper chains stay on the last barrel


@dataclass
class Model:
    files: dict[str, SourceFile]
    file_graph: nx.DiGraph
    module_of: dict[str, str]
    module_graph: nx.DiGraph
    edge_lines: dict = field(default_factory=dict)  # (src_file, dst_file) -> [lines]
    unresolved: int = 0
    resolved: int = 0
    depth: int = 0
    same_package_edges: int = 0  # java edges from same-package type use (no import statement)
    unresolved_by_root: dict = field(default_factory=dict)  # top import prefix -> count (diagnostics)
    # unresolved imports that LOOK internal (java prefix of a repo package, ts relative or tsconfig alias):
    # likely resolution misses or generated code; everything else is treated as an external library
    unresolved_internal_like: int = 0
    # parse/resolution quality per language + TS rule counts (results.json graph.parse_quality)
    stats: dict = field(default_factory=dict)


def _reexport_follower(files: dict[str, SourceFile], res: Resolver):
    """find(file, name) -> file that declares `name`, following `export ... from` chains of barrels.

    Returns None when `file` has no export table or the name is not found (the caller keeps its edge on
    the imported file). A hop is followed only inside one workspace package (`res.package_of`): a barrel
    that re-exports another package keeps the edge (the barrel's own import of that package is the
    dependency the manifest rules check). Results that hit a cycle or the hop limit are not memoised.
    """
    memo: dict = {}

    def find(path: str, name: str, depth: int = 0, seen: frozenset = frozenset()) -> tuple[str | None, bool, bool]:
        """(declaring file or None, certain, hit_cut)."""
        key = (path, name)
        if key in memo:
            return (*memo[key], False)
        sf = files.get(path)
        ex = sf.exports if sf is not None else None
        if ex is None:
            return None, False, False
        if name in ex.local:
            memo[key] = (path, True)
            return path, True, False
        if depth >= MAX_REEXPORT_HOPS or path in seen:
            return None, False, True
        seen = seen | {path}
        pkg = res.package_of(path)
        cut = False
        if name in ex.named:
            raw, orig = ex.named[name]
            tg = res.resolve(sf, raw, count=False)
            if not tg or res.package_of(tg[0]) != pkg:
                out = path  # from outside the repo or another package: stop on this file
            elif orig == "*":
                out = tg[0]  # export * as ns from './x': the module itself
            else:
                got, _certain, cut = find(tg[0], orig, depth + 1, seen)
                out = got or tg[0]  # a named re-export says where the name comes from
            if not cut:
                memo[key] = (out, True)
            return out, True, cut
        maybe = None
        for raw in ex.star:
            tg = res.resolve(sf, raw, count=False)
            if not tg:
                continue  # star re-export of an external module: unknown names
            if res.package_of(tg[0]) != pkg:
                maybe = maybe or path  # may come from another package: last in-package file
                continue
            got, certain, sub_cut = find(tg[0], name, depth + 1, seen)
            cut = cut or sub_cut
            if got and certain:
                if not cut:
                    memo[key] = (got, True)
                return got, True, cut
            maybe = maybe or got
        if not cut:
            memo[key] = (maybe, False)
        return maybe, False, cut

    return find


def _module(path: str, depth: int) -> str:
    d = posixpath.dirname(path)
    parts = d.split("/") if d else []
    return "/".join(parts[:depth]) if parts else "(root)"


def adaptive_modules(paths: list[str], max_modules: int = 60) -> dict[str, str]:
    """Split the biggest directory until no module holds > max(10, 10%) of files.

    Fixed depth fails on real layouts (src/main/java/de/tum/... vs tests/x). Deterministic:
    always split the largest splittable module, ties by name.
    """
    dirs = {p: (posixpath.dirname(p).split("/") if posixpath.dirname(p) else []) for p in paths}
    level = {p: min(1, len(d)) for p, d in dirs.items()}  # how many dir parts form the module
    limit = max(10, len(paths) // 10)

    def name(p):
        return "/".join(dirs[p][: level[p]]) or "(root)"

    while True:
        groups: dict[str, list[str]] = defaultdict(list)
        for p in paths:
            groups[name(p)].append(p)
        if len(groups) >= max_modules:
            break
        cands = [(len(v), k) for k, v in groups.items()
                 if len(v) > limit and any(len(dirs[p]) > level[p] for p in v)]
        if not cands:
            break
        _, k = sorted(cands, key=lambda x: (-x[0], x[1]))[0]
        for p in groups[k]:
            if len(dirs[p]) > level[p]:
                level[p] += 1
    return {p: name(p) for p in paths}


def build_model(files: dict[str, SourceFile], tsconfig_text: str | None = None,
                depth: int | None = None, configs: dict[str, str] | None = None) -> Model:
    """`configs` = the repo's package.json / tsconfig*.json texts at the same commit (core.parse.read_configs);
    without them TS/JS resolution uses only the root tsconfig (old behaviour)."""
    res = Resolver(files, tsconfig_text, configs)
    find_decl = _reexport_follower(files, res)
    g = nx.DiGraph()
    g.add_nodes_from(sorted(files))
    edge_lines: dict = defaultdict(list)
    resolved = unresolved = same_pkg = 0
    unres_root: Counter = Counter()
    internal_like = 0
    redirected = 0
    q: dict = defaultdict(Counter)  # per language: files, parse_errors, imports, resolved, internal_like, assets
    jpk = {".".join(f.package.split(".")[:3]) for f in files.values() if f.lang == "java" and f.package}
    aliases = tuple(sorted({k.rstrip("*") for k, _ in res.ts_paths if k.rstrip("*")} | res.alias_prefixes))
    for path in sorted(files):
        f = files[path]
        lq = q[f.lang]
        lq["files"] += 1
        lq["files_with_parse_errors"] += f.parse_errors > 0
        for raw, line in f.imports:
            targets = res.resolve(f, raw)
            lq["imports"] += 1
            if targets:
                resolved += 1
                lq["resolved"] += 1
            else:
                unresolved += 1  # mostly external libs; reported, not hidden
                unres_root[_import_root(f.lang, raw)] += 1
                if f.lang == "java":
                    like = ".".join(raw.split(".")[:3]) in jpk
                elif f.lang == "python":
                    like = raw.startswith(".")
                elif configs and is_asset(raw):
                    like = False
                    lq["unresolved_assets"] += 1
                else:
                    like = raw.startswith(".") or (bool(aliases) and raw.startswith(aliases)) or (
                        bool(configs) and split_package(raw)[0] in res.pkg_by_name)
                internal_like += like
                lq["unresolved_internal_like"] += like
            names = f.import_names.get((raw, line)) if targets else None
            dests = list(targets)  # same order as before for everything that is not a named TS/JS import
            if names:  # named import: land on the file that declares each name (through barrels)
                dests = []
                for t in targets:
                    for n in names:  # names are sorted -> deterministic
                        d = find_decl(t, n)[0] or t
                        if d != path and d not in dests:
                            dests.append(d)
                if set(dests) != set(targets):
                    redirected += 1
            for t in dests:
                g.add_edge(path, t)
                edge_lines[(path, t)].append(line)
        for t, line in res.java_same_package(f):
            if (path, t) not in edge_lines:
                g.add_edge(path, t)
                edge_lines[(path, t)].append(line)
                same_pkg += 1
    if depth:
        module_of = {p: _module(p, depth) for p in files}
    else:
        module_of = adaptive_modules(sorted(files))
        depth = 0  # 0 = adaptive
    mg = nx.DiGraph()
    loc = Counter()
    for p, m in module_of.items():
        loc[m] += files[p].loc
    for m in sorted(loc):
        mg.add_node(m, loc=loc[m], n_files=sum(1 for x in module_of.values() if x == m))
    for a, b in g.edges():
        ma, mb = module_of[a], module_of[b]
        if ma != mb:
            w = mg.edges[ma, mb]["weight"] + 1 if mg.has_edge(ma, mb) else 1
            mg.add_edge(ma, mb, weight=w)
    top = dict(sorted(unres_root.items(), key=lambda x: (-x[1], x[0]))[:30])
    stats = dict(by_lang={lang: dict(sorted(c.items())) for lang, c in sorted(q.items())},
                 vue_files=sum(1 for p in files if p.endswith(".vue")),
                 configs_read=len(configs or {}), workspace_packages=len(res.pkg_by_name),
                 ts_resolved_by_rule=dict(sorted(res.rule_hits.items())),
                 reexport_redirected_imports=redirected)
    return Model(files, g, module_of, mg, dict(edge_lines), unresolved, resolved, depth, same_pkg, top, internal_like,
                 stats)


def _import_root(lang: str, raw: str) -> str:
    """Coarse bucket for an unresolved import: java `org.springframework`, ts `@angular/core`, `rxjs`."""
    if lang == "java":
        return ".".join(raw.split(".")[:2])
    if lang == "python":
        return raw.split("|", 1)[0].split(".")[0] or "."
    if raw.startswith("."):
        return "(relative)"
    parts = raw.split("/")
    return "/".join(parts[:2]) if raw.startswith("@") else parts[0]
