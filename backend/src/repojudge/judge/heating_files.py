"""Heating up since A (P1 of the AI Twin Test, a list inside the AI-risk panel): which production files need attention
now, AI-marked or not.

Reads the AI-risk git facts (core/ai_commits: one numstat pass from 12 full months before A's month to B; every path
named as it is at B, so renames are followed). Counted changes = commits that are not automation and not bulk
(> archaeology.MAX_FILES files) and change lines of the file (a pure rename is not a change).
Candidates = production source files at B (code the judge parses, not tests, not lockfiles), minus translation
folders (i18n / locales / translations), tool config files (eslint.config.mjs, vitest.config.ts, ...) and
re-export-only files (barrels: only `export ... from` / `import` lines).
  old file heating up  existed at A; >= 6 changes after A; changes/month after A >= 2x before A (before = from the
                       window start to A). Ranked by the rise in changes/month. The real drift signal.
  new since A          born after A; >= 6 changes; ranked by changes/month since its first change.
Per shown file: rework = share of the lines its changes added (seeded sample of <= 12 first-parent changes with a full
30-day window) that were gone 30 days later (`git blame --reverse`, as in judge/ai_twin.py); changes whose commit also
touched a test file; share of AI-marked changes; share of the busiest developer (no names); the lines to open first =
the B-side hunk adding the most lines since A (old files) or since the file's first change (new files). One action
per row.
Per-file AI-marked vs unmarked comparisons are left out on purpose: with <= 30 changes per file they flip between
samples. Rework results are cached in <out>/heating_files_cache.json.gz. 0 LLM tokens.
"""
from __future__ import annotations

import calendar
from bisect import bisect_right
import gzip
import json
import os
import random
import re
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from repojudge.analysis.analyze import role
from repojudge.core.ai_commits import AUTOMATION_CLASSES, is_lockfile
from repojudge.core.parse import lang_of
from repojudge.judge.ai_twin import BLAME_WORKERS, DAY, OUTCOME_DAYS, SEED, count_reworked_lines, run_git_text
from repojudge.judge.archaeology import MAX_FILES

VERSION = 1
CACHE_VERSION = 1
CACHE_FILE = "heating_files_cache.json.gz"
MONTH = 30.4375 * DAY
MIN_CHANGES_AFTER, MIN_RATE_RATIO = 6, 2.0
TOP_OLD, TOP_NEW = 10, 5
REWORK_SAMPLE = 12
BARREL_CHECK_DEPTH = 40            # ranked candidates read at B to drop barrels before cutting to the top N
LOW_TEST_SHARE, HIGH_REWORK, HIGH_OWNER_SHARE = 0.25, 0.25, 0.6
TRANSLATION = re.compile(r"(?i)(^|/)(i18n|l10n|locales?|translations?)(/|$)")
TOOL_CONFIG = re.compile(r"(?i)(^|/)\.?(eslint|prettier|babel|jest|vite|vitest|webpack|rollup|karma|playwright|tsup|stylelint|"
                         r"commitlint|lint-staged|tailwind|postcss|storybook|cypress|turbo|nx)(rc)?(\.[\w-]+)*\.[cm]?[jt]s$")
CODE_LINE = re.compile(r"\b(function|class|const|let|var|return|if|for|while|interface|enum|def|public|private|protected)\b|=")
COMMENT = re.compile(r"//.*?$|/\*.*?\*/", re.S | re.M)
STRING = re.compile(r"'[^'\n]*'|\"[^\"\n]*\"")
HUNK = re.compile(r"(?m)^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass
class FileHeat:
    path: str
    existed_at_a: bool
    before: int = 0
    after: list = field(default_factory=list)   # [(time, sha, author, is_ai_marked, touched_tests)], newest first


def build_heating_files(repo: str, facts: dict, findings: list[dict], out_dir, workers: int = BLAME_WORKERS) -> dict:
    """judge.json `ai_risk.heating_files`. facts: the AI-risk git facts (see ai_risk.read_git_facts)."""
    t0 = time.time()
    a_time, b_time, since_time = facts["a"]["time"], facts["b"]["time"], parse_window_start(facts["since"])
    candidates, filtered = list_heating_candidates(facts["loc_at_b"])
    heat = collect_counted_changes_per_file(facts["commits"], candidates, set(facts["files_at_a"]))
    months = dict(before=round((a_time - since_time) / MONTH, 2), after=round((b_time - a_time) / MONTH, 2))
    old = rank_old_files_heating_up(heat, months)
    new = rank_new_files(heat, b_time)
    texts = read_texts_at(repo, facts["b"]["sha"], [h.path for h in old[:BARREL_CHECK_DEPTH] + new[:BARREL_CHECK_DEPTH]])
    old, new = drop_reexport_only_files(old, texts, filtered)[:TOP_OLD], drop_reexport_only_files(new, texts, filtered)[:TOP_NEW]
    timeline = read_first_parent_timeline(repo, facts["b"]["sha"], since_time)
    rework = load_cached_or_compute_file_rework(repo, old + new, timeline, Path(out_dir), workers)
    finding_of = map_primary_file_to_best_finding(findings)
    focus_of = find_most_changed_lines_per_file(repo, facts["a"]["sha"], facts["b"]["sha"], old, new)
    return dict(version=VERSION, status="ok", a=dict(sha=facts["a"]["sha"], date=facts["a"]["date"]), months=months,
                old=[describe_heating_row(h, "old", months, b_time, rework, finding_of, focus_of) for h in old],
                new=[describe_heating_row(h, "new", months, b_time, rework, finding_of, focus_of) for h in new],
                counts=dict(candidates=len(candidates), old_heating=len(old), new_files=len(new), **filtered),
                rules=dict(min_changes_after=MIN_CHANGES_AFTER, min_rate_ratio=MIN_RATE_RATIO, rework_sample=REWORK_SAMPLE,
                           top_old=TOP_OLD, top_new=TOP_NEW),
                seconds=round(time.time() - t0, 2))


def parse_window_start(since: str) -> int:
    return calendar.timegm(time.strptime(since, "%Y-%m-%d"))


# ---- candidates and changes ----

def list_heating_candidates(loc_at_b: dict[str, int]) -> tuple[set[str], dict]:
    """Production source files at B with > 0 lines; translation folders and tool config files counted and left out."""
    files = {p for p, n in loc_at_b.items() if n > 0 and is_production_source_path(p)}
    translations = {p for p in files if TRANSLATION.search(p)}
    configs = {p for p in files - translations if TOOL_CONFIG.search(p)}
    return files - translations - configs, dict(translation_files_left_out=len(translations),
                                                 tool_config_files_left_out=len(configs), reexport_only_files_left_out=0)


def is_production_source_path(path: str) -> bool:
    # tooling=False: TOOL_CONFIG below counts tool config files itself (reported as left out)
    return role(path, tooling=False) == "prod" and lang_of(path) is not None and not is_lockfile(path)


def is_counted_commit(c: dict) -> bool:
    """Not automation, not a bulk commit (renames, formatting, lint passes)."""
    return c["class"] not in AUTOMATION_CLASSES and len(c["numstat"]) <= MAX_FILES


def collect_counted_changes_per_file(commits: list[dict], candidates: set[str], files_at_a: set[str]) -> dict[str, FileHeat]:
    heat: dict[str, FileHeat] = {}
    for c in commits:
        if not is_counted_commit(c):
            continue
        paths = {p for p, added, deleted in c["numstat"] if added + deleted > 0}   # a pure rename is not a change
        touched_tests = any(role(p) == "test" for p in paths)
        for p in sorted(paths & candidates):
            h = heat.setdefault(p, FileHeat(p, existed_at_a=p in files_at_a))
            if c["after_a"]:
                h.after.append((c["time"], c["sha"], c["author"], c["is_ai_marked"], touched_tests))
            else:
                h.before += 1
    return heat


def rank_old_files_heating_up(heat: dict[str, FileHeat], months: dict) -> list[FileHeat]:
    """Existed at A, >= 6 changes after A, changes/month at least doubled; biggest rise first."""
    rows = []
    for h in heat.values():
        before, after = h.before / months["before"], len(h.after) / months["after"]
        if h.existed_at_a and len(h.after) >= MIN_CHANGES_AFTER and after >= MIN_RATE_RATIO * before and after > before:
            rows.append((after - before, h))
    return [h for _, h in sorted(rows, key=lambda x: (-x[0], x[1].path))]


def rank_new_files(heat: dict[str, FileHeat], b_time: int) -> list[FileHeat]:
    rows = [(compute_rate_since_birth(h, b_time), h) for h in heat.values()
            if not h.existed_at_a and len(h.after) >= MIN_CHANGES_AFTER]
    return [h for _, h in sorted(rows, key=lambda x: (-x[0], x[1].path))]


def compute_rate_since_birth(h: FileHeat, b_time: int) -> float:
    born = min(t for t, *_ in h.after)
    return len(h.after) / max(1.0, (b_time - born) / MONTH)


# ---- barrels ----

def read_texts_at(repo: str, sha: str, paths: list[str]) -> dict[str, str]:
    """File texts at `sha` via one `git cat-file --batch` (missing paths left out)."""
    paths = list(dict.fromkeys(p for p in paths if "\n" not in p))
    if not paths:
        return {}
    out = subprocess.run(["git", "-C", repo, "cat-file", "--batch"], check=True, capture_output=True,
                         input="".join(f"{sha}:{p}\n" for p in paths).encode()).stdout
    texts, pos = {}, 0
    for p in paths:
        end = out.index(b"\n", pos)
        header, pos = out[pos:end].split(), end + 1
        if len(header) != 3:
            continue
        size = int(header[2])
        texts[p] = out[pos:pos + size].decode("utf-8", errors="replace")
        pos += size + 1
    return texts


def is_reexport_only(text: str) -> bool:
    """A barrel: at least one `from '...'` and no line of code besides export/import lists."""
    lines = [ln.strip() for ln in COMMENT.sub("", text).splitlines() if ln.strip()]
    code = [STRING.sub("''", ln) for ln in lines]             # words inside module paths ('./zod-class') are not code
    return bool(lines) and any(" from " in ln or ln.startswith("export *") for ln in lines) and \
        not any(CODE_LINE.search(ln) for ln in code)


def drop_reexport_only_files(rows: list[FileHeat], texts: dict[str, str], filtered: dict) -> list[FileHeat]:
    kept = []
    for h in rows[:BARREL_CHECK_DEPTH]:
        if is_reexport_only(texts.get(h.path, "")):
            filtered["reexport_only_files_left_out"] += 1
        else:
            kept.append(h)
    return kept


# ---- rework per file (sampled, cached) ----

def read_first_parent_timeline(repo: str, b_sha: str, since_time: int) -> list[tuple[int, str]]:
    """[(committer time, sha)] of B's first-parent chain since the window start, oldest first."""
    since = time.strftime("%Y-%m-%d %H:%M:%S +0000", time.gmtime(since_time))
    out = subprocess.run(["git", "-C", repo, "log", b_sha, "--first-parent", f"--since={since}", "--format=%ct %H"],
                         capture_output=True, check=True).stdout.decode()
    rows = [(int(t), sha) for t, sha in (ln.split() for ln in out.splitlines() if ln.strip())]
    return sorted(rows, key=lambda x: x[0])


def head_at(timeline: list[tuple[int, str]], t: int) -> str:
    """Last first-parent commit at or before t."""
    return timeline[max(0, bisect_right(timeline, (t, "\uffff")) - 1)][1]


def list_rework_jobs(rows: list[FileHeat], timeline: list[tuple[int, str]]) -> list[tuple[str, str, str]]:
    """(path, sha, head 30 days later) for a seeded sample of <= 12 first-parent changes with a full window."""
    on_mainline, end = {sha for _, sha in timeline}, timeline[-1][0] if timeline else 0
    jobs = []
    for h in rows:
        changes = sorted((t, sha) for t, sha, *_ in h.after if sha in on_mainline and t + OUTCOME_DAYS * DAY <= end)
        picked = changes if len(changes) <= REWORK_SAMPLE else sorted(random.Random(SEED).sample(changes, REWORK_SAMPLE))
        jobs += [(h.path, sha, head_at(timeline, t + OUTCOME_DAYS * DAY)) for t, sha in picked]
    return jobs


def load_cached_or_compute_file_rework(repo: str, rows: list[FileHeat], timeline: list[tuple[int, str]], out_dir: Path,
                                       workers: int) -> dict[str, dict]:
    """path -> {gone, total, sampled}."""
    path, key = out_dir / CACHE_FILE, dict(repo=os.path.realpath(repo), version=CACHE_VERSION, days=OUTCOME_DAYS)
    cache = read_cache(path, key)
    jobs = list_rework_jobs(rows, timeline) if timeline else []
    missing = [j for j in jobs if ":".join(j) not in cache]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for job, counts in zip(missing, pool.map(lambda j: count_reworked_lines(repo, j[1], j[2], (j[0],)), missing)):
            cache[":".join(job)] = list(counts)
    if missing:
        write_cache(path, key, cache)
    out: dict[str, dict] = {h.path: dict(gone=0, total=0, sampled=0) for h in rows}
    for job in jobs:
        gone, total = cache[":".join(job)]
        r = out[job[0]]
        r["gone"], r["total"], r["sampled"] = r["gone"] + gone, r["total"] + total, r["sampled"] + 1
    return out


def read_cache(path: Path, key: dict) -> dict:
    try:
        data = json.loads(gzip.decompress(path.read_bytes()))
    except (OSError, EOFError, ValueError):
        return {}
    return dict(data.get("rework") or {}) if isinstance(data, dict) and data.get("key") == key else {}


def write_cache(path: Path, key: dict, cache: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(dict(key=key, rework=cache), separators=(",", ":"), sort_keys=True).encode()
    path.write_bytes(gzip.compress(data, mtime=0))


# ---- lines to open first ----

def find_most_changed_lines_per_file(repo: str, a_sha: str, b_sha: str, old: list[FileHeat],
                                     new: list[FileHeat]) -> dict[str, dict | None]:
    """path -> {start, end, added} at B: the hunk adding the most lines since A (old files) or since the file's first
    change after A (new files); None when no added line is found (the UI then opens line 1)."""
    bases = {h.path: a_sha for h in old} | {h.path: min(h.after)[1] for h in new if h.after}
    return {path: pick_largest_added_hunk(run_git_text(repo, "diff", "-U0", "--no-color", base, b_sha, "--", path))
            for path, base in bases.items()}


def pick_largest_added_hunk(diff: str) -> dict | None:
    """B-side line range of the hunk with the most added lines (first one on ties)."""
    best = None
    for m in HUNK.finditer(diff):
        start, count = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
        if count and (best is None or count > best["added"]):
            best = dict(start=start, end=start + count - 1, added=count)
    return best


# ---- rows and actions ----

def map_primary_file_to_best_finding(findings: list[dict]) -> dict[str, dict]:
    """primary file -> the best-placed judge finding on it (lowest position)."""
    best: dict[str, dict] = {}
    for f in findings or []:
        files = f.get("files") or []
        pos = f.get("position")
        if files and pos is not None and (files[0] not in best or pos < best[files[0]]["position"]):
            best[files[0]] = dict(id=f.get("id"), title=f.get("title"), position=pos)
    return best


def describe_heating_row(h: FileHeat, kind: str, months: dict, b_time: int, rework: dict, finding_of: dict,
                         focus_of: dict | None = None) -> dict:
    n = len(h.after)
    tests = sum(x[4] for x in h.after)
    ai = sum(x[3] for x in h.after)
    top_dev = Counter(x[2] for x in h.after).most_common(1)[0][1] if n else 0
    rw = rework.get(h.path, dict(gone=0, total=0, sampled=0))
    row = dict(file=h.path, kind=kind, changes_before=h.before, changes_after=n,
               rate_before=round(h.before / months["before"], 2) if kind == "old" else None,
               rate_after=round(n / months["after"], 2) if kind == "old" else round(compute_rate_since_birth(h, b_time), 2),
               rework_share=round(rw["gone"] / rw["total"], 4) if rw["total"] else None, rework_lines=rw["total"],
               rework_sampled=rw["sampled"], test_changes=tests, ai_changes=ai, ai_share=round(ai / n, 4) if n else None,
               top_developer_share=round(top_dev / n, 4) if n else None, finding=finding_of.get(h.path),
               focus=(focus_of or {}).get(h.path))
    row["action"] = choose_action(row)
    return row


def choose_action(row: dict) -> dict:
    """One action, first match wins: its judge finding; add tests; review rework; share knowledge; watch."""
    f, n = row["finding"], row["changes_after"]
    if f:
        return dict(kind="finding", text=f"Start with judge finding #{f['position']} on this file: its card says what to "
                                          "change (and offers a guardrail when one fits).")
    if n and row["test_changes"] / n < LOW_TEST_SHARE:
        return dict(kind="tests", text=f"Add tests: only {row['test_changes']} of {n} changes since A touched a test file.")
    if row["rework_share"] is not None and row["rework_share"] >= HIGH_REWORK:
        return dict(kind="rework", text=f"Review before more changes: {100 * row['rework_share']:.0f}% of the sampled "
                                         "added lines were reworked within 30 days.")
    if row["top_developer_share"] is not None and row["top_developer_share"] >= HIGH_OWNER_SHARE:
        return dict(kind="owner", text=f"Share knowledge: one developer made {100 * row['top_developer_share']:.0f}% of "
                                        "the changes since A.")
    what = "changes per month rose" if row["kind"] == "old" else "a new file that changes often"
    return dict(kind="watch", text=f"Watch: {what}, no other warning sign here.")


def markdown_lines(heating: dict | None) -> list[str]:
    """judge.md sub-section of the AI-risk section; nothing when the key is missing."""
    if not heating:
        return []
    L = ["", f"### Heating up since A ({(heating.get('a') or {}).get('date', '?')})", ""]
    if heating.get("status") != "ok":
        return L + [f"- Not computed: {heating.get('error') or heating.get('status')}"]
    c = heating["counts"]
    L.append(f"Production source files; left out: {c['translation_files_left_out']} translation files, "
             f"{c.get('tool_config_files_left_out', 0)} tool config files, {c['reexport_only_files_left_out']} re-export-only files. Months before A: {heating['months']['before']}, "
             f"after A: {heating['months']['after']}.")
    for kind, title in (("old", "Old files heating up (existed at A)"), ("new", "New since A (fastest-changing)")):
        L += ["", f"**{title}**", ""]
        L += [f"- `{r['file']}`: {describe_row_numbers(r)} -> {r['action']['text']}" for r in heating[kind]] or ["- none"]
    return L


def describe_row_numbers(r: dict) -> str:
    rate = (f"{r['rate_before']:.1f} -> {r['rate_after']:.1f} changes/month" if r["kind"] == "old"
            else f"{r['rate_after']:.1f} changes/month since its first change")
    rework = (f"{100 * r['rework_share']:.0f}% of added lines reworked in 30 d ({r['rework_sampled']} changes sampled)"
              if r["rework_share"] is not None else "rework not measured")
    return (f"{rate} · {rework} · {r['test_changes']} of {r['changes_after']} changes touched tests · "
            f"{100 * (r['ai_share'] or 0):.0f}% AI-marked · busiest developer {100 * (r['top_developer_share'] or 0):.0f}%")
