"""Step 4 gate "deliberate trade-off": a choice the team documented is a DECISION (deliberate), never a FIX.

Sources, all quoted verbatim and cited, never generated:
    PR text         github.py DELIBERATE over the PR body (needs gh; frozen in github_cache.json)
    code comment    a comment line in the finding's lead file at B, in the class header comment or within NEAR_LINES of
                    an evidence line, that holds a MARKER and names the finding's topic (e.g. "query" for a meddling service)
    commit message  a sentence of an A..B commit message that holds a MARKER and names the class of a file the commit
                    touched and the finding covers
A MARKER alone is not enough: "deliberately not stored" in a comment says nothing about a god class, so the topic word
(code comment), the class name (commit message) or the module / file name / a path segment (PR text) ties the
sentence to the finding. A PR sentence that names none of them ("temporary workaround for the CI flake") is not
evidence of a deliberate trade-off.
"""
from __future__ import annotations

import re
from collections import defaultdict

from repojudge.judge.evidence import REFINED_KINDS
from repojudge.judge.snapshots import git

MARKER = re.compile(r"\b(intentional(?:ly)?|on purpose|deliberate(?:ly)?|by design|trade-?offs?|for performance(?: reasons)?|"
                    r"performance reasons|temporar(?:y|ily) until|accepted (?:debt|risk))\b", re.I)
_CLASS_TOPIC = r"\b(concerns?|responsibilit\w*|logic|endpoints?|routes?|controllers?|resources?|services?|class|split|together|in one place)\b"
_PERSISTENCE_TOPIC = r"\b(quer(?:y|ies)|sql|jpql|hql|criteria|entity ?manager|jdbc|native|repositor(?:y|ies)|entit(?:y|ies)|joins?|database)\b"
_WEB_TOPIC = r"\b(http|response\w*|status|web|servlet|requests?|headers?|controllers?)\b"
_ARCH_TOPIC = r"\b(depend\w*|imports?|modules?|coupl\w*|cycl\w*|access|api|boundar\w*|layer\w*|packages?|interfaces?)\b"
TOPIC = {k: re.compile(v, re.I) for k, v in dict(
    promiscuous_controller=_CLASS_TOPIC, brain_controller=_CLASS_TOPIC, god_class=_CLASS_TOPIC,
    meddling_service=_PERSISTENCE_TOPIC, brain_repository=_PERSISTENCE_TOPIC, fat_repository=_PERSISTENCE_TOPIC,
    layer_leak=_WEB_TOPIC).items()}
ARCH_TOPIC = re.compile(_ARCH_TOPIC, re.I)
NEAR_LINES = 5
HEADER_LINES = 40
QUOTE_CHARS = 240
COMMENT = re.compile(r"^\s*(//|/\*|\*)")
TRAILING_COMMENT = re.compile(r"\s//\s?(.*)$")
GENERIC_SEGMENTS = {"src", "main", "java", "test", "tests", "webapp", "resources", "packages", "server", "client",
                    "frontend", "backend", "core", "common", "shared", "util", "utils", "service", "services", "module",
                    "modules", "domain", "rest", "impl", "internal", "config", "model", "models", "types", "index", "spec"}
TYPE_DECL = re.compile(r"^\s*(export\s+)?(default\s+)?((public|private|protected|abstract|final|sealed|static)\s+)*"
                       r"(class|interface|record|enum|@interface)\s+\w+")


def topic_of(kind: str) -> re.Pattern:
    return TOPIC.get(kind, ARCH_TOPIC)


def comment_text(line: str) -> str | None:
    """The prose of a comment line ('// x', '/** x', ' * x', or code followed by '// x'); None if no comment."""
    if COMMENT.match(line):
        return re.sub(r"^\s*(//+|/\*+|\*+/?)\s?", "", line).rstrip(" */").strip()
    m = TRAILING_COMMENT.search(line)
    return m.group(1).strip() if m and not any(q in line[:m.start()] for q in "\"'`") else None


def header_comment_lines(lines: list[str]) -> list[int]:
    """0-based indexes of the comment lines right above the first type declaration (annotations and blanks skipped)."""
    decl = next((n for n, ln in enumerate(lines) if TYPE_DECL.match(ln)), None)
    out, n = [], (decl or 0) - 1
    while decl is not None and n >= 0 and len(out) < HEADER_LINES:
        s = lines[n].strip()
        if comment_text(lines[n]) is not None:
            out.append(n)
        elif s and not s.startswith("@"):
            break
        n -= 1
    return sorted(out)


def near_evidence_lines(f: dict, lead: str, n_lines: int) -> list[int]:
    """0-based lines within NEAR_LINES of a precise evidence line in the lead file (line-1 evidence is a whole-file cite).
    Class-level smells (evidence.REFINED_KINDS) get none: their evidence is routes / constructor / methods, and a marker
    comment there talks about that endpoint or method ('the body is intentionally NOT @Valid'), not about the class's
    design. For them a trade-off counts in the class header comment, PR text or commit message, as before exact
    evidence (their evidence used to start at line 1, which this scan skips)."""
    if f.get("kind") in REFINED_KINDS:
        return []
    out = set()
    for e in f.get("evidence") or []:
        if e.get("file") == lead and int(e.get("start", 1)) > 1:
            lo, hi = int(e["start"]) - 1 - NEAR_LINES, int(e.get("end", e["start"])) - 1 + NEAR_LINES
            out.update(range(max(0, lo), min(n_lines, hi + 1)))
    return sorted(out)


def quote_around(lines: list[str], n: int) -> str:
    """The marker comment line, continued by the next comment line when the sentence runs on."""
    text = comment_text(lines[n]) or ""
    if not text.endswith((".", ":", ";")) and n + 1 < len(lines) and comment_text(lines[n + 1]):
        text += " " + comment_text(lines[n + 1])
    return " ".join(text.split())[:QUOTE_CHARS]


def find_deliberate_comment(f: dict, sb) -> dict | None:
    """First marker comment in the lead file's header comment or near its evidence that also names the topic."""
    lead = (f.get("files") or [None])[0]
    blob = sb.blobs.get(lead) if lead else None
    if blob is None:
        return None
    lines = blob.decode("utf-8", "replace").splitlines()
    topic = topic_of(f["kind"])
    for n in sorted(set(header_comment_lines(lines)) | set(near_evidence_lines(f, lead, len(lines)))):
        text = comment_text(lines[n])
        window = " ".join(comment_text(lines[m]) or "" for m in range(max(0, n - 1), min(len(lines), n + 2)))
        if text and MARKER.search(text) and topic.search(window):
            return dict(source="code comment", quote=quote_around(lines, n), file=lead, line=n + 1,
                        cite=f"{lead}:{n + 1}", deliberate=True)
    return None


def read_commit_messages(repo: str, a: str, b: str) -> dict[str, str]:
    """sha -> full commit message for every non-merge commit A..B (one git call, no patches)."""
    out = git(repo, "log", f"{a}..{b}", "--no-merges", "--format=%H%x1f%B%x1e", check=False)
    msgs = {}
    for rec in out.split("\x1e"):
        sha, sep, body = rec.strip().partition("\x1f")
        if sep:
            msgs[sha] = body
    return msgs


def marker_sentences(message: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n\s*\n|\n\s*[-*] ", message)
    return [" ".join(p.split())[:QUOTE_CHARS] for p in parts if MARKER.search(p)]


def index_marker_commits(hist, messages: dict[str, str]) -> dict[str, list[tuple]]:
    """file -> [(date, sha, pr, sentence)] for commits whose message holds a marker sentence (most hold none)."""
    idx = defaultdict(list)
    for c in hist.commits:
        for s in marker_sentences(messages.get(c.sha, "")):
            for p in sorted(set(c.files)):
                idx[p].append((c.date, c.sha, c.pr, s))
    return {p: sorted(v) for p, v in idx.items()}


def class_name_of(path: str) -> str:
    return path.rsplit("/", 1)[-1].split(".", 1)[0]


def find_deliberate_commit(f: dict, marker_commits: dict) -> dict | None:
    """First marker sentence (by file order, then date) of a commit touching the finding's files that names one of them."""
    for p in (f.get("files") or [])[:5]:
        name = class_name_of(p)
        for date, sha, pr, sentence in marker_commits.get(p, []):
            if len(name) > 3 and re.search(r"\b" + re.escape(name) + r"\b", sentence):
                return dict(source="commit message", quote=sentence, sha=sha, pr=pr, date=date[:10],
                            cite=f"commit {sha[:10]}" + (f" (PR #{pr})" if pr else ""), deliberate=True)
    return None


def names_of_finding(f: dict) -> set[str]:
    """Words that tie a sentence to f: its module (whole and last segment), file class names, specific path segments."""
    names = set()
    module = f.get("module") or ""
    if module:
        names |= {module, module.rstrip("/").rsplit("/", 1)[-1]}
    for p in f.get("files") or []:
        names.add(class_name_of(p))
        names |= set(p.split("/")[:-1])
    return {n for n in names if len(n) > 3 and n.lower() not in GENERIC_SEGMENTS}


def is_naming_the_finding(sentence: str, names: set[str]) -> bool:
    return any(re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", sentence, re.I) for n in sorted(names))


def find_deliberate_pr_text(f: dict, pr: dict | None) -> dict | None:
    """First marker sentence of the PR body that names the finding's module, file or path; None otherwise."""
    if not pr or not pr.get("deliberate"):
        return None
    names = names_of_finding(f)
    sentences = pr.get("marker_sentences") or [pr.get("quote") or ""]
    quote = next((s for s in sentences if is_naming_the_finding(s, names)), None)
    return normalise_pr_rationale(dict(pr, quote=quote)) if quote else None


def normalise_pr_rationale(pr: dict) -> dict:
    return dict(pr, source="PR text", cite=f"PR #{pr['number']}")


def build_deliberate_finder(sb, hist, messages: dict[str, str], prs: dict):
    """f -> the documented trade-off for finding f (PR text, then code comment, then commit message) or None."""
    marker_commits = index_marker_commits(hist, messages)

    def find(f: dict) -> dict | None:
        return (find_deliberate_pr_text(f, prs.get(f["key"])) or find_deliberate_comment(f, sb)
                or find_deliberate_commit(f, marker_commits))
    return find
