"""Java method-level call graph at one commit: our extractor (scripts/callgraph/CallGraph.java) on the Eclipse JDT
inside DesigniteJava.jar, compiled by `scripts/install_tools.sh callgraph` into $REPOJUDGE_TOOLS_DIR/callgraph/.

No build and no library jars: JDT resolves calls against the repo's own sources (source roots = each file's folder
minus its package path). A call becomes an edge only when it binds to a method declared in the tree ("internal");
library and unresolved call sites are only counted (CallGraph.counts). Virtual and interface calls bind to the method
of the receiver's DECLARED type: those edges are `exact`. "A caller of I.m may reach Impl.m" is derived here from the
type table (same name, same erased parameters, or a type-variable parameter, up the super types) and is kept apart as
`override`. Implicit members (default / record / anonymous constructors, record accessors, enum values / valueOf) get
synthetic rows flagged `implicit`; calls from field initialisers and init blocks have the caller `T#<fieldinit>()`
(instance) or `T#<clinit>()` (static).

Two entry points, both cached in <out>/tool_cache/ per (tool, sha[, hash of the file list]):
    build_call_graph(repo, sha, cache)                   every Java file at sha (--all)
    build_changed_file_graphs(repo, jobs, cache)         per (sha, files): parse only those files, the rest of the tree
                                                         at sha is the source path (--files); <= WORKERS JVMs at once
Statuses: "ran", "not installed", "skipped (no Java code)", "timed out", "failed: <stderr>".
Keys: a type missing from the class path is "?Simple" (package-free: JDT invents the using file's package for it); an
anonymous / local class is "<enclosing member>$anon<k>" / "<enclosing member>$<Name>" (stable when another member gains
one). Duplicate type / method keys keep the first file (counts.duplicate_*_dropped).
Known limits: Spring events, reflection and HTTP calls are invisible; calls into library supertypes (e.g. Spring Data's
save / findById on our repositories) are library calls, not edges; a declaration whose binding is null keeps a
syntactic key ending in "?" (counts.declaration_binding_null).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, NamedTuple

from repojudge.core.parse import lang_of
from repojudge.integrations.external_tools import TMP, ToolCache, TreeExports, read_tool_version, run_command, \
    tool_timeout, tools_dir

TOOL = "callgraph"
JAVA_PATHSPEC = (":(glob)**/*.java",)
FULL_HEAP, FILES_HEAP = "-Xmx8g", "-Xmx4g"      # 4 changed-file JVMs at once stay within 16 GB
WORKERS = 4
UNDECLARED = "undeclared"
INIT_CALLERS = ("<fieldinit>", "<clinit>")


class Method(NamedTuple):
    key: str
    file: str
    start: int
    end: int
    flags: tuple
    annotations: tuple
    type_annotations: tuple
    mapping: tuple | None          # (verb, path) of a *Mapping annotation; path "?" = not a constant string
    hash: str | None               # sha1 of the declaration's tokens (no javadoc, comments, whitespace); None if implicit
    type_var_params: int           # bit i set = parameter i is a type variable


class TypeRow(NamedTuple):
    fqn: str
    file: str
    kind: str
    super: str | None
    interfaces: tuple
    line: int
    annotations: tuple
    mapping_path: str | None


class Edge(NamedTuple):
    caller: int
    callee: int
    line: int
    dispatch: str                  # static | virtual | interface | ctor | super | methodref
    in_lambda: bool


# ---------------------------------------------------------------- locating and running the extractor

def find_extractor() -> tuple[Path, Path] | None:
    """(class dir, JDT jar) or None when the extractor is not compiled, DesigniteJava.jar is missing or java is absent."""
    classes, jar = tools_dir() / TOOL, tools_dir() / "designite" / "DesigniteJava.jar"
    if not (classes / "CallGraph.class").exists() or not jar.exists() or not shutil.which("java"):
        return None
    return classes, jar


def list_java_sources(repo: str, sha: str) -> list[str]:
    """Java files at sha that repojudge itself parses (core.parse.lang_of: no node_modules, no build output)."""
    out = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", "-z", sha], capture_output=True, check=True).stdout
    return sorted(p for p in out.decode("utf-8", "replace").split("\0") if p.endswith(".java") and lang_of(p) == "java")


def status_only(status: str, **kw) -> dict:
    return dict(dict(tool=TOOL, status=status, seconds=0.0), **kw)


def run_extractor(ext: tuple[Path, Path], tree: Path, sources: list[str], files: list[str] | None) -> dict:
    """One JVM: --all when files is None, else --files. Returns the parsed JSON with status / seconds / version."""
    classes, jar = ext
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="repojudge-callgraph-", dir=TMP) as work:
        w = Path(work)
        (w / "sources.txt").write_text("\n".join(sources))
        mode = ["--all"] if files is None else ["--files", str(w / "files.txt")]
        if files is not None:
            (w / "files.txt").write_text("\n".join(files))
        heap = FULL_HEAP if files is None else FILES_HEAP
        state, _ = run_command(["java", heap, "-cp", f"{classes}:{jar}", "CallGraph", "--tree", str(tree),
                                "--sources", str(w / "sources.txt"), *mode, "--out", str(w / "out.json")], tool_timeout())
        if state != "ok":
            return status_only(state if state == "timed out" else "failed: " + state.removeprefix("failed (").rstrip(")"),
                               seconds=round(time.time() - t0, 1))
        data = json.loads((w / "out.json").read_text())
    return dict(data, tool=TOOL, status="ran", seconds=round(time.time() - t0, 1), version=read_tool_version(TOOL))


# ---------------------------------------------------------------- public entry points

def build_call_graph(repo: str, sha: str, cache: ToolCache, module_of: Callable[[str], str] | dict | None = None) -> "CallGraph":
    """Full call graph at sha (every Java file parsed)."""
    ext = find_extractor()
    if not ext:
        return CallGraph(status_only("not installed"), module_of)
    hit = cache.load(TOOL, sha)
    if hit:
        return CallGraph(hit, module_of)
    sources = list_java_sources(repo, sha)
    if not sources:
        return CallGraph(status_only("skipped (no Java code)"), module_of)
    exports = TreeExports(repo, JAVA_PATHSPEC)
    try:
        data = run_extractor(ext, exports.tree(sha), sources, None)
    finally:
        exports.cleanup()
    cache.save(TOOL, sha, data)
    return CallGraph(data, module_of)


def build_changed_file_graphs(repo: str, jobs: list[tuple[str, list[str]]], cache: ToolCache,
                              module_of: Callable[[str], str] | dict | None = None) -> list["CallGraph"]:
    """One graph per (sha, files): only `files` are parsed, the whole Java tree at sha is the source path.
    Cache key: sha + sha1 of the sorted file list. Trees are exported once per sha; at most WORKERS JVMs run at once."""
    ext = find_extractor()
    if not ext:
        return [CallGraph(status_only("not installed"), module_of) for _ in jobs]
    results: list[dict | None] = [cache.load(TOOL, sha, file_list_variant(files)) for sha, files in jobs]
    todo = [i for i, r in enumerate(results) if r is None]
    exports = TreeExports(repo, JAVA_PATHSPEC)
    try:
        sources = {sha: list_java_sources(repo, sha) for sha in sorted({jobs[i][0] for i in todo})}
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(exports.tree, [sha for sha, src in sources.items() if src]))
            done = pool.map(lambda i: run_changed_file_job(ext, exports, jobs[i][0], sources[jobs[i][0]], jobs[i][1]), todo)
            for i, data in zip(todo, done):
                results[i] = data
                cache.save(TOOL, jobs[i][0], data, file_list_variant(jobs[i][1]))
    finally:
        exports.cleanup()
    return [CallGraph(r, module_of) for r in results]


def run_changed_file_job(ext: tuple[Path, Path], exports: TreeExports, sha: str, sources: list[str], files: list[str]) -> dict:
    """The tree at sha is already exported (exports.tree is then a lookup)."""
    wanted = sorted(set(files) & set(sources))
    dropped = [[f, "not a Java file repojudge parses (core.parse.lang_of)"] for f in sorted(set(files) - set(sources))]
    if not wanted:
        return status_only("skipped (no Java code)", counts=dict(requested_skipped=dropped))
    data = run_extractor(ext, exports.tree(sha), sources, wanted)
    if "counts" in data:
        data["counts"]["requested_skipped"] = dropped + data["counts"].get("requested_skipped", [])
    return data


def file_list_variant(files: list[str]) -> str:
    return "files-" + hashlib.sha1("\n".join(sorted(set(files))).encode()).hexdigest()[:12]


# ---------------------------------------------------------------- the graph

class CallGraph:
    """Methods, types and exact edges of one extractor run, plus override expansion. All lookups are by integer
    method id; `method_id(key)` maps a key. A graph that did not run is empty and keeps its status string."""

    def __init__(self, data: dict, module_of: Callable[[str], str] | dict | None = None):
        self.status = data.get("status", "failed: no status")
        self.cached = bool(data.get("cached"))
        self.seconds = data.get("seconds", 0.0)
        self.counts = data.get("counts", {})
        self.roots = data.get("roots", [])
        self.methods = [Method(m[0], m[1], m[2], m[3], tuple(m[4]), tuple(m[5]), tuple(m[6]),
                               tuple(m[7]) if m[7] else None, m[8], m[9]) for m in data.get("methods", [])]
        self.types = {t[0]: TypeRow(t[0], t[1], t[2], t[3], tuple(t[4]), t[5], tuple(t[6]), t[7]) for t in data.get("types", [])}
        self.edges = [Edge(e[0], e[1], e[2], e[3], bool(e[4])) for e in data.get("edges", [])]
        self.id_of = {m.key: i for i, m in enumerate(self.methods)}
        self._module_of = module_of
        self._callers = self._callees = self._overrides = self._overridden_by = self._by_file = None

    def is_ran(self) -> bool:
        return self.status == "ran"

    def summary(self) -> dict:
        """Small run record for judge.json (never the graph itself)."""
        c = self.counts
        return dict(status=self.status, cached=self.cached, seconds=self.seconds, roots=len(self.roots),
                    files_parsed=c.get("files_parsed", 0), methods=len(self.methods), types=len(self.types),
                    edges=len(self.edges), syntax_error_files=c.get("syntax_error_files", 0),
                    declaration_binding_null=c.get("declaration_binding_null", 0), skipped=c.get("skipped", {}),
                    skipped_examples=c.get("skipped_examples", [])[:3], duplicate_types_dropped=c.get("duplicate_types_dropped", 0),
                    duplicate_methods_dropped=c.get("duplicate_methods_dropped", 0), duplicate_examples=c.get("duplicate_examples", [])[:3],
                    parse_ms=c.get("parse_ms", 0), peak_heap_mb=c.get("peak_heap_mb", 0),
                    call_sites=sum_call_site_counts(c.get("call_sites_by_root", {})))

    # ----- lookups

    def method_id(self, key: str) -> int | None:
        return self.id_of.get(key)

    def module_of(self, file: str) -> str:
        if callable(self._module_of):
            return self._module_of(file)
        if isinstance(self._module_of, dict):
            return self._module_of.get(file, UNDECLARED)
        return UNDECLARED

    def methods_in_file(self, file: str) -> list[int]:
        if self._by_file is None:
            self._by_file = defaultdict(list)
            for i, m in enumerate(self.methods):
                if not is_synthetic_row(m):
                    self._by_file[m.file].append(i)
        return self._by_file.get(file, [])

    def callers_exact(self, mid: int) -> list[Edge]:
        if self._callers is None:
            self._build_edge_indexes()
        return self._callers.get(mid, [])

    def callees(self, mid: int) -> list[Edge]:
        if self._callees is None:
            self._build_edge_indexes()
        return self._callees.get(mid, [])

    def overridden_methods(self, mid: int) -> set[int]:
        """Methods that `mid` overrides or implements (any depth up the super types declared in the tree)."""
        if self._overrides is None:
            self._overrides = build_override_index(self.methods, self.types)
        return self._overrides.get(mid, set())


    def callers_override(self, mid: int) -> list[Edge]:
        """Call sites that bind to a method `mid` overrides: they MAY dispatch to `mid` at run time (derived, not exact)."""
        return [e for s in sorted(self.overridden_methods(mid)) for e in self.callers_exact(s)]

    def _build_edge_indexes(self) -> None:
        callers, callees = defaultdict(list), defaultdict(list)
        for e in self.edges:
            callers[e.callee].append(e)
            callees[e.caller].append(e)
        self._callers, self._callees = dict(callers), dict(callees)


def is_synthetic_row(m: Method) -> bool:
    return "implicit" in m.flags or "unparsed" in m.flags


def sum_call_site_counts(by_root: dict) -> dict:
    out = defaultdict(int)
    for counts in by_root.values():
        for k, v in counts.items():
            if k != "files":
                out[k] += v
    return dict(sorted(out.items()))


# ---------------------------------------------------------------- override expansion

def split_method_key(key: str) -> tuple[str, str, tuple[str, ...]]:
    """'a.B#m(int,java.lang.String)' -> ('a.B', 'm', ('int', 'java.lang.String'))."""
    owner, rest = key.split("#", 1)
    name, params = rest.split("(", 1)
    params = params.rstrip("?").rstrip(")")
    return owner, name, tuple(params.split(",")) if params else ()


def can_override(m: Method) -> bool:
    _, name, _ = split_method_key(m.key)
    return not ({"static", "private", "ctor"} & set(m.flags)) and name != "<init>" and name not in INIT_CALLERS


def build_super_type_closure(types: dict[str, TypeRow]) -> dict[str, list[str]]:
    """type -> every super type reachable through `super` / `interfaces` (declared in the tree or not), sorted."""
    memo: dict[str, set[str]] = {}

    def walk(t: str, seen: frozenset) -> set[str]:
        if t in memo:
            return memo[t]
        row = types.get(t)
        out: set[str] = set()
        for s in ([row.super] if row and row.super else []) + list(row.interfaces if row else []):
            if s in seen:
                continue
            out.add(s)
            out |= walk(s, seen | {s})
        memo[t] = out
        return out
    return {t: sorted(walk(t, frozenset({t}))) for t in sorted(types)}


def is_signature_match(sub_params: tuple, sup_params: tuple, sup_type_vars: int) -> bool:
    """Same arity; each parameter equal, or the super method's parameter is a type variable (generic interface)."""
    return len(sub_params) == len(sup_params) and all(
        a == b or (sup_type_vars >> i) & 1 for i, (a, b) in enumerate(zip(sub_params, sup_params)))


def build_override_index(methods: list[Method], types: dict[str, TypeRow]) -> dict[int, set[int]]:
    """method id -> ids of the methods it overrides / implements."""
    by_owner_name = defaultdict(list)
    parsed = [split_method_key(m.key) for m in methods]
    for i, (owner, name, _) in enumerate(parsed):
        if can_override(methods[i]):
            by_owner_name[(owner, name)].append(i)
    closure = build_super_type_closure(types)
    out = {}
    for i, (owner, name, params) in enumerate(parsed):
        if not can_override(methods[i]):
            continue
        sups = {j for s in closure.get(owner, []) for j in by_owner_name.get((s, name), [])
                if is_signature_match(params, parsed[j][2], methods[j].type_var_params)}
        if sups:
            out[i] = sups
    return out
