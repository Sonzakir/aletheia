"""AI Twin Test (add-on block of the AI-risk panel): is the AI-marked risk real here, or is it *who* and *where*?

Each AI-marked commit after A (human author, >= 1 added source line) gets a "twin": an unmarked commit by the SAME
author (e-mail), in the same area, with added source lines within x2, within +-90 days; nearest by
|log(size ratio)| + days/90; a twin may serve several AI-marked commits. Only pairs whose two 30-day windows end
before B are analysed. History = first-parent commits of B (merges as their first-parent diff).

Port of the frozen pre-registration (vault `06-Agents/runs/assets/ai-twin-prereg-2026-11-28-Soner/twin_all.py`,
sha256 d42310bc...): same groups, time rule, outcomes, matching rule and seeds (random.Random(7) for the samples; one
numpy default_rng(7) for the 2,000 bootstrap resamples, drawn in the script's order: per outcome the author-grouped
CI, then the per-pair CI; then the naive rows). Groups, "after A" and areas: judge/ai_twin_rules.py.
Outcomes per commit:
  O1 (primary) share of the commit's added non-blank source lines deleted or changed within 30 days
     (`git blame --reverse --first-parent c..head(c + 30 days)`, first 15 source files, first 200 line ranges each);
  O2 a fix/bug/hotfix/regression/revert-titled commit touches one of the same files within 30 days;
  O3 test and non-test source files changed together;   O4 added source lines (balance check).
CI: 95%, bootstrap over authors (each resampled author brings all their pairs). The per-pair CI is kept only to
show how much grouping by author widens it.
Verdict (pre-registered): "insufficient data" if < 100 pairs or the minimum detectable effect > 10 pts; else
"difference" if the author-grouped CI of O1 excludes 0; else "no detectable difference" + upper bound (the CI's
upper end). Minimum detectable effect (fixed before the Artemis run) = (1.96 + 0.84) x SE with SE = CI width /
(2 x 1.96): the gap this sample finds with 80% power at 5% two-sided. Exploratory gate, added after the
pre-registration: also "insufficient data" with fewer than 10 developers in the pairs.
Differences from the frozen script, all listed in the panel caveats (write_twin_caveats): areas (product rules:
package folder of the commit's own tree + language), the developer gate, history start time of day, and the
additions it never had (sensitivity lines, balance table, example pairs, loose-tier rework sample).
O1 values are cached per (commit, head after 30 days) in <out>/ai_twin_cache.json.gz, parsed commits per (B, window,
rules, record fields) in <out>/ai_twin_commits_cache.json.gz. 0 LLM tokens.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import random
import re
import subprocess
import time
from bisect import bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Callable

import numpy as np

from repojudge.core.ai_commits import FIELD_SEP, RECORD_SEP, describe_commit
from repojudge.judge.ai_twin_rules import (BUILD_FILES, FROZEN_REGEXES, LANGUAGE_FAMILY, PRODUCT_AREA_TEXT, TwinRules,
                                           build_product_rules, compute_after_a_time, compute_history_start,
                                           format_git_time, is_ai_tool_author, is_frozen_lockfile)

VERSION = 2
CACHE_VERSION = 2          # parsed commits; 2: frozen groups, per-commit-tree areas, key carries the record's fields
REWORK_CACHE_VERSION = 1   # O1 per (commit, head): independent of groups and areas, so older caches stay valid
CACHE_FILE = "ai_twin_cache.json.gz"   # git-ignored with the rest of the out dir
COMMITS_CACHE_FILE = "ai_twin_commits_cache.json.gz"
DAY = 86400
STRICT_DAYS, LOOSE_DAYS, OUTCOME_DAYS = 90, 180, 30
SIZE_RATIO = 2.0
MAX_FILES_PER_COMMIT, MAX_LINE_RANGES = 15, 200
BOOT_N, SEED = 2000, 7
NAIVE_SAMPLE = 300
MIN_PAIRS, MAX_MDE_PTS = 100, 10.0
MIN_DEVELOPERS = 10          # exploratory gate, added after the pre-registration
Z95, Z80 = 1.96, 0.8416
BLAME_WORKERS = 10
LOOSE_O1_SAMPLE = 500
LOW_AI_SHARE = 0.10
TOP_AUTHORS_LEFT_OUT = 5
N_EXAMPLES = 3
SATURATED_SHARE = 0.75
MIN_SENSITIVITY_PAIRS = 30   # below this a sensitivity line is shown as "too few pairs to read"

SRC = re.compile(r"\.(ts|tsx|js|jsx|mjs|cjs|vue|java|kt|py|go|scss|css|html|sql|ftl|groovy)$")
GEN = re.compile(r"(\.min\.|\.snap$|/dist/|/generated/|\.d\.ts$|__snapshots__)")
TEST = re.compile(r"(?i)(test|spec|__tests__)")
FIX_TITLE = re.compile(r"(?i)\b(fix(e[sd])?|bug|hotfix|regression|revert)\b")
FEAT_TITLE = re.compile(r"(?i)^feat\b")
BLAME_HEADER = re.compile(r"^([0-9a-f]{40}) (\d+) (\d+)")
HUNK_HEADER = re.compile(r"\+(\d+)(?:,(\d+))?")
OUTCOMES = (("o1", "Rework of added lines within 30 days", "share"),
            ("o2", "Fix follow-up within 30 days", "share"),
            ("o3", "Tests changed alongside", "share"),
            ("o4", "Added source lines", "lines"))
TWIN_CLASSES = ("ai", "unmarked", "autofix", "bot")


@dataclass
class TwinCommit:
    sha: str
    time: int
    author: str                      # e-mail, lower case: "same developer"
    cls: str                         # one of TWIN_CLASSES
    title: str
    files: list[str]                 # every changed path except lockfiles (for O2)
    src: list[str]                   # source files with >= 1 added line (for O1)
    added_src: int
    area: str | None
    is_ai_tool_author: bool
    tests_alongside: int             # O3
    after_a: bool = False
    fix_follow_up: int = 0           # O2


@dataclass
class Timeline:
    commits: list[TwinCommit]
    times: list[int] = field(default_factory=list)
    end_time: int = 0

    def head_at(self, t: int) -> str:
        """Last first-parent commit at or before time t (the code as it stood then)."""
        return self.commits[max(0, bisect_right(self.times, t) - 1)].sha


@dataclass
class CommitGroups:
    after: list[TwinCommit]
    ai: list[TwinCommit]
    eligible: list[TwinCommit]                       # AI-marked, human author, >= 1 added source line
    unmarked_after: list[TwinCommit]
    unmarked_by_author: dict[str, list[TwinCommit]]  # twin pool (before and after A)


@dataclass
class NaiveGroups:
    ai_all: list[TwinCommit]
    unmarked_all: list[TwinCommit]
    ai_sample: list[TwinCommit]                      # O1 needs blame: <= 300 per group
    unmarked_sample: list[TwinCommit]


def build_ai_twin(repo: str, a_sha: str, b_sha: str, out_dir, file_level: dict | None = None,
                  rules: TwinRules | None = None, workers: int = BLAME_WORKERS) -> dict:
    """judge.json `ai_risk.twin`. file_level: the AI-risk panel's {status, outcomes} for the agreement line."""
    """rules: None = product rules (judge/ai_twin_rules.build_product_rules); the port check passes the frozen ones."""
    t0 = time.time()
    real = os.path.realpath(repo)
    a, b = describe_commit(real, a_sha), describe_commit(real, b_sha)
    after_time = compute_after_a_time(a["time"])
    since_time = compute_history_start(after_time)
    commits = (read_twin_commits(real, b["sha"], since_time, rules) if rules
               else load_cached_or_read_product_commits(real, b["sha"], since_time, Path(out_dir)))
    mark_commits_after_a(commits, after_time)
    result = analyse_twins(real, commits, Path(out_dir), workers)
    rules_name = rules.name if rules else "product"
    result.update(version=VERSION, status="ok", a=dict(sha=a["sha"], date=a["date"]), b=dict(sha=b["sha"], date=b["date"]),
                  after_a_from=format_git_time(after_time), history_from=format_git_time(since_time),
                  rules=describe_rules(rules_name, rules.area_text if rules else None),
                  agreement=describe_agreement_with_file_level(result["verdict"], file_level),
                  sentence=write_twin_sentence(Path(real).name, result),
                  caveats=write_twin_caveats(result["counts"], is_product_rules=rules is None))
    result["run"]["seconds"] = round(time.time() - t0, 2)
    return result


def analyse_twins(repo: str, commits: list[TwinCommit], out_dir: Path, workers: int = BLAME_WORKERS) -> dict:
    """Matching, O1-O4, naive vs twin rows, verdict, sensitivity, balance and examples (rules already applied)."""
    if not commits:
        return build_empty_result()
    timeline = build_timeline(commits)
    add_fix_follow_up_flags(commits)
    groups = split_commit_groups(commits)
    strict = match_twins(groups.eligible, groups.unmarked_by_author, is_strict=True)
    loose = match_twins(groups.eligible, groups.unmarked_by_author, is_strict=False)
    pairs = keep_pairs_with_full_window(strict, timeline.end_time)
    naive = sample_naive_groups(groups, timeline.end_time, random.Random(SEED))
    loose_sample = sample_pairs(keep_pairs_with_full_window(loose, timeline.end_time), LOOSE_O1_SAMPLE)
    o1, blame = load_cached_or_compute_rework_shares(repo, list_commits_needing_rework(pairs, naive, loose_sample),
                                                     timeline, out_dir, workers)
    nrng = np.random.default_rng(SEED)
    twin_rows = [compare_twin_outcome(key, label, unit, pairs, o1, nrng) for key, label, unit in OUTCOMES]
    naive_rows = [compare_naive_outcome(key, label, unit, naive, o1, nrng) for key, label, unit in OUTCOMES]
    return dict(counts=count_twin_groups(commits, groups, strict, loose, pairs), naive=naive_rows, twin=twin_rows,
                verdict=decide_verdict(twin_rows[0]),
                sensitivity=build_sensitivity_lines(pairs, loose_sample, o1, commits),
                balance=build_balance_table(pairs, naive), examples=pick_example_pairs(pairs, o1),
                run=dict(blame_jobs=blame["jobs"], blame_cached=blame["cached"], blame_seconds=blame["seconds"]))


def build_empty_result() -> dict:
    rows = [dict(metric=k, label=label, unit=unit, n=0, n_authors=0, ai_mean=None, twin_mean=None, diff=None,
                 ci_author=None, ci_pairs=None, primary=k == "o1", saturated=False) for k, label, unit in OUTCOMES]
    naive = [dict(metric=k, label=label, unit=unit, n_ai=0, n_unmarked=0, ai_mean=None, unmarked_mean=None, diff=None,
                  ci=None, sampled=k == "o1") for k, label, unit in OUTCOMES]
    counts = count_twin_groups([], CommitGroups([], [], [], [], {}), [], [], [])
    return dict(counts=counts, naive=naive, twin=rows, verdict=decide_verdict(rows[0]), sensitivity=[], balance=[],
                examples=[], run=dict(blame_jobs=0, blame_cached=0, blame_seconds=0.0))


# ---- rules ----

def describe_rules(name: str, area_text: str | None) -> dict:
    return dict(name=name, strict_days=STRICT_DAYS, loose_days=LOOSE_DAYS, outcome_days=OUTCOME_DAYS,
                size_ratio=SIZE_RATIO, bootstrap=BOOT_N, seed=SEED, min_pairs=MIN_PAIRS, max_mde_pts=MAX_MDE_PTS,
                min_developers=MIN_DEVELOPERS, naive_o1_sample=NAIVE_SAMPLE, loose_o1_sample=LOOSE_O1_SAMPLE,
                groups="frozen pre-registered markers (judge/ai_twin_rules.py)",
                after_a="committer time on or after the UTC midnight after A's commit",
                area=area_text or PRODUCT_AREA_TEXT)


# ---- reading first-parent history ----

def load_cached_or_read_product_commits(repo: str, b_sha: str, since_time: int, out_dir: Path) -> list[TwinCommit]:
    """Parsed first-parent records under the product rules, cached per (repo, B, window start, rules fingerprint)."""
    path, key = out_dir / COMMITS_CACHE_FILE, build_commits_cache_key(repo, b_sha, since_time)
    cached = read_commits_cache(path, key)
    if cached is not None:
        return cached
    commits = read_twin_commits(repo, b_sha, since_time, build_product_rules(repo, b_sha, since_time))
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(dict(key=key, commits=[asdict(c) for c in commits]), separators=(",", ":"), sort_keys=True).encode()
    path.write_bytes(gzip.compress(data, mtime=0))
    return commits


def build_commits_cache_key(repo: str, b_sha: str, since_time: int) -> dict:
    """Changes with the rules (regexes, build files, languages) and with the record's field list."""
    rules = [*(r.pattern for r in FROZEN_REGEXES), SRC.pattern, GEN.pattern, TEST.pattern, "area: commit's own tree",
             ",".join(BUILD_FILES), json.dumps(LANGUAGE_FAMILY, sort_keys=True)]
    return dict(repo=os.path.realpath(repo), b=b_sha, since=since_time, version=CACHE_VERSION,
                fields=[f.name for f in fields(TwinCommit)], fingerprint=hashlib.sha1("|".join(rules).encode()).hexdigest())


def read_commits_cache(path: Path, key: dict) -> list[TwinCommit] | None:
    """None when missing, unreadable, made under other rules or for another record layout."""
    try:
        data = json.loads(gzip.decompress(path.read_bytes()))
        if not isinstance(data, dict) or data.get("key") != key:
            return None
        return [TwinCommit(**c) for c in data["commits"]]
    except (OSError, EOFError, ValueError, TypeError, KeyError):
        return None


def read_twin_commits(repo: str, b_sha: str, since_time: int, rules: TwinRules) -> list[TwinCommit]:
    """First-parent commits of B since `since_time`, oldest first (stable: same-second commits keep git's order)."""
    out = subprocess.run(["git", "-C", repo, "log", b_sha, "--first-parent", "--diff-merges=first-parent",
                          f"--since={format_git_time(since_time)}", "--format=%x1e%H%x1f%ct%x1f%an%x1f%ae%x1f%B%x1f", "--numstat"],
                         capture_output=True, check=True).stdout.decode("utf-8", errors="replace")
    return parse_twin_log(out, rules)


def parse_twin_log(out: str, rules: TwinRules) -> list[TwinCommit]:
    commits = []
    for rec in out.split(RECORD_SEP)[1:]:
        sha, ct, name, email, body, stat = rec.split(FIELD_SEP, 5)
        commits.append(build_twin_commit(sha, int(ct), name, email, body, parse_numstat_rows(stat), rules))
    commits.sort(key=lambda c: c.time)
    return commits


def parse_numstat_rows(stat: str) -> list[tuple[str, int, int]]:
    rows = []
    for line in stat.strip().splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            added, deleted, path = parts
            rows.append((normalise_rename_path(path), 0 if added == "-" else int(added), 0 if deleted == "-" else int(deleted)))
    return rows


def normalise_rename_path(path: str) -> str:
    """numstat rename "a/{x => y}/f" or "x => y" -> the new name at that commit (frozen script's `norm`)."""
    if "=>" in path:
        path = re.sub(r"\{[^{}]*=> ([^{}]*)\}", r"\1", path)
        if "=>" in path:
            path = path.split("=> ")[-1]
        path = path.replace("//", "/")
    return path


def build_twin_commit(sha: str, ct: int, name: str, email: str, body: str, rows: list[tuple[str, int, int]],
                      rules: TwinRules) -> TwinCommit:
    author = f"{name} <{email}>"
    src = [(p, a) for p, a, _ in rows if is_twin_source(p)]
    return TwinCommit(sha=sha, time=ct, author=email.lower(), cls=rules.classify(author, body),
                      title=body.strip().splitlines()[0] if body.strip() else "",
                      files=[p for p, _, _ in rows if not is_frozen_lockfile(p)], src=[p for p, a in src if a > 0],
                      added_src=sum(a for _, a in src), area=pick_commit_area(src, lambda p: rules.area_of(sha, p)),
                      is_ai_tool_author=is_ai_tool_author(author),
                      tests_alongside=int(any(is_test_path(p) for p, _ in src) and any(not is_test_path(p) for p, _ in src)))


def is_twin_source(path: str) -> bool:
    return bool(SRC.search(path)) and not GEN.search(path) and not is_frozen_lockfile(path)


def is_test_path(path: str) -> bool:
    return bool(TEST.search(path))


def pick_commit_area(src: list[tuple[str, int]], area_of: Callable[[str], str]) -> str | None:
    """The area holding most added source lines (+1 per file); ties: the first file's area."""
    weight = Counter()
    for p, added in src:
        weight[area_of(p)] += added + 1
    return weight.most_common(1)[0][0] if weight else None


def mark_commits_after_a(commits: list[TwinCommit], after_time: int) -> None:
    """Frozen rule: by committer time, not by ancestry (twin_all.py: `ts >= A_TS`)."""
    for c in commits:
        c.after_a = c.time >= after_time


# ---- groups, O2, matching ----

def build_timeline(commits: list[TwinCommit]) -> Timeline:
    return Timeline(commits, [c.time for c in commits], commits[-1].time)


def add_fix_follow_up_flags(commits: list[TwinCommit]) -> None:
    """O2: a fix-titled commit within 30 days after c (time order, c itself excluded) touches one of c's files."""
    fixes = [(c.time, set(c.files)) for c in commits if FIX_TITLE.search(c.title)]
    fix_times = [t for t, _ in fixes]
    for c in commits:
        files = set(c.files)
        lo, hi = bisect_right(fix_times, c.time), bisect_right(fix_times, c.time + OUTCOME_DAYS * DAY)
        c.fix_follow_up = int(any(fixes[k][1] & files for k in range(lo, hi)))


def split_commit_groups(commits: list[TwinCommit]) -> CommitGroups:
    after = [c for c in commits if c.after_a]
    ai = [c for c in after if c.cls == "ai"]
    pool: dict[str, list[TwinCommit]] = defaultdict(list)
    for c in commits:
        if c.cls == "unmarked":
            pool[c.author].append(c)
    return CommitGroups(after=after, ai=ai, eligible=[c for c in ai if not c.is_ai_tool_author and c.added_src > 0],
                        unmarked_after=[c for c in after if c.cls == "unmarked"], unmarked_by_author=dict(pool))


def match_twins(eligible: list[TwinCommit], pool: dict[str, list[TwinCommit]],
                is_strict: bool) -> list[tuple[TwinCommit, TwinCommit]]:
    pairs = [(c, find_twin(c, pool.get(c.author, []), is_strict)) for c in eligible]
    return [(c, t) for c, t in pairs if t is not None]


def find_twin(c: TwinCommit, candidates: list[TwinCommit], is_strict: bool) -> TwinCommit | None:
    """Strict: same area, size within x2, +-90 days. Loose: +-180 days only. Nearest by |log size ratio| + days/90."""
    best, best_score = None, 1e9
    for t in candidates:
        days = abs(t.time - c.time) / DAY
        if days > (STRICT_DAYS if is_strict else LOOSE_DAYS) or t.added_src <= 0:
            continue
        if is_strict and not is_same_area_and_similar_size(c, t):
            continue
        score = abs(math.log(t.added_src / c.added_src)) + days / STRICT_DAYS
        if score < best_score:
            best, best_score = t, score
    return best


def is_same_area_and_similar_size(c: TwinCommit, t: TwinCommit) -> bool:
    ratio = t.added_src / c.added_src
    return t.area == c.area and 1 / SIZE_RATIO <= ratio <= SIZE_RATIO


def keep_pairs_with_full_window(pairs: list[tuple[TwinCommit, TwinCommit]], end_time: int) -> list[tuple]:
    window = OUTCOME_DAYS * DAY
    return [(c, t) for c, t in pairs if c.time + window <= end_time and t.time + window <= end_time]


def sample_naive_groups(groups: CommitGroups, end_time: int, rng: random.Random) -> NaiveGroups:
    """All AI-marked vs all unmarked commits after A (full 30-day window, >= 1 added source line); O1 on <= 300 each."""
    window = OUTCOME_DAYS * DAY
    unmarked = [c for c in groups.unmarked_after if c.added_src > 0 and c.time + window <= end_time]
    ai = [c for c in groups.eligible if c.time + window <= end_time]
    unmarked_sample = rng.sample(unmarked, min(NAIVE_SAMPLE, len(unmarked)))   # the frozen script's draw order
    ai_sample = ai if len(ai) <= NAIVE_SAMPLE else rng.sample(ai, NAIVE_SAMPLE)
    return NaiveGroups(ai, unmarked, ai_sample, unmarked_sample)


def sample_pairs(pairs: list[tuple], k: int) -> list[tuple]:
    """Seeded sample of <= k pairs, back in time order."""
    if len(pairs) <= k:
        return pairs
    picked = set(random.Random(SEED).sample(range(len(pairs)), k))
    return [p for i, p in enumerate(pairs) if i in picked]


# ---- O1: rework via reverse blame (parallel, cached) ----

def list_commits_needing_rework(pairs: list[tuple], naive: NaiveGroups, loose_sample: list[tuple]) -> list[TwinCommit]:
    seen: dict[str, TwinCommit] = {}
    for c in ([c for c, _ in pairs] + [t for _, t in pairs] + naive.unmarked_sample + naive.ai_sample
              + [c for c, _ in loose_sample] + [t for _, t in loose_sample]):
        seen.setdefault(c.sha, c)
    return list(seen.values())


def load_cached_or_compute_rework_shares(repo: str, commits: list[TwinCommit], timeline: Timeline, out_dir: Path,
                                         workers: int) -> tuple[dict[str, float | None], dict]:
    """sha -> O1 (None: no added non-blank source line found); plus {jobs, cached, seconds}."""
    t0 = time.time()
    path, key = out_dir / CACHE_FILE, build_cache_key(repo)
    cache = read_rework_cache(path, key)
    jobs = {c.sha: (c.sha, timeline.head_at(c.time + OUTCOME_DAYS * DAY), tuple(c.src)) for c in commits}
    missing = [j for j in jobs.values() if cache_key_of(j) not in cache]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for job, value in zip(missing, pool.map(lambda j: compute_rework_share(repo, *j), missing)):
            cache[cache_key_of(job)] = value
    if missing:
        write_rework_cache(path, key, cache)
    shares = {sha: cache[cache_key_of(j)] for sha, j in jobs.items()}
    return shares, dict(jobs=len(jobs), cached=len(jobs) - len(missing), seconds=round(time.time() - t0, 2))


def cache_key_of(job: tuple) -> str:
    return f"{job[0]}:{job[1]}"


def build_cache_key(repo: str) -> dict:
    rules = "|".join([SRC.pattern, GEN.pattern, str(MAX_FILES_PER_COMMIT), str(MAX_LINE_RANGES), str(OUTCOME_DAYS)])
    return dict(repo=os.path.realpath(repo), version=REWORK_CACHE_VERSION, fingerprint=hashlib.sha1(rules.encode()).hexdigest())


def read_rework_cache(path: Path, key: dict) -> dict:
    """{} when missing, unreadable or made under other rules."""
    try:
        data = json.loads(gzip.decompress(path.read_bytes()))
        return dict(data.get("o1") or {}) if isinstance(data, dict) and data.get("key") == key else {}
    except (OSError, EOFError, ValueError, TypeError, AttributeError):
        return {}


def write_rework_cache(path: Path, key: dict, cache: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(dict(key=key, o1=cache), separators=(",", ":"), sort_keys=True).encode()
    path.write_bytes(gzip.compress(data, mtime=0))


def compute_rework_share(repo: str, sha: str, head: str, src: tuple[str, ...]) -> float | None:
    """Share of the commit's added non-blank source lines no longer there (deleted or changed) at `head`."""
    gone, total = count_reworked_lines(repo, sha, head, src)
    return gone / total if total else None


def count_reworked_lines(repo: str, sha: str, head: str, src: tuple[str, ...]) -> tuple[int, int]:
    """(added non-blank lines gone at `head`, added non-blank lines found) over the first 15 source files."""
    total = gone = 0
    for path in src[:MAX_FILES_PER_COMMIT]:
        added = list_added_line_numbers(repo, sha, path)
        if not added:
            continue
        wanted = set(added)
        for line_no, last_sha in read_reverse_blame(repo, sha, head, path, added):
            if line_no in wanted:
                total += 1
                gone += last_sha != head
    return gone, total


def list_added_line_numbers(repo: str, sha: str, path: str) -> list[int]:
    """Line numbers (in the commit's version) of the non-blank lines it added to `path`."""
    out = run_git_text(repo, "diff", "-U0", "--no-color", sha + "^1", sha, "--", path)
    numbers, cur = [], None
    for line in out.splitlines():
        if line.startswith("@@"):
            m = HUNK_HEADER.search(line)
            cur = int(m.group(1)) if m else None
        elif cur is not None and line.startswith("+") and not line.startswith("+++"):
            if line[1:].strip():
                numbers.append(cur)
            cur += 1
    return numbers


def read_reverse_blame(repo: str, sha: str, head: str, path: str, added: list[int]) -> list[tuple[int, str]]:
    """(line number in `sha`, last first-parent commit up to `head` where the line still existed)."""
    args = ["blame", "--reverse", "--first-parent", "--porcelain"]
    for lo, hi in group_line_ranges(added)[:MAX_LINE_RANGES]:
        args += ["-L", f"{lo},{hi}"]
    out = run_git_text(repo, *args, f"{sha}..{head}", "--", path)
    return [(int(m.group(3)), m.group(1)) for m in map(BLAME_HEADER.match, out.splitlines()) if m]


def group_line_ranges(numbers: list[int]) -> list[list[int]]:
    ranges: list[list[int]] = []
    for x in numbers:
        if ranges and x == ranges[-1][1] + 1:
            ranges[-1][1] = x
        else:
            ranges.append([x, x])
    return ranges


def run_git_text(repo: str, *args: str) -> str:
    """git output as text; a failing call (root commit, file gone) reads as empty, like the frozen script."""
    return subprocess.run(["git", "-C", repo, *args], capture_output=True).stdout.decode("utf-8", errors="replace")


# ---- comparisons and bootstrap ----

def read_outcome(c: TwinCommit, key: str, o1: dict[str, float | None]) -> float | None:
    return o1.get(c.sha) if key == "o1" else float(dict(o2=c.fix_follow_up, o3=c.tests_alongside, o4=c.added_src)[key])


def compare_twin_outcome(key: str, label: str, unit: str, pairs: list[tuple], o1: dict, nrng) -> dict:
    """Mean AI-marked minus twin; CI grouped by author (primary) and per pair (to show the widening)."""
    rows = [(read_outcome(c, key, o1), read_outcome(t, key, o1), c.author) for c, t in pairs]
    rows = [r for r in rows if r[0] is not None and r[1] is not None]
    by_author = group_differences_by_author(rows)
    ci_author = bootstrap_author_grouped_ci(by_author, nrng) if rows else None
    ci_pairs = bootstrap_mean_ci(np.array([x - y for x, y, _ in rows], float), nrng) if rows else None
    x, y = np.array([r[0] for r in rows], float), np.array([r[1] for r in rows], float)
    nd = 2 if unit == "lines" else 4
    row = dict(metric=key, label=label, unit=unit, n=len(rows), n_authors=len(by_author),
               ai_mean=round_or_none(x.mean() if rows else None, nd), twin_mean=round_or_none(y.mean() if rows else None, nd),
               diff=round_or_none((x - y).mean() if rows else None, nd), ci_author=round_pair(ci_author, nd),
               ci_pairs=round_pair(ci_pairs, nd), primary=key == "o1",
               saturated=bool(unit == "share" and rows and min(x.mean(), y.mean()) >= SATURATED_SHARE))
    if unit == "lines" and rows:
        row.update(ai_median=float(np.median(x)), twin_median=float(np.median(y)))
    return row


def compare_naive_outcome(key: str, label: str, unit: str, naive: NaiveGroups, o1: dict, nrng) -> dict:
    """All AI-marked vs all unmarked after A; O1 on the seeded samples (blame is costly)."""
    ai, unmarked = (naive.ai_sample, naive.unmarked_sample) if key == "o1" else (naive.ai_all, naive.unmarked_all)
    a = np.array([v for v in (read_outcome(c, key, o1) for c in ai) if v is not None], float)
    b = np.array([v for v in (read_outcome(c, key, o1) for c in unmarked) if v is not None], float)
    nd = 2 if unit == "lines" else 4
    ci = bootstrap_difference_ci(a, b, nrng) if len(a) and len(b) else None
    row = dict(metric=key, label=label, unit=unit, n_ai=len(a), n_unmarked=len(b),
               ai_mean=round_or_none(a.mean() if len(a) else None, nd),
               unmarked_mean=round_or_none(b.mean() if len(b) else None, nd),
               diff=round_or_none(a.mean() - b.mean() if len(a) and len(b) else None, nd), ci=round_pair(ci, nd),
               sampled=key == "o1")
    if unit == "lines" and len(a) and len(b):
        row.update(ai_median=float(np.median(a)), unmarked_median=float(np.median(b)))
    return row


def group_differences_by_author(rows: list[tuple]) -> dict[str, list[float]]:
    """author -> pair differences, authors in order of first appearance (fixes the bootstrap's draw order)."""
    by_author: dict[str, list[float]] = defaultdict(list)
    for x, y, author in rows:
        by_author[author].append(x - y)
    return dict(by_author)


def bootstrap_author_grouped_ci(by_author: dict[str, list[float]], nrng, n: int = BOOT_N) -> tuple[float, float]:
    """Percentile 95% CI of the mean pair difference, resampling whole authors (one draw of K authors per resample)."""
    sums = np.array([sum(v) for v in by_author.values()], float)
    sizes = np.array([len(v) for v in by_author.values()], float)
    k = len(sums)
    means = []
    for _ in range(n):
        idx = nrng.integers(0, k, k)
        means.append(sums[idx].sum() / sizes[idx].sum())
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def bootstrap_mean_ci(d: np.ndarray, nrng, n: int = BOOT_N) -> tuple[float, float]:
    means = d[nrng.integers(0, len(d), (n, len(d)))].mean(1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def bootstrap_difference_ci(a: np.ndarray, b: np.ndarray, nrng, n: int = BOOT_N) -> tuple[float, float]:
    ia, ib = nrng.integers(0, len(a), (n, len(a))), nrng.integers(0, len(b), (n, len(b)))
    d = a[ia].mean(1) - b[ib].mean(1)
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def round_or_none(x, nd: int):
    return None if x is None else round(float(x), nd)


def round_pair(ci, nd: int):
    return None if ci is None else [round(float(ci[0]), nd), round(float(ci[1]), nd)]


# ---- verdict ----

def decide_verdict(o1: dict) -> dict:
    """Pre-registered three-state rule on O1 (author-grouped CI), in percentage points."""
    ci = o1.get("ci_author")
    mde = compute_minimum_detectable_effect_pts(ci) if ci and o1["n_authors"] >= 2 else None
    reasons = list_insufficient_data_reasons(o1["n"], o1["n_authors"], mde)
    state = "insufficient_data" if reasons else "difference" if (ci[0] > 0 or ci[1] < 0) else "no_detectable_difference"
    return dict(state=state, n_pairs=o1["n"], n_authors=o1["n_authors"], mde_pts=round_or_none(mde, 1),
                diff_pts=to_pts(o1.get("diff")), ci_pts=[to_pts(x) for x in ci] if ci else None,
                upper_bound_pts=to_pts(ci[1]) if state == "no_detectable_difference" else None, reasons=reasons,
                rule=f"insufficient data if < {MIN_PAIRS} pairs or minimum detectable effect > {MAX_MDE_PTS:g} pts "
                     f"(pre-registered), or < {MIN_DEVELOPERS} developers (exploratory gate, added after the "
                     "pre-registration); else difference if the 95% CI (grouped by developer) excludes 0; "
                     "else no detectable difference")


def compute_minimum_detectable_effect_pts(ci: list[float]) -> float:
    """(1.96 + 0.84) x SE, SE = CI width / (2 x 1.96): the gap found with 80% power at 5% two-sided, in pts."""
    return (Z95 + Z80) * (ci[1] - ci[0]) / (2 * Z95) * 100


def list_insufficient_data_reasons(n_pairs: int, n_developers: int, mde_pts: float | None) -> list[str]:
    """Pre-registered: pairs and smallest detectable gap; exploratory (added after the pre-registration): developers."""
    reasons = []
    if n_pairs < MIN_PAIRS:
        reasons.append(f"{n_pairs} twin pairs (needs at least {MIN_PAIRS})")
    if n_developers < MIN_DEVELOPERS:
        reasons.append(f"{n_developers} developers with twin pairs (needs at least {MIN_DEVELOPERS}; exploratory gate, "
                       "added after the pre-registration)")
    if mde_pts is None:
        reasons.append("fewer than 2 developers with twin pairs: no interval")
    elif mde_pts > MAX_MDE_PTS:
        reasons.append(f"smallest detectable gap {mde_pts:.1f} pts (needs at most {MAX_MDE_PTS:g})")
    return reasons


def to_pts(x) -> float | None:
    return None if x is None else round(100 * float(x), 1)


# ---- counts, sensitivity, balance, examples ----

def count_twin_groups(commits: list[TwinCommit], groups: CommitGroups, strict: list, loose: list, pairs: list) -> dict:
    by_class = Counter(c.cls for c in groups.after)
    ai_authors = Counter(c.author for c in groups.ai if not c.is_ai_tool_author)
    unmarked_authors = {c.author for c in groups.unmarked_after}
    pair_authors = Counter(c.author for c, _ in pairs)
    top = sum(n for _, n in pair_authors.most_common(TOP_AUTHORS_LEFT_OUT))
    return dict(commits_read=len(commits), commits_after_a=len(groups.after),
                **{f"{k}_after_a": by_class.get(k, 0) for k in TWIN_CLASSES},
                ai_tool_author_after_a=sum(c.is_ai_tool_author for c in groups.ai), eligible_ai=len(groups.eligible),
                authors_with_ai=len(ai_authors), authors_with_both=sum(a in unmarked_authors for a in ai_authors),
                strict_matches=len(strict), match_rate=round(len(strict) / len(groups.eligible), 4) if groups.eligible else None,
                loose_matches=len(loose), loose_match_rate=round(len(loose) / len(groups.eligible), 4) if groups.eligible else None,
                pairs_full_window=len(pairs), distinct_twins=len({t.sha for _, t in pairs}), pair_authors=len(pair_authors),
                top5_author_share_of_pairs=round(top / len(pairs), 4) if pairs else None)


def build_sensitivity_lines(pairs: list[tuple], loose_sample: list[tuple], o1: dict, commits: list[TwinCommit]) -> list[dict]:
    """O1 again (fresh seed each) on: months with < 10% AI-marked commits; top 5 authors left out; loose tier."""
    share = compute_monthly_ai_share(commits)
    top = {a for a, _ in Counter(c.author for c, _ in pairs).most_common(TOP_AUTHORS_LEFT_OUT)}
    return [compare_o1_subset("low_ai_months", "Only months where under 10% of commits are AI-marked (less hidden AI among twins)",
                              [p for p in pairs if share.get(month_of(p[0].time), 0.0) < LOW_AI_SHARE], o1),
            compare_o1_subset("without_top5", "Top 5 developers (by pairs) left out",
                              [p for p in pairs if p[0].author not in top], o1),
            compare_o1_subset("loose_tier", f"Loose twins: same developer within {LOOSE_DAYS} days, any area and size "
                              f"(seeded sample of up to {LOOSE_O1_SAMPLE} pairs)", loose_sample, o1)]


def compare_o1_subset(name: str, label: str, pairs: list[tuple], o1: dict) -> dict:
    row = compare_twin_outcome("o1", label, "share", pairs, o1, np.random.default_rng(SEED))
    ci = row["ci_author"]
    return dict(name=name, label=label, n=row["n"], n_authors=row["n_authors"], diff_pts=to_pts(row["diff"]),
                ci_pts=[to_pts(x) for x in ci] if ci else None,
                excludes_zero=bool(ci) and (ci[0] > 0 or ci[1] < 0) and row["n_authors"] >= 2,
                is_too_few_pairs=row["n"] < MIN_SENSITIVITY_PAIRS)


def compute_monthly_ai_share(commits: list[TwinCommit]) -> dict[str, float]:
    total, ai = Counter(), Counter()
    for c in commits:
        total[month_of(c.time)] += 1
        ai[month_of(c.time)] += c.cls == "ai"
    return {m: ai[m] / n for m, n in total.items()}


def month_of(t: int) -> str:
    return time.strftime("%Y-%m", time.gmtime(t))


def build_balance_table(pairs: list[tuple], naive: NaiveGroups) -> list[dict]:
    """Twins should look alike on what we did not want to compare; naive groups show what matching removed."""
    ai, twins = [c for c, _ in pairs], [t for _, t in pairs]
    groups = dict(naive_ai=naive.ai_all, naive_unmarked=naive.unmarked_all, twin_ai=ai, twin=twins)
    rows = [("Added source lines, median", "lines", lambda cs: median_or_none([c.added_src for c in cs])),
            ("Added source lines, mean", "lines", lambda cs: mean_or_none([c.added_src for c in cs])),
            ("Title says feat", "share", lambda cs: mean_or_none([bool(FEAT_TITLE.search(c.title)) for c in cs])),
            ("Title says fix", "share", lambda cs: mean_or_none([bool(FIX_TITLE.search(c.title)) for c in cs]))]
    table = [dict(label=label, unit=unit, **{g: fn(cs) for g, cs in groups.items()}) for label, unit, fn in rows]
    days = [abs(c.time - t.time) / DAY for c, t in pairs]
    table.append(dict(label="Days apart, median", unit="days", naive_ai=None, naive_unmarked=None, twin_ai=None,
                      twin=median_or_none(days)))
    table.append(dict(label="Twin made before A", unit="share", naive_ai=None, naive_unmarked=None, twin_ai=None,
                      twin=mean_or_none([not t.after_a for t in twins])))
    return table


def median_or_none(xs: list) -> float | None:
    return round(float(np.median(xs)), 2) if xs else None


def mean_or_none(xs: list) -> float | None:
    return round(float(np.mean(xs)), 4) if xs else None


def pick_example_pairs(pairs: list[tuple], o1: dict) -> list[dict]:
    """N_EXAMPLES seeded random pairs (not the best matches), in time order."""
    picked = sample_pairs(pairs, N_EXAMPLES)
    return [dict(ai=describe_example_commit(c, o1), twin=describe_example_commit(t, o1),
                 days_apart=round(abs(c.time - t.time) / DAY, 1)) for c, t in picked]


def describe_example_commit(c: TwinCommit, o1: dict) -> dict:
    return dict(sha=c.sha, date=time.strftime("%Y-%m-%d", time.gmtime(c.time)), subject=c.title[:160],
                added_src=c.added_src, area=c.area, rework=round_or_none(o1.get(c.sha), 4))


# ---- plain-words text: agreement, sentence, caveats, judge.md ----

def describe_agreement_with_file_level(verdict: dict, file_level: dict | None) -> str:
    """One line: does the same-developer comparison agree with the file-level rework lift?"""
    file_reading = read_file_level_rework(file_level)
    if verdict["state"] == "insufficient_data":
        return "No agreement check: the same-developer comparison has too little data here."
    if file_reading is None:
        return "No agreement check: the file-level comparison was not computed for this run."
    twin_reading = "none" if verdict["state"] == "no_detectable_difference" else ("higher" if verdict["diff_pts"] > 0 else "lower")
    measures = ("(file level: fix commits within 90 days per 1,000 lines, files of the same size, churn and age; "
                "twins: share of added lines reworked within 30 days, same developer)")
    if file_reading == twin_reading:
        what = "no clear difference" if twin_reading == "none" else f"{twin_reading} rework on AI-marked work"
        return f"Both show {what}, on different outcomes {measures}."
    if twin_reading == "none":
        return ("The two controls disagree: the file-level comparison finds "
                f"{'more' if file_reading == 'higher' else 'less'} rework on AI-touched files, the same developer's "
                "twins find no detectable difference. Likely reason: who works where; the file-level control cannot "
                f"hold the developer fixed {measures}.")
    return (f"The two controls disagree: the same developer's twins find {twin_reading} rework on AI-marked commits, "
            f"the file-level comparison finds {'no clear difference' if file_reading == 'none' else file_reading + ' rework'}. "
            f"The twin test holds the developer fixed, the file-level test cannot {measures}.")


def read_file_level_rework(file_level: dict | None) -> str | None:
    """'higher' | 'lower' | 'none' from the AI-risk rework lift, None when it was not computed."""
    if not file_level or file_level.get("status") != "ok":
        return None
    row = next((o for o in file_level.get("outcomes") or [] if o.get("metric") == "rework_fixes_90d"), None)
    if not row or row.get("note") or not row.get("ci95") or row["ci95"][0] is None:
        return None
    lo, hi = row["ci95"]
    return "higher" if lo > 1 else "lower" if hi is not None and hi < 1 else "none"


def write_twin_sentence(repo_name: str, result: dict) -> str:
    """The panel's one sentence: naive counts, the fair gap with its CI, what it rules out, the caveat."""
    v, naive = result["verdict"], {r["metric"]: r for r in result["naive"]}
    parts = [describe_naive_counts(repo_name, naive)]
    if v["ci_pts"]:
        parts.append(f"Compared with the same developer's similar unmarked commits ({v['n_pairs']:,} twin pairs, "
                     f"{v['n_authors']} developers): rework {format_pts(v['diff_pts'])} "
                     f"(95% CI {format_pts(v['ci_pts'][0])} to {format_pts(v['ci_pts'][1])}, grouped by developer).")
    parts.append(describe_verdict_in_words(v))
    parts.append("Signal, not proof: unmarked AI use among the twins would hide a difference.")
    return " ".join(parts)


def describe_naive_counts(repo_name: str, naive: dict) -> str:
    o1, o2 = naive.get("o1") or {}, naive.get("o2") or {}
    if o2.get("diff") is None:
        return f"In {repo_name}, {describe_missing_naive_groups(o2)}"
    rework = f", rework {format_pts(to_pts(o1['diff']))}" if o1.get("diff") is not None else ""
    return (f"In {repo_name}, raw counts (all AI-marked vs all unmarked commits after A): fix follow-ups "
            f"{format_pts(to_pts(o2['diff']))}{rework}.")


def describe_missing_naive_groups(o2: dict) -> str:
    """Which naive group is empty (commits after A with added source lines and a full 30-day window)."""
    missing = [name for name, n in (("AI-marked", o2.get("n_ai")), ("unmarked", o2.get("n_unmarked"))) if not n]
    if not missing:
        return "there is nothing to compare."
    return (f"there are no {' and no '.join(missing)} commits after A with added source lines and a full 30-day "
            "window, so there is nothing to compare.")


def describe_verdict_in_words(v: dict) -> str:
    if v["state"] == "insufficient_data":
        is_mde_said = v["mde_pts"] is None or v["mde_pts"] > MAX_MDE_PTS
        mde = "" if is_mde_said else f" The smallest gap this sample could detect is about {v['mde_pts']:.1f} pts."
        return f"Insufficient data: {'; '.join(v['reasons'])}.{mde}"
    if v["state"] == "difference":
        word = "more" if v["diff_pts"] > 0 else "less"
        return (f"Difference: AI-marked commits were reworked {abs(v['diff_pts']):.1f} pts {word} often than their "
                "twins (the 95% CI excludes 0).")
    return (f"No detectable difference: the data fit at most about {max(v['upper_bound_pts'], 0):.1f} pts more "
            "rework on AI-marked commits (95% upper bound).")


def format_pts(x: float | None) -> str:
    return "–" if x is None else f"{x:+.1f} pts".replace("-", "−")


def write_twin_caveats(counts: dict, is_product_rules: bool = True) -> list[str]:
    return [f"Marked vs unmarked, not proof of who wrote the code: only commits that say so (AI co-author trailers, "
            f"'Generated with' lines, AI author names) count as AI-marked. Markers undercount AI use, so some twins "
            f"are probably AI-assisted too; that pulls the gap towards 0.",
            f"Matched {counts['strict_matches']:,} of {counts['eligible_ai']:,} eligible AI-marked commits "
            f"({format_share(counts['match_rate'])}); unmatched commits (often big or in areas the developer rarely "
            f"works in without AI) are not compared.",
            "Matching holds developer, area and size fixed; commit type and other unmeasured differences remain (the "
            "balance table shows the feat/fix shares of both groups).",
            f"In neither group: Copilot Autofix ({counts['autofix_after_a']}), bots and automation such as n8n-cat-bot "
            f"({counts['bot_after_a']}), and commits authored by an AI tool ({counts['ai_tool_author_after_a']}).",
            "Counts here are first-parent commits of B (a merged pull request counts once) with the pre-registered "
            "markers; the file-level comparison above counts every non-merge commit with its own markers, so its "
            "AI-marked count differs.",
            "Fix follow-ups and tests changed alongside are secondary outcomes: when most commits of both groups have "
            "them (marked saturated) they can hardly differ.",
            f"The naive rework row compares seeded samples of {NAIVE_SAMPLE} commits per group (git blame is slow), so it "
            "moves by a few points when the groups change; the twin rows use every pair.",
            "Pre-registered: groups, outcomes, matching rule, seeds and decision rule were frozen in git before the "
            "out-of-sample run on Artemis; n8n was the development run.",
            describe_differences_from_frozen_script(is_product_rules)]


def describe_differences_from_frozen_script(is_product_rules: bool) -> str:
    """Every way this run differs from the frozen pre-registered script (twin_all.py)."""
    diffs = (["areas are the nearest package folder in the commit's own tree + language (the script hand-wrote areas "
              "for n8n, Keycloak and Artemis)"] if is_product_rules else [])
    diffs += [f"an exploratory gate, added after the pre-registration: fewer than {MIN_DEVELOPERS} developers in the "
              "pairs means insufficient data",
              "A and the history start come from A's commit (the UTC midnight after it; history from the first of the "
              "month 7 months earlier) where the script hard-coded 2025-03-01 and 2024-08-01, the same days for "
              "--a 2025-03-01",
              "history is read from 00:00 UTC that day while the script's --since=2024-08-01 is read by git at the "
              "time of day of the run, so the number of commits read can differ by a few (no pair changes)",
              "distinct twins count only pairs with a full 30-day window",
              "additions the script did not have (sensitivity lines, loose-tier rework sample, balance table, example "
              "pairs, agreement line); the script's top-file and title-prefix printouts are left out"]
    return ("Differences from the pre-registered script: " + "; ".join(diffs) + ". Run with the script's rules "
            "(judge/ai_twin_rules.build_frozen_rules, scripts/ai_twin_check_dev_run.py), this code reproduces its n8n "
            "and Artemis numbers exactly.")


def format_share(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def markdown_lines(twin: dict | None) -> list[str]:
    """judge.md sub-section of the AI-risk section; nothing when the key is missing."""
    if not twin:
        return []
    L = ["", "### Fair comparison: same developer (twins)", ""]
    if twin.get("status") != "ok":
        return L + [f"- Not computed: {twin.get('error') or twin.get('status')}"]
    v, c = twin["verdict"], twin["counts"]
    L += [f"**{format_state(v['state'])}.** {twin['sentence']}", "", f"- {twin['agreement']}",
          f"- Match rate: {c['strict_matches']:,} of {c['eligible_ai']:,} eligible AI-marked commits "
          f"({format_share(c['match_rate'])}); {c['pairs_full_window']:,} pairs with a full 30-day window, "
          f"{c['pair_authors']} developers; top 5 developers hold {format_share(c['top5_author_share_of_pairs'])} of pairs.",
          "", "| Outcome | naive: AI-marked vs unmarked [95% CI] | twins: AI-marked vs twin [95% CI, by developer] "
          "| twins, not grouped [95% CI] | pairs / developers |", "|---|---|---|---|---|"]
    for n, t in zip(twin["naive"], twin["twin"]):
        L.append(f"| {t['label']}{' (primary)' if t['primary'] else ' (secondary' + (', saturated)' if t['saturated'] else ')')} "
                 f"| {format_diff(n['diff'], n['ci'], n['unit'])} | {format_diff(t['diff'], t['ci_author'], t['unit'])} "
                 f"| {format_diff(t['diff'], t['ci_pairs'], t['unit'])} | {t['n']:,} / {t['n_authors']} |")
    L += ["", "Sensitivity (rework, grouped by developer):"]
    L += [f"- {s['label']}: {format_pts(s['diff_pts'])} [{format_ci_pts(s['ci_pts'])}], {s['n']:,} pairs, "
          f"{s['n_authors']} developers" + ("; too few pairs to read" if s["is_too_few_pairs"] else "")
          for s in twin["sensitivity"]]
    L += ["", "Caveats:"] + [f"- {x}" for x in twin["caveats"]]
    return L


def format_state(state: str) -> str:
    return dict(difference="Difference", no_detectable_difference="No detectable difference",
                insufficient_data="Insufficient data").get(state, state)


def format_diff(diff, ci, unit: str) -> str:
    if diff is None:
        return "–"
    if unit == "lines":
        return f"{diff:+.0f} lines [{ci[0]:+.0f}, {ci[1]:+.0f}]" if ci else f"{diff:+.0f} lines"
    return f"{format_pts(to_pts(diff))} [{format_ci_pts([to_pts(x) for x in ci]) if ci else '–'}]"


def format_ci_pts(ci) -> str:
    return "–" if not ci else f"{ci[0]:+.1f} to {ci[1]:+.1f}".replace("-", "−")
