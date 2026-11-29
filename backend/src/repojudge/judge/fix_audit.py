"""Fix Audit (deterministic, no LLM): of the findings at snapshot A that are gone at B, which first-parent commit
removed each one, and was that a REAL fix or only COSMETIC (the detector went quiet, the problem stayed or moved)?

Scope: the file-level design detectors of design.py (god_class, brain_controller, promiscuous_controller,
fat_repository, brain_repository, layer_leak, meddling_service), bars frozen on A as in `judge`.
History-based findings (co-change: modularity_violation, crossing, unstable_interface) can vanish because the history
window moved, not because code changed: they are labelled `measurement_effect` and never credited as fixes.

How a removing commit is found: follow the finding's file along the first-parent commits A..B (renames followed) and
re-run the detectors on the file's version after each commit that touched it. The removing commit is the LAST one
after which the finding is absent while it was present before (later flips are counted in `flips`).
Approximation (stated in the output): one file is re-analysed alone; its imports resolve against the union of the files
at A and B (fan-out), not against the exact tree of that commit.

Labels (checked in this order, each with file:line evidence):
  renamed             the file moved and the finding persists under the new path at B (or, when git saw no rename,
                      a file of the same name took its code in the removing commit and is still a finding): not gone.
  measurement_effect  history-based kind, the file itself never changed A..B (only its neighbours did), or it moved
                      to a path counted as test/aux code (the detector stopped looking).
  smell_moved         in the removing commit another file gains a finding of the same or a related kind.
  file_deleted        the file is deleted (no rename) and no receiving file becomes a finding: no fix credit.
  cosmetic            the detector went quiet but the problem is still there: a removed import's type is still used
                      (simple or fully qualified name), a *Service swapped for an *Api/*Facade that is still injected,
                      a service still imports a web type (MediaType), @SuppressWarnings added, or a god class only lost
                      fan-out (WMC still >= 47).
  code_deleted        the commit adds < 30% of the production lines it deletes: logic removed, no fix credit.
  real_fix            everything else: the metric fell under the bar, the logic did not land in a new finding.
  unresolved          the one-file re-analysis still sees the finding at B although the full B snapshot does not.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from dataclasses import dataclass, field
from types import SimpleNamespace

import networkx as nx

from repojudge.analysis.analyze import role as file_role
from repojudge.core.ai_commits import AI_MARKED_CLASSES, classify_commit, parse_pr_number
from repojudge.core.parse import lang_of, parse_repo, read_configs
from repojudge.core.resolve import Resolver
from repojudge.judge import design
from repojudge.judge.roles import HTTP_TYPES, PERSISTENCE_API, class_infos

FILE_LEVEL_KINDS = ("god_class", "brain_controller", "promiscuous_controller", "fat_repository", "brain_repository",
                    "layer_leak", "meddling_service")
HISTORY_KINDS = ("modularity_violation", "crossing", "unstable_interface")
RELATED_KINDS = {
    "god_class": {"god_class", "brain_controller"},
    "brain_controller": {"brain_controller", "god_class"},
    "promiscuous_controller": {"promiscuous_controller", "brain_controller"},
    "fat_repository": {"fat_repository", "brain_repository"},
    "brain_repository": {"brain_repository", "fat_repository"},
    "layer_leak": {"layer_leak"},
    "meddling_service": {"meddling_service"},
}
METRIC_FIELDS = {"god_class": ("wmc", "fan_out"), "brain_controller": ("wmc",),
                 "promiscuous_controller": ("routes", "services"), "fat_repository": ("entities",),
                 "brain_repository": ("query_complexity",), "layer_leak": ("http_types",),
                 "meddling_service": ("persistence_api",)}
METRIC = {"god_class": "wmc", "brain_controller": "wmc", "promiscuous_controller": "routes", "fat_repository": "entities",
          "brain_repository": "query_complexity", "layer_leak": "http_types", "meddling_service": "persistence_api"}
LABELS = ("real_fix", "cosmetic", "smell_moved", "code_deleted", "file_deleted", "measurement_effect", "unresolved")
COUNTERPART_SHARE = 0.3          # code_deleted when the commit adds less than this share of the prod lines it deletes
MAX_RECEIVERS = 25               # receiving files re-analysed per removing commit (largest additions first)
MIN_RECEIVER_ADDED = 5           # lines a file must gain in the commit to count as a receiver
MIN_MOVED_LINES = 3              # identical code lines removed from the file and added to the receiver = "moved"
MIN_CODE_LINE = 12               # shorter lines (braces, "return x;") do not count as moved code
GOD_CLASS_WMC = 47
APPROXIMATIONS = (
    "Each file is re-analysed alone at each commit; imports resolve against the files at A and B (not the exact tree);"
    " TS barrel re-exports are not followed, so TS fan-out can differ from the full snapshot (see consistency_at_a).",
    "Fast mode only: God Class uses the WMC>=47 and fan-out>5 approximation (no DesigniteJava TCC/ATFD).",
    "First-parent commits only: a merge commit is credited as one change (the PR), its inner commits are not split.",
    "Cosmetic signals are textual (type names still used after the import is removed, @SuppressWarnings added).",
)


# ---------- one file, re-analysed alone ----------

@dataclass
class FileEvaluator:
    resolver: Resolver
    bars: dict
    declared: dict[str, str]
    cache: dict = field(default_factory=dict)


@dataclass
class FileState:
    path: str
    text: str
    info: object | None                      # roles.ClassInfo, None when the file is not a prod class
    findings: list[dict]

    def kinds(self) -> set[str]:
        return {f["kind"] for f in self.findings}

    def metric(self, kind: str) -> int:
        return metric_value(self.info, kind)


def build_file_evaluator(sa, sb, bars: dict, tsconfig_text: str | None = None,
                         configs: dict[str, str] | None = None) -> FileEvaluator:
    """Imports resolve against the files of A and B together (B wins on a path present in both); TS/JS needs the
    repo's tsconfig / package.json texts (of A and B) to resolve aliases and workspace packages."""
    files = {**sa.files, **sb.files}
    return FileEvaluator(Resolver(files, tsconfig_text, configs), bars, {**sa.declared, **sb.declared})


def evaluate_file(ev: FileEvaluator, path: str, blob: bytes | None) -> FileState | None:
    """Design findings of one file version (None: file absent or not source). Cached by (path, blob hash)."""
    if blob is None or not lang_of(path):
        return None
    key = (path, hashlib.sha1(blob).hexdigest())
    if key not in ev.cache:
        ev.cache[key] = analyse_one_file(ev, path, blob)
    return ev.cache[key]


def analyse_one_file(ev: FileEvaluator, path: str, blob: bytes) -> FileState:
    sf = parse_repo("", "", {path: blob})[path]
    targets = resolve_import_targets(ev.resolver, sf)
    snap = build_one_file_snapshot(ev, path, blob, sf, targets)
    snap.classes = class_infos(snap)
    return FileState(path, blob.decode("utf-8", "replace"), snap.classes.get(path), design.detect(snap, ev.bars))


def resolve_import_targets(res: Resolver, sf) -> list[str]:
    out = {t for raw, _line in sf.imports for t in res.resolve(sf, raw, count=False)}
    out |= {t for t, _line in res.java_same_package(sf)}
    return sorted(out - {sf.path})


def build_one_file_snapshot(ev: FileEvaluator, path: str, blob: bytes, sf, targets: list[str]) -> SimpleNamespace:
    """The minimal Snapshot shape that roles.class_infos and design.detect read."""
    g = nx.DiGraph()
    g.add_node(path)
    g.add_edges_from((path, t) for t in targets)
    roles = {p: file_role(p) for p in [path, *targets]}
    return SimpleNamespace(files={path: sf}, blobs={path: blob}, roles=roles,
                           declared={path: ev.declared.get(path, "(root)")}, model=SimpleNamespace(file_graph=g))


def metric_facts(state: FileState | None, kind: str) -> dict | None:
    """{field: value} of the facts the detector of `kind` reads (None: file gone)."""
    if state is None or state.info is None:
        return None
    return {f: count_or_value(getattr(state.info, f)) for f in METRIC_FIELDS[kind]}


def count_or_value(v) -> int:
    return len(v) if isinstance(v, list) else int(v)


def metric_value(info, kind: str) -> int:
    if info is None:
        return 0
    v = getattr(info, METRIC[kind])
    return len(v) if isinstance(v, list) else int(v)


# ---------- git (objects only, never the working tree) ----------

def git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True).stdout.decode("utf-8", "replace")


def read_tsconfig(repo: str, rev: str) -> str | None:
    blob = read_blob(repo, rev, "tsconfig.json")
    return blob.decode("utf-8", "replace") if blob is not None else None


def read_blob(repo: str, rev: str, path: str) -> bytes | None:
    p = subprocess.run(["git", "-C", repo, "cat-file", "blob", f"{rev}:{path}"], capture_output=True)
    return p.stdout if p.returncode == 0 else None


@dataclass
class FirstParentCommit:
    sha: str
    parent: str
    author: str
    email: str
    date: str
    body: str
    changes: dict[str, tuple[str, str]]      # path before -> (status letter, path after)

    @property
    def subject(self) -> str:
        return self.body.strip().split("\n", 1)[0] if self.body.strip() else ""


def read_first_parent_commits(repo: str, a_sha: str, b_sha: str) -> list[FirstParentCommit]:
    """Oldest first; a merge on the first-parent line is diffed against its first parent (git >= 2.31)."""
    out = git(repo, "-c", "core.quotePath=false", "-c", "diff.renameLimit=3000", "log", "--first-parent", "--reverse",
              "-M", "--name-status", "--format=%x1e%H%x1f%P%x1f%an%x1f%ae%x1f%aI%x1f%B%x1f", f"{a_sha}..{b_sha}")
    return [parse_commit_record(rec) for rec in out.split("\x1e")[1:]]


def parse_commit_record(rec: str) -> FirstParentCommit:
    sha, parents, author, email, date, body, stat = rec.split("\x1f", 6)
    return FirstParentCommit(sha, (parents.split() or [""])[0], author, email, date, body, parse_name_status(stat))


def parse_name_status(stat: str) -> dict[str, tuple[str, str]]:
    changes = {}
    for line in stat.strip().splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0][:1] in "RC":
            if parts[0][0] == "R":
                changes[parts[1]] = ("R", parts[2])
            changes.setdefault(parts[2], ("A", parts[2]))
        elif len(parts) == 2:
            changes[parts[1]] = (parts[0][:1], parts[1])
    return changes


@dataclass
class Touch:
    commit: FirstParentCommit
    before: str            # path before the commit
    status: str            # M | R | D | A
    after: str             # path after the commit (== before unless renamed)


def trace_file(commits: list[FirstParentCommit], path: str) -> list[Touch]:
    """Commits that touched `path`, renames followed, until it is deleted."""
    out, cur = [], path
    for c in commits:
        hit = c.changes.get(cur)
        if not hit or (hit[0] == "A" and not out and cur != path):
            continue
        status, after = hit
        out.append(Touch(c, cur, status, after))
        if status == "D":
            break
        cur = after
    return out


# ---------- the removing commit ----------

@dataclass
class Removal:
    touch: Touch
    before: FileState | None
    after: FileState | None
    flips: int             # present/absent changes over all touches (1 = clean removal)


def find_removing_commit(repo: str, ev: FileEvaluator, kind: str, a_state: FileState, touches: list[Touch]) -> Removal | None:
    """The last touch after which `kind` is absent while it was present before; None if present after the last touch."""
    states = [a_state] + [state_after_touch(repo, ev, t) for t in touches]
    present = [is_present(s, kind) for s in states]
    if present[-1]:
        return None
    last = max(i for i, p in enumerate(present) if p)
    flips = sum(1 for i in range(1, len(present)) if present[i] != present[i - 1])
    return Removal(touches[last], states[last], states[last + 1], flips)


def state_after_touch(repo: str, ev: FileEvaluator, t: Touch) -> FileState | None:
    return None if t.status == "D" else evaluate_file(ev, t.after, read_blob(repo, t.commit.sha, t.after))


def is_present(state: FileState | None, kind: str) -> bool:
    return state is not None and kind in state.kinds()


# ---------- classification ----------

@dataclass
class Receiver:
    path: str
    added: int
    before: FileState | None
    after: FileState | None

    def new_kinds(self) -> set[str]:
        return (self.after.kinds() if self.after else set()) - (self.before.kinds() if self.before else set())

    def gain(self, kind: str) -> int:
        a = metric_value(self.after.info if self.after else None, kind)
        b = metric_value(self.before.info if self.before else None, kind)
        return max(0, a - b)


def classify_removal(repo: str, ev: FileEvaluator, kind: str, rm: Removal) -> dict:
    """{label, reason, evidence: [{file, line, rev, why}]} for one removing commit."""
    if is_no_longer_production(rm):
        return label("measurement_effect", f"file moved to a path counted as {file_role(rm.touch.after)}, not production "
                                           "code: the detector stopped looking", [ev_line(rm.touch.after, 1, rm.touch.commit.sha,
                                                                                         f"role {file_role(rm.touch.after)}")])
    numstat = read_prod_numstat(repo, rm.touch.commit, lang_of(rm.touch.before))
    receivers = find_receivers(repo, ev, rm.touch, numstat)
    moved = find_smell_moved(kind, receivers, read_moved_line_counts(repo, rm.touch), rm.touch.commit.sha, rm.touch.before)
    if moved:
        return moved
    if rm.touch.status == "D":
        return label("file_deleted", "file deleted without rename, no other file became a finding",
                     [ev_line(rm.touch.before, 1, rm.touch.commit.parent, "file deleted in this commit")])
    cosmetic = find_cosmetic_signal(repo, kind, rm)
    if cosmetic:
        return cosmetic
    if is_code_deleted(numstat):
        return label("code_deleted", code_deleted_reason(kind, rm, numstat), [first_removed_hunk(repo, rm.touch)])
    return label("real_fix", real_fix_reason(kind, rm, receivers), [first_removed_hunk(repo, rm.touch)])


def is_no_longer_production(rm: Removal) -> bool:
    return rm.after is not None and rm.after.info is None and file_role(rm.touch.after) != "prod"


def label(name: str, reason: str, evidence: list[dict]) -> dict:
    return dict(label=name, reason=reason, evidence=[e for e in evidence if e])


def ev_line(path: str, line: int, rev: str, why: str) -> dict:
    return dict(file=path, line=int(line), rev=rev[:10], why=why)


def read_prod_numstat(repo: str, c: FirstParentCommit, lang: str | None) -> list[tuple[int, int, str]]:
    """(added, deleted, path after) of the production source files in `lang` the commit changed (a Java finding is
    compared with Java code only: frontend lines are not where server logic went)."""
    rows = []
    for line in git(repo, "-c", "core.quotePath=false", "diff", "--numstat", "-M", c.parent, c.sha).splitlines():
        added, deleted, path = line.split("\t", 2)
        path = rename_target(path)
        if added.isdigit() and deleted.isdigit() and lang_of(path) == lang and file_role(path) == "prod":
            rows.append((int(added), int(deleted), path))
    return rows


def find_receivers(repo: str, ev: FileEvaluator, t: Touch, numstat: list[tuple[int, int, str]]) -> list[Receiver]:
    """Other prod source files that gained lines in the removing commit, re-analysed before and after it."""
    rows = sorted(((a, p) for a, _d, p in numstat if a >= MIN_RECEIVER_ADDED and p not in (t.before, t.after)),
                  key=lambda r: (-r[0], r[1]))
    return [build_receiver(repo, ev, t.commit, path, added) for added, path in rows[:MAX_RECEIVERS]]


def rename_target(numstat_path: str) -> str:
    """'a/{x => y}/b' or 'x => y' -> the new path."""
    m = re.match(r"^(.*)\{(.*) => (.*)\}(.*)$", numstat_path)
    if m:
        return re.sub("//+", "/", m.group(1) + m.group(3) + m.group(4))
    return numstat_path.split(" => ", 1)[1] if " => " in numstat_path else numstat_path


def build_receiver(repo: str, ev: FileEvaluator, c: FirstParentCommit, path: str, added: int) -> Receiver:
    before_path = next((b for b, (s, a) in c.changes.items() if a == path and s == "R"), path)
    return Receiver(path, added, evaluate_file(ev, before_path, read_blob(repo, c.parent, before_path)),
                    evaluate_file(ev, path, read_blob(repo, c.sha, path)))


def is_same_file_name(a: str, b: str) -> bool:
    return a.rsplit("/", 1)[-1] == b.rsplit("/", 1)[-1]


def find_smell_moved(kind: str, receivers: list[Receiver], moved_lines: dict[str, int], sha: str,
                     moved_from: str = "") -> dict | None:
    """The first receiver that took code from the file (>= MIN_MOVED_LINES identical lines) and became a related finding."""
    for r in receivers:
        hit = sorted(r.new_kinds() & RELATED_KINDS[kind]) if moved_lines.get(r.path, 0) >= MIN_MOVED_LINES else []
        if hit:
            f = next(x for x in r.after.findings if x["kind"] == hit[0])
            e = f["evidence"][0]
            if is_same_file_name(r.path, f["key"]) and is_same_file_name(r.path, moved_from):
                return label("renamed", f"moved to {r.path} (git saw no rename; {moved_lines[r.path]} lines identical) and "
                                        f"still a {hit[0]} there", [ev_line(r.path, e["start"], sha, e["why"])])
            return label("smell_moved", f"{r.path.rsplit('/', 1)[-1]} became a {hit[0]} in the same commit "
                                        f"(+{r.added} lines, {moved_lines[r.path]} of them moved from this file; "
                                        f"{e['why']})", [ev_line(r.path, e["start"], sha, e["why"])])
    return None


def read_moved_line_counts(repo: str, t: Touch) -> dict[str, int]:
    """Per other file: how many of its added code lines are identical to lines the commit removed from the finding's file."""
    diff = read_commit_line_changes(repo, t.commit)
    removed = diff.get(t.before, ({}, set()))[1]
    return {p: len(added & removed) for p, (added, _r) in ((p, (a, r)) for p, (a, r) in diff.items())
            if p not in (t.before, t.after)}


def read_commit_line_changes(repo: str, c: FirstParentCommit) -> dict[str, tuple[set, set]]:
    """path -> (added code lines, removed code lines), stripped; imports, braces, comments and short lines left out.
    Added lines are keyed by the new path, removed lines by the old path."""
    out: dict[str, tuple[set, set]] = {}
    old = new = None
    text = git(repo, "-c", "core.quotePath=false", "diff", "-M", "--unified=0", "--no-color", c.parent, c.sha)
    for ln in text.split("\n"):
        if ln.startswith("--- "):
            old = ln[6:] if ln.startswith("--- a/") else None
        elif ln.startswith("+++ "):
            new = ln[6:] if ln.startswith("+++ b/") else None
        elif ln.startswith("+") and new and is_code_line(ln[1:]):
            out.setdefault(new, (set(), set()))[0].add(ln[1:].strip())
        elif ln.startswith("-") and old and is_code_line(ln[1:]):
            out.setdefault(old, (set(), set()))[1].add(ln[1:].strip())
    return out


def is_code_line(line: str) -> bool:
    s = line.strip()
    return len(s) >= MIN_CODE_LINE and not s.startswith(("import ", "package ", "//", "*", "/*", "@Override"))


def find_cosmetic_signal(repo: str, kind: str, rm: Removal) -> dict | None:
    sha = rm.touch.commit.sha
    lingering = find_lingering_type_use(kind, rm.before, rm.after)
    if lingering:
        name, line = lingering
        return label("cosmetic", f"import removed but {name} is still used", [ev_line(rm.touch.after, line, sha,
                                                                                         f"{name} still used")])
    swap = find_service_swapped_for_facade(kind, rm.before, rm.after)
    if swap:
        old, new, line = swap
        return label("cosmetic", f"service {old} replaced by {new}: same dependency, the detector counts only *Service",
                     [ev_line(rm.touch.after, line, sha, f"imports {new}")])
    web = find_remaining_web_type(kind, rm.before, rm.after)
    if web:
        name, line = web
        return label("cosmetic", f"still imports the web type {name}", [ev_line(rm.touch.after, line, sha, name)])
    sup = find_added_suppression(repo, rm.touch)
    if sup:
        return label("cosmetic", "@SuppressWarnings added in the removing commit", [ev_line(rm.touch.after, sup, sha,
                                                                                            "@SuppressWarnings added")])
    if kind == "god_class" and rm.after.info and rm.after.info.wmc >= GOD_CLASS_WMC:
        return label("cosmetic", f"still WMC {rm.after.info.wmc} >= {GOD_CLASS_WMC}; only fan-out fell "
                                 f"({rm.before.info.fan_out}->{rm.after.info.fan_out})",
                     [ev_line(rm.touch.after, 1, sha, f"WMC {rm.after.info.wmc}")])
    return None


IMPORT_LINE = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)(?:\.\*)?\s*;", re.M)
FQN_PREFIX = {"layer_leak": ("org.springframework.http.", "jakarta.servlet.", "javax.servlet.",
                             "org.springframework.web.bind.annotation."),
              "meddling_service": ("jakarta.persistence.", "javax.persistence.", "org.springframework.jdbc.",
                                   "org.hibernate.")}


def find_lingering_type_use(kind: str, before: FileState, after: FileState) -> tuple[str, int] | None:
    """(type name, line) of a type whose import the commit removed but whose name the new version still uses."""
    names = removed_import_names(kind, before, after)
    code = code_lines(after.text)
    for name in names:
        rx = re.compile(r"(?<![\w.])" + re.escape(name) + r"\b")
        for i, ln in code:
            if rx.search(ln):
                return name, i
    for prefix in FQN_PREFIX.get(kind, ()):
        for i, ln in enumerate(after.text.split("\n"), 1):
            if is_fqn_use(ln, prefix):
                return prefix + "*", i
    return None


def is_fqn_use(line: str, prefix: str) -> bool:
    """A fully qualified use in code, or a wildcard import of that package (both evade the import regex)."""
    s = line.lstrip()
    if s.startswith(("//", "*", "/*")) or prefix not in s:
        return False
    return not s.startswith("import ") or bool(re.match(r"import\s+" + re.escape(prefix) + r"(?:\w+\.)*\*\s*;", s))


WEB_IMPORT = re.compile(r"^import\s+(org\.springframework\.http\.\w+|org\.springframework\.web\.(?:bind|client)\.\S+|"
                        r"jakarta\.servlet\.\S+|javax\.servlet\.\S+)\s*;", re.M)


def find_service_swapped_for_facade(kind: str, before: FileState, after: FileState) -> tuple[str, str, int] | None:
    """(removed service, new facade type, its import line) when a controller swapped a *Service for an *Api-like type."""
    if kind != "promiscuous_controller" or before.info is None or after.info is None:
        return None
    removed = sorted(set(before.info.services) - set(after.info.services))
    old_imports = {raw for raw, _ in import_rows(before.text)}
    added = [(raw, ln) for raw, ln in import_rows(after.text) if raw not in old_imports]
    for svc in removed:
        name = svc.rsplit(".", 1)[-1]
        for raw, ln in added:
            if is_same_role_renamed(name, raw.rsplit(".", 1)[-1]):
                return name, raw.rsplit(".", 1)[-1], ln
    return None


def is_same_role_renamed(service: str, new: str) -> bool:
    """ExamAccessService -> ExamAccessApi, FilePathService -> FilePathConverter: same stem, no longer named *Service."""
    stem = service[: -len("Service")] if service.endswith("Service") else service
    return len(stem) >= 4 and new.startswith(stem) and not new.endswith("Service")


def import_rows(text: str) -> list[tuple[str, int]]:
    return [(m.group(1), text.count("\n", 0, m.start()) + 1) for m in IMPORT_LINE.finditer(text)]


def find_remaining_web_type(kind: str, before: FileState, after: FileState) -> tuple[str, int] | None:
    """(type, line) of a web import that shows the HTTP concern stayed: one from the same package as a flagged import
    the commit removed (HttpHeaders gone, MediaType still there), or an HTTP client the commit itself added
    (RestTemplate -> RestClient migration). A pre-existing HTTP client alone does not count."""
    if kind != "layer_leak" or after is None:
        return None
    old = {m.group(1) for m in WEB_IMPORT.finditer(before.text)}
    removed_families = {web_family(n) for n in old - {m.group(1) for m in WEB_IMPORT.finditer(after.text)}}
    for m in WEB_IMPORT.finditer(after.text):
        name = m.group(1)
        if web_family(name) in removed_families or (web_family(name) == "web.client" and name not in old):
            return name.rsplit(".", 1)[-1], after.text.count("\n", 0, m.start()) + 1
    return None


def web_family(name: str) -> str:
    for fam in ("http", "web.bind", "web.client", "servlet"):
        if f".{fam}." in name:
            return fam
    return name


def removed_import_names(kind: str, before: FileState, after: FileState) -> list[str]:
    """Simple names of the imports that made the finding and that are gone in the new version."""
    if before.info is None:
        return []
    if kind in ("layer_leak", "meddling_service"):
        rx = HTTP_TYPES if kind == "layer_leak" else PERSISTENCE_API
        old = {imported_name(before.text, m.start()) for m in rx.finditer(before.text)}
        new = {imported_name(after.text, m.start()) for m in rx.finditer(after.text)}
    elif kind == "fat_repository":
        old, new = set(before.info.entities), set(after.info.entities if after.info else [])
    elif kind == "promiscuous_controller":
        old, new = set(before.info.services), set(after.info.services if after.info else [])
    else:
        return []
    return sorted({n.rsplit(".", 1)[-1] for n in old - new if n and n[-1] != "*"})


def imported_name(text: str, start: int) -> str:
    """Imported name of the import line starting at `start` ('' for a wildcard; the regex match ends early)."""
    end = text.find("\n", start)
    m = IMPORT_LINE.match(text[start: end if end >= 0 else len(text)])
    return "" if not m or m.group(0).rstrip(" ;").endswith("*") else m.group(1)


def code_lines(text: str) -> list[tuple[int, str]]:
    """(line number, line) of the lines that are neither imports, package, nor comments."""
    out = []
    for i, ln in enumerate(text.split("\n"), 1):
        s = ln.lstrip()
        if not s or s.startswith(("import ", "package ", "//", "*", "/*")):
            continue
        out.append((i, ln))
    return out


def find_added_suppression(repo: str, t: Touch) -> int | None:
    """New-file line of the first @SuppressWarnings the removing commit added to the file."""
    for new_line, text in added_lines(repo, t):
        if "@SuppressWarnings" in text:
            return new_line
    return None


def added_lines(repo: str, t: Touch) -> list[tuple[int, str]]:
    out, line = [], 0
    for ln in file_diff(repo, t).split("\n"):
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)", ln)
        if m:
            line = int(m.group(1))
        elif ln.startswith("+") and not ln.startswith("+++"):
            out.append((line, ln[1:]))
            line += 1
    return out


def file_diff(repo: str, t: Touch) -> str:
    c = t.commit
    paths = [t.before] if t.after == t.before else [t.before, t.after]
    return git(repo, "-c", "core.quotePath=false", "diff", "-M", "--unified=0", c.parent, c.sha, "--", *paths)


def first_removed_hunk(repo: str, t: Touch) -> dict | None:
    """The first hunk that removed lines from the file (old-file line at the parent)."""
    for ln in file_diff(repo, t).split("\n"):
        m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+\d+", ln)
        if m and m.group(2) != "0":
            return ev_line(t.before, int(m.group(1)), t.commit.parent, "first removed hunk (before the commit)")
    return None


def is_code_deleted(numstat: list[tuple[int, int, str]]) -> bool:
    """The commit mostly deletes production code: it adds less than COUNTERPART_SHARE of what it deletes."""
    added, deleted = sum(r[0] for r in numstat), sum(r[1] for r in numstat)
    return deleted > 0 and added < COUNTERPART_SHARE * deleted


def code_deleted_reason(kind: str, rm: Removal, numstat: list[tuple[int, int, str]]) -> str:
    return (f"{describe_metric_change(kind, rm)}; the commit deletes {sum(r[1] for r in numstat)} "
            f"production lines and adds only {sum(r[0] for r in numstat)}")


def real_fix_reason(kind: str, rm: Removal, receivers: list[Receiver]) -> str:
    went = [r.path.rsplit("/", 1)[-1] for r in receivers if r.gain(kind) > 0][:3]
    tail = f"; moved into {', '.join(went)} (none became a finding)" if went else ""
    return describe_metric_change(kind, rm) + tail


def describe_metric_change(kind: str, rm: Removal) -> str:
    """'routes 5->5, services 5->3' (the facts the detector reads, before -> after the commit)."""
    b, a = metric_facts(rm.before, kind) or {}, metric_facts(rm.after, kind) or {}
    return ", ".join(f"{f} {b.get(f)}->{a.get(f)}" for f in METRIC_FIELDS[kind])


# ---------- the audit ----------

def audit_vanished(repo: str, ev: FileEvaluator, commits: list[FirstParentCommit], gone: list[dict],
                   b_keys: set[tuple[str, str]], a_blobs: dict) -> list[dict]:
    """One case per vanished file-level finding of A."""
    return [audit_one_finding(repo, ev, commits, f, b_keys, a_blobs) for f in gone]


def audit_one_finding(repo: str, ev: FileEvaluator, commits: list[FirstParentCommit], f: dict,
                      b_keys: set[tuple[str, str]], a_blobs: dict) -> dict:
    kind, path = f["kind"], f["key"]
    touches = trace_file(commits, path)
    path_at_b = touches[-1].after if touches and touches[-1].status != "D" else (None if touches else path)
    base = build_case_base(f, path_at_b)
    if path_at_b and path_at_b != path and (kind, path_at_b) in b_keys:
        return {**base, **label("renamed", f"finding persists at B under {path_at_b}", [ev_line(path_at_b, 1, "B", "renamed")])}
    if not touches:
        return {**base, **label("measurement_effect", "file unchanged A..B; only other files changed (fan-out, roles)",
                                [ev_line(path, f["evidence"][0]["start"], "A", f["evidence"][0]["why"])])}
    a_state = evaluate_file(ev, path, a_blobs.get(path))
    if not is_present(a_state, kind):
        return {**base, **label("unresolved", "one-file re-analysis does not see the finding at A", [])}
    rm = find_removing_commit(repo, ev, kind, a_state, touches)
    if rm is None:
        return {**base, **label("unresolved", "one-file re-analysis still sees the finding at B", [])}
    return {**base, **describe_removal(kind, rm), **classify_removal(repo, ev, kind, rm)}


def build_case_base(f: dict, path_at_b: str | None) -> dict:
    e = f["evidence"][0]
    return dict(kind=f["kind"], file_at_a=f["key"], file_at_b=path_at_b, finding_at_a=dict(
        title=f["title"], why=e["why"], file=e["file"], line=e["start"]), metric=METRIC.get(f["kind"]))


def describe_removal(kind: str, rm: Removal) -> dict:
    c = rm.touch.commit
    cls = classify_commit(f"{c.author} <{c.email}>", c.body)
    return dict(commit=dict(sha=c.sha, short=c.sha[:10], pr=parse_pr_number(c.subject), date=c.date[:10],
                            subject=c.subject[:160], ai_class=cls, is_ai=cls in AI_MARKED_CLASSES),
                status=rm.touch.status, metric_before=metric_facts(rm.before, kind),
                metric_after=metric_facts(rm.after, kind), flips=rm.flips)


def audit_history_findings(gone_history: list[dict]) -> list[dict]:
    """History-based findings that vanished: never a fix (the co-change window moved)."""
    return [{**build_case_base(f, None), **label("measurement_effect", "co-change finding: the history window moved "
                                                 "(12 months before A vs A..B), not necessarily the code",
                                                 [ev_line(f["evidence"][0]["file"], f["evidence"][0]["start"], "A",
                                                          f["evidence"][0]["why"])])} for f in gone_history]


def summarize_cases(cases: list[dict], commits: list[FirstParentCommit]) -> dict:
    by_label = {lb: sum(1 for c in cases if c["label"] == lb) for lb in (*LABELS, "renamed")}
    return dict(by_label=by_label, by_kind=count_labels_by_kind(cases), ai=ai_shares(cases, commits))


def count_labels_by_kind(cases: list[dict]) -> dict:
    out: dict = {}
    for c in cases:
        out.setdefault(c["kind"], {}).setdefault(c["label"], 0)
        out[c["kind"]][c["label"]] += 1
    return out


def ai_shares(cases: list[dict], commits: list[FirstParentCommit]) -> dict:
    """AI-marked share of the removing commits per label vs the base rate of all first-parent commits A..B."""
    base = [classify_commit(f"{c.author} <{c.email}>", c.body) in AI_MARKED_CLASSES for c in commits]
    out = dict(base_rate=dict(ai=sum(base), of=len(base)))
    for lb in ("real_fix", "cosmetic", "smell_moved", "code_deleted", "file_deleted"):
        with_commit = [c for c in cases if c["label"] == lb and c.get("commit")]
        out[lb] = dict(ai=sum(1 for c in with_commit if c["commit"]["is_ai"]), of=len(with_commit))
    return out


def split_vanished(findings_a: list[dict], findings_b: list[dict], kinds: tuple[str, ...]) -> list[dict]:
    """Findings of A (of these kinds) whose (kind, key) is absent at B."""
    keys_b = {(f["kind"], f["key"]) for f in findings_b}
    return [f for f in findings_a if f["kind"] in kinds and (f["kind"], f["key"]) not in keys_b]


def build_audit(repo: str, sa, sb, bars: dict, design_a: list[dict], design_b: list[dict],
                history_a: list[dict], history_b: list[dict]) -> dict:
    """The whole Fix Audit of A -> B (no I/O beyond git objects)."""
    configs = {**read_configs(repo, sa.sha), **read_configs(repo, sb.sha)}
    ev = build_file_evaluator(sa, sb, bars, read_tsconfig(repo, sb.sha) or read_tsconfig(repo, sa.sha), configs)
    commits = read_first_parent_commits(repo, sa.sha, sb.sha)
    gone = split_vanished(design_a, design_b, FILE_LEVEL_KINDS)
    cases = audit_vanished(repo, ev, commits, gone, {(f["kind"], f["key"]) for f in design_b}, sa.blobs) \
        + audit_history_findings(split_vanished(history_a, history_b, HISTORY_KINDS))
    return dict(counts=count_findings(design_a, history_a, cases), summary=summarize_cases(cases, commits),
                consistency_at_a=measure_consistency_at_a(ev, design_a, sa.blobs),
                first_parent_commits=len(commits), cases=sort_cases(cases))


def count_findings(design_a: list[dict], history_a: list[dict], cases: list[dict]) -> dict:
    vanished = [c for c in cases if c["label"] != "renamed"]
    return dict(file_level_at_a=len(design_a), history_based_at_a=len(history_a),
                file_level_vanished=sum(1 for c in vanished if c["kind"] in FILE_LEVEL_KINDS),
                history_based_vanished=sum(1 for c in vanished if c["kind"] in HISTORY_KINDS),
                renamed_persisting=sum(1 for c in cases if c["label"] == "renamed"))


def measure_consistency_at_a(ev: FileEvaluator, design_a: list[dict], a_blobs: dict) -> dict:
    """How many A findings the one-file re-analysis reproduces (the approximation's own check)."""
    same = sum(1 for f in design_a if is_present(evaluate_file(ev, f["key"], a_blobs.get(f["key"])), f["kind"]))
    return dict(reproduced=same, of=len(design_a))


LABEL_ORDER = {lb: i for i, lb in enumerate(("real_fix", "cosmetic", "smell_moved", "code_deleted", "file_deleted",
                                             "unresolved", "measurement_effect", "renamed"))}


def sort_cases(cases: list[dict]) -> list[dict]:
    return sorted(cases, key=lambda c: (LABEL_ORDER.get(c["label"], 99), c["kind"], c["file_at_a"]))
