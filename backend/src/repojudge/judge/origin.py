"""Which PR caused a finding? (deterministic, git only, no LLM, no network)

For each covered finding we look at its file between A and B:
- every commit (PR) that touched the file, oldest first, with the file read before and after that commit;
- the numbers the finding's detectors look at (routes, injected services, WMC, LOC, entity types, ...);
- a commit that pushed one of those numbers up is "caused by", one that pushed it down is "improved by".
Import-based findings (crossing, unstable interface, ...) also count the import lines a PR added or removed
(Step 2 import events). Hidden-coupling findings list the PRs that changed the file together with its partner.
Formatting-only commits (archaeology.cosmetic) are skipped and counted.

Fallback: when no PR since A changed a number, `git blame -w -M -C` on the cited lines says which commit last
wrote them ("last touched by"); blame alone is not used for attribution, because a reformat PR would own lines it
did not design (Artemis #4007 owns most route lines of FileUploadSubmissionResource).

Authors are left out unless show_authors=True: a finding names a change, not a person.
Only fields are added; finding ids, ranking and the result hash do not change.
"""
from __future__ import annotations

import re
import subprocess
from collections import defaultdict

from repojudge.core.parse import extract_functions, extract_imports, lang_of
from repojudge.judge.roles import HTTP_TYPES, PERSISTENCE_API, QUERY, SQL_TOKENS, route_lines

PR_NUM = re.compile(r"\(#(\d+)\)")
OWN_PR_AT_END = re.compile(r"\(#(\d+)\)\s*$")   # a revert's own PR: `Revert "Fix x (#5)" (#7)` -> 7
MAX_COMMITS = 40          # per file; newest are kept when a file has more
MAX_CAUSES = 3
MAX_IMPROVEMENTS = 2

METRICS_OF = {             # detector -> numbers it is built on (higher = worse for all of them)
    "promiscuous_controller": ("routes", "services"),
    "brain_controller": ("wmc",),
    "god_class": ("wmc", "loc"),
    "fat_repository": ("entities",),
    "brain_repository": ("query_complexity",),
    "meddling_service": ("persistence_api",),
    "layer_leak": ("http_types",),
}
IMPORT_KINDS = {"crossing", "unstable_interface", "rule_divergence", "layer_leak", "spreading_module"}
COCHANGE_KINDS = {"modularity_violation"}
LABEL = {"routes": "routes", "services": "injected services", "wmc": "complexity (WMC)", "loc": "lines",
         "entities": "entity types", "query_complexity": "@Query complexity", "persistence_api": "persistence API imports",
         "http_types": "HTTP type imports", "imports": "import lines"}


# ---------- reading blobs

class BlobReader:
    """One `git cat-file --batch` process for all reads (fast on Windows too)."""

    def __init__(self, repo: str):
        self.proc = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE)
        self.cache: dict[str, bytes | None] = {}

    def read(self, rev: str, path: str) -> bytes | None:
        key = f"{rev}:{path}"
        if key in self.cache:
            return self.cache[key]
        self.proc.stdin.write(key.encode() + b"\n")
        self.proc.stdin.flush()
        header = self.proc.stdout.readline().split()
        data = None
        if len(header) == 3 and header[1] == b"blob":
            data = self.proc.stdout.read(int(header[2]) + 1)[:-1]
        self.cache[key] = data
        return data

    def close(self):
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.wait()


# ---------- numbers of one file

def file_metrics(path: str, src: bytes | None) -> dict[str, int]:
    """The detector inputs of one file version, computed the same way as roles.class_infos (file-local only)."""
    if src is None:
        return {}
    lang = lang_of(path)
    if lang not in ("java", "typescript", "tsx", "vue"):  # vue: parse.py reads its <script> blocks
        return {}
    text = src.decode("utf-8", "replace")
    imports, _ = extract_imports(lang, src)
    raws = [raw for raw, _line in imports]
    m = dict(loc=src.count(b"\n") + (0 if src.endswith(b"\n") or not src else 1),
             wmc=sum(fn.ccn for fn in extract_functions(path, src)), imports=len(raws))
    if lang == "java":
        m["routes"] = len(route_lines(text))
        m["services"] = len({r for r in raws if ".service." in r and r.rsplit(".", 1)[-1].endswith("Service")})
        m["entities"] = len({r for r in raws if ".domain." in r and r.rsplit(".", 1)[-1][:1].isupper()})
        m["persistence_api"] = len(PERSISTENCE_API.findall(text))
        m["http_types"] = len(HTTP_TYPES.findall(text))
        m["query_complexity"] = sum(len(SQL_TOKENS.findall(q.group(1))) for q in QUERY.finditer(text))
    else:
        m["services"] = len({r for r in raws if r.endswith(".service") or r.endswith("-service")})
    return m


def metric_keys(f: dict) -> list[str]:
    keys = []
    for d in f.get("detectors") or [f.get("kind")]:
        for k in METRICS_OF.get(d, ()):
            if k not in keys:
                keys.append(k)
        if d in IMPORT_KINDS and "imports" not in keys:
            keys.append("imports")
    return keys


# ---------- history helpers

def past_names(path: str, renames: dict) -> set[str]:
    """All paths the file had between A and B (renames map old -> new)."""
    names, grew = {path}, True
    while grew:
        grew = False
        for old, new in renames.items():
            if new in names and old not in names:
                names.add(old)
                grew = True
    return names


def commits_touching(hist, names: set[str]) -> list:
    hits = [c for c in hist.commits if names & set(c.files)]
    return sorted(hits, key=lambda c: (c.date, c.sha))[-MAX_COMMITS:]


def path_in(commit, names: set[str]) -> str:
    return sorted(names & set(commit.files))[0]


def pr_of_subject(subject: str) -> int | None:
    """PR number of a squash title "... (#123)". A revert quotes the reverted title, so only its own trailing
    number counts: `Revert "Fix x (#5)"` maps to no PR, `Revert "Fix x (#5)" (#7)` to PR 7."""
    subject = subject or ""
    m = (OWN_PR_AT_END if is_revert_subject(subject) else PR_NUM).search(subject)
    return int(m.group(1)) if m else None


def is_revert_subject(subject: str) -> bool:
    return subject.lstrip().lower().startswith("revert")


def authors_of(repo: str, shas: list[str]) -> dict[str, str]:
    if not shas:
        return {}
    out = subprocess.run(["git", "-C", repo, "show", "-s", "--format=%H|%an", *sorted(set(shas))],
                         capture_output=True, encoding="utf-8", errors="replace")
    return dict(line.split("|", 1) for line in out.stdout.splitlines() if "|" in line)


# ---------- attribution

def describe(delta: dict[str, int]) -> str:
    return ", ".join(f"{'+' if v > 0 else ''}{v} {LABEL.get(k, k)}" for k, v in delta.items() if v)


def change_entry(c, delta: dict, kind: str) -> dict:
    return dict(sha=c.sha, short=c.sha[:8], date=c.date[:10], pr=c.pr, title=c.subject[:120], ai_trailer=c.ai_trailer,
                delta=delta, what=describe(delta) if delta else kind)


def metric_changes(f: dict, path: str, hist, blobs: BlobReader) -> tuple[list[dict], list[dict], int, dict, dict]:
    """Per commit: how the finding's numbers moved. Returns caused, improved, skipped-cosmetic, value at A, at B."""
    keys = [k for k in metric_keys(f) if k != "imports"]
    names = past_names(path, hist.renames)
    caused, improved, cosmetic = [], [], 0
    for c in commits_touching(hist, names):
        p = path_in(c, names)
        if p in c.cosmetic:
            cosmetic += 1
            continue
        before = file_metrics(p, blobs.read(c.sha + "^", p) or _renamed_parent(c, p, hist, blobs))
        after = file_metrics(p, blobs.read(c.sha, p))
        delta = {k: after.get(k, 0) - before.get(k, 0) for k in keys if after.get(k, 0) != before.get(k, 0)}
        if any(v > 0 for v in delta.values()):
            caused.append(change_entry(c, {k: v for k, v in delta.items() if v > 0}, "grew"))
        elif delta and all(v < 0 for v in delta.values()):
            improved.append(change_entry(c, delta, "shrank"))
    at_a = file_metrics(path, _at(hist.a, names, blobs))
    at_b = file_metrics(path, blobs.read(hist.b, path))
    return caused, improved, cosmetic, {k: at_a.get(k, 0) for k in keys}, {k: at_b.get(k, 0) for k in keys}


def _renamed_parent(c, p: str, hist, blobs: BlobReader) -> bytes | None:
    for old, new in sorted(hist.renames.items()):
        if new == p:
            data = blobs.read(c.sha + "^", old)
            if data is not None:
                return data
    return None


def _at(rev: str, names: set[str], blobs: BlobReader) -> bytes | None:
    for n in sorted(names):
        data = blobs.read(rev, n)
        if data is not None:
            return data
    return None


def import_changes(path: str, hist) -> list[dict]:
    """PRs that added import lines to the file (Step 2 events; moved imports are not counted as new)."""
    names = past_names(path, hist.renames)
    by_commit = hist.by_sha()
    born = defaultdict(int)
    for e in hist.events:
        if e.file in names and e.kind == "born":
            born[e.sha] += 1
    out = [change_entry(by_commit[s], {"imports": n}, "imports") for s, n in born.items() if s in by_commit]
    return sorted(out, key=lambda x: (-x["delta"]["imports"], x["date"], x["sha"]))


def cochange_commits(f: dict, path: str, hist) -> list[dict]:
    names = past_names(path, hist.renames)
    partners = set()
    for q in (f.get("files") or [])[1:]:
        partners |= past_names(q, hist.renames)
    out = []
    for c in commits_touching(hist, names):
        if partners & set(c.changed_files()):
            out.append(change_entry(c, {}, "changed together with a partner file"))
    return out


def blame_fallback(repo: str, b: str, f: dict, path: str) -> list[dict]:
    """`git blame -w -M -C` on the first cited range: which commits last wrote those lines (not attribution)."""
    ev = next((e for e in f.get("evidence") or [] if e.get("file") == path), None)
    if not ev:
        return []
    lo, hi = int(ev.get("start") or 1), int(ev.get("end") or ev.get("start") or 1)
    out = subprocess.run(["git", "-C", repo, "blame", "-w", "-M", "-C", "--line-porcelain", f"-L{lo},{hi}", b, "--", path],
                         capture_output=True, encoding="utf-8", errors="replace")
    meta, lines = {}, defaultdict(int)
    sha = None
    for line in out.stdout.splitlines():
        m = re.match(r"^([0-9a-f]{40}) \d+ \d+", line)
        if m:
            sha = m.group(1)
            meta.setdefault(sha, {})
        elif sha and line.startswith("committer-time "):
            meta[sha]["time"] = int(line.split()[1])
        elif sha and line.startswith("summary "):
            meta[sha]["summary"] = line[8:]
        elif sha and line.startswith("\t"):
            lines[sha] += 1
    res = [dict(sha=s, short=s[:8], pr=pr_of_subject(meta[s].get("summary")), title=(meta[s].get("summary") or "")[:120],
                lines=n) for s, n in lines.items()]
    return sorted(res, key=lambda x: (-x["lines"], x["sha"]))[:3]


def origin_of(f: dict, repo: str, hist, blobs: BlobReader) -> dict | None:
    files = f.get("files") or []
    if not files or lang_of(files[0]) not in ("java", "typescript", "tsx", "vue"):
        return None
    path = files[0]
    caused, improved, cosmetic, at_a, at_b = metric_changes(f, path, hist, blobs)
    kinds = set(f.get("detectors") or [f.get("kind")])
    if kinds & IMPORT_KINDS:
        caused += [x for x in import_changes(path, hist) if x["sha"] not in {c["sha"] for c in caused}]
    together = cochange_commits(f, path, hist) if kinds & COCHANGE_KINDS else []
    order = metric_keys(f)          # main number first (routes before lines), so lines never outweigh it
    caused = sorted(caused, key=lambda x: (tuple(-x["delta"].get(k, 0) for k in order), x["date"], x["sha"]))
    o = dict(file=path, caused_by=caused[:MAX_CAUSES], caused_more=max(0, len(caused) - MAX_CAUSES),
             improved_by=sorted(improved, key=lambda x: (sum(x["delta"].values()), x["date"]))[:MAX_IMPROVEMENTS],
             changed_together=together[:MAX_CAUSES], cosmetic_skipped=cosmetic, at_a=at_a, at_b=at_b,
             existed_at_a=bool(at_a) and any(at_a.values()) and f.get("genealogy") != "born",
             method="metric diff per commit A..B (formatting-only commits skipped)")
    if not caused and not together:
        o["last_touched_by"] = blame_fallback(repo, hist.b, f, path)
        o["method"] += "; no PR since A changed these numbers -> git blame -w -M -C on the cited lines"
    return o


def attach_origins(findings: list[dict], repo: str, hist, show_authors: bool = False) -> int:
    """Adds f['origin'] to every given finding. Returns how many got one."""
    blobs = BlobReader(repo)
    n = 0
    try:
        for f in findings:
            o = origin_of(f, repo, hist, blobs)
            if o is not None:
                f["origin"] = o
                n += 1
    finally:
        blobs.close()
    if show_authors:
        add_authors(findings, repo)
    return n


def add_authors(findings: list[dict], repo: str) -> None:
    entries = [e for f in findings if f.get("origin")
               for key in ("caused_by", "improved_by", "changed_together", "last_touched_by")
               for e in f["origin"].get(key) or []]
    names = authors_of(repo, [e["sha"] for e in entries])
    for e in entries:
        if e["sha"] in names:
            e["author"] = names[e["sha"]]


def markdown_lines(f: dict, pr_url=None) -> list[str]:
    o = f.get("origin")
    if not o:
        return []

    def ref(e):
        label = f"PR #{e['pr']}" if e.get("pr") else f"commit {e['short']}"
        if e.get("pr") and pr_url:
            label = f"[{label}]({pr_url(e['pr'])})"
        who = f" by {e['author']}" if e.get("author") else ""
        return f"{label} ({e['date']}{who}): {e['what']}" if e.get("date") else f"{label}"

    L = []
    if o["caused_by"]:
        more = f" (+{o['caused_more']} more)" if o["caused_more"] else ""
        L.append("- **Caused by:** " + "; ".join(ref(e) for e in o["caused_by"]) + more)
    if o["changed_together"]:
        L.append("- **Changed together in:** " + "; ".join(ref(e) for e in o["changed_together"]))
    if o["improved_by"]:
        L.append("- **Improved by:** " + "; ".join(ref(e) for e in o["improved_by"]))
    if o.get("existed_at_a"):
        L.append("- **Existed before A:** " + ", ".join(f"{LABEL.get(k, k)} {o['at_a'][k]} -> {o['at_b'][k]}"
                                                       for k in o["at_a"]))
    if o.get("last_touched_by"):
        L.append("- **Last touched by (git blame, not proof of cause):** "
                 + "; ".join((f"PR #{e['pr']}" if e.get("pr") else f"commit {e['short']}") + f" ({e['lines']} lines)"
                             for e in o["last_touched_by"]))
    return L
