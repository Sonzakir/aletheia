"""Optional external detectors (precise mode): triangulation and lineage, never required.

Installed by `scripts/install_tools.sh` into $REPOJUDGE_TOOLS_DIR (default ~/hackatum-tools):
    DesigniteJava 1.1.2 (Sharma et al.)   designite/DesigniteJava.jar, per declared module, at A and B: design smells and
        type metrics; with our patch also TCC and foreign data accesses (-> ATFD), so the God Class rule is the real one
    RefactoringMiner 3.2.0 (Tsantalis et al. TSE 2022)  refactoringminer/current/bin/RefactoringMiner -c, on the commits
        behind lineage-gated findings and new files: moves / renames / extractions -> moved vs born
    ARCADE Core 1.2.0 (Laser et al. FSE 2020)  arcade/ARCADE_Core.jar: ACDC clustering + dependency smells (cycle, link
        overload) at A and B, on OUR class dependency graph (its own fact extractor needs the paid SciTools Understand)
    archlint 0.17.1 (TS/JS)  archlint/archlint scan with its architecture detectors, on the TS/JS root at B
Safety and cost: the user's repo is never checked out (trees are exported with `git archive` into /tmp; RefactoringMiner
reads a `--shared --no-checkout` clone in /tmp). Each output is cached per (tool, sha) in <out>/tool_cache/. Every call
has a timeout (REPOJUDGE_TOOL_TIMEOUT seconds, default 900) and degrades to "not installed" / "timed out" / "failed".
Agreement: a tool agrees with a finding when it flags one of the finding's first 3 files with a smell of the same
concern (size, coupling, cycle, layering), see CONCERN_OF_KIND and the *_CONCERN tables. A cycle smell only backs a
cycle finding: ARCADE's one big dependency cycle spans most components, so counting it as coupling would agree with
almost everything. Tools disagree a lot
(Lefever et al. ICSE-SEIP 2021), so agreement is information, not a requirement.
Precision modes: fast = no external tools; precise = all installed tools; auto = precise when the impact zone
(files changed A..B plus their direct neighbours) is <= AUTO_LIMIT files, else fast.
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

AUTO_LIMIT = 500
DEFAULT_TIMEOUT = 900
DEFAULT_RMINER_COMMITS = 80
WORKERS = 4
TMP = "/tmp"
TOOLS = ("designite", "refactoringminer", "arcade", "archlint")
LABEL = dict(designite="DesigniteJava", refactoringminer="RefactoringMiner", arcade="ARCADE", archlint="archlint")
LM_GOD_CLASS = "God Class (Lanza-Marinescu)"

CONCERN_OF_KIND = {
    "god_class": "size", "brain_controller": "size", "promiscuous_controller": "size", "fat_repository": "size",
    "brain_repository": "size", "meddling_service": "layering", "layer_leak": "layering",
    "unstable_interface": "coupling", "crossing": "coupling", "modularity_violation": "coupling",
    "rule_divergence": "coupling", "spreading_module": "coupling", "package_cycle": "cycle",
}
DESIGNITE_CONCERN = {
    "Insufficient Modularization": {"size"}, "Multifaceted Abstraction": {"size"}, LM_GOD_CLASS: {"size"},
    "Hub-like Modularization": {"coupling", "size"}, "Cyclic-Dependent Modularization": {"cycle"},
}
ARCADE_SMELL = {"bdc": "dependency cycle", "buo": "link overload", "bco": "concern overload", "spf": "scattered functionality"}
ARCADE_CONCERN = {"dependency cycle": {"cycle"}, "link overload": {"coupling"}}
ARCHLINT_DETECTORS = "cyclic_dependency,package_cycles,god_module,large_file,hub_module,hub_dependency,high_coupling,sdp_violation,lcom"
ARCHLINT_CONCERN = {
    "cyclic_dependency": {"cycle"}, "cyclic_dependency_cluster": {"cycle"}, "package_cycle": {"cycle"}, "god_module": {"size", "coupling"}, "large_file": {"size"},
    "low_cohesion": {"size"}, "hub_module": {"coupling"}, "hub_dependency": {"coupling"}, "high_coupling": {"coupling"},
    "sdp_violation": {"coupling"}, "layer_violation": {"layering"},
}
MOVE_REFACTORINGS = ("Move Class", "Rename Class", "Move And Rename Class", "Move Method", "Move And Rename Method",
                     "Move Attribute", "Move And Rename Attribute", "Extract And Move Method", "Move Code", "Pull Up Method",
                     "Push Down Method", "Pull Up Attribute", "Push Down Attribute", "Extract Class", "Extract Superclass",
                     "Extract Subclass", "Extract Interface", "Move Package", "Rename Package", "Move Source Folder")
CLASS_MOVES = ("Move Class", "Rename Class", "Move And Rename Class")
LINEAGE_KINDS = ("spreading_module", "rule_divergence")


# ---------------------------------------------------------------- precision mode

def impact_zone(sb, hist) -> set[str]:
    changed = {f for c in hist.commits for f in c.files if f in sb.files}
    g = sb.model.file_graph
    zone = set(changed)
    for f in changed:
        zone.update(g.predecessors(f))
        zone.update(g.successors(f))
    return zone


def choose_mode(mode: str, zone: set) -> str:
    if mode == "auto":
        return "precise" if len(zone) <= AUTO_LIMIT else "fast"
    return mode


# ---------------------------------------------------------------- locating installed tools

def tools_dir() -> Path:
    return Path(os.environ.get("REPOJUDGE_TOOLS_DIR") or Path.home() / "hackatum-tools").expanduser()


def tool_timeout() -> int:
    return int(os.environ.get("REPOJUDGE_TOOL_TIMEOUT") or DEFAULT_TIMEOUT)


def rminer_commit_cap() -> int:
    return int(os.environ.get("REPOJUDGE_RMINER_MAX_COMMITS") or DEFAULT_RMINER_COMMITS)


def find_tool(tool: str) -> Path | None:
    """Path of the installed executable / jar, or None (not installed, or java missing for the Java tools)."""
    rel = dict(designite="designite/DesigniteJava.jar", refactoringminer="refactoringminer/current/bin/RefactoringMiner",
               arcade="arcade/ARCADE_Core.jar", archlint="archlint/archlint")[tool]
    p = tools_dir() / rel
    needs_java = tool != "archlint"
    if not p.exists() or (needs_java and not shutil.which("java")):
        return None
    return p


def read_tool_version(tool: str) -> str:
    v = tools_dir() / tool / "VERSION"
    return v.read_text().splitlines()[0].strip() if v.exists() else ""


def tool_result(tool: str, status: str, **kw) -> dict:
    return dict(dict(tool=LABEL[tool], status=status, seconds=0.0, findings=0), **kw)


def is_ran(res: dict | None) -> bool:
    return bool(res) and str(res.get("status", "")).startswith("ran")


# ---------------------------------------------------------------- cache, export, subprocess

class ToolCache:
    """One JSON file per (tool, sha) in <out>/tool_cache/; a hit skips the tool run entirely.
    Only successful runs are stored, stamped with the installed tool version: a reinstall or upgrade misses the cache,
    and a failed or timed-out run is retried next time. `variant` separates several runs at one sha (e.g. the call
    graph of a list of changed files: variant = hash of the list)."""

    def __init__(self, folder: Path | None):
        self.folder = Path(folder) if folder else None

    def _path(self, tool: str, sha: str, variant: str = "") -> Path:
        return self.folder / (f"{tool}-{sha[:12]}-{variant}.json" if variant else f"{tool}-{sha[:12]}.json")

    def load(self, tool: str, sha: str, variant: str = "") -> dict | None:
        if not self.folder or not self._path(tool, sha, variant).exists():
            return None
        data = json.loads(self._path(tool, sha, variant).read_text())
        if data.get("cache_version") != read_tool_version(tool):
            return None
        return dict(data, cached=True)

    def save(self, tool: str, sha: str, data: dict, variant: str = "") -> None:
        if self.folder and is_successful_run(data):
            self.folder.mkdir(parents=True, exist_ok=True)
            self._path(tool, sha, variant).write_text(json.dumps(dict(data, cache_version=read_tool_version(tool)), sort_keys=True))


def is_successful_run(data: dict) -> bool:
    """A whole-tool result that ran, or a RefactoringMiner per-commit result with state ok."""
    return is_ran(data) or data.get("state") == "ok"


class TreeExports:
    """`git archive <sha> | tar -x` into /tmp, at most once per sha; removed by cleanup(). Never a checkout.
    pathspecs: export only matching paths (e.g. (":(glob)**/*.java",) for the call graph)."""

    def __init__(self, repo: str, pathspecs: tuple[str, ...] = ()):
        self.repo, self.dirs, self.pathspecs = repo, {}, pathspecs

    def tree(self, sha: str) -> Path:
        if sha not in self.dirs:
            d = Path(tempfile.mkdtemp(prefix=f"repojudge-tree-{sha[:10]}-", dir=TMP))
            export_tree_with_git_archive(self.repo, sha, d, self.pathspecs)
            self.dirs[sha] = d
        return self.dirs[sha]

    def cleanup(self) -> None:
        for d in self.dirs.values():
            shutil.rmtree(d, ignore_errors=True)
        self.dirs = {}


def export_tree_with_git_archive(repo: str, sha: str, dest: Path, pathspecs: tuple[str, ...] = ()) -> None:
    archive = subprocess.Popen(["git", "-C", repo, "archive", sha, *(["--", *pathspecs] if pathspecs else [])],
                               stdout=subprocess.PIPE)
    subprocess.run(["tar", "-x", "-C", str(dest)], stdin=archive.stdout, check=True, capture_output=True)
    archive.stdout.close()
    if archive.wait() != 0:
        raise RuntimeError(f"git archive {sha} failed")


@contextmanager
def shared_clone_without_checkout(repo: str):
    """A /tmp clone that borrows the repo's objects (--shared) and has no working tree: tools read history from it."""
    d = Path(tempfile.mkdtemp(prefix="repojudge-clone-", dir=TMP))
    try:
        subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", repo, str(d / "repo")], check=True,
                       capture_output=True)
        yield d / "repo"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def run_command(cmd: list[str], timeout: float, cwd: str | None = None) -> tuple[str, str]:
    """(state, stdout) with state 'ok' | 'timed out' | 'failed (...)'. On timeout the whole process group is killed
    (the RefactoringMiner launcher is a shell script that starts java)."""
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                         encoding="utf-8", errors="replace")
    try:
        out, err = p.communicate(timeout=max(1.0, timeout))
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return "timed out", ""
    if p.returncode != 0:
        return f"failed (exit {p.returncode}: {err.strip()[-160:]})", out
    return "ok", out


def read_csv_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8", errors="replace") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------- Java type index (tool output -> file path)

def java_type_index(snap) -> tuple[dict, dict]:
    """(fqn -> path, simple name -> sorted paths) over production Java files (one public type per file)."""
    fqn, simple = {}, defaultdict(list)
    for p in snap.prod():
        f = snap.files[p]
        if f.lang == "java" and f.package:
            name = p.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            fqn[f"{f.package}.{name}"] = p
            simple[name].append(p)
    return fqn, {k: sorted(v) for k, v in simple.items()}


def resolve_type_to_path(name: str, fqn: dict, simple: dict) -> str | None:
    """Exact FQN, else a UNIQUE simple-name match (types of other modules come back with a guessed package)."""
    if name in fqn:
        return fqn[name]
    cands = simple.get(name.rsplit(".", 1)[-1], [])
    return cands[0] if len(cands) == 1 else None


# ---------------------------------------------------------------- DesigniteJava

def run_designite(snap, exports: TreeExports, cache: ToolCache) -> dict:
    jar = find_tool("designite")
    if not jar:
        return tool_result("designite", "not installed")
    hit = cache.load("designite", snap.sha)
    if hit:
        return hit
    modules = java_modules(snap)
    if not modules:
        return tool_result("designite", "skipped (no Java code)")
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="repojudge-designite-", dir=TMP) as work:
        states = run_designite_per_module(jar, exports.tree(snap.sha), snap, modules, Path(work))
        res = parse_designite_outputs(snap, [Path(work) / f"out{i}" for i in range(len(modules))])
    res.update(designite_run_status(states, list(modules)), seconds=round(time.time() - t0, 1),
               version=read_tool_version("designite"))
    cache.save("designite", snap.sha, res)
    return res


def java_modules(snap) -> dict[str, list[str]]:
    """Declared module -> its production Java files. Designite on the whole tree stalls (> 20 min on Artemis)."""
    by = defaultdict(list)
    for p in snap.prod():
        f = snap.files[p]
        if f.lang == "java" and f.package:
            by[snap.declared[p]].append(p)
    return dict(sorted(by.items()))


def run_designite_per_module(jar: Path, tree: Path, snap, modules: dict, work: Path) -> list[str]:
    def one(i_mod):
        i, mod = i_mod
        src, out = work / f"src{i}", work / f"out{i}"
        link_files_as_package_root(tree, modules[mod], snap.files, src)
        out.mkdir(parents=True)
        state, _ = run_command(["java", "-Xmx3g", "-jar", str(jar), "-i", str(src), "-o", str(out)], tool_timeout())
        return state
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(one, enumerate(modules)))


def link_files_as_package_root(tree: Path, paths: list[str], files: dict, dest: Path) -> None:
    """Lay files out as <package dirs>/<File>.java so JDT resolves bindings inside the module (hard links, no copy)."""
    dest.mkdir(parents=True, exist_ok=True)
    for p in paths:
        target = dest / files[p].package.replace(".", "/") / p.rsplit("/", 1)[-1]
        if target.exists() or not (tree / p).exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(tree / p, target)
        except OSError:
            shutil.copyfile(tree / p, target)


def designite_run_status(states: list[str], modules: list[str]) -> dict:
    timed_out = [m for m, s in zip(modules, states) if s == "timed out"]
    failed = [m for m, s in zip(modules, states) if s.startswith("failed")]
    ok = len(modules) - len(timed_out) - len(failed)
    status = "ran" if ok == len(modules) else f"ran ({ok}/{len(modules)} modules)" if ok else \
        "timed out" if timed_out else "failed"
    note = f"per declared module ({len(modules)})" + (f"; timed out: {', '.join(timed_out[:5])}" if timed_out else "") \
        + (f"; failed: {', '.join(failed[:5])}" if failed else "")
    return dict(status=status, modules=len(modules), modules_timed_out=timed_out, modules_failed=failed, note=note)


def parse_designite_outputs(snap, outs: list[Path]) -> dict:
    """Design smells per file, and per-class metrics WMC / TCC / ATFD (ATFD counts attributes of OTHER project classes)."""
    fqn, simple = java_type_index(snap)
    type_path = lambda row: fqn.get(f"{row['Package Name']}.{row['Type Name']}")
    smells, metrics, foreign = defaultdict(set), {}, defaultdict(set)
    for out in outs:
        for row in read_csv_rows(out / "designCodeSmells.csv"):
            if type_path(row):
                smells[type_path(row)].add(row["Code Smell"])
        for row in read_csv_rows(out / "typeMetrics.csv"):
            if type_path(row) and type_path(row) not in metrics:
                metrics[type_path(row)] = designite_metrics_row(row)
        for row in read_csv_rows(out / "foreignDataAccess.csv"):
            owner = resolve_type_to_path(row["Accessed Type"], fqn, simple)
            if type_path(row) and owner and owner != type_path(row):
                foreign[type_path(row)].add(f"{owner}#{row['Attribute']}")
    has_foreign_data = any((out / "foreignDataAccess.csv").exists() for out in outs)
    for p, m in metrics.items():
        m["atfd"] = len(foreign.get(p, ())) if has_foreign_data else None
        if is_lanza_marinescu_god_class(m):
            smells[p].add(LM_GOD_CLASS)
    by_file = {p: sorted(v) for p, v in sorted(smells.items())}
    return dict(tool=LABEL["designite"], by_file=by_file, metrics=dict(sorted(metrics.items())),
                findings=sum(len(v) for v in by_file.values()),
                god_classes=sum(1 for m in metrics.values() if is_lanza_marinescu_god_class(m)))


def designite_metrics_row(row: dict) -> dict:
    num = lambda k, cast=int: cast(row[k]) if row.get(k) not in (None, "") else None
    tcc = num("TCC", float)
    return dict(wmc=num("WMC"), tcc=None if tcc is None or tcc < 0 else round(tcc, 4), loc=num("LOC"), nom=num("NOM"),
                fan_out=num("FANOUT"))


def is_lanza_marinescu_god_class(m: dict) -> bool:
    """Lanza & Marinescu (2006): WMC >= 47 (very high) AND TCC < 1/3 AND ATFD > 5 (few)."""
    return m.get("wmc") is not None and m.get("tcc") is not None and m.get("atfd") is not None \
        and m["wmc"] >= 47 and m["tcc"] < 1 / 3 and m["atfd"] > 5


# ---------------------------------------------------------------- ARCADE

def run_arcade(snap, cache: ToolCache) -> dict:
    jar = find_tool("arcade")
    if not jar:
        return tool_result("arcade", "not installed")
    hit = cache.load("arcade", snap.sha)
    if hit:
        return hit
    deps = class_dependencies(snap)
    if not deps:
        return tool_result("arcade", "skipped (no Java dependencies)")
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="repojudge-arcade-", dir=TMP) as work:
        state = run_acdc_and_smell_detector(jar, deps, Path(work))
        res = parse_arcade_outputs(snap, Path(work)) if state == "ok" else tool_result("arcade", state)
    res.update(seconds=round(time.time() - t0, 1), version=read_tool_version("arcade"))
    if state == "ok":
        res["status"] = "ran"
    cache.save("arcade", snap.sha, res)
    return res


def class_dependencies(snap) -> list[tuple[str, str]]:
    """Our resolved import graph between production Java classes (FQNs), the input ARCADE expects as deps.rsf."""
    fqn, _ = java_type_index(snap)
    name_of = {p: n for n, p in fqn.items()}
    return sorted({(name_of[a], name_of[b]) for a, b in snap.model.file_graph.edges() if a in name_of and b in name_of and a != b})


def run_acdc_and_smell_detector(jar: Path, deps: list, work: Path) -> str:
    (work / "deps.rsf").write_text("".join(f"depends {a} {b}\n" for a, b in deps))
    state, _ = run_command(["java", "-cp", str(jar), "edu.usc.softarch.arcade.clustering.acdc.ACDC",
                            str(work / "deps.rsf"), str(work / "clusters.rsf")], tool_timeout())
    if state != "ok":
        return state
    state, _ = run_command(["java", "-cp", str(jar), "edu.usc.softarch.arcade.antipattern.detection.ArchSmellDetector",
                            str(work / "deps.rsf"), str(work / "clusters.rsf"), str(work / "smells.json")], tool_timeout())
    return state


def parse_arcade_outputs(snap, work: Path) -> dict:
    fqn, _ = java_type_index(snap)
    members = defaultdict(list)
    for line in (work / "clusters.rsf").read_text().splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] == "contain":
            members[parts[1]].append(parts[2])
    smells = json.loads((work / "smells.json").read_text() or "{}").get("smellcollection", [])
    by_file, by_type = defaultdict(set), Counter()
    for s in smells:
        name = ARCADE_SMELL.get(s.get("type"), s.get("type") or "smell")
        by_type[name] += 1
        for cluster in s.get("clusters", []):
            for cls in members.get(cluster, []):
                if cls in fqn:
                    by_file[fqn[cls]].add(name)
    return dict(tool=LABEL["arcade"], components=len(members), smells_by_type=dict(sorted(by_type.items())),
                findings=sum(by_type.values()), by_file={p: sorted(v) for p, v in sorted(by_file.items())},
                note="ACDC on our class dependency graph; dependency smells only (topic smells need Mallet)")


# ---------------------------------------------------------------- archlint

def run_archlint(snap, exports: TreeExports, cache: ToolCache) -> dict:
    exe = find_tool("archlint")
    if not exe:
        return tool_result("archlint", "not installed")
    root = ts_root(snap)
    if root is None:
        return tool_result("archlint", "skipped (no TS/JS code)")
    hit = cache.load("archlint", snap.sha)
    if hit:
        return hit
    t0 = time.time()
    tree = exports.tree(snap.sha)
    with tempfile.TemporaryDirectory(prefix="repojudge-archlint-", dir=TMP) as work:
        report = Path(work) / "archlint.json"
        state, _ = run_command([str(exe), "scan", str(tree / root), "-q", "-j", "-r", str(report), "--no-cache", "--no-git",
                                "-d", ARCHLINT_DETECTORS], tool_timeout())
        ok = is_archlint_report_written(state, report)
        res = parse_archlint_report(report, tree) if ok else tool_result("archlint", state)
    res.update(seconds=round(time.time() - t0, 1), version=read_tool_version("archlint"), root=root or ".",
               note=f"architecture detectors on {root or '.'}")
    if ok:
        res["status"] = "ran"
    cache.save("archlint", snap.sha, res)
    return res


def is_archlint_report_written(state: str, report: Path) -> bool:
    """archlint exits 1 when it finds smells (CI mode) but still writes the report."""
    return (state == "ok" or state.startswith("failed (exit 1:")) and report.exists() and report.stat().st_size > 0


def ts_root(snap) -> str | None:
    """Deepest directory holding all production TS/JS files ('' = repo root); None if there are none."""
    dirs = sorted({p.rsplit("/", 1)[0] if "/" in p else "" for p in snap.prod()
                   if snap.files[p].lang in ("typescript", "tsx", "javascript")})
    if not dirs:
        return None
    return os.path.commonpath(dirs) if all(dirs) else ""


def normalize_archlint_type(t: str) -> str:
    base = re.split(r"[:{(]", t, maxsplit=1)[0].strip()
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", base).lower().replace(" ", "_")
    return {"package_cycles": "package_cycle", "lcom": "low_cohesion"}.get(snake, snake)


def parse_archlint_report(report: Path, tree: Path) -> dict:
    data = json.loads(report.read_text() or "{}")
    roots = sorted({str(tree), os.path.realpath(tree)}, key=len, reverse=True)
    rel = lambda f: next((os.path.relpath(f, r) for r in roots if f.startswith(r + "/")), f)
    by_file, by_type = defaultdict(set), Counter()
    for s in data.get("smells", []):
        kind = normalize_archlint_type(str(s.get("type") or s.get("name") or "smell"))
        by_type[kind] += 1
        for f in s.get("files") or []:
            by_file[rel(f)].add(kind)
    return dict(tool=LABEL["archlint"], smells_by_type=dict(sorted(by_type.items())), findings=sum(by_type.values()),
                by_file={p: sorted(v) for p, v in sorted(by_file.items())},
                grade=(data.get("summary") or {}).get("architecture_grade"))


# ---------------------------------------------------------------- RefactoringMiner (lineage)

def select_lineage_commits(cands: list[dict], sa, hist, cap: int) -> tuple[list[str], int]:
    """Commits worth mining: those that 'born' an import behind a lineage-gated finding, and the first commit touching
    each candidate file that did not exist at A. Most-relevant first, capped; returns (sorted shas, number wanted)."""
    want = Counter()
    gated_files = {p for f in cands if f["kind"] in LINEAGE_KINDS for p in f["files"]}
    for e in hist.events:
        if e.kind == "born" and e.file in gated_files:
            want[e.sha] += 1
    new_files = {f["files"][0] for f in cands if f["files"] and f["files"][0] not in sa.files}
    first_touch = {}
    for c in sorted(hist.commits, key=lambda c: (c.date, c.sha)):
        for p in c.files:
            if p in new_files:
                first_touch.setdefault(p, c.sha)
    want.update(first_touch.values())
    ranked = sorted(want, key=lambda s: (-want[s], s))
    return sorted(ranked[:cap]), len(want)


def run_refactoringminer(repo: str, commits: list[str], wanted: int, cache: ToolCache) -> dict:
    exe = find_tool("refactoringminer")
    if not exe:
        return tool_result("refactoringminer", "not installed")
    t0 = time.time()
    per_commit = {c: cache.load("refactoringminer", c) for c in commits}
    todo = [c for c, hit in per_commit.items() if hit is None]
    if todo:
        with shared_clone_without_checkout(repo) as clone:
            per_commit.update(mine_commits_in_parallel(exe, clone, todo, cache))
    res = aggregate_refactorings(per_commit)
    states = Counter(r.get("state", "ok") for r in per_commit.values())
    status = "ran" if states["ok"] == len(commits) else f"ran ({states['ok']}/{len(commits)} commits)" if states["ok"] \
        else "timed out" if states["timed out"] else "failed"
    res.update(status=status, seconds=round(time.time() - t0, 1), version=read_tool_version("refactoringminer"),
               commits_mined=len(commits), commits_wanted=wanted, cached=not todo and bool(commits),
               note=f"{len(commits)} of {wanted} lineage commits mined (cap {rminer_commit_cap()})")
    return res


def mine_commits_in_parallel(exe: Path, clone: Path, commits: list[str], cache: ToolCache) -> dict:
    deadline = time.time() + tool_timeout()

    def one(sha):
        left = deadline - time.time()
        if left <= 0:
            return sha, dict(state="timed out", refactorings=[])
        with tempfile.TemporaryDirectory(prefix="repojudge-rminer-", dir=TMP) as work:
            out = Path(work) / "r.json"
            state, _ = run_command([str(exe), "-c", str(clone), sha, "-json", str(out)], min(left, 300))
            refs = parse_refactoringminer_json(out) if state == "ok" and out.exists() else []
        res = dict(state=state, refactorings=refs)
        if state == "ok":
            cache.save("refactoringminer", sha, res)
        return sha, res
    with ThreadPoolExecutor(WORKERS) as pool:
        return dict(pool.map(one, commits))


def parse_refactoringminer_json(path: Path) -> list[dict]:
    """Only code that moved between files matters for lineage: (type, from files, to files)."""
    out = []
    for c in json.loads(path.read_text() or "{}").get("commits", []):
        for r in c.get("refactorings", []):
            if r.get("type") not in MOVE_REFACTORINGS:
                continue
            left = sorted({x.get("filePath", "") for x in r.get("leftSideLocations", []) if x.get("filePath")})
            right = sorted({x.get("filePath", "") for x in r.get("rightSideLocations", []) if x.get("filePath")})
            if left and right and left != right:
                out.append(dict(type=r["type"], left=left, right=right))
    return sorted(out, key=lambda r: (r["type"], r["left"], r["right"]))


def aggregate_refactorings(per_commit: dict) -> dict:
    """moved_into: commit -> file -> refactoring types that brought code INTO that file from another one;
    class_origins: new path -> old path for moved / renamed classes."""
    moved_into, origins, n = {}, {}, 0
    for sha in sorted(per_commit):
        for r in per_commit[sha].get("refactorings", []):
            n += 1
            for f in r["right"]:
                if set(r["left"]) - {f}:
                    moved_into.setdefault(sha, {}).setdefault(f, set()).add(r["type"])
            if r["type"] in CLASS_MOVES and len(r["left"]) == 1 and len(r["right"]) == 1:
                origins.setdefault(r["right"][0], r["left"][0])
    moved_into = {s: {f: sorted(t) for f, t in sorted(d.items())} for s, d in moved_into.items()}
    return dict(tool=LABEL["refactoringminer"], findings=n, moved_into=moved_into, class_origins=dict(sorted(origins.items())))


# ---------------------------------------------------------------- orchestration

def skipped_tools(mode: str) -> dict:
    return dict(mode=mode, **{t: dict(tool_result(t, f"skipped ({mode})"), runs={}) for t in TOOLS})


def run_snapshot_tools(repo: str, sa, sb, mode: str, cache_dir: Path | None) -> dict:
    """Precise mode, before the detectors run: DesigniteJava and ARCADE at A and B, archlint at B."""
    if mode != "precise":
        return skipped_tools(mode)
    cache, exports = ToolCache(cache_dir), TreeExports(repo)
    try:
        runs = dict(designite=dict(A=run_designite(sa, exports, cache), B=run_designite(sb, exports, cache)),
                    arcade=dict(A=run_arcade(sa, cache), B=run_arcade(sb, cache)),
                    archlint=dict(B=run_archlint(sb, exports, cache)))
    finally:
        exports.cleanup()
    ext = dict(mode=mode, **{t: summarize_runs(t, r) for t, r in runs.items()})
    ext["refactoringminer"] = dict(tool_result("refactoringminer", "pending"), runs={})
    return ext


def run_lineage_tool(repo: str, ext: dict, cands: list[dict], sa, hist, cache_dir: Path | None) -> dict:
    """Precise mode, after the detectors: RefactoringMiner on the commits that decide moved vs born."""
    if ext.get("mode") != "precise":
        return ext
    commits, wanted = select_lineage_commits(cands, sa, hist, rminer_commit_cap())
    run = run_refactoringminer(repo, commits, wanted, ToolCache(cache_dir))
    ext["refactoringminer"] = summarize_runs("refactoringminer", dict(AB=run))
    return ext


def summarize_runs(tool: str, runs: dict) -> dict:
    """One row per tool: status / findings of the B run (or the A..B run), total runtime over all its runs."""
    main = runs.get("B") or runs.get("AB") or next(iter(runs.values()))
    return dict(tool=LABEL[tool], status=main.get("status"), findings=main.get("findings", 0),
                seconds=round(sum(r.get("seconds", 0) or 0 for r in runs.values()), 1), version=main.get("version", ""),
                cached=all(r.get("cached") for r in runs.values()), note=main.get("note", ""), runs=runs)


def class_metrics(ext: dict, side: str) -> dict:
    """DesigniteJava class metrics (wmc, tcc, atfd, ...) by file path at side 'A' or 'B'; {} when it did not run."""
    run = (ext.get("designite") or {}).get("runs", {}).get(side) or {}
    return run.get("metrics", {}) if is_ran(run) else {}


def lineage_facts(ext: dict) -> dict:
    """RefactoringMiner's moves for the lineage gate and the genealogy; {} when it did not run."""
    run = (ext.get("refactoringminer") or {}).get("runs", {}).get("AB") or {}
    if not is_ran(run):
        return {}
    return dict(moved_into=run.get("moved_into", {}), class_origins=run.get("class_origins", {}))


# ---------------------------------------------------------------- agreement

def finding_concerns(f: dict) -> set[str]:
    kinds = f.get("detectors") or [f["kind"]]
    return {CONCERN_OF_KIND[k] for k in kinds if k in CONCERN_OF_KIND}


def agreement(f: dict, tools: dict) -> list[str]:
    """Names of external tools that flag one of the finding's first 3 files with a smell of the same concern."""
    return sorted(agreement_evidence(f, tools))


def agreement_evidence(f: dict, tools: dict) -> dict[str, list[str]]:
    """{tool name: [its smells on the finding's files that share the finding's concern]}."""
    concerns, files = finding_concerns(f), (f.get("files") or [])[:3]
    out = {}
    for tool, table in (("designite", DESIGNITE_CONCERN), ("arcade", ARCADE_CONCERN), ("archlint", ARCHLINT_CONCERN)):
        by_file = ((tools.get(tool) or {}).get("runs", {}).get("B") or {}).get("by_file") or {}
        smells = sorted({s for p in files for s in by_file.get(p, []) if table.get(s, set()) & concerns})
        if smells:
            out[LABEL[tool]] = smells
    return out


def annotate_tool_agreement(findings: list[dict], tools: dict) -> None:
    """tool_agreement (names), tool_evidence (smells) and the science witness' agreeing_tools, per finding."""
    for f in findings:
        ev = agreement_evidence(f, tools)
        f["tool_agreement"], f["tool_evidence"] = sorted(ev), ev
        if ev and (f.get("witnesses") or {}).get("science"):
            f["witnesses"]["science"] = dict(f["witnesses"]["science"], agreeing_tools=sorted(ev))


def agreement_with_top(findings_in_order: list[dict], k: int = 20) -> dict[str, int]:
    """Per smell tool: how many of the k first-ranked findings it agrees with."""
    c = Counter(t for f in findings_in_order[:k] for t in (f.get("tool_agreement") or []))
    return {LABEL[t]: c.get(LABEL[t], 0) for t in ("designite", "arcade", "archlint")}
