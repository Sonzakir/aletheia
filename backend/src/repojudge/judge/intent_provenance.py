"""Said vs. Did, step 1: which commit (and PR) gave birth to each new module dependency? (deterministic, git only)

Method (spec "Provenance algorithm"): keep a running import-line count per module pair over the first-parent history
from A to B, starting from the counts at A and applying each commit's import-line delta. A pair's **birth** is the
LAST commit where its count went from 0 to > 0, so it is the commit after which the pair exists and stays until B.
The naive "PR of the oldest surviving import line" was wrong for 40% of Artemis pairs (the pair existed before).

* Count = import lines in production files of module X whose target lies in module Y (Java FQN under the repo's
  package root, TS relative / tsconfig-alias paths, dynamic `import()`), modules as declared (DEC-001).
* The replay keeps every file's import lines (test and aux files too, so a file renamed from there into production
  carries its lines). Renames carry them to the new path (a pure rename has no +/- lines but can move lines into
  another module); relative TS imports are re-resolved from the new place.
* Per import line, never per commit: within one file, an import removed and added again (reorder, reformat) is no
  change. A net-added line is MOVED when that exact import (same target) left another file in the same commit
  ("move"), or when the same class / file name left with a different target ("retarget": the class moved; generic
  names such as index, utils, types, api, model never count); a renamed file carries its lines ("rename", also from a
  test folder into production). Every other net-added line is NEW.
* RELOCATED: every import line of the birth commit for that pair was moved (rule move / retarget / rename), or the pair
  is inherited from the module it was extracted from ("extraction"). A birth with any new line is BORN.
* Self-check: the counts at the end of the replay must equal the counts read at B for >= 99% of pairs; the share
  and the first mismatches are reported, never hidden.
"""
from __future__ import annotations

import posixpath
import re
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from repojudge.analysis.analyze import role as file_role
from repojudge.core.resolve import Resolver
from repojudge.judge.origin import pr_of_subject
from repojudge.judge.snapshots import java_root, ts_module_match

REPLAY_OK = 0.99
MAX_EXPANDED = 5
MAX_MISMATCHES = 20
SOURCE_GLOBS = ("*.java", "*.ts", "*.tsx")
EXCLUDE_GLOBS = (":(exclude,glob)**/src/test/**", ":(exclude,glob)**/*.spec.ts")
EXCLUDED_PATH = re.compile(r"(^|/)src/test/|\.spec\.ts$")
MOVE_RULES = ("move", "retarget", "rename")
BORN_BY_RULE = {"move": "moved code", "retarget": "moved class (import retargeted)", "rename": "renamed file",
                "extraction": "module extraction"}
GENERIC_TOKENS = {"index", "util", "utils", "types", "type", "api", "model", "models", "constants", "constant", "helpers",
                  "helper", "shared", "common", "config", "service", "services", "module", "routes", "public-api",
                  "public_api", "interfaces", "interface", "enums", "dto", "dtos", "entities", "entity", "main", "core", "base"}
MERGE_PR = re.compile(r"^Merge pull request #(\d+)\b")
JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+?)(?:\.\*)?\s*;")
TS_FROM = re.compile(r"""\bfrom\s+['"]([^'"]+)['"]""")
TS_BARE = re.compile(r"""^\s*import\s+['"]([^'"]+)['"]""")
TS_DYNAMIC = re.compile(r"""\b(?:import|require)\(\s*['"]([^'"]+)['"]\s*\)""")
TS_STATEMENT = re.compile(r"^\s*(?:import|export)\b|^[\w\s,${}*]*\}\s*from\b")
COMMENT = re.compile(r"^\s*(//|/\*|\*)")
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)")


# ---------------------------------------------------------------- import lines and modules

def import_specs_of_line(path: str, line: str) -> list[str]:
    """The import targets written on one source line (Java FQN or TS module specifier); [] for any other line."""
    if COMMENT.match(line):
        return []
    if path.endswith(".java"):
        m = JAVA_IMPORT.match(line)
        return [m.group(1)] if m else []
    specs = [m.group(1) for m in TS_DYNAMIC.finditer(line)]
    if TS_STATEMENT.match(line):
        m = TS_FROM.search(line) or TS_BARE.match(line)
        if m:
            specs.append(m.group(1))
    return specs


def is_tracked_source(path: str | None) -> bool:
    return bool(path) and path.endswith((".java", ".ts", ".tsx")) and not path.endswith(".d.ts") \
        and file_role(path) == "prod"


def is_replayed_source(path: str | None) -> bool:
    """Every source file the history read sees (production, test and aux files outside src/test and *.spec.ts)."""
    return bool(path) and path.endswith((".java", ".ts", ".tsx")) and not EXCLUDED_PATH.search(path)


def import_key(path: str, spec: str) -> str:
    """The import's target as one string: Java FQN or TS specifier; a relative TS specifier is resolved from its file."""
    return posixpath.normpath(posixpath.join(posixpath.dirname(path), spec)) if spec.startswith(".") else spec


def class_token(key: str) -> str | None:
    """The class / file name an import names (`...course.domain.Course` -> Course, `app/core/user.service` ->
    user.service); None for generic names and wildcard imports, which never make a move."""
    if "/" in key or not re.search(r"\.[A-Z]", key):
        name = key.rstrip("/").rsplit("/", 1)[-1]
    else:
        name = key[re.search(r"\.[A-Z]", key).start() + 1:]
    return None if len(name) < 4 or name.lower() in GENERIC_TOKENS else name


@dataclass
class ModuleMapper:
    """path -> declared module and (importing path, import spec) -> target module, as a pure function of the path,
    so counts at A, at B and in the replay share one definition."""
    declared: dict[str, str]                         # path -> module, B wins over A
    modules: set[str]
    java_root_pkg: str
    ts_paths: list[tuple[str, list[str]]] = field(default_factory=list)
    ts_base: str | None = None
    dir_module: dict[str, str] = field(default_factory=dict)
    target_cache: dict = field(default_factory=dict)

    def module_of(self, path: str) -> str | None:
        if path in self.declared:
            return self.declared[path]
        return self.module_by_path_rule(path) or self.module_by_nearest_dir(path)

    def module_by_path_rule(self, path: str) -> str | None:
        if path.endswith(".java"):
            return self.java_module_by_path(path)
        hit = ts_module_match(path)
        return hit[0] if hit and hit[0] in self.modules else None

    def java_module_by_path(self, path: str) -> str | None:
        if not self.java_root_pkg:
            return None
        root = "/" + self.java_root_pkg.replace(".", "/") + "/"
        i = ("/" + path).find(root)
        rest = ("/" + path)[i + len(root):] if i >= 0 else ""
        module = "server/" + rest.split("/", 1)[0] if "/" in rest else None
        return module if module in self.modules else None

    def module_by_nearest_dir(self, path: str) -> str | None:
        d = posixpath.dirname(path)
        while d and d != ".":
            if d in self.dir_module:
                return self.dir_module[d]
            d = posixpath.dirname(d)
        return None

    def target_module(self, src_path: str, spec: str) -> str | None:
        key = (posixpath.dirname(src_path), spec) if spec.startswith(".") else (src_path.endswith(".java"), spec)
        if key not in self.target_cache:
            self.target_cache[key] = self.compute_target_module(src_path, spec)
        return self.target_cache[key]

    def compute_target_module(self, src_path: str, spec: str) -> str | None:
        if src_path.endswith(".java"):
            if not self.java_root_pkg or not spec.startswith(self.java_root_pkg + "."):
                return None
            module = "server/" + spec[len(self.java_root_pkg) + 1:].split(".", 1)[0]
            return module if module in self.modules else None
        for candidate in self.ts_candidate_paths(src_path, spec):
            module = self.module_of_target_path(candidate)
            if module:
                return module
        return None

    def ts_candidate_paths(self, src_path: str, spec: str) -> list[str]:
        if spec.startswith("."):
            return [posixpath.normpath(posixpath.join(posixpath.dirname(src_path), spec))]
        root = self.ts_base or "."
        out = []
        for pattern, targets in self.ts_paths:
            if pattern.endswith("*") and spec.startswith(pattern[:-1]):
                out += [posixpath.normpath(posixpath.join(root, t.replace("*", spec[len(pattern) - 1:]))) for t in targets]
            elif spec == pattern:
                out += [posixpath.normpath(posixpath.join(root, t)) for t in targets]
        if self.ts_base:
            out.append(posixpath.normpath(posixpath.join(self.ts_base, spec)))
        return out

    def module_of_target_path(self, candidate: str) -> str | None:
        if candidate.startswith(".."):
            return None
        hit = ts_module_match(candidate.rstrip("/") + "/index.ts")
        if hit and hit[0] in self.modules:
            return hit[0]
        for p in (candidate, candidate + ".ts", candidate + ".tsx", candidate + "/index.ts"):
            if p in self.declared:
                return self.declared[p]
        return self.module_by_nearest_dir(candidate + "/x")

    def pairs_of_imports(self, path: str | None, specs: Counter) -> Counter:
        """(module of path, target module) -> import lines, for one production file's import specs."""
        out = Counter()
        if not specs or not is_tracked_source(path):
            return out
        src = self.module_of(path)
        if src is None:
            return out
        for spec, n in specs.items():
            dst = self.target_module(path, spec)
            if dst and dst != src and n > 0:
                out[(src, dst)] += n
        return out

    def all_module_roots(self) -> dict[str, list[str]]:
        """module -> its folder prefixes, in one pass over the declared files."""
        roots: dict[str, set] = defaultdict(set)
        for p, m in self.declared.items():
            if is_tracked_source(p):
                roots[m].add(self.root_of(p, m))
        return {m: compress_roots(r) for m, r in sorted(roots.items())}


    def root_of(self, path: str, module: str) -> str:
        if path.endswith(".java") and self.java_root_pkg:
            root = self.java_root_pkg.replace(".", "/") + "/" + module.split("/", 1)[-1] + "/"
            i = path.find(root)
            if i >= 0:
                return path[:i + len(root)]
        hit = ts_module_match(path)
        if hit and hit[0] == module:
            return path[:hit[1]]
        return posixpath.dirname(path) + "/"


def compress_roots(roots) -> list[str]:
    out: list[str] = []
    for r in sorted(roots, key=lambda x: (len(x), x)):
        if not any(r.startswith(o) for o in out):
            out.append(r)
    return out


def build_module_mapper(sa, sb, tsconfig_text: str | None = None) -> ModuleMapper:
    declared = dict(sa.declared, **sb.declared)
    dir_module: dict[str, str] = {}
    for path, module in sorted(declared.items()):
        dir_module.setdefault(posixpath.dirname(path), module)
    res = Resolver({}, tsconfig_text)
    return ModuleMapper(declared, set(declared.values()), java_root(sb.files) or java_root(sa.files), res.ts_paths,
                        res.ts_base, dir_module)


def specs_of_text(path: str, text: str) -> Counter:
    c = Counter()
    for line in text.splitlines():
        c.update(import_specs_of_line(path, line))
    return c


def import_state_of_snapshot(snap, keep=is_tracked_source) -> dict[str, Counter]:
    """path -> Counter(import spec -> lines) for the files `keep` accepts (default: tracked production files)."""
    return {p: specs_of_text(p, b.decode("utf-8", "replace")) for p, b in sorted(snap.blobs.items()) if keep(p)}


def pair_counts_of_state(state: dict[str, Counter], mapper: ModuleMapper) -> Counter:
    total = Counter()
    for path, specs in state.items():
        total.update(mapper.pairs_of_imports(path, specs))
    return total


# ---------------------------------------------------------------- reading the first-parent history

@dataclass
class FileDiff:
    old: str | None
    new: str | None
    removed: list[str] = field(default_factory=list)
    added: list[tuple[str, int]] = field(default_factory=list)   # (spec, line number after the commit)
    renamed_from: str | None = None     # an added file that git renamed from a path the history read excludes (src/test)


@dataclass
class CommitDiff:
    sha: str
    parent: str
    date: str
    subject: str
    pr: int | None
    files: list[FileDiff] = field(default_factory=list)


def pr_of_commit(subject: str) -> int | None:
    """Squash title "(#123)" (the same rule as origin.py) or a merge commit "Merge pull request #123"."""
    m = MERGE_PR.match(subject or "")
    return int(m.group(1)) if m else pr_of_subject(subject)


def read_first_parent_diffs(repo: str, a: str, b: str) -> list[CommitDiff]:
    """One `git log --first-parent -p -U0` pass, oldest first; merge commits are diffed against their first parent.
    A second, name-only pass finds files renamed from an excluded path (src/test) into production."""
    out = subprocess.run(["git", "-C", repo, "-c", "diff.renameLimit=0", "log", "--reverse", "--first-parent",
                          "--diff-merges=first-parent", "-M", "-p", "--unified=0", "--no-color", "--no-ext-diff",
                          "--format=##C##%H|%P|%cI|%s", f"{a}..{b}", "--", *SOURCE_GLOBS, *EXCLUDE_GLOBS],
                         check=True, capture_output=True, encoding="utf-8", errors="replace").stdout
    commits = parse_first_parent_diffs(out)
    mark_renames_from_excluded_paths(commits, read_renames_from_excluded_paths(repo, a, b))
    return commits


def read_renames_from_excluded_paths(repo: str, a: str, b: str) -> dict[str, dict[str, str]]:
    """sha -> {new path: old path} for first-parent renames from src/test (or *.spec.ts) into a production file."""
    out = subprocess.run(["git", "-C", repo, "-c", "diff.renameLimit=0", "log", "--first-parent", "--diff-merges=first-parent",
                          "-M", "--diff-filter=R", "--name-status", "--no-color", "--format=##C##%H", f"{a}..{b}", "--",
                          *SOURCE_GLOBS], check=True, capture_output=True, encoding="utf-8", errors="replace").stdout
    renames: dict[str, dict[str, str]] = defaultdict(dict)
    sha = ""
    for line in out.splitlines():
        parts = line.split("\t")
        if line.startswith("##C##"):
            sha = line[5:].strip()
        elif len(parts) == 3 and parts[0].startswith("R"):
            old, new = _unquote(parts[1]), _unquote(parts[2])
            if EXCLUDED_PATH.search(old) and is_tracked_source(new):
                renames[sha][new] = old
    return renames


def mark_renames_from_excluded_paths(commits: list[CommitDiff], renames: dict[str, dict[str, str]]) -> None:
    for c in commits:
        for fd in c.files:
            if fd.old is None and fd.new in renames.get(c.sha, {}):
                fd.renamed_from = renames[c.sha][fd.new]


def _unquote(path: str) -> str:
    return path[1:-1] if len(path) >= 2 and path[0] == path[-1] == '"' else path


def parse_first_parent_diffs(log_text: str) -> list[CommitDiff]:
    commits: list[CommitDiff] = []
    cur: CommitDiff | None = None
    fd: FileDiff | None = None
    in_header, new_line = False, 0
    for line in log_text.splitlines():
        if line.startswith("##C##"):
            sha, parents, date, subject = (line[5:].split("|", 3) + ["", "", ""])[:4]
            cur = CommitDiff(sha, (parents.split() or [""])[0], date, subject, pr_of_commit(subject))
            commits.append(cur)
            fd = None
        elif cur is None:
            continue
        elif line.startswith("diff --git "):
            fd, in_header = start_file_diff(line), True
            cur.files.append(fd)
        elif fd is None:
            continue
        elif in_header:
            in_header = read_header_line(fd, line)
            if not in_header:
                new_line = _hunk_start(line)
        elif line.startswith("@@"):
            new_line = _hunk_start(line)
        elif line[:1] == "-":
            fd.removed += import_specs_of_line(fd.old or fd.new or "", line[1:])
        elif line[:1] == "+":
            fd.added += [(s, new_line) for s in import_specs_of_line(fd.new or fd.old or "", line[1:])]
            new_line += 1
    return commits


def start_file_diff(line: str) -> FileDiff:
    """`diff --git a/X b/X` names the file of a plain modification (renames and adds/deletes are in the header)."""
    m = re.match(r'^diff --git "?a/(.+?)"? "?b/(.+?)"?$', line)
    same = m.group(1) if m and m.group(1) == m.group(2) else None
    return FileDiff(same, same)


def read_header_line(fd: FileDiff, line: str) -> bool:
    """Updates fd from one diff header line; False once the first hunk starts."""
    if line.startswith("rename from "):
        fd.old = _unquote(line[12:])
    elif line.startswith("rename to "):
        fd.new = _unquote(line[10:])
    elif line.startswith("new file mode"):
        fd.old = None
    elif line.startswith("deleted file mode"):
        fd.new = None
    elif line.startswith("--- "):
        fd.old = None if line[4:] == "/dev/null" else _unquote(line[4:]).removeprefix("a/")
    elif line.startswith("+++ "):
        fd.new = None if line[4:] == "/dev/null" else _unquote(line[4:]).removeprefix("b/")
    elif line.startswith("@@"):
        return False
    return True


def _hunk_start(line: str) -> int:
    m = HUNK.match(line)
    return int(m.group(1)) if m else 0


# ---------------------------------------------------------------- replay

@dataclass
class PairStep:
    """What one commit did to one module pair."""
    net: int = 0
    new: int = 0            # import lines written anew
    moved_by: Counter = field(default_factory=Counter)   # rule (move | retarget | rename) -> import lines moved in
    first_new: tuple[str, int] | None = None     # (file, line) at the commit
    first_moved: tuple[str, int] | None = None

    @property
    def moved(self) -> int:
        return sum(self.moved_by.values())

    def where(self) -> tuple[str, int] | None:
        return self.first_new or self.first_moved


@dataclass
class LeftImports:
    """The import lines that LEFT a file in one commit (net per file and target), to be matched by moved lines."""
    by_key: Counter = field(default_factory=Counter)
    keys_by_token: dict = field(default_factory=dict)

    def take_same_import(self, key: str) -> bool:
        if self.by_key[key] <= 0:
            return False
        self.by_key[key] -= 1
        return True

    def take_same_class_elsewhere(self, key: str) -> bool:
        """The same class / file name left with a different target: the class moved, this import followed it."""
        for other in self.keys_by_token.get(class_token(key), ()):
            if other != key and self.by_key[other] > 0:
                self.by_key[other] -= 1
                return True
        return False


def replay_commit(commit: CommitDiff, state: dict[str, Counter], mapper: ModuleMapper) -> dict[tuple, PairStep]:
    """Apply one commit to the per-file import state; return its effect per module pair."""
    left = collect_imports_that_left_files(commit)
    steps: dict[tuple, PairStep] = defaultdict(PairStep)
    for fd in commit.files:
        before = mapper.pairs_of_imports(fd.old, state.get(fd.old, Counter())) if fd.old else Counter()
        specs = state.pop(fd.old, Counter()) if fd.old else Counter()
        carried = mapper.pairs_of_imports(fd.new, specs) if fd.new else Counter()
        apply_line_changes(specs, fd)
        if fd.new and is_replayed_source(fd.new):
            state[fd.new] = specs
        after = mapper.pairs_of_imports(fd.new, specs) if fd.new else Counter()
        record_net_and_carried_lines(steps, fd, before, carried, after)
        record_added_lines(steps, fd, left, mapper)
    return {p: s for p, s in steps.items() if s.net or s.moved or s.new}


def net_added_lines(fd: FileDiff) -> list[tuple[str, int]]:
    """Added (spec, line) minus the lines of the same spec removed from the same file (a reorder is no change)."""
    budget = Counter(fd.removed)
    out = []
    for spec, line in fd.added:
        if budget[spec] > 0:
            budget[spec] -= 1
        else:
            out.append((spec, line))
    return out


def net_removed_specs(fd: FileDiff) -> Counter:
    return Counter(fd.removed) - Counter(spec for spec, _ in fd.added)


def collect_imports_that_left_files(commit: CommitDiff) -> LeftImports:
    left = LeftImports()
    for fd in commit.files:
        path = fd.old or fd.new or ""
        for spec, n in net_removed_specs(fd).items():
            left.by_key[import_key(path, spec)] += n
    tokens: dict[str, list[str]] = defaultdict(list)
    for key in sorted(left.by_key):
        if class_token(key):
            tokens[class_token(key)].append(key)
    left.keys_by_token = dict(tokens)
    return left


def apply_line_changes(specs: Counter, fd: FileDiff) -> None:
    for spec in fd.removed:
        if specs.get(spec, 0) > 0:
            specs[spec] -= 1
    for spec, _ in fd.added:
        specs[spec] += 1
    for spec in [s for s, n in specs.items() if n <= 0]:
        del specs[spec]


def record_net_and_carried_lines(steps: dict, fd: FileDiff, before: Counter, carried: Counter, after: Counter) -> None:
    for pair in set(before) | set(after):
        steps[pair].net += after[pair] - before[pair]
    for pair in carried:
        if carried[pair] > before[pair]:
            steps[pair].moved_by["rename"] += carried[pair] - before[pair]
            steps[pair].first_moved = steps[pair].first_moved or (fd.new, 0)


def record_added_lines(steps: dict, fd: FileDiff, left: LeftImports, mapper: ModuleMapper) -> None:
    """Net-added import lines per pair, one rule per line: rename (file renamed from src/test), move (the same import
    left another file), retarget (the same class left with another target), else new."""
    if not is_tracked_source(fd.new):
        return
    src = mapper.module_of(fd.new)
    for spec, line in net_added_lines(fd):
        dst = mapper.target_module(fd.new, spec)
        if src is None or dst is None or dst == src:
            continue
        rule = rule_of_added_line(fd, import_key(fd.new, spec), left)
        st = steps[(src, dst)]
        if rule:
            st.moved_by[rule] += 1
            st.first_moved = st.first_moved or (fd.new, line)
        else:
            st.new += 1
            st.first_new = st.first_new or (fd.new, line)


def rule_of_added_line(fd: FileDiff, key: str, left: LeftImports) -> str | None:
    if fd.renamed_from:
        return "rename"
    if left.take_same_import(key):
        return "move"
    if left.take_same_class_elsewhere(key):
        return "retarget"
    return None


def commit_fact(c: CommitDiff) -> dict:
    return dict(sha=c.sha, short=c.sha[:8], parent=c.parent, date=c.date[:10], pr=c.pr, title=c.subject[:140])


def replay_history(commits: list[CommitDiff], state: dict[str, Counter], mapper: ModuleMapper) -> tuple[Counter, dict, dict]:
    """Running pair counts over the commits. Returns final counts, birth per pair (last 0 -> >0), and every
    positive step per pair in order (for "expanded by")."""
    counts = pair_counts_of_state(state, mapper)
    births: dict[tuple, dict] = {}
    growth: dict[tuple, list[dict]] = defaultdict(list)
    for c in commits:
        for pair, st in sorted(replay_commit(c, state, mapper).items()):
            was = counts[pair]
            counts[pair] = was + st.net
            if st.net > 0:
                where = st.where()
                fact = dict(commit_fact(c), lines=st.net, moved=st.moved, new=st.new, moved_by=dict(sorted(st.moved_by.items())),
                            file=where[0] if where else None, line=where[1] if where and where[1] else None)
                growth[pair].append(fact)
                if was <= 0 < counts[pair]:
                    births[pair] = fact
    return +counts, births, growth


# ---------------------------------------------------------------- rows for the new pairs

def build_provenance(sa, sb, repo: str, new_pairs: list[tuple[str, str]], module_births: list[dict] | None = None,
                     tsconfig_text: str | None = None, commits: list[CommitDiff] | None = None) -> dict:
    """Provenance rows for `new_pairs` (the Delta DSM's new cells) and the replay self-check.
    module_births: decisions.module_births (extracted modules and their parents)."""
    mapper = build_module_mapper(sa, sb, tsconfig_text)
    commits = read_first_parent_diffs(repo, sa.sha, sb.sha) if commits is None else commits
    state_b = import_state_of_snapshot(sb)
    counts_a = pair_counts_of_state(import_state_of_snapshot(sa), mapper)
    counts_b = pair_counts_of_state(state_b, mapper)
    final, births, growth = replay_history(commits, import_state_of_snapshot(sa, is_replayed_source), mapper)
    extractions = extractions_of(module_births)
    rows = [build_row(p, births.get(p), growth.get(p, []), counts_a, counts_b, extractions) for p in sorted(new_pairs)]
    return dict(rows=rows, summary=summarize_rows(rows, final, counts_b, len(commits)), mapper=mapper,
                counts_a=counts_a, counts_b=counts_b, commits=commits,
                pair_files=files_importing_pairs(state_b, mapper, set(new_pairs)))


def files_importing_pairs(state: dict[str, Counter], mapper: ModuleMapper, pairs: set) -> dict[str, set]:
    """path -> the given pairs its import lines create (production files at B only)."""
    out = {}
    for path, specs in state.items():
        hit = set(mapper.pairs_of_imports(path, specs)) & pairs
        if hit:
            out[path] = hit
    return out


def build_row(pair: tuple[str, str], birth: dict | None, growth: list[dict], counts_a: Counter, counts_b: Counter,
              extractions: dict[str, dict]) -> dict:
    later = growth[growth.index(birth) + 1:] if birth in growth else []
    born_by, rule = classify_birth(pair, birth, counts_a, extractions)
    row = dict(src=pair[0], dst=pair[1], lines_a=counts_a[pair], lines_b=counts_b[pair], birth=birth, born_by=born_by,
               relocated_by=rule, new_lines_later=sum(g["new"] for g in later), expanded_by=later[:MAX_EXPANDED],
               expanded_more=max(0, len(later) - MAX_EXPANDED), expanded_prs=len({g["pr"] for g in later if g["pr"]}))
    row["state"] = "UNATTRIBUTED" if birth is None else "RELOCATED" if rule else "BORN"
    if birth is None:
        row["why_unattributed"] = ("already imported at A by import text (the matrix counts resolved files only)"
                                   if counts_a[pair] else "no import line for this pair found in the history")
    return row


def classify_birth(pair: tuple[str, str], birth: dict | None, counts_a: Counter,
                   extractions: dict[str, dict]) -> tuple[str, str | None]:
    """(born_by text, relocation rule or None). RELOCATED only when the birth commit moved every import line of the
    pair (no new line): "extraction" when the pair is inherited from the module one side was extracted from, else the
    rule that moved most lines (move, retarget, rename)."""
    if birth is None:
        return "unknown", None
    if birth["new"] > 0 or not birth["moved"]:
        return "new import", None
    if is_inherited_from_extraction(pair, counts_a, extractions):
        return BORN_BY_RULE["extraction"], "extraction"
    moved_by = birth.get("moved_by") or {}
    rule = max(MOVE_RULES, key=lambda r: (moved_by.get(r, 0), -MOVE_RULES.index(r)))
    return BORN_BY_RULE[rule], rule


def is_inherited_from_extraction(pair: tuple[str, str], counts_a: Counter, extractions: dict[str, dict]) -> bool:
    """One side was extracted from an old module and the pair lifted to the old modules already existed at A."""
    lift = lambda m: (extractions.get(m) or {}).get("parent") or m
    if not any(m in extractions for m in pair):
        return False
    return lift(pair[0]) == lift(pair[1]) or (lift(pair[0]), lift(pair[1])) in counts_a


def extractions_of(module_births: list[dict]) -> dict[str, dict]:
    """decisions.module_births -> {extracted module: {parent, first_commit}}."""
    return {d["module"]: dict(parent=d["facts"]["parent"], first_commit=d["facts"].get("first_commit"))
            for d in module_births or [] if d.get("status") == "extracted" and d["facts"].get("parent")}


def summarize_rows(rows: list[dict], final: Counter, counts_b: Counter, n_commits: int) -> dict:
    checked = sorted(set(final) | set(counts_b))
    mismatches = [dict(src=a, dst=b, replay=final[(a, b)], at_b=counts_b[(a, b)])
                  for a, b in checked if final[(a, b)] != counts_b[(a, b)]]
    agreement = (len(checked) - len(mismatches)) / len(checked) if checked else 1.0
    attributed = sum(r["birth"] is not None for r in rows)
    return dict(new_pairs=len(rows), attributed=attributed,
                attribution_rate=round(attributed / len(rows), 4) if rows else None,
                relocated=sum(r["state"] == "RELOCATED" for r in rows), born=sum(r["state"] == "BORN" for r in rows),
                relocated_by=dict(sorted(Counter(r["relocated_by"] for r in rows if r["relocated_by"]).items())),
                relocated_with_new_lines_later=sum(r["state"] == "RELOCATED" and r["new_lines_later"] > 0 for r in rows),
                unattributed=len(rows) - attributed, commits_replayed=n_commits,
                replay=dict(pairs=len(checked), matching=len(checked) - len(mismatches), agreement=round(agreement, 4),
                            ok=agreement >= REPLAY_OK, threshold=REPLAY_OK, mismatches=mismatches[:MAX_MISMATCHES],
                            method="running import-line counts per module pair: counts at A + every first-parent "
                                   "commit's import-line delta, compared with the counts read at B"))
