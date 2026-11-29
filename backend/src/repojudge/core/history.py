"""Stage 1 - Repository history (deterministic, git only)."""
from __future__ import annotations

import re
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations

MAX_FILES_PER_COMMIT = 30  # bulk commits (renames, formatting) would fake co-change


def git(repo: str, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", repo, *args], check=True, capture_output=True, encoding="utf-8", errors="replace"
    ).stdout


@dataclass
class History:
    head: str
    n_commits: int
    churn: Counter = field(default_factory=Counter)        # file -> lines added+deleted
    commits: Counter = field(default_factory=Counter)      # file -> #commits touching it
    authors: dict = field(default_factory=lambda: defaultdict(set))
    cochange: Counter = field(default_factory=Counter)     # (a, b) sorted -> #commits together


def read_history(repo: str, rev: str = "HEAD", since: str | None = None) -> History:
    """Newest-first walk. Renames are followed: a commit `old => new` records alias old -> new, so all
    OLDER commits that touched `old` are credited to the file's name at `rev` (like `git log --follow`,
    but for every file at once). renameLimit=0: big restructure commits otherwise silently skip
    rename detection (Artemis 2024-09: 2289 files)."""
    head = git(repo, "rev-parse", rev).strip()
    args = ["-c", "diff.renameLimit=0", "log", rev, "--no-merges", "--numstat", "-M", "--format=@@%H\t%ae"]
    if since:
        args.append(f"--since={_det_date(since)}")
    out = git(repo, *args)
    h = History(head=head, n_commits=0)
    files: list[str] = []
    author = ""
    alias: dict[str, str] = {}  # older path -> path at rev

    def cur(p: str) -> str:
        seen = 0
        while p in alias and seen < 50:  # chains a -> b -> c; bounded against loops
            p, seen = alias[p], seen + 1
        return p

    def flush():
        uniq = sorted(set(files))
        if 1 < len(uniq) <= MAX_FILES_PER_COMMIT:
            for a, b in combinations(uniq, 2):
                h.cochange[(a, b)] += 1

    for line in out.splitlines():
        if line.startswith("@@"):
            if h.n_commits:
                flush()
            files = []
            author = line.split("\t", 1)[1] if "\t" in line else ""
            h.n_commits += 1
        elif line.strip():
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            add, dele, path = parts
            if " => " in path:  # rename in this commit: old name -> (current name of) new name
                old, new = _rename_source(path), _rename_target(path)
                path = cur(new)
                if old != new and old not in alias:
                    alias[old] = path
            else:
                path = cur(path)
            n = (int(add) if add.isdigit() else 0) + (int(dele) if dele.isdigit() else 0)
            h.churn[path] += n
            h.commits[path] += 1
            h.authors[path].add(author)
            files.append(path)
    if h.n_commits:
        flush()
    return h


def _det_date(s: str) -> str:
    # bare YYYY-MM-DD makes git use the current time of day -> non-deterministic window
    return f"{s} 00:00:00 +0000" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else s


_BRACE_RENAME = re.compile(r"\{([^{}]*?) => ([^{}]*?)\}")


def _rename_source(path: str) -> str:
    m = _BRACE_RENAME.search(path)
    if m:
        return (path[: m.start()] + m.group(1) + path[m.end():]).replace("//", "/")
    return path.split(" => ", 1)[0].strip() if " => " in path else path


def _rename_target(path: str) -> str:
    # "src/{a => b}/x.py", "src/{ => new}/x.py", or "a.py => b.py"; braces may also be literal
    m = _BRACE_RENAME.search(path)
    if m:
        return (path[: m.start()] + m.group(2) + path[m.end():]).replace("//", "/")
    return path.split(" => ", 1)[1].strip() if " => " in path else path
