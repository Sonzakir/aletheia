"""PR X-ray, call part: per recent PR (judge.json jit.latest_commits), which Java methods changed, which call edges the
PR added or removed, which of them cross a declared module boundary (new at module level? closes a cycle? breaks a
team rule?), and how far the changed methods reach through their callers (modules, REST endpoints).

Per PR (sha = its squash commit on the first parent, parent = sha^1):
1. changed Java files: `git diff --name-status -M parent sha` (renames tracked).
2. only those files are parsed, at parent and at sha (integrations/callgraph.py --files; the whole Java tree at that
   commit is the source path). Changed method = same key, different token hash (comments / whitespace ignored);
   added / removed = key on one side only. A signature change is removed + added (no fuzzy pairing).
3. call edges = every call site in the changed files, diffed as a multiset of (caller key, callee key): moved or
   reformatted code gives no new edge. Cross-module = declared modules of caller and callee file differ (production
   code only). Each one gets: new_module_edge (no production file of the caller's module imports the callee's module
   at parent: git grep), closes_cycle (a path back callee module -> ... -> caller module in B's declared-module import
   graph, cited), closes_tangle_cycle (same on the judge's tangle graph: service/repository/controller targets, sanctioned
   api/domain/dto excluded), team_rule (core.rules.classify_edge with the rules at B).
4. blast radius from the full call graph at B: callers of each changed / added method, exact and override separately,
   transitive (production callers only), modules reached, REST endpoints reached (caller carrying a *Mapping
   annotation) and the depth of the closest one. These are callers AS OF B, not at the PR's own commit.
Lists are capped at CAP items, totals are always exact; every sort order is deterministic.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import time
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor

import networkx as nx

from repojudge.analysis.analyze import role as file_role
from repojudge.core.parse import SourceFile, lang_of
from repojudge.core.rules import classify_edge
from repojudge.integrations.callgraph import UNDECLARED, CallGraph, build_changed_file_graphs
from repojudge.integrations.external_tools import ToolCache
from repojudge.integrations.sarif_tools import AnalyzerJob, analyze_pr, analyze_prs, read_installed_versions
from repojudge.judge.antipatterns import CODE_KINDS, module_graph
from repojudge.judge.snapshots import java_root

CAP = 10
VERSION = "pr-xray 2"
IMPORT_CHECK_TOOL = "callgraph"            # git-grep answers, cached per (parent sha, java root, check version)
IMPORT_CHECK_VERSION = "module-imports 2"
LIMITS = [
    "Java only.",
    "A signature change shows as one removed + one added method (no fuzzy pairing).",
    "Implicit members (record accessors / canonical constructors, default constructors) are not diffed as methods; "
    "a changed record shows up through its callers' new and removed edges.",
    "Only the changed files are parsed: an unchanged file whose call now resolves to a different method is not seen.",
    "Blast radius = callers as of B (the analysed commit), not at the PR's own commit; for older PRs they may differ.",
    "Calls through reflection, Spring events and HTTP are invisible; virtual calls bind to the declared type "
    "(override callers are listed apart).",
    "new_module_edge looks at import lines at the parent (git grep); a call through a returned type without an import "
    "is not counted as an earlier edge.",
    "closes_cycle is raised only when the module edge is new at the parent; an existing edge on a cycle is "
    "inside_existing_cycle. Cycles are looked up in B's module graphs.",
    "Modules come from the declared partition at B (sb.declared); a file that no longer exists at B is 'undeclared' "
    "and its edges are only counted.",
    "Duplicate fully-qualified type or method keys keep the first file JDT reports (counts in parse.*.duplicates).",
    "Known gaps: an anonymous subclass's implicit constructor has no edge to its base constructor; a body the JDT "
    "scanner rejects hashes as 'invalid-input'; constants in interface fields are callers <clinit>.",
]


# ---------------------------------------------------------------- entry point

def build_pr_xray(repo: str, sb, graph_b: CallGraph, latest_commits: list[dict], cache: ToolCache) -> dict:
    t0 = time.time()
    if not graph_b.is_ran():
        return dict(status=graph_b.status, items=[], limits=LIMITS, version=VERSION, seconds=round(time.time() - t0, 1))
    prs = [resolve_pr_commits(repo, c) for c in latest_commits]
    changes = [read_changed_java_files(repo, p["parent"], p["sha"]) if p["parent"] else [] for p in prs]
    jobs = build_parse_jobs(prs, changes)
    graphs = dict(zip(jobs, build_changed_file_graphs(repo, [(sha, list(files)) for sha, files in jobs], cache)))
    ctx = ModuleContext(repo, sb, cache)
    blast = BlastRadius(graph_b, sb)
    items = [build_pr_entry(p, ch, graphs, ctx, blast) for p, ch in zip(prs, changes)]
    ctx.save_import_checks()
    summary = attach_analyzer_warnings(repo, prs, changes, graphs, items, cache)
    return dict(status="ran", version=VERSION, items=items, limits=LIMITS, callers_as_of=dict(sha=sb.sha, date=sb.date),
                analyzers_summary=summary,
                prs=len(items), parses=len(jobs), parses_cached=sum(g.cached for g in graphs.values()),
                seconds=round(time.time() - t0, 1))


# ---------------------------------------------------------------- one change alone (Analyze live, commands/serve.py)

CHANGE_STAGES = ("resolve", "diff", "parse_before", "parse_after", "calls", "cycles", "endpoints", "pmd", "semgrep", "done")
ANALYZER_ORDER = ("pmd", "semgrep")
PR_IN_SUBJECT = re.compile(r"\(#(\d+)\)\s*$")


class XrayTargetError(Exception):
    """A target the live analysis cannot run on, with a plain-words reason for the page (never a stack trace).
    code: bad_input | not_found | ambiguous | no_java_change | root_commit | parse_failed | tool_missing."""

    def __init__(self, code: str, message: str, hint: str = "", choices: list[dict] | None = None):
        super().__init__(message)
        self.code, self.message, self.hint, self.choices = code, message, hint, choices or []

    def as_dict(self) -> dict:
        return dict(code=self.code, message=self.message, hint=self.hint, choices=self.choices)


def analyze_one_change(repo: str, sb, graph_b: CallGraph, commit_sha: str, cache: ToolCache, progress=None, *,
                       meta: dict | None = None, ctx: "ModuleContext | None" = None,
                       blast: "BlastRadius | None" = None) -> dict:
    """One PR / commit, exactly the item build_pr_xray writes for it (same helpers, same order of facts).
    meta = {pr, subject, date} as in jit.latest_commits; None reads them from git. ctx / blast may be shared across
    calls (the server keeps one of each). progress(stage, detail) for CHANGE_STAGES."""
    report = progress or ignore_progress
    if not graph_b.is_ran():
        raise XrayTargetError("tool_missing", f"The call graph at B did not run: {graph_b.status}.",
                              "Install the extractor with scripts/install_tools.sh callgraph.")
    p = resolve_one_commit_and_report(repo, commit_sha, meta, report)
    change = read_changed_java_files_and_report(repo, p, report)
    graphs = build_both_side_graphs_and_report(repo, p, change, cache, report)
    ctx, blast = ctx or ModuleContext(repo, sb, cache), blast or BlastRadius(graph_b, sb)
    item = build_pr_entry(p, change, graphs, ctx, blast, report)
    ctx.save_import_checks()
    item["analyzers"] = run_analyzers_on_one_change_and_report(repo, p, change, graphs, item, cache, report)
    report("done", dict(text=item["status"]))
    return item


def read_commit_meta(repo: str, sha: str) -> dict:
    """{pr, subject, date} of one commit in the jit.latest_commits shape (subject cut to 90, date YYYY-MM-DD)."""
    date, subject = git(repo, "log", "-1", "--format=%cs%x1f%s", sha).rstrip("\n").split("\x1f", 1)
    m = PR_IN_SUBJECT.search(subject)
    return dict(pr=int(m.group(1)) if m else None, subject=subject[:90], date=date)


def resolve_one_commit_and_report(repo: str, commit_sha: str, meta: dict | None, report) -> dict:
    p = resolve_pr_commits(repo, dict(meta if meta is not None else read_commit_meta(repo, commit_sha), sha=commit_sha))
    if not p["parent"]:
        raise XrayTargetError("root_commit", "This is the first commit of the repository: there is nothing before it to compare.")
    report("resolve", dict(text=f"{p['sha'][:10]} vs parent {p['parent'][:10]}"))
    return p


def read_changed_java_files_and_report(repo: str, p: dict, report) -> list[dict]:
    change = read_changed_java_files(repo, p["parent"], p["sha"])
    report("diff", dict(text=f"{len(change)} Java files changed"))
    return change


def build_both_side_graphs_and_report(repo: str, p: dict, change: list[dict], cache: ToolCache, report) -> dict:
    """Parent side and PR side parsed in parallel (one JVM each, cached per file list); keys as in build_parse_jobs."""
    jobs = {"parse_before": (p["parent"], old_side_files(change)), "parse_after": (p["sha"], new_side_files(change))}

    def parse(stage: str):
        t0 = time.time()
        sha, files = jobs[stage]
        g = build_changed_file_graphs(repo, [(sha, list(files))], cache)[0] if files else EMPTY_GRAPH
        report(stage, dict(ms=int((time.time() - t0) * 1000), text=f"{len(files)} files" + (" (cached)" if g.cached else "")))
        return g

    with ThreadPoolExecutor(2) as pool:
        done = dict(zip(jobs, pool.map(parse, list(jobs))))
    return {jobs[k]: g for k, g in done.items() if jobs[k][1]}


def run_analyzers_on_one_change_and_report(repo: str, p: dict, change: list[dict], graphs: dict, item: dict,
                                           cache: ToolCache, report) -> dict:
    job = build_analyzer_job(p, change, graphs, item)
    versions = read_installed_versions() if job else {}
    res = analyze_pr(repo, job, cache, versions, lambda tool, row: report(tool, dict(text=f"{row.get('new', 0)} new, "
                                                                               f"{row.get('fixed', 0)} fixed"
                                                                               if row["status"] == "ran" else row["status"])),
                     ANALYZER_ORDER)
    for tool in ANALYZER_ORDER:
        if tool not in res["by_tool"]:
            report(tool, dict(text=res["status"]))
    return res


def count_changed_files_by_extension(repo: str, parent: str, sha: str) -> dict[str, int]:
    """'.ts' -> n for every file the commit changed (the 'no Java change' message)."""
    names = git(repo, "diff", "--name-only", "-z", parent, sha).split("\0")
    return dict(Counter(("." + n.rsplit(".", 1)[1]) if "." in n.rsplit("/", 1)[-1] else "(no extension)" for n in names if n).most_common())


def resolve_pr_commits(repo: str, c: dict) -> dict:
    sha = git(repo, "rev-parse", c["sha"]).strip()
    parents = git(repo, "rev-list", "--parents", "-n", "1", sha).split()[1:]
    return dict(sha=sha, parent=parents[0] if parents else None, pr=c.get("pr"), subject=c.get("subject"), date=c.get("date"))


def read_changed_java_files(repo: str, parent: str, sha: str) -> list[dict]:
    """[{status: A|M|D|R|C|T, path, old_path}] for Java files repojudge parses (core.parse.lang_of)."""
    out = git(repo, "diff", "--name-status", "-M", "-z", parent, sha).split("\0")
    rows, i = [], 0
    while i < len(out) - 1:
        st = out[i]
        if st[:1] in "RC":
            old, new, i = out[i + 1], out[i + 2], i + 3
        else:
            old = new = out[i + 1]
            i += 2
        if any(p.endswith(".java") and lang_of(p) == "java" for p in (old, new)):
            rows.append(dict(status=st[:1], path=new, old_path=old if old != new else None))
    return sorted(rows, key=lambda r: r["path"])


def old_side_files(change: list[dict]) -> tuple[str, ...]:
    return tuple(sorted((r["old_path"] or r["path"]) for r in change if r["status"] in "MDRT"))


def new_side_files(change: list[dict]) -> tuple[str, ...]:
    return tuple(sorted(r["path"] for r in change if r["status"] in "AMRCT"))


def build_parse_jobs(prs: list[dict], changes: list[list[dict]]) -> list[tuple[str, tuple[str, ...]]]:
    jobs = []
    for p, ch in zip(prs, changes):
        if not ch:
            continue
        for job in ((p["parent"], old_side_files(ch)), (p["sha"], new_side_files(ch))):
            if job[1] and job not in jobs:
                jobs.append(job)
    return jobs


def git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=True, encoding="utf-8",
                          errors="replace").stdout


# ---------------------------------------------------------------- static analyzers on the changed methods

def attach_analyzer_warnings(repo: str, prs: list[dict], changes: list[list[dict]], graphs: dict, items: list[dict],
                             cache: ToolCache) -> dict:
    """Semgrep (team rules) + PMD (baseline) per PR, new / fixed warnings inside changed methods (integrations/sarif_tools.py)."""
    jobs = [build_analyzer_job(p, ch, graphs, it) for p, ch, it in zip(prs, changes, items)]
    results, summary = analyze_prs(repo, jobs, cache)
    for it, res in zip(items, results):
        it["analyzers"] = res
    return summary


def build_analyzer_job(p: dict, change: list[dict], graphs: dict, item: dict) -> AnalyzerJob | None:
    """None when the PR has no parsed production Java change; ranges and keys from the same graphs as diff_methods."""
    if not p["parent"] or not change or not str(item.get("status", "")).startswith(("ran", "no changed Java file exists at B")):
        return None
    old_files, new_files = old_side_files(change), new_side_files(change)
    a = method_hashes(graphs.get((p["parent"], old_files), EMPTY_GRAPH), old_files)
    b = method_hashes(graphs.get((p["sha"], new_files), EMPTY_GRAPH), new_files)
    prod_before = [f for f in old_files if file_role(f) == "prod"]
    prod_after = [f for f in new_files if file_role(f) == "prod"]
    if not prod_before and not prod_after:
        return None
    changed = {k for k in a.keys() & b.keys() if a[k][0] != b[k][0]}
    return AnalyzerJob(sha=p["sha"], parent=p["parent"], files_before=prod_before, files_after=prod_after,
                       ranges_before={k: v[1:] for k, v in a.items()}, ranges_after={k: v[1:] for k, v in b.items()},
                       keys_before=changed | (a.keys() - b.keys()), keys_after=changed | (b.keys() - a.keys()))


# ---------------------------------------------------------------- one PR

def build_pr_entry(p: dict, change: list[dict], graphs: dict, ctx: "ModuleContext", blast: "BlastRadius",
                   progress=None) -> dict:
    """progress(stage, detail) after `calls`, `cycles` and `endpoints` (Analyze live); None in the batch run."""
    report = progress or ignore_progress
    head = dict(sha=p["sha"][:10], pr=p["pr"], subject=p["subject"], date=p["date"], parent=(p["parent"] or "")[:10])
    if not p["parent"]:
        return dict(head, status="root commit (no parent)")
    if not change:
        return dict(head, status="no Java change")
    before = graphs.get((p["parent"], old_side_files(change)), EMPTY_GRAPH)
    after = graphs.get((p["sha"], new_side_files(change)), EMPTY_GRAPH)
    failed = [f"{side}: {g.status}" for side, g in (("parent", before), ("PR", after)) if g is not EMPTY_GRAPH and not g.is_ran()]
    parse = dict(parent=summarize_parse(before), pr=summarize_parse(after))
    if failed:
        return dict(head, status="; ".join(failed), java_files=summarize_java_files(change), parse=parse)
    methods = diff_methods(before, old_side_files(change), after, new_side_files(change))
    keys = methods.pop("changed_or_added_keys")
    declared = any(r["path"] in ctx.sb.declared or (r["old_path"] or "") in ctx.sb.declared for r in change)
    calls = diff_calls(before, after, ctx, p["parent"])
    report("calls", dict(text=f"{calls['new']} new calls, {calls['new_cross_module']} cross-module"))
    report("cycles", dict(text=f"{len(calls['new_module_edges_closing_cycle'])} new cycles"))
    status = "ran" if declared else "no changed Java file exists at B (no declared module): cross-module checks empty"
    blast_radius = blast.build_for_pr(keys)
    report("endpoints", dict(text=f"{(blast_radius['total'] or {}).get('endpoints_reached', 0)} endpoints reached"))
    return dict(head, status=status, java_files=summarize_java_files(change), parse=parse, methods=methods, calls=calls,
                blast_radius=blast_radius)


def ignore_progress(stage: str, detail: dict | None = None) -> None:
    return None


def summarize_parse(g: CallGraph) -> dict:
    """What the extractor skipped among this side's changed files: counts by reason + up to 3 paths."""
    c = g.counts
    req = c.get("requested_skipped", [])
    return dict(files_parsed=c.get("files_parsed", 0), skipped=dict(Counter(r for _, r in req)), skipped_examples=[p for p, _ in req][:3],
                syntax_error_files=c.get("syntax_error_files", 0), syntax_error_examples=c.get("syntax_error_examples", [])[:3],
                duplicates=dict(types=c.get("duplicate_types_dropped", 0), methods=c.get("duplicate_methods_dropped", 0),
                                examples=c.get("duplicate_examples", [])[:3]))


EMPTY_GRAPH = CallGraph(dict(status="ran"))      # a side without Java files (all added / all deleted)


def summarize_java_files(change: list[dict]) -> dict:
    c = Counter(r["status"] for r in change)
    return dict(total=len(change), added=c["A"], modified=c["M"] + c["T"], deleted=c["D"], renamed=c["R"], copied=c["C"],
                items=change[:CAP])


def method_hashes(g: CallGraph, files: tuple[str, ...]) -> dict[str, tuple]:
    """key -> (hash, file, start, end) of the methods declared in `files` (implicit / unparsed rows excluded)."""
    out = {}
    for f in files:
        for i in g.methods_in_file(f):
            m = g.methods[i]
            out[m.key] = (m.hash, m.file, m.start, m.end)
    return out


def diff_methods(before: CallGraph, old_files: tuple, after: CallGraph, new_files: tuple) -> dict:
    a, b = method_hashes(before, old_files), method_hashes(after, new_files)
    changed = sorted(k for k in a.keys() & b.keys() if a[k][0] != b[k][0])
    added, removed = sorted(b.keys() - a.keys()), sorted(a.keys() - b.keys())
    rows = [dict(change=kind, key=k, file=src[k][1], start=src[k][2], end=src[k][3], role=file_role(src[k][1]))
            for kind, keys, src in (("changed", changed, b), ("added", added, b), ("removed", removed, a)) for k in keys]
    rows.sort(key=lambda r: (r["role"] != "prod", CHANGE_ORDER[r["change"]], r["file"], r["start"], r["key"]))
    prod = Counter(r["change"] for r in rows if r["role"] == "prod")
    return dict(changed=len(changed), added=len(added), removed=len(removed), unchanged=len(a.keys() & b.keys()) - len(changed),
                production=dict(changed=prod["changed"], added=prod["added"], removed=prod["removed"]),
                items=rows[:CAP], changed_or_added_keys=[r["key"] for r in rows if r["change"] != "removed" and r["role"] == "prod"],
                note="same key + different token hash = changed; a signature change is removed + added")


CHANGE_ORDER = dict(changed=0, added=1, removed=2)


# ---------------------------------------------------------------- call edges

def edge_multiset(g: CallGraph) -> Counter:
    return Counter((g.methods[e.caller].key, g.methods[e.callee].key) for e in g.edges)


def call_sites_of(g: CallGraph, caller: str, callee: str) -> list[tuple[str, int]]:
    ci, ce = g.method_id(caller), g.method_id(callee)
    return sorted((g.methods[ci].file, e.line) for e in g.callees(ci) if e.callee == ce)


def diff_calls(before: CallGraph, after: CallGraph, ctx: "ModuleContext", parent: str) -> dict:
    old, new = edge_multiset(before), edge_multiset(after)
    added, gone = new - old, old - new
    new_all = [x for x in (cross_module_edge(after, k, n, ctx) for k, n in sorted(added.items())) if x]
    gone_all = [x for x in (cross_module_edge(before, k, n, ctx) for k, n in sorted(gone.items())) if x]
    new_cross, gone_cross = [x for x in new_all if not is_undeclared(x)], [x for x in gone_all if not is_undeclared(x)]
    for x in new_cross:
        ctx.annotate_new_cross_module_edge(x, parent)
    for x in new_cross + gone_cross:
        x.pop("caller_file"), x.pop("callee_file")              # the call sites carry the caller file
    return dict(new=sum(added.values()), removed=sum(gone.values()), new_pairs=len(added), removed_pairs=len(gone),
                new_cross_module=sum(x["sites_added"] for x in new_cross),
                removed_cross_module=sum(x["sites_added"] for x in gone_cross),
                new_cross_module_pairs=len(new_cross),
                new_or_removed_pairs_with_undeclared_module=len(new_all) + len(gone_all) - len(new_cross) - len(gone_cross),
                new_cross_module_closing_cycle=sum(1 for x in new_cross if x["closes_cycle"]),
                new_cross_module_inside_existing_cycle=sum(1 for x in new_cross if x["inside_existing_cycle"]),
                new_cross_module_closing_tangle_cycle=sum(1 for x in new_cross if x["closes_tangle_cycle"]),
                module_edge_checks_failed=sorted({x["module_edge_check"] for x in new_cross if x["module_edge_check"] != "ok"}),
                new_cross_module_breaking_team_rule=sum(1 for x in new_cross if x["breaks_team_rule"]),
                new_module_edges=sorted({f"{x['from']}->{x['to']}" for x in new_cross if x["new_module_edge"]}),
                new_module_edges_closing_cycle=sorted({(f"{x['from']}->{x['to']}", " -> ".join(x["cycle_path"]))
                                                       for x in new_cross if x["closes_cycle"]}),
                cross_module_items=sorted(new_cross, key=cross_edge_sort_key)[:CAP],
                removed_cross_module_items=[{k: x[k] for k in ("from", "to", "caller", "callee", "sites_added")}
                                            for x in sorted(gone_cross, key=cross_edge_sort_key)[:CAP]],
                note="multiset diff of (caller, callee) over every call site in the changed files; production code only "
                     "for the cross-module lists")


def is_undeclared(x: dict) -> bool:
    return UNDECLARED in (x["from"], x["to"])


def cross_edge_sort_key(x: dict) -> tuple:
    return (not x.get("closes_cycle"), not x.get("breaks_team_rule"), x["from"], x["to"], x["caller"], x["callee"])


def cross_module_edge(g: CallGraph, key: tuple[str, str], n: int, ctx: "ModuleContext") -> dict | None:
    caller, callee = key
    cf, ef = g.methods[g.method_id(caller)].file, g.methods[g.method_id(callee)].file
    if file_role(cf) != "prod" or file_role(ef) != "prod":
        return None
    x, y = ctx.module_of(cf), ctx.module_of(ef)
    if x == y:
        return None
    sites = call_sites_of(g, caller, callee)
    return {"from": x, "to": y, "caller": caller, "callee": callee, "caller_file": cf, "callee_file": ef,
            "sites_added": n, "sites_at_pr_commit": len(sites),
            "call_sites_at_pr_commit": [dict(file=f, line=ln) for f, ln in sites[:3]]}


# ---------------------------------------------------------------- module facts at B / at the parent

class ModuleContext:
    """Declared modules (as in snapshots.declared_partition), the module graphs at B, the team rules at B, and a
    git-grep check for "did the caller's module import the callee's module at the parent"."""

    def __init__(self, repo: str, sb, cache: ToolCache):
        self.repo, self.sb, self.root, self.cache = repo, sb, java_root(sb.files), cache
        self.variant = "module-imports-" + hashlib.sha1(f"{IMPORT_CHECK_VERSION}|{self.root}".encode()).hexdigest()[:10]
        self.import_graph = build_declared_java_import_graph(sb)
        self.tangle_graph = module_graph(sb)
        self._grep: dict[str, dict[str, bool]] = {}      # sha -> "x|y" -> imports at sha (cached per sha)
        self._dirty: set[str] = set()

    def module_of(self, file: str) -> str:
        """The declared module at B (sb.declared, the same map as call_coupling and the blast radius)."""
        return self.sb.declared.get(file, UNDECLARED)

    def annotate_new_cross_module_edge(self, x: dict, parent: str) -> None:
        """new_module_edge: True / False / None (could not check, see module_edge_check). A cycle is only `closes_cycle`
        when the PR created the module edge; an existing edge on a cycle is `inside_existing_cycle`."""
        had, x["module_edge_check"] = self.has_import_at(parent, x["from"], x["to"])
        x["new_module_edge"] = None if had is None else not had
        on_cycle, x["cycle_path"] = path_back(self.import_graph, x["to"], x["from"])
        x["closes_cycle"], x["inside_existing_cycle"] = on_cycle and had is False, on_cycle and had is True
        x["tangle_target"] = self.is_tangle_target(x["caller_file"], x["callee_file"])
        on_tangle, x["tangle_path"] = path_back(self.tangle_graph, x["to"], x["from"]) if x["tangle_target"] else (False, None)
        x["closes_tangle_cycle"] = None if x["tangle_target"] is None else (on_tangle and had is False)
        x["team_rule"] = self.classify_with_rules_at_b(x)
        x["breaks_team_rule"] = x["team_rule"]["status"] == "violation" and x["team_rule"]["source"] == "declared"

    def has_import_at(self, sha: str, x: str, y: str) -> tuple[bool | None, str]:
        """(does a production file of x import a package of y at sha, "ok") or (None, why it could not be checked).
        Only successful answers are cached."""
        if sha not in self._grep:
            hit = self.cache.load(IMPORT_CHECK_TOOL, sha, self.variant)
            self._grep[sha] = dict(hit["pairs"]) if hit else {}
        known = self._grep[sha]
        if f"{x}|{y}" in known:
            return known[f"{x}|{y}"], "ok"
        answer, why = self.grep_module_import(sha, x, y)
        if answer is not None:
            known[f"{x}|{y}"] = answer
            self._dirty.add(sha)
        return answer, why

    def save_import_checks(self) -> None:
        for sha in sorted(self._dirty):
            self.cache.save(IMPORT_CHECK_TOOL, sha, dict(status="ran", pairs=self._grep[sha]), self.variant)

    def grep_module_import(self, sha: str, x: str, y: str) -> tuple[bool | None, str]:
        if not (self.root and x.startswith("server/") and y.startswith("server/")):
            return None, "not a server/<package> module: no package to grep"
        px, py = re.escape(f"{self.root}.{x[7:]}"), re.escape(f"{self.root}.{y[7:]}")
        r = subprocess.run(["git", "-C", self.repo, "grep", "-l", "-E", "--all-match", "-e", rf"^package[[:space:]]+{px}[.;]",
                            "-e", rf"^import[[:space:]]+(static[[:space:]]+)?{py}[.;]", sha, "--", "*.java"], capture_output=True,
                           encoding="utf-8", errors="replace")
        if r.returncode not in (0, 1):                                  # 1 = no match; >= 2 / 128 = error
            return None, f"git grep failed: exit {r.returncode}: {r.stderr.strip()[:120]}"
        return any(file_role(ln.split(":", 1)[1]) == "prod" for ln in r.stdout.splitlines() if ":" in ln), "ok"

    def is_tangle_target(self, a: str, b: str) -> bool | None:
        """The edge would be in the judge's tangle graph (callee is a service / repository / controller, not sanctioned);
        None when a file no longer exists at B (its class kind is unknown)."""
        if a not in self.sb.files or b not in self.sb.files:
            return None
        cb = self.sb.classes.get(b)
        return bool(cb and cb.kind in CODE_KINDS
                    and classify_edge(self.sb.rules, self.sb.files[a], self.sb.files[b])[0] not in ("sanctioned", "frozen"))

    def classify_with_rules_at_b(self, x: dict) -> dict:
        src = self.sb.files.get(x["caller_file"]) or source_file_stub(x["caller_file"], x["caller"])
        dst = self.sb.files.get(x["callee_file"]) or source_file_stub(x["callee_file"], x["callee"])
        status, source, detail = classify_edge(self.sb.rules, src, dst)
        return dict(status=status, source=source, **{k: detail[k] for k in ("target_module", "target_subpackage", "allowed")
                                                      if k in detail})


def package_of_key(method_key: str) -> str:
    """Package of a method key by Java naming convention: the lower-case segments before the first type name."""
    segs = method_key.split("#", 1)[0].split(".")
    pkg = []
    for s in segs:
        if s[:1].isupper():
            break
        pkg.append(s)
    return ".".join(pkg)


def source_file_stub(path: str, method_key: str) -> SourceFile:
    return SourceFile(path=path, lang="java", loc=0, package=package_of_key(method_key))


def build_declared_java_import_graph(sb) -> nx.DiGraph:
    g = nx.DiGraph()
    for (a, b), lines in sb.model.edge_lines.items():
        if a.endswith(".java") and b.endswith(".java") and sb.roles.get(a) == "prod" and sb.roles.get(b) == "prod":
            ma, mb = sb.declared.get(a), sb.declared.get(b)
            if ma != mb and ma and mb:
                g.add_edge(ma, mb)
    return g


def path_back(g: nx.DiGraph, start: str, goal: str) -> tuple[bool, list[str] | None]:
    """(True, [start, ..., goal]) when the module graph at B has a path start -> goal (shortest, ties by networkx's
    deterministic BFS on sorted insertion), else (False, None)."""
    if start not in g or goal not in g:
        return False, None
    try:
        return True, nx.shortest_path(g, start, goal)
    except nx.NetworkXNoPath:
        return False, None


# ---------------------------------------------------------------- blast radius at B

class BlastRadius:
    """Callers of a method in the full graph at B, production callers only. `exact` follows exact edges; `any` also
    follows override edges (a call to I.m may reach Impl.m)."""

    def __init__(self, graph: CallGraph, sb):
        self.g, self.sb = graph, sb
        self.is_prod = [file_role(m.file) == "prod" for m in graph.methods]
        self._exact: dict[int, list[int]] = {}
        self._override: dict[int, list[int]] = {}

    def exact_callers(self, mid: int) -> list[int]:
        if mid not in self._exact:
            self._exact[mid] = sorted({e.caller for e in self.g.callers_exact(mid) if self.is_prod[e.caller]})
        return self._exact[mid]

    def override_callers(self, mid: int) -> list[int]:
        if mid not in self._override:
            self._override[mid] = sorted({e.caller for e in self.g.callers_override(mid) if self.is_prod[e.caller]})
        return self._override[mid]

    def walk(self, starts: list[int], with_override: bool) -> dict[int, int]:
        """method id -> depth (0 = a start method) over transitive callers."""
        depth = {s: 0 for s in starts}
        q = deque(starts)
        while q:
            m = q.popleft()
            nxt = self.exact_callers(m) + (self.override_callers(m) if with_override else [])
            for c in nxt:
                if c not in depth:
                    depth[c] = depth[m] + 1
                    q.append(c)
        return depth

    def endpoint_of(self, mid: int) -> dict | None:
        m = self.g.methods[mid]
        if not m.mapping:
            return None
        t = self.g.types.get(m.key.split("#", 1)[0])
        prefix = (t.mapping_path or "") if t else ""
        path = "/".join(x.strip("/") for x in (prefix, m.mapping[1]) if x and x.strip("/"))
        return dict(verb=m.mapping[0], path="/" + path, method=m.key, file=m.file, line=m.start)

    def summarize_walk(self, starts: list[int]) -> dict:
        exact, anyd = self.walk(starts, False), self.walk(starts, True)
        endpoints = []
        for mid, d in anyd.items():
            ep = self.endpoint_of(mid)
            if ep:
                endpoints.append(dict(ep, depth=d, exact=mid in exact))
        endpoints.sort(key=lambda e: (e["depth"], not e["exact"], e["verb"], e["path"], e["method"]))
        modules = lambda ids: sorted({self.g.module_of(self.g.methods[i].file) for i in ids})
        return dict(transitive_callers_exact=len(exact) - len(starts), transitive_callers_with_override=len(anyd) - len(starts),
                    modules_reached_exact=modules(exact), modules_reached_with_override=modules(anyd),
                    endpoints_reached=len(endpoints), endpoints_reached_exact=sum(e["exact"] for e in endpoints),
                    closest_endpoint_depth_exact=min((e["depth"] for e in endpoints if e["exact"]), default=None),
                    closest_endpoint_depth_with_override=min((e["depth"] for e in endpoints), default=None),
                    endpoints=endpoints[:CAP])

    def build_for_pr(self, keys: list[str]) -> dict:
        """Blast radius of the PR's changed + added methods (keys at the PR commit, looked up at B)."""
        found = [(k, self.g.method_id(k)) for k in keys]
        present = [(k, mid) for k, mid in found if mid is not None]
        per_method = [self.summarize_method(k, mid) for k, mid in present[:CAP]]
        total = self.summarize_walk(sorted({mid for _, mid in present})) if present else None
        return dict(as_of="B", note="changed + added production methods; callers as of B (the analysed commit), "
                                    "production callers only; the PR's own callers may differ for older PRs",
                    methods=len(keys), methods_found_at_b=len(present), methods_not_at_b=len(keys) - len(present),
                    total=total, per_method=per_method)

    def summarize_method(self, key: str, mid: int) -> dict:
        direct = self.g.callers_exact(mid)
        override = self.g.callers_override(mid)
        s = self.summarize_walk([mid])
        return dict(key=key, direct_call_sites_exact=sum(self.is_prod[e.caller] for e in direct),
                    direct_call_sites_override=sum(self.is_prod[e.caller] for e in override),
                    direct_test_call_sites=sum(not self.is_prod[e.caller] for e in direct),
                    transitive_callers_exact=s["transitive_callers_exact"],
                    transitive_callers_with_override=s["transitive_callers_with_override"],
                    modules_reached_exact=len(s["modules_reached_exact"]), endpoints_reached=s["endpoints_reached"],
                    closest_endpoint_depth_exact=s["closest_endpoint_depth_exact"],
                    closest_endpoint_depth_with_override=s["closest_endpoint_depth_with_override"])
