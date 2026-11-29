"""Rules of the AI Twin Test (judge/ai_twin.py): which group a commit is in, its area, and where "after A" starts.

Groups: the frozen pre-registered script's regexes and order, copied verbatim from the vault file
`06-Agents/runs/assets/ai-twin-prereg-2026-11-28-Soner/twin_all.py` (sha256 d42310bc..., lines 12-20 and 67-70).
Do not edit them. First match wins:
  autofix   "Copilot Autofix" in the author name or the first 300 characters of the message
  bot       bot / automation author (incl. n8n-cat-bot, n8n-assistant) or a dependabot / renovate co-author line
  ai        AI co-author / assisted / generated / signed-off trailer, Claude-Session, robot emoji, "Generated with
            <tool>", or an AI tool as author
  unmarked  everything else
Time (frozen rule): "after A" = committer time on or after the UTC midnight that follows A's commit; for
`--a 2025-03-01` (A = the last commit before that date) this is the script's `committer time >= 2025-03-01`.
History is read from the first day of the month 7 months before that boundary (the script: 2024-08-01).
Areas, two rule sets:
  frozen   the script's hand-written areas for n8n, Keycloak and Artemis (any other repo gets the Artemis rule).
  product  nearest folder holding a build file (package.json, pom.xml, ...) IN THE COMMIT'S OWN TREE, plus the
           language family of the file. Each commit's set of build files is replayed from one `git ls-tree` of the
           oldest commit read plus the first-parent additions and deletions of build files (one `git log`), so no
           layout from after the commit leaks in.
"""
from __future__ import annotations

import calendar
import posixpath
import re
import subprocess
import time
from dataclasses import dataclass
from typing import Callable

DAY = 86400
HISTORY_MONTHS_BEFORE_A = 7

# ---- frozen regexes: verbatim copies of twin_all.py lines 12-20, do not edit ----
FROZEN_AI_NAMES = (r"\bclaude\b|\banthropic\b|copilot|cursor|\bdevin\b|devin-ai|\bcodex\b|chatgpt|openai|\bgemini\b|\baider\b"
                   r"|windsurf|codeium|google-labs-jules|\bjules\b|coderabbit|cubic-dev-ai|mendral|multica|tabnine|codewhisperer|amazon q")
FROZEN_AI_TRAILER = re.compile(r"(?im)^\s*(co-authored-by|assisted-by|generated-by|signed-off-by)\s*:.*(" + FROZEN_AI_NAMES + ")")
FROZEN_AI_SESSION = re.compile(r"(?im)^\s*claude-session\s*:|🤖|generated (with|by) \[?(claude|copilot|cursor|codex|chatgpt|gemini|aider|devin)")
FROZEN_AI_AUTHOR = re.compile(r"(?i)\bclaude\b|\banthropic\b|copilot|cursoragent|devin-ai|\bcodex\b|google-labs-jules|coderabbit|cubic-dev-ai|mendral|multica")
FROZEN_AUTOFIX = re.compile(r"(?i)copilot autofix|autofix.*copilot|copilot.*autofix")
FROZEN_BOT = re.compile(r"(?i)\[bot\]|\(bot\)|github-actions|renovate|dependabot|weblate|n8n-cat-bot|^n8n-assistant")
FROZEN_AUTO_TRAILER = re.compile(r"(?im)^\s*co-authored-by:.*(dependabot|renovate|github-actions)")
FROZEN_LOCK = re.compile(r"(^|/)(pnpm-lock\.yaml|package-lock\.json|yarn\.lock|gradle\.lockfile)$")
FROZEN_REGEXES = (FROZEN_AI_TRAILER, FROZEN_AI_SESSION, FROZEN_AI_AUTHOR, FROZEN_AUTOFIX, FROZEN_BOT, FROZEN_AUTO_TRAILER,
                  FROZEN_LOCK)

BUILD_FILES = ("package.json", "pom.xml", "build.gradle", "build.gradle.kts", "go.mod", "pyproject.toml", "setup.py",
               "Cargo.toml", "composer.json", "Gemfile")
BUILD_FILE_SUFFIXES = (".csproj",)
LANGUAGE_FAMILY = {"ts": "ts/js", "tsx": "ts/js", "js": "ts/js", "jsx": "ts/js", "mjs": "ts/js", "cjs": "ts/js",
                   "vue": "ts/js", "java": "jvm", "kt": "jvm", "groovy": "jvm", "py": "python", "go": "go",
                   "html": "markup/style", "ftl": "markup/style", "scss": "markup/style", "css": "markup/style",
                   "sql": "sql"}
PRODUCT_AREA_TEXT = ("nearest folder with a build file (package.json, pom.xml, build.gradle, go.mod, pyproject.toml, "
                     "Cargo.toml, ...) in the commit's own tree, plus the language family")
FROZEN_AREA_TEXT = "hand-written areas of the pre-registered script (n8n, Keycloak; Artemis rule for any other repo)"


@dataclass(frozen=True)
class TwinRules:
    name: str
    classify: Callable[[str, str], str]      # ("name <email>", message) -> autofix | bot | ai | unmarked
    area_of: Callable[[str, str], str]       # (commit sha, path at that commit) -> area
    area_text: str


# ---- groups ----

def classify_like_frozen_script(author: str, body: str) -> str:
    """The frozen script's class (twin_all.py lines 67-70): autofix, then bot, then ai, else unmarked."""
    name = author.split(" <", 1)[0]
    if FROZEN_AUTOFIX.search(name) or FROZEN_AUTOFIX.search(body[:300]):
        return "autofix"
    if FROZEN_BOT.search(author) or FROZEN_AUTO_TRAILER.search(body):
        return "bot"
    if FROZEN_AI_TRAILER.search(body) or FROZEN_AI_SESSION.search(body) or FROZEN_AI_AUTHOR.search(author):
        return "ai"
    return "unmarked"


def is_ai_tool_author(author: str) -> bool:
    return bool(FROZEN_AI_AUTHOR.search(author))


def is_frozen_lockfile(path: str) -> bool:
    return bool(FROZEN_LOCK.search(path))


# ---- time ----

def compute_after_a_time(a_commit_time: int) -> int:
    """UTC midnight after A's commit: commits at or after it are "after A" (frozen rule, by committer time)."""
    return (a_commit_time // DAY + 1) * DAY


def compute_history_start(after_a_time: int) -> int:
    """First day (UTC) of the month HISTORY_MONTHS_BEFORE_A months before the boundary's month."""
    t = time.gmtime(after_a_time)
    n = t.tm_year * 12 + t.tm_mon - 1 - HISTORY_MONTHS_BEFORE_A
    return calendar.timegm((n // 12, n % 12 + 1, 1, 0, 0, 0))


# ---- frozen areas ----

def build_frozen_rules(repo_name: str) -> TwinRules:
    area = build_frozen_area(repo_name)
    return TwinRules(name="frozen pre-registered script", classify=classify_like_frozen_script,
                     area_of=lambda _sha, path: area(path), area_text=FROZEN_AREA_TEXT)


def build_frozen_area(repo_name: str) -> Callable[[str], str]:
    """twin_all.py lines 33-47, the repo picked by folder name as the script picked it by its argument."""
    def area(p: str) -> str:
        s = p.split("/")
        if repo_name == "n8n":
            if s[0] == "packages" and len(s) > 2:
                return "/".join(s[:3]) if s[1] in ("@n8n", "frontend", "nodes-base") and len(s) > 3 and s[1] != "nodes-base" else "/".join(s[:2])
            return s[0]
        if repo_name == "keycloak":
            if s[0] in ("js",) and len(s) > 2:
                return "/".join(s[:3])
            if len(s) > 2 and s[0] in ("services", "model", "federation", "quarkus", "testsuite", "tests", "rest", "operator"):
                return "/".join(s[:2])
            return s[0]
        if p.startswith("src/main/java/de/tum/") or p.startswith("src/test/java/de/tum/"):
            return "java:" + (s[7] if len(s) > 8 else "root")
        if p.startswith("src/main/webapp/app/"):
            return "web:" + (s[4] if len(s) > 5 else "root")
        return s[0]
    return area


# ---- product areas: package folders of each commit's own tree ----

def build_product_rules(repo: str, b_sha: str, since_time: int) -> TwinRules:
    folders_at = read_package_folders_per_commit(repo, b_sha, since_time)
    return TwinRules(name="product", classify=classify_like_frozen_script,
                     area_of=lambda sha, path: find_package_and_language_area(path, folders_at(sha)),
                     area_text=PRODUCT_AREA_TEXT)


def read_package_folders_per_commit(repo: str, b_sha: str, since_time: int) -> Callable[[str], frozenset[str]]:
    """sha -> package folders in that commit's tree, for every first-parent commit of B since `since_time`
    (any other sha: its own `git ls-tree`, cached)."""
    shas = list_first_parent_shas(repo, b_sha, since_time)
    known = replay_package_folders(repo, shas, read_build_file_changes(repo, b_sha, since_time)) if shas else {}
    extra: dict[str, frozenset[str]] = {}

    def folders_at(sha: str) -> frozenset[str]:
        if sha in known:
            return known[sha]
        if sha not in extra:
            extra[sha] = list_package_folders(read_build_files_at(repo, sha))
        return extra[sha]
    return folders_at


def list_first_parent_shas(repo: str, b_sha: str, since_time: int) -> list[str]:
    """Same walk as the twin log (first parent, same --since), newest first."""
    return run_git(repo, "rev-list", "--first-parent", f"--since={format_git_time(since_time)}", b_sha).split()


def read_build_file_changes(repo: str, b_sha: str, since_time: int) -> dict[str, list[tuple[str, str]]]:
    """sha -> [(A | D | M | T, path)] of build files, each first-parent commit against its first parent."""
    out = run_git(repo, "-c", "core.quotePath=false", "log", b_sha, "--first-parent", "--diff-merges=first-parent",
                  "--full-history", "--no-renames", "--name-status", f"--since={format_git_time(since_time)}",
                  "--format=%x1e%H", "--", *build_file_pathspecs())
    changes: dict[str, list[tuple[str, str]]] = {}
    for rec in out.split("\x1e")[1:]:
        sha, _, rest = rec.partition("\n")
        rows = [ln.split("\t", 1) for ln in rest.splitlines() if "\t" in ln]
        changes[sha.strip()] = [(status[:1], path) for status, path in rows if is_build_file(path)]
    return changes


def replay_package_folders(repo: str, shas_newest_first: list[str],
                           changes: dict[str, list[tuple[str, str]]]) -> dict[str, frozenset[str]]:
    """Build files of the oldest commit's tree, then each later commit's additions and deletions applied in order."""
    oldest = shas_newest_first[-1]
    files = set(read_build_files_at(repo, oldest))
    folders = list_package_folders(files)
    out = {oldest: folders}
    for sha in reversed(shas_newest_first[:-1]):
        if apply_build_file_changes(files, changes.get(sha, [])):
            folders = list_package_folders(files)
        out[sha] = folders
    return out


def apply_build_file_changes(files: set[str], changes: list[tuple[str, str]]) -> bool:
    """Adds (A) and deletes (D) build files in place; True when a build file was added or deleted."""
    is_changed = False
    for status, path in changes:
        if status == "A":
            files.add(path)
            is_changed = True
        elif status == "D":
            files.discard(path)
            is_changed = True
    return is_changed


def read_build_files_at(repo: str, sha: str) -> set[str]:
    out = run_git(repo, "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", sha)
    return {p for p in out.splitlines() if is_build_file(p)}


def is_build_file(path: str) -> bool:
    return posixpath.basename(path) in BUILD_FILES or path.endswith(BUILD_FILE_SUFFIXES)


def build_file_pathspecs() -> list[str]:
    return [f":(glob)**/{name}" for name in BUILD_FILES] + [f":(glob)**/*{suffix}" for suffix in BUILD_FILE_SUFFIXES]


def list_package_folders(build_files: set[str]) -> frozenset[str]:
    """Folders holding a build file ("" = repo root)."""
    return frozenset(posixpath.dirname(p) for p in build_files if is_build_file(p))


def find_package_and_language_area(path: str, package_folders: frozenset[str] | set[str]) -> str:
    """"<nearest package folder>:<language family>", e.g. "packages/cli:ts/js"; "." is the repo root."""
    folder = posixpath.dirname(path)
    while folder and folder not in package_folders:
        folder = posixpath.dirname(folder)
    ext = path.rsplit(".", 1)[-1].lower() if "." in posixpath.basename(path) else ""
    return f"{folder or '.'}:{LANGUAGE_FAMILY.get(ext, ext or 'other')}"


def format_git_time(t: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S +0000", time.gmtime(t))


def run_git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=True).stdout.decode("utf-8", errors="replace")
