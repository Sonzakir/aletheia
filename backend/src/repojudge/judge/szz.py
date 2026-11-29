"""SZZ: which earlier commits wrote the lines that later bug fixes had to change (evidence only, DEC-002).

* B-SZZ (Sliwerski, Zimmermann & Zeller, MSR 2005; Kim et al. ASE 2006 for the noise filters): for every fix commit
  between A and B, take the lines it deleted or modified in production Java/TS files, skip blank, comment-only and
  import lines, and `git blame --porcelain -w` them at the fix's parent (git follows whole-file renames). Every blamed
  commit is a CANDIDATE bug-introducing commit. Lines blamed to merge commits or mass edits (bulk reformat / move) are
  skipped: those commits only re-touched the line.
* R-SZZ (Davies et al. 2014; best classic variant in Rosa et al. ICSE 2021): per fix, the most recent candidate.
* PR-SZZ (Bludau & Pretschner, SANER 2022): map each introducing commit to its PR through the squash title "(#123)",
  so the answer reads "introduced by PR #X".
Fix detection: archaeology's title regex, plus the PR labels bug / bugfix / security fix when the gh cache has the PR.
Plain SZZ is right about half the time on Java, so every result is labelled "suspected".
Work is capped (MAX_FIXES most recent fixes, MAX_FILES_PER_FIX, MAX_LINES_PER_FILE), blame runs in a thread pool, and
results are cached per fix in <out>/szz.json; output order is sorted, so re-runs are identical.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from repojudge.analysis.analyze import role as file_role
from repojudge.judge.archaeology import MAX_FILES, PR_NUM, code_of_line
from repojudge.llm import szz_rerank

VERSION = 1
MAX_FIXES = 500
MAX_FILES_PER_FIX = 20
MAX_LINES_PER_FILE = 80
MASS_FILES = 1000           # a blamed commit touching more files than this is a bulk edit, not an author of the line
                            # (Artemis squash-merges real feature PRs with 200+ files, so the bar is high)
REFORMAT_FILES = 30         # ... or more than this with a reformat / move / rename subject
REFORMAT = re.compile(r"\b(format|reformat|prettier|spotless|lint|eslint|checkstyle|rename|move|migrat\w*|license|copyright)\b", re.I)
FIX_LABELS = {"bug", "bugfix", "security fix"}
CODE_PATHS = ("*.java", "*.ts", "*.tsx")
BLAME_WORKERS = 8
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")
BLAME_HEADER = re.compile(r"^([0-9a-f]{40}) \d+ (\d+)(?: \d+)?$")
NOT_BEHAVIOUR = re.compile(r"^\s*(import\b|package\b|export\s+\*\s+from\b|\}\s*from\s+['\"])")


@dataclass
class FixLines:
    """The lines one fix deleted or modified, at the fix's parent: path -> [(line number, code)]."""
    sha: str
    date: str
    pr: int | None
    subject: str
    source: str                                   # "title" | "label"
    files: dict = field(default_factory=dict)


def _git(repo: str, *args: str, stdin: str | None = None) -> str:
    return subprocess.run(["git", "-C", repo, *args], input=stdin, capture_output=True, encoding="utf-8",
                          errors="replace").stdout


# ---------------------------------------------------------------- 1 which commits are fixes
def fix_source(commit, pr_labels: dict) -> str | None:
    """'title' (archaeology's fix regex), 'label' (a bug label on its PR in the gh cache) or None."""
    if commit.is_fix:
        return "title"
    labels = {x.lower() for x in pr_labels.get(commit.pr) or []}
    return "label" if labels & FIX_LABELS else None


def read_pr_labels_from_gh_cache(gh_data: dict) -> dict[int, list[str]]:
    """PR number -> labels for every PR the gh cache already holds (no network)."""
    out = {}
    for k, v in (gh_data or {}).items():
        if k.startswith("pr:") and isinstance(v, dict):
            out[int(k[3:])] = list(v.get("labels") or [])
    return out


def select_recent_fixes(hist, pr_labels: dict, limit: int = MAX_FIXES) -> list[tuple]:
    """(commit, source) for the `limit` most recent fix commits that are not bulk commits, oldest first."""
    fixes = [(c, fix_source(c, pr_labels)) for c in hist.commits if len(c.files) <= MAX_FILES]
    fixes = sorted(((c, s) for c, s in fixes if s), key=lambda cs: (cs[0].date, cs[0].sha))
    return fixes[-limit:] if limit else fixes


# ---------------------------------------------------------------- 2 the lines each fix changed
def is_production_code(path: str) -> bool:
    return path.endswith((".java", ".ts", ".tsx")) and file_role(path) == "prod"


def is_blamable_line(line: str) -> bool:
    """A deleted line that carries behaviour: not blank, not a comment, not an import / package line."""
    return bool(code_of_line(line)) and not NOT_BEHAVIOUR.match(line)


def read_deleted_lines_of_fixes(repo: str, shas: list[str]) -> dict[str, dict]:
    """One `git log -p --unified=0 -w` pass over all fixes: sha -> {old path: [(old line number, code)]}.
    Whitespace-only changes disappear with -w; added and deleted files are skipped."""
    if not shas:
        return {}
    out = _git(repo, "-c", "diff.renameLimit=0", "log", "--no-walk=unsorted", "--stdin", "-M", "-p", "--unified=0", "-w",
               "--no-color", "--format=##F##%H", "--", *CODE_PATHS, stdin="\n".join(shas) + "\n")
    return parse_deleted_lines(out)


def parse_deleted_lines(out: str) -> dict[str, dict]:
    res: dict[str, dict] = {}
    cur = path = None
    old_no, in_hdr = 0, False
    for line in out.splitlines():
        if line.startswith("##F##"):
            cur, path, in_hdr = line[5:], None, False
            res[cur] = {}
        elif line.startswith("diff --git "):
            path, in_hdr = None, True
        elif in_hdr and line.startswith("--- "):
            path = line[6:] if line.startswith("--- a/") else None
        elif in_hdr and line.startswith("+++ "):
            path = None if line.endswith("/dev/null") else path
        elif line.startswith("@@"):
            m = HUNK.match(line)
            old_no, in_hdr = (int(m.group(1)) if m else 0), False
        elif not in_hdr and line.startswith("-"):
            if cur and path and is_production_code(path) and is_blamable_line(line[1:]):
                res[cur].setdefault(path, []).append((old_no, line[1:].strip()[:200]))
            old_no += 1
    return {s: {p: ls[:MAX_LINES_PER_FILE] for p, ls in sorted(fs.items())[:MAX_FILES_PER_FIX]} for s, fs in res.items()}


# ---------------------------------------------------------------- 3 blame them at the fix's parent
def line_ranges(numbers: list[int]) -> list[tuple[int, int]]:
    """[3, 4, 5, 9] -> [(3, 5), (9, 9)] (one -L per range, so one blame call per file)."""
    out = []
    for n in sorted(set(numbers)):
        if out and n == out[-1][1] + 1:
            out[-1] = (out[-1][0], n)
        else:
            out.append((n, n))
    return out


def blame_lines_at_parent(repo: str, fix_sha: str, path: str, numbers: list[int]) -> dict[int, str]:
    """old line number -> blamed commit sha ('' for boundary / root commits, which are skipped)."""
    args = ["blame", "--porcelain", "-w"]
    for s, e in line_ranges(numbers):
        args += ["-L", f"{s},{e}"]
    return parse_blame_porcelain(_git(repo, *args, f"{fix_sha}^", "--", path))


def parse_blame_porcelain(out: str) -> dict[int, str]:
    got, cur, cur_line, boundary = {}, None, 0, set()
    for line in out.splitlines():
        m = BLAME_HEADER.match(line)
        if m:
            cur, cur_line = m.group(1), int(m.group(2))
        elif line == "boundary" and cur:
            boundary.add(cur)
        elif line.startswith("\t") and cur:
            got[cur_line] = cur
    return {n: ("" if s in boundary else s) for n, s in got.items()}


def blame_fix(repo: str, fx: FixLines) -> dict:
    """path -> [[line, blamed sha, code]] for one fix (sha '' = boundary, dropped later)."""
    res = {}
    for path, lines in fx.files.items():
        blamed = blame_lines_at_parent(repo, fx.sha, path, [n for n, _ in lines])
        res[path] = [[n, blamed.get(n, ""), code] for n, code in lines]
    return res


# ---------------------------------------------------------------- 4 facts about the blamed commits
def read_commit_facts(repo: str, shas: list[str]) -> dict[str, dict]:
    """sha -> date, subject, PR, files changed, parents, mass (bulk edit or merge)."""
    if not shas:
        return {}
    out = _git(repo, "log", "--no-walk=unsorted", "--stdin", "--format=##K##%H|%P|%cI|%s", "--shortstat",
               stdin="\n".join(shas) + "\n")
    facts, cur = {}, None
    for line in out.splitlines():
        if line.startswith("##K##"):
            sha, parents, date, subject = line[5:].split("|", 3)
            m = PR_NUM.search(subject)
            cur = facts[sha] = dict(date=date, subject=subject[:160], pr=int(m.group(1)) if m else None,
                                    parents=len(parents.split()), files_changed=0)
        elif cur is not None and "file" in line and "changed" in line:
            cur["files_changed"] = int(line.split()[0])
    for f in facts.values():
        f["mass"] = is_mass_commit(f)
    return facts


def is_mass_commit(f: dict) -> bool:
    """Merges, bulk edits, and reformat / move / rename commits only re-touch lines: never the author of a bug."""
    return f["parents"] > 1 or f["files_changed"] > MASS_FILES or (
        f["files_changed"] > REFORMAT_FILES and bool(REFORMAT.search(f["subject"])))


# ---------------------------------------------------------------- 5 B-SZZ, R-SZZ, PR-SZZ per fix
def build_fix_record(fx: FixLines, blamed: dict, facts: dict) -> dict:
    """Candidates (B-SZZ), the most recent one (R-SZZ) and its PR (PR-SZZ). Lines blamed to boundary or mass
    commits are kept in `files` but marked skipped."""
    files, cands = {}, set()
    skipped = 0
    for path, rows in sorted(blamed.items()):
        files[path] = rows
        for _, sha, _ in rows:
            if sha and sha in facts and not facts[sha]["mass"]:
                cands.add(sha)
            else:
                skipped += 1
    cands_sorted = sorted(cands, key=lambda s: (facts[s]["date"], s))
    intro = cands_sorted[-1] if cands_sorted else None
    return dict(sha=fx.sha, date=fx.date, pr=fx.pr, subject=fx.subject[:160], source=fx.source, files=files,
                candidates=cands_sorted, skipped_lines=skipped, introducing=intro,
                introducing_pr=facts[intro]["pr"] if intro else None)


def read_cache(path: Path) -> dict:
    try:
        d = json.loads(path.read_text())
        return d if d.get("version") == VERSION else {}
    except (OSError, ValueError):
        return {}


def run_szz(repo: str, hist, out: Path, gh_data: dict | None = None, limit: int = MAX_FIXES,
            workers: int = BLAME_WORKERS) -> dict:
    """B-SZZ + R-SZZ + PR-SZZ for the fixes between A and B. Writes <out>/szz.json (also the per-fix cache)."""
    t0 = time.time()
    cache = read_cache(Path(out) / "szz.json")
    cached = {f["sha"]: f for f in cache.get("fixes", [])}
    fixes = select_recent_fixes(hist, read_pr_labels_from_gh_cache(gh_data or {}), limit)
    fresh = read_and_blame_fixes(repo, [cs for cs in fixes if cs[0].sha not in cached], workers)
    facts = read_missing_commit_facts(repo, cache.get("commits", {}), fresh)
    records = [cached.get(c.sha) or build_fix_record(*fresh[c.sha], facts) for c, _ in fixes]
    result = build_szz_result(hist, records, facts, sum(c.sha in cached for c, _ in fixes), round(time.time() - t0, 1))
    write_szz_json(Path(out), result)
    return result


def read_and_blame_fixes(repo: str, fixes: list[tuple], workers: int) -> dict[str, tuple]:
    """sha -> (FixLines, blamed rows per file); one diff pass for all fixes, blame calls in a thread pool."""
    deleted = read_deleted_lines_of_fixes(repo, [c.sha for c, _ in fixes])
    fls = [FixLines(c.sha, c.date, c.pr, c.subject, s, deleted.get(c.sha, {})) for c, s in fixes]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        blamed = list(ex.map(lambda f: blame_fix(repo, f), fls))
    return {f.sha: (f, b) for f, b in zip(fls, blamed)}


def read_missing_commit_facts(repo: str, known: dict, fresh: dict) -> dict:
    """Commit facts from the cache plus one `git log --no-walk` pass for every newly blamed commit."""
    facts = dict(known)
    new = sorted({s for _, b in fresh.values() for rows in b.values() for _, s, _ in rows if s and s not in facts})
    facts.update(read_commit_facts(repo, new))
    return facts


def build_szz_result(hist, records: list[dict], facts: dict, n_cached: int, seconds: float) -> dict:
    used = sorted({s for r in records for s in r["candidates"]})
    n_title = sum(1 for c in hist.commits if c.is_fix)
    return dict(version=VERSION, a=hist.a, b=hist.b, fixes=records, commits={s: facts[s] for s in used},
                summary=summarize_szz(records, facts, hist, n_title, n_cached, seconds))


def write_szz_json(out: Path, result: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "szz.json").write_text(json.dumps(result, indent=1, sort_keys=True))


def summarize_szz(records: list[dict], facts: dict, hist, n_title_fixes: int, n_cached: int, seconds: float) -> dict:
    in_window = {c.sha for c in hist.commits}
    intro = sorted({r["introducing"] for r in records if r["introducing"]})
    cands = sorted({s for r in records for s in r["candidates"]})
    by_pr = Counter(r["introducing_pr"] for r in records if r["introducing_pr"])
    with_lines = [r for r in records if any(r["files"].values())]
    return dict(
        method="B-SZZ (blame -w at the fix's parent) + R-SZZ (most recent candidate) + PR-SZZ (squash title)",
        label="suspected (plain SZZ is right about half the time on Java)",
        fixes_detected_by_title=n_title_fixes, fixes_analysed=len(records), cap=MAX_FIXES,
        fixes_with_blamable_lines=len(with_lines), fixes_with_introducer=sum(1 for r in records if r["introducing"]),
        lines_blamed=sum(len(rows) for r in records for rows in r["files"].values()),
        lines_skipped_mass_or_boundary=sum(r["skipped_lines"] for r in records),
        candidate_commits=len(cands), introducing_commits=len(intro),
        introducing_in_a_to_b=sum(1 for s in intro if s in in_window),
        introducing_mapped_to_pr=sum(1 for s in intro if facts.get(s, {}).get("pr")),
        share_mapped_to_pr=round(sum(1 for s in intro if facts.get(s, {}).get("pr")) / len(intro), 3) if intro else None,
        top_introducing_prs=[dict(pr=p, later_fixes=n, subject=_subject_of_pr(p, records, facts))
                             for p, n in sorted(by_pr.items(), key=lambda x: (-x[1], x[0]))[:10]],
        cached_fixes=n_cached, seconds=seconds)


def _subject_of_pr(pr: int, records: list[dict], facts: dict) -> str:
    sha = next((r["introducing"] for r in records if r["introducing_pr"] == pr), None)
    return facts.get(sha, {}).get("subject", "") if sha else ""


# ---------------------------------------------------------------- 6 evidence for findings (never a verdict)
def forward_path(path: str, renames: dict) -> str:
    """Follow A..B renames old -> new to the path at B (bounded, so a rename cycle cannot loop)."""
    for _ in range(20):
        nxt = renames.get(path)
        if not nxt or nxt == path:
            break
        path = nxt
    return path


def index_fixes_by_file(szz: dict, renames: dict) -> dict[str, list[tuple]]:
    """path at B -> sorted [(fix sha, fix date, introducing sha, introducing PR)] from the blamed lines in that file."""
    commits = szz.get("commits", {})
    idx = defaultdict(set)
    for r in szz.get("fixes", []):
        for path, rows in r["files"].items():
            for _, sha, _ in rows:
                if sha in commits:
                    idx[forward_path(path, renames)].add((r["sha"], r["date"], sha, commits[sha]["pr"]))
    return {p: sorted(v) for p, v in sorted(idx.items())}


def szz_evidence_for_files(files: list[str], idx: dict, commits: dict) -> dict | None:
    """'N later fixes trace back to PR #X that introduced this code' for one finding's files (suspected)."""
    rows = sorted({r for p in files for r in idx.get(p, [])})
    if not rows:
        return None
    fixes = sorted({r[0] for r in rows})
    per_pr = defaultdict(set)
    for fix, _, sha, pr in rows:
        per_pr[pr if pr else "commit " + sha[:8]].add(fix)
    lead, lead_fixes = sorted(per_pr.items(), key=lambda kv: (-len(kv[1]), str(kv[0])))[0]
    sha = next(r[2] for r in rows if (r[3] if r[3] else "commit " + r[2][:8]) == lead)
    who = f"PR #{lead}" if isinstance(lead, int) else lead
    text = (f"{len(lead_fixes)} later fix(es) trace back to {who} ({commits[sha]['date'][:10]}) that introduced this code; "
            f"{len(fixes)} fix(es) since A changed lines first written in {len(per_pr)} PR(s)/commit(s) (SZZ, suspected)")
    return dict(text=text, fixes=len(fixes), introducing_pr=lead if isinstance(lead, int) else None,
                introducing_sha=sha, fixes_from_lead=len(lead_fixes), introducers=len(per_pr),
                fix_shas=fixes[:10], label="suspected")


def annotate_findings_with_szz(findings: list[dict], szz: dict, renames: dict) -> int:
    """Adds f['szz'] (and appends its text to an EXISTING history witness). Never adds a witness, never changes
    verdicts or ranking criteria (DEC-002: bugs stay extra evidence). Returns the number of findings annotated."""
    idx = index_fixes_by_file(szz, renames)
    n = 0
    for f in findings:
        ev = szz_evidence_for_files(f.get("files") or [], idx, szz.get("commits", {}))
        if not ev:
            continue
        f["szz"] = ev
        hw = (f.get("witnesses") or {}).get("history")
        if hw:
            f["witnesses"] = dict(f["witnesses"], history=dict(hw, why=hw["why"] + "; " + ev["text"], szz=ev))
        n += 1
    return n


def markdown_lines(s: dict | None, top: list[dict], rerank: dict | None = None) -> list[str]:
    """judge.md section from the SZZ summary: what SZZ found, labelled suspected, plus the LLM4SZZ status line."""
    if not s:
        return []
    L = ["## Bug archaeology (SZZ, suspected)", "",
         f"- {s['method']}. {s['label']}.",
         f"- {s['fixes_analysed']} fix commits analysed (cap {s['cap']}, most recent first; {s['fixes_detected_by_title']} found by title); "
         f"{s['fixes_with_blamable_lines']} changed production Java/TS lines, {s['lines_blamed']} lines blamed "
         f"({s['lines_skipped_mass_or_boundary']} skipped: merge, bulk/reformat or root commits).",
         f"- {s['candidate_commits']} candidate introducing commits (B-SZZ); {s['introducing_commits']} most-recent introducers (R-SZZ), "
         f"{s['introducing_in_a_to_b']} of them between A and B; {s['introducing_mapped_to_pr']} mapped to a PR "
         f"({round(100 * (s['share_mapped_to_pr'] or 0))}%, PR-SZZ).",
         "- Bugs stay extra evidence (DEC-002): SZZ never creates, removes or ranks a finding."]
    if s["top_introducing_prs"]:
        L.append("- PRs whose code later fixes changed most: " + "; ".join(
            f"#{x['pr']} ({x['later_fixes']} fixes) {x['subject'][:70]}" for x in s["top_introducing_prs"][:5]))
    for f in top:
        if f.get("szz"):
            L.append(f"- Top finding **{f['title'][:70]}**: {f['szz']['text']}.")
    return L + (szz_rerank.markdown_lines(rerank) if rerank else [""])
