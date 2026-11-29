"""Step 2 - read the history between A and B (deterministic, git only).

* Import-line archaeology: one `git log -p --unified=0` pass gives, for every commit in A..B, the import lines
  added/removed per file. An import that is removed in one file and added in another in the SAME commit, or
  that sits in a file git reports as renamed, is MOVED, not BORN (PR #14729 on Artemis is the textbook case).
* Commit facts: PR number from the squash title "(#123)", fix label (title regex; PR labels via github.py),
  AI co-author trailer (lower bound only), files touched -> change cost per file and month.
* Cosmetic edits: a file whose diff in a commit only adds/removes blank lines, comment lines or whitespace
  (the removed and added code lines, in order, are equal once comments and whitespace are stripped) is touched but not
  CHANGED: it does not count as change cost (a comment-only edit must not resurface an old smell).
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from repojudge.judge.snapshots import git

JAVA_IMPORT = re.compile(r"^import\s+(?:static\s+)?([\w.]+?)(?:\.\*)?\s*;")
TS_FROM = re.compile(r"""\bfrom\s+['"]([^'"]+)['"]""")
PR_NUM = re.compile(r"\(#(\d+)\)\s*$")
FIX = re.compile(r"\b(fix(e[sd])?|bug|hotfix|regression)\b|issue where", re.I)
AI = re.compile(r"claude|anthropic|copilot|cursor|codex|devin|gemini", re.I)
COMMENT_LINE = re.compile(r"^\s*(//|/\*|\*)")
TRAILING_COMMENT = re.compile(r"\s+//.*$")
MAX_FILES = 60  # bigger commits are bulk moves / formatting; still parsed for moves, not counted as change cost


@dataclass
class Commit:
    sha: str
    date: str
    subject: str
    pr: int | None
    is_fix: bool
    ai_trailer: bool
    files: list[str] = field(default_factory=list)
    cosmetic: set = field(default_factory=set)   # files touched only in comments / whitespace (no change cost)

    def changed_files(self) -> list[str]:
        """Sorted, so every Counter built from it has the same key order under any PYTHONHASHSEED."""
        return sorted(set(self.files) - self.cosmetic)


@dataclass
class ImportEvent:
    sha: str
    date: str
    pr: int | None
    file: str
    target: str          # java FQN or ts module specifier
    kind: str            # born | moved | removed


@dataclass
class History:
    a: str
    b: str
    commits: list[Commit] = field(default_factory=list)
    events: list[ImportEvent] = field(default_factory=list)
    renames: dict = field(default_factory=dict)   # old path -> new path (A..B)

    def months(self) -> float:
        if not self.commits:
            return 1.0
        d = sorted(c.date for c in self.commits)
        y0, m0, y1, m1 = int(d[0][:4]), int(d[0][5:7]), int(d[-1][:4]), int(d[-1][5:7])
        return max(1.0, (y1 - y0) * 12 + (m1 - m0) + 1)

    def change_count(self, commits=None) -> Counter:
        c = Counter()
        for cm in (self.commits if commits is None else commits):
            if len(cm.files) <= MAX_FILES:
                c.update(cm.changed_files())
        return c

    def fix_count(self, commits=None) -> Counter:
        c = Counter()
        for cm in (self.commits if commits is None else commits):
            if cm.is_fix and len(cm.files) <= MAX_FILES:
                c.update(cm.changed_files())
        return c

    def by_sha(self) -> dict:
        return {c.sha: c for c in self.commits}


def _import_target(path: str, line: str) -> str | None:
    s = line.strip()
    if path.endswith(".java"):
        m = JAVA_IMPORT.match(s)
        return m.group(1) if m else None
    if path.endswith((".ts", ".tsx", ".js", ".mts", ".cts", ".vue")) and ("import" in s or "export" in s or s.startswith("}")):
        m = TS_FROM.search(s)
        return m.group(1) if m else None
    return None


def code_of_line(line: str) -> str:
    """A diff line reduced to its code: '' for blank and full-line comment lines, else the line without a
    trailing // comment and without any whitespace."""
    if COMMENT_LINE.match(line):
        return ""
    return re.sub(r"\s+", "", TRAILING_COMMENT.sub("", line))


def cosmetic_files(files: list[str], code_added: dict, code_removed: dict) -> set:
    """Files whose added and removed code lines are the same sequence: only comments / whitespace changed."""
    return {f for f in files if code_added.get(f, []) == code_removed.get(f, [])}


def read_history(repo: str, a: str, b: str, paths=("*.java", "*.ts", "*.tsx", "*.mts", "*.cts", "*.vue")) -> History:
    h = History(a, b)
    out = git(repo, "-c", "diff.renameLimit=0", "log", f"{a}..{b}", "--no-merges", "-M", "-p", "--unified=0",
              "--format=##C##%H|%cI|%s|%(trailers:key=Co-authored-by,valueonly,separator=;)", "--", *paths)
    cur: Commit | None = None
    file = minus_path = None
    in_hdr = False
    added: dict = defaultdict(set)    # target -> files (this commit)
    removed: dict = defaultdict(set)
    renamed_to: dict = {}
    code_added: dict = defaultdict(list)    # file -> normalised code lines added, in diff order (this commit)
    code_removed: dict = defaultdict(list)

    def flush():
        if cur is None:
            return
        cur.cosmetic = cosmetic_files(cur.files, code_added, code_removed)
        moved_targets = {t for t in added if t in removed}
        for t, fs in sorted(added.items()):
            for f in sorted(fs):
                kind = "moved" if (t in moved_targets or f in renamed_to.values()) else "born"
                h.events.append(ImportEvent(cur.sha, cur.date, cur.pr, f, t, kind))
        for t, fs in sorted(removed.items()):
            if t in added:
                continue
            for f in sorted(fs):
                if f in renamed_to:
                    continue
                h.events.append(ImportEvent(cur.sha, cur.date, cur.pr, f, t, "removed"))
        h.renames.update(renamed_to)

    for line in out.splitlines():
        if line.startswith("##C##"):
            flush()
            sha, date, rest = line[5:].split("|", 2)
            subject, _, trailers = rest.rpartition("|")
            m = PR_NUM.search(subject)
            cur = Commit(sha, date, subject, int(m.group(1)) if m else None, bool(FIX.search(subject)),
                         bool(AI.search(trailers)))
            h.commits.append(cur)
            added, removed, renamed_to, file = defaultdict(set), defaultdict(set), {}, None
            code_added, code_removed = defaultdict(list), defaultdict(list)
        elif line.startswith("diff --git "):
            file, in_hdr = None, True
        elif line.startswith("@@"):
            in_hdr = False
        elif in_hdr and line.startswith("rename from "):
            _rf = line[len("rename from "):]
            renamed_to[_rf] = None
        elif in_hdr and line.startswith("rename to "):
            for k, v in list(renamed_to.items()):
                if v is None:
                    renamed_to[k] = line[len("rename to "):]
        elif in_hdr and line.startswith("--- "):
            minus_path = line[6:] if line.startswith("--- a/") else None
        elif in_hdr and line.startswith("+++ "):
            # deleted file: '+++ /dev/null' -> removals belong to the old path (needed for move detection)
            file = minus_path if line.endswith("/dev/null") else (line[6:] if line.startswith("+++ b/") else line[4:])
            if cur is not None and file:
                cur.files.append(file)
        elif file and not in_hdr and line[:1] in "+-":
            t = _import_target(file, line[1:])
            if t:
                (added if line[0] == "+" else removed)[t].add(file)
            code = code_of_line(line[1:])
            if code:
                (code_added if line[0] == "+" else code_removed)[file].append(code)
    flush()
    return h
