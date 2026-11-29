"""Static analyzers on a PR's changed methods (PR X-ray): Semgrep with the repo's own rule files ("team rule") and PMD 7
with a small pinned ruleset (`pmd_baseline.xml`, "baseline").

Per PR: only the changed production Java files are exported (`git show <sha>:<path>`, paths kept) at the parent and at
the PR commit into two /tmp dirs; each tool runs once per side. Each warning is mapped to the innermost method whose
line range holds it (ranges come from the PR X-ray call graph). A warning counts only inside a changed / added method
(after) or a changed / removed method (before). Signature = (tool, rule, method key, whitespace-normalised flagged line):
new = after and not before, fixed = before and not after. Team rules are read at the PR commit and used on both sides,
so a new warning means new code, not a new rule. Offline and deterministic: Semgrep never loads registry configs and
never sends metrics. Results are cached per (tool, PR sha) with the tool version + ruleset hash + file lists in the key.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

TOOLS = ("semgrep", "pmd")
LABEL = dict(semgrep="team rule", pmd="baseline")
TOOL_NAME = dict(semgrep="Semgrep", pmd="PMD")
PMD_RULESET = Path(__file__).with_name("pmd_baseline.xml")
TIMEOUT = 60
WORKERS = 4
CAP = 10
VERSION = "analyzers 1"
TMP = "/tmp"


@dataclass(frozen=True)
class Warning:
    tool: str
    rule: str
    file: str
    line: int
    message: str
    text: str                                   # whitespace-normalised flagged line


@dataclass
class AnalyzerJob:
    """One PR: changed production Java files per side, method ranges per side (key -> (file, start, end)), and the
    method keys that count (after: changed + added; before: changed + removed)."""
    sha: str
    parent: str
    files_before: list[str]
    files_after: list[str]
    ranges_before: dict[str, tuple[str, int, int]] = field(default_factory=dict)
    ranges_after: dict[str, tuple[str, int, int]] = field(default_factory=dict)
    keys_before: set[str] = field(default_factory=set)
    keys_after: set[str] = field(default_factory=set)


# ---------------------------------------------------------------- entry point

def analyze_prs(repo: str, jobs: list[AnalyzerJob | None], cache) -> tuple[list[dict], dict]:
    """Per job (None = no production Java change) the PR payload, plus the run summary (tools, versions, rules, totals)."""
    t0 = time.time()
    versions = read_installed_versions()
    with ThreadPoolExecutor(WORKERS) as ex:
        results = list(ex.map(lambda j: analyze_pr(repo, j, cache, versions), jobs))
    return results, build_summary(results, versions, round(time.time() - t0, 1))


def analyze_pr(repo: str, job: AnalyzerJob | None, cache, versions: dict[str, str], progress=None,
               order: tuple[str, ...] = TOOLS) -> dict:
    """progress(tool, by_tool row) after each tool, in `order`; the payload is the same for any order (by_tool keeps
    TOOLS order, the warning sort ties only within one tool)."""
    if job is None:
        return dict(status="no Java change", new=[], new_total=0, fixed_total=0, by_tool={})
    if not versions:
        return dict(status="not installed", new=[], new_total=0, fixed_total=0, by_tool={})
    by_tool, new_by_tool = {}, {}
    for tool in order:
        by_tool[tool], new_by_tool[tool] = run_one_tool_and_diff(repo, job, tool, versions, cache)
        if progress:
            progress(tool, by_tool[tool])
    by_tool = {t: by_tool[t] for t in TOOLS if t in by_tool}
    new_all = [w for t in TOOLS for w in new_by_tool.get(t, [])]
    new_all.sort(key=lambda x: (x["tool"] != "semgrep", x["file"], x["line"], x["rule"]))
    ran = [t for t in by_tool.values() if t["status"] == "ran"]
    status = "ran" if ran else next(iter(by_tool.values()))["status"]
    return dict(status=status, new=new_all[:CAP], new_total=len(new_all),
                fixed_total=sum(t["fixed"] for t in ran), by_tool=by_tool)


def run_one_tool_and_diff(repo: str, job: AnalyzerJob, tool: str, versions: dict[str, str], cache) -> tuple[dict, list[dict]]:
    """(by_tool row, new warning rows) of one tool on both sides of a PR."""
    if tool not in versions:
        return dict(status="not installed", new=0, fixed=0), []
    res = run_tool_on_both_sides_cached(repo, job, tool, versions[tool], cache)
    if res["status"] != "ran":
        return dict(status=res["status"], new=0, fixed=0, seconds=res.get("seconds", 0)), []
    before = [Warning(**w) for w in res["before"]]
    after = [Warning(**w) for w in res["after"]]
    new, fixed = diff_warnings(before, after, job)
    return dict(status="ran", new=len(new), fixed=len(fixed), rules=res.get("rules", 0), seconds=res.get("seconds", 0)), new


def build_summary(results: list[dict], versions: dict[str, str], seconds: float) -> dict:
    tools = {}
    for tool in TOOLS:
        rows = [r["by_tool"][tool] for r in results if tool in r.get("by_tool", {})]
        ran = [x for x in rows if x["status"] == "ran"]
        tools[tool] = dict(name=TOOL_NAME[tool], label=LABEL[tool], version=versions.get(tool, "not installed"),
                           prs_ran=len(ran), new_total=sum(x["new"] for x in ran), fixed_total=sum(x["fixed"] for x in ran),
                           rules=max((x.get("rules", 0) for x in ran), default=0))
    return dict(version=VERSION, tools=tools, pmd_rules=list_pmd_rule_names(), seconds=seconds,
                new_total=sum(r.get("new_total", 0) for r in results), fixed_total=sum(r.get("fixed_total", 0) for r in results),
                note="warnings inside changed / added methods only; new = (tool, rule, method, flagged line) absent at the parent")


# ---------------------------------------------------------------- new / fixed matching (pure)

def find_method_at(ranges: dict[str, tuple[str, int, int]], file: str, line: int) -> str | None:
    """Innermost method (smallest line range) of `file` that holds `line`; ties by key."""
    best = None
    for key, (f, start, end) in ranges.items():
        if f == file and start <= line <= end:
            cand = (end - start, key)
            if best is None or cand < best:
                best = cand
    return best[1] if best else None


def signature(w: Warning, method: str | None) -> tuple:
    return (w.tool, w.rule, method, w.text)


def diff_warnings(before: list[Warning], after: list[Warning], job: AnalyzerJob) -> tuple[list[dict], list[dict]]:
    """(new, fixed) payload rows. new: inside a changed / added method after, signature absent before (any method).
    fixed: inside a changed / removed method before, signature absent after."""
    sig_before = {signature(w, find_method_at(job.ranges_before, w.file, w.line)) for w in before}
    sig_after = {signature(w, find_method_at(job.ranges_after, w.file, w.line)) for w in after}
    new = collect_rows(after, job.ranges_after, job.keys_after, sig_before)
    fixed = collect_rows(before, job.ranges_before, job.keys_before, sig_after)
    return new, fixed


def collect_rows(warnings: list[Warning], ranges: dict, keys: set[str], other_side: set[tuple]) -> list[dict]:
    rows, seen = [], set()
    for w in sorted(warnings, key=lambda w: (w.file, w.line, w.tool, w.rule)):
        method = find_method_at(ranges, w.file, w.line)
        sig = signature(w, method)
        if method in keys and sig not in other_side and sig not in seen:
            seen.add(sig)
            rows.append(dict(tool=w.tool, rule=w.rule, label=LABEL[w.tool], file=w.file, line=w.line, method=method,
                             message=w.message))
    return rows


def normalise_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- running the tools

def read_installed_versions() -> dict[str, str]:
    out = {}
    if shutil.which("pmd"):
        v = run_quiet(["pmd", "--version"])
        m = re.search(r"PMD (\d+\.\d+\.\d+)", v or "")
        if m:
            out["pmd"] = m.group(1)
    if shutil.which("semgrep"):
        v = run_quiet(["semgrep", "--version", "--disable-version-check"])
        m = re.search(r"(\d+\.\d+\.\d+)", v or "")
        if m:
            out["semgrep"] = m.group(1)
    return out


def run_quiet(cmd: list[str]) -> str | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None


def list_pmd_rule_names() -> list[str]:
    return re.findall(r'ref="category/java/\w+\.xml/(\w+)"', PMD_RULESET.read_text())


def run_tool_on_both_sides_cached(repo: str, job: AnalyzerJob, tool: str, version: str, cache) -> dict:
    t0 = time.time()
    rules = read_team_rules(repo, job.sha) if tool == "semgrep" else {"pmd_baseline.xml": PMD_RULESET.read_text()}
    if not rules:
        return dict(status="no team rules at the PR commit", seconds=0)
    ruleset_hash = hashlib.sha1(json.dumps(sorted(rules.items())).encode()).hexdigest()
    variant = "an-" + hashlib.sha1(f"{VERSION}|{version}|{ruleset_hash}|{job.files_before}|{job.files_after}".encode()).hexdigest()[:12]
    hit = cache.load(f"analyzer-{tool}", job.sha, variant) if cache else None
    if hit:
        return hit
    work = Path(tempfile.mkdtemp(prefix=f"repojudge-an-{tool}-{job.sha[:10]}-", dir=TMP))
    try:
        rule_paths = write_rule_files(rules, work / "rules")
        sides = {}
        for side, sha, files in (("before", job.parent, job.files_before), ("after", job.sha, job.files_after)):
            status, warns = run_tool_on_side(repo, tool, sha, files, work / side, rule_paths)
            if status != "ran":
                return dict(status=status, seconds=round(time.time() - t0, 1))
            sides[side] = [w.__dict__ for w in warns]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    res = dict(status="ran", before=sides["before"], after=sides["after"], rules=count_rules(tool, rules),
               seconds=round(time.time() - t0, 1))
    if cache:
        cache.save(f"analyzer-{tool}", job.sha, res, variant)
    return res


def count_rules(tool: str, rules: dict[str, str]) -> int:
    if tool == "pmd":
        return len(list_pmd_rule_names())
    return sum(len(re.findall(r"^\s*-\s*id\s*:", t, re.M)) for t in rules.values())


def read_team_rules(repo: str, sha: str) -> dict[str, str]:
    """Semgrep rule files of the repo at `sha`: *.yml / *.yaml under a path containing 'semgrep' with a top-level
    `rules:` key (Artemis: supporting_scripts/security/semgrep/*.yml)."""
    names = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", sha], capture_output=True, text=True).stdout
    out = {}
    for p in names.splitlines():
        if "semgrep" in p.lower() and p.endswith((".yml", ".yaml")):
            text = git_show(repo, sha, p)
            if text and re.search(r"^rules\s*:", text, re.M):
                out[p] = text
    return out


def write_rule_files(rules: dict[str, str], folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, (name, text) in enumerate(sorted(rules.items())):
        p = folder / f"{i}-{Path(name).name}"
        p.write_text(text)
        paths.append(p)
    return paths


def git_show(repo: str, sha: str, path: str) -> str | None:
    r = subprocess.run(["git", "-C", repo, "show", f"{sha}:{path}"], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def export_files(repo: str, sha: str, files: list[str], folder: Path) -> list[str]:
    kept = []
    for f in files:
        text = git_show(repo, sha, f)
        if text is None:
            continue
        dest = folder / f
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
        kept.append(f)
    return kept


def run_tool_on_side(repo: str, tool: str, sha: str, files: list[str], folder: Path, rule_paths: list[Path]) -> tuple[str, list[Warning]]:
    folder.mkdir(parents=True, exist_ok=True)
    kept = export_files(repo, sha, files, folder)
    if not kept:
        return "ran", []
    cmd = build_pmd_command(folder, kept) if tool == "pmd" else build_semgrep_command(rule_paths, kept)
    try:
        r = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return "timed out", []
    except OSError as e:
        return f"failed: {e}"[:160], []
    ok_codes = (0, 4) if tool == "pmd" else (0, 1)          # pmd 4 = violations found; semgrep 1 = findings
    if r.returncode not in ok_codes:
        return f"failed: exit {r.returncode}: {r.stderr.strip()[-120:]}", []
    try:
        data = json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        return "failed: unreadable JSON output", []
    raw = parse_pmd_json(data) if tool == "pmd" else parse_semgrep_json(data)
    rows = [(rule, relative_to(folder, f), line, msg) for rule, f, line, msg in raw]
    return "ran", [Warning(tool, rule, f, line, msg, read_line(folder / f, line)) for rule, f, line, msg in rows]


def relative_to(folder: Path, f: str) -> str:
    p = Path(f)
    if p.is_absolute():
        try:
            return str(p.resolve().relative_to(folder.resolve()))
        except ValueError:
            return f
    return strip_dot(f)


def build_pmd_command(folder: Path, files: list[str]) -> list[str]:
    lst = folder.parent / f"{folder.name}-files.txt"
    lst.write_text("\n".join(files) + "\n")
    return ["pmd", "check", "--no-progress", "--no-cache", "-R", str(PMD_RULESET), "--file-list", str(lst), "-f", "json"]


def build_semgrep_command(rule_paths: list[Path], files: list[str]) -> list[str]:
    cmd = ["semgrep", "scan", "--metrics=off", "--disable-version-check", "--json", "--quiet", "--no-git-ignore",
           "--timeout", "20"]
    for p in rule_paths:
        cmd += ["--config", str(p)]
    return cmd + files


def parse_pmd_json(data: dict) -> list[tuple[str, str, int, str]]:
    return [(v["rule"], strip_dot(f["filename"]), int(v["beginline"]), v.get("description", ""))
            for f in data.get("files", []) for v in f.get("violations", [])]


def parse_semgrep_json(data: dict) -> list[tuple[str, str, int, str]]:
    return [(r["check_id"].split(".")[-1], strip_dot(r["path"]), int(r["start"]["line"]),
             normalise_line((r.get("extra") or {}).get("message", ""))[:240]) for r in data.get("results", [])]


def strip_dot(p: str) -> str:
    return p[2:] if p.startswith("./") else p


def read_line(path: Path, line: int) -> str:
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return ""
    return normalise_line(lines[line - 1]) if 0 < line <= len(lines) else ""
