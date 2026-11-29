"""AI-marked commits (a lower bound: unmarked AI use is invisible), read from git only and deterministic.

One `git log --no-merges --numstat` pass over [first day of (month of A) - 12 months, B] gives compact per-commit
records; one `git rev-list A..B` says which of them are "after A". Each commit gets ONE class, checked in this order:
  unknown       automation whose nature is unclear (n8n-cat-bot): counted in neither group, even with AI co-authors.
  ai / autofix  message trailer (Co-authored-by / Assisted-by / Generated-by) naming an AI tool, a line starting with
                "Generated with <tool>" / 🤖 / Claude-Session, or an AI author name. "autofix" = GitHub Copilot
                Autofix (`Co-authored-by: Copilot Autofix powered by AI`), a sub-class of AI-marked.
  bot           renovate, dependabot, github-actions, weblate, *[bot]: automation, not AI.
  human         everything else.
Regexes come from the research script orchestration/research/ai_markers.py, tightened: no Signed-off-by (humans sign
off), `cursor` / `amazon q` as whole words, 🤖 and "Generated with" only at the start of a line.
Files at A are reported under their name at B (renames after A followed), so "new since A" is a plain set test.

AI-instruction files: the first commit (full history up to B) that ADDS AGENTS.md, CLAUDE.md or .cursorrules at the
repo root, .github/copilot-instructions.md, or any file under the root .claude/ folder (one entry per kind; nested
copies such as packages/x/AGENTS.md are not counted, they come after the root file in practice).
"""
from __future__ import annotations

import hashlib
import re
import subprocess

from repojudge.core.history import _rename_source, _rename_target

AI_NAMES = (r"\bclaude\b|\banthropic\b|copilot|\bcursor\b|cursoragent|\bdevin\b|devin-ai|\bcodex\b|chatgpt|openai|\bgemini\b"
            r"|\baider\b|windsurf|codeium|google-labs-jules|\bjules\b|coderabbit|cubic-dev-ai|mendral|multica|tabnine"
            r"|codewhisperer|\bamazon q\b")
AI_TRAILER = re.compile(r"(?im)^\s*(co-authored-by|assisted-by|generated-by)\s*:.*(" + AI_NAMES + ")")
AI_SESSION = re.compile(r"(?im)^\s*claude-session\s*:|^\s*🤖|^\s*generated (with|by) \[?(claude|copilot|cursor|codex|chatgpt|gemini|aider|devin)")
AI_AUTHOR = re.compile(r"(?i)\bclaude\b|\banthropic\b|copilot|cursoragent|devin-ai|\bcodex\b|google-labs-jules|coderabbit|cubic-dev-ai|mendral|multica")
AUTOFIX_TRAILER = re.compile(r"(?im)^\s*co-authored-by\s*:\s*copilot autofix")
UNCLEAR_BOT = re.compile(r"(?i)n8n-cat-bot")
AUTO_AUTHOR = re.compile(r"(?i)\[bot\]|\(bot\)|github-actions|renovate|dependabot|weblate")
AUTO_TRAILER = re.compile(r"(?im)^\s*co-authored-by:.*(dependabot|renovate|github-actions)")
LOCK = re.compile(r"(^|/)(pnpm-lock\.yaml|package-lock\.json|yarn\.lock|gradle\.lockfile)$")
PR_SUBJECT = re.compile(r"\(#(\d+)\)\s*$")

AI_MARKED_CLASSES = ("ai", "autofix")
AUTOMATION_CLASSES = ("bot", "unknown")
WINDOW_MONTHS_BEFORE_A = 12
INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md", ".cursorrules", ".github/copilot-instructions.md")
INSTRUCTION_DIR = ".claude/"
RECORD_SEP, FIELD_SEP = "\x1e", "\x1f"
CLASSIFICATION_REGEXES = (AI_TRAILER, AI_SESSION, AI_AUTHOR, AUTOFIX_TRAILER, UNCLEAR_BOT, AUTO_AUTHOR, AUTO_TRAILER, LOCK)


def git(repo: str, *args: str, stdin: bytes | None = None) -> str:
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, input=stdin).stdout.decode(
        "utf-8", errors="replace")


def read_ai_commit_log(repo: str, a_rev: str, b_rev: str) -> dict:
    """{"a": {sha, date, time}, "b": {...}, "since": "YYYY-MM-01", "commits": [record, newest first],
    "instruction_files": [{path, date, sha, pr}], "files_at_a": [path at A, named at B]}. A record: sha, time (unix),
    date, author, class, is_ai_marked, has_ai_marker, subject, pr, after_a, numstat [[path at B, added, deleted], ...]
    (binary "-" = 0)."""
    a, b = describe_commit(repo, a_rev), describe_commit(repo, b_rev)
    since = window_start(a["date"])
    after_a = list_commits_after(repo, a["sha"], b["sha"])
    commits, renames_after_a = parse_numstat_log(read_numstat_log(repo, b["sha"], since), after_a)
    files_at_a = name_files_at_b(list_files_at(repo, a["sha"]), renames_after_a)
    return dict(a=a, b=b, since=since, commits=commits, instruction_files=read_instruction_file_births(repo, b["sha"]),
                files_at_a=files_at_a)


def describe_commit(repo: str, rev: str) -> dict:
    sha, date, ct = git(repo, "log", "-1", "--format=%H%x1f%cs%x1f%ct", rev).strip().split(FIELD_SEP)
    return dict(sha=sha, date=date, time=int(ct))


def classification_fingerprint() -> str:
    """sha1 of every classification regex, so a cache made under other rules is never reused."""
    return hashlib.sha1("\n".join(r.pattern for r in CLASSIFICATION_REGEXES).encode()).hexdigest()


def window_start(a_date: str) -> str:
    """First day of the month WINDOW_MONTHS_BEFORE_A months before A's month (full months in the baseline)."""
    return shift_month(a_date[:7], -WINDOW_MONTHS_BEFORE_A) + "-01"


def shift_month(month: str, k: int) -> str:
    """"YYYY-MM" moved by k months."""
    n = int(month[:4]) * 12 + int(month[5:7]) - 1 + k
    return f"{n // 12:04d}-{n % 12 + 1:02d}"


def list_commits_after(repo: str, a_sha: str, b_sha: str) -> set[str]:
    return set(git(repo, "rev-list", "--no-merges", f"{a_sha}..{b_sha}").split())


def read_numstat_log(repo: str, b_sha: str, since: str) -> str:
    fmt = "%x1e%H%x1f%ct%x1f%cs%x1f%an%x1f%ae%x1f%B%x1f"
    return git(repo, "-c", "core.quotePath=false", "log", b_sha, "--no-merges", "--numstat", "-M",
               f"--since={since} 00:00:00 +0000", f"--format={fmt}")


def parse_numstat_log(out: str, after_a: set[str]) -> tuple[list[dict], dict[str, str]]:
    """Newest first. Renames are followed: an older commit that touched `old` is credited to the file's name at B.
    Also returns the renames made after A (name before the rename -> name at B)."""
    alias: dict[str, str] = {}
    renames_after_a: dict[str, str] = {}
    commits = []
    for rec in out.split(RECORD_SEP)[1:]:
        sha, ct, date, name, email, body, stat = rec.split(FIELD_SEP, 6)
        author = f"{name} <{email}>"
        cls = classify_commit(author, body)
        subject = body.strip().split("\n", 1)[0] if body.strip() else ""
        is_after_a = sha in after_a
        rows = parse_numstat_rows_at_b(stat, alias, renames_after_a if is_after_a else None)
        commits.append(dict(sha=sha, time=int(ct), date=date, author=name, **{"class": cls},
                            is_ai_marked=cls in AI_MARKED_CLASSES, has_ai_marker=has_ai_marker(author, body),
                            subject=subject, pr=parse_pr_number(subject), after_a=is_after_a, numstat=rows))
    return commits, renames_after_a


def name_files_at_b(files_at_a: set[str], renames_after_a: dict[str, str]) -> list[str]:
    """Each file of A under its name at B (values of renames_after_a are already names at B: no chain to follow)."""
    return sorted({renames_after_a.get(p, p) for p in files_at_a})


def classify_commit(author: str, body: str) -> str:
    """'unknown' | 'ai' | 'autofix' | 'bot' | 'human' (first match wins, in this order)."""
    if UNCLEAR_BOT.search(author):
        return "unknown"
    if has_ai_marker(author, body):
        return "autofix" if AUTOFIX_TRAILER.search(body) else "ai"
    if AUTO_AUTHOR.search(author) or AUTO_TRAILER.search(body):
        return "bot"
    return "human"


def has_ai_marker(author: str, body: str) -> bool:
    return bool(AI_TRAILER.search(body) or AI_SESSION.search(body) or AI_AUTHOR.search(author))


def parse_pr_number(subject: str) -> int | None:
    m = PR_SUBJECT.search(subject)
    return int(m.group(1)) if m else None


def parse_numstat_rows_at_b(stat: str, alias: dict[str, str], renames_after_a: dict[str, str] | None) -> list[list]:
    """[[path at B, added, deleted]]; records this commit's renames in `alias` (older name -> name at B) and, for a
    commit after A, in `renames_after_a`."""
    rows = []
    for line in stat.strip().splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        added, deleted, path = parts
        rows.append([resolve_path_at_b(path, alias, renames_after_a), parse_line_count(added), parse_line_count(deleted)])
    return rows


def resolve_path_at_b(path: str, alias: dict[str, str], renames_after_a: dict[str, str] | None) -> str:
    """Newest first, so the rename seen last for a name is the one closest after the older commits: overwrite."""
    if " => " not in path:
        return follow_alias(path, alias)
    old, new = _rename_source(path).lstrip("/"), _rename_target(path).lstrip("/")
    at_b = follow_alias(new, alias)
    if old != new and old != at_b:
        alias[old] = at_b
        if renames_after_a is not None:
            renames_after_a[old] = at_b
    return at_b


def follow_alias(path: str, alias: dict[str, str]) -> str:
    seen = 0
    while path in alias and seen < 50:  # chains a -> b -> c; bounded against loops
        path, seen = alias[path], seen + 1
    return path


def parse_line_count(s: str) -> int:
    return int(s) if s.isdigit() else 0


def is_lockfile(path: str) -> bool:
    return bool(LOCK.search(path))


def read_instruction_file_births(repo: str, b_sha: str) -> list[dict]:
    """First commit adding each AI-instruction file kind, sorted by date: [{path, date, sha (short), pr}]."""
    out = git(repo, "-c", "core.quotePath=false", "log", b_sha, "--no-renames", "--diff-filter=A", "--name-only",
              "--format=%x1e%h%x1f%ct%x1f%cs%x1f%s%x1f", "--", *INSTRUCTION_FILES, INSTRUCTION_DIR)
    first: dict[str, tuple] = {}
    for rec in out.split(RECORD_SEP)[1:]:
        sha, ct, date, subject, names = rec.split(FIELD_SEP, 4)
        for path in names.strip().splitlines():
            kind = instruction_kind(path)
            if kind and (kind not in first or int(ct) <= first[kind][0]):
                first[kind] = (int(ct), dict(path=path, date=date, sha=sha, pr=parse_pr_number(subject)))
    return [entry for _, entry in sorted(first.values(), key=lambda x: (x[0], x[1]["path"]))]


def instruction_kind(path: str) -> str | None:
    if path in INSTRUCTION_FILES:
        return path
    return INSTRUCTION_DIR if path.startswith(INSTRUCTION_DIR) else None


def list_files_at(repo: str, sha: str) -> set[str]:
    return set(git(repo, "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", sha).splitlines())


def count_lines_at(repo: str, sha: str, paths: list[str]) -> dict[str, int]:
    """Newline count of each blob at `sha`, via one `git cat-file --batch`; missing paths are left out."""
    paths = [p for p in paths if "\n" not in p]
    if not paths:
        return {}
    out = subprocess.run(["git", "-C", repo, "cat-file", "--batch"], check=True, capture_output=True,
                         input="".join(f"{sha}:{p}\n" for p in paths).encode()).stdout
    return parse_cat_file_line_counts(out, paths)


def parse_cat_file_line_counts(out: bytes, paths: list[str]) -> dict[str, int]:
    counts, pos = {}, 0
    for p in paths:
        end = out.index(b"\n", pos)
        header = out[pos:end].split()
        pos = end + 1
        if len(header) != 3:  # "<name> missing" / "ambiguous"
            continue
        size = int(header[2])
        counts[p] = out.count(b"\n", pos, pos + size)
        pos += size + 1
    return counts
