"""Bonus: AI-generated risk (lower bound). Are production source files touched by AI-marked commits after A worse off
than comparable other files?

Exposure: a production SOURCE file (analysis role "prod" and a language core/parse reads; exists at B; > 0 lines)
changed after A by a counted commit (not automation, not bulk) is "AI-touched" when >= 1 AI-marked commit (incl.
Copilot Autofix) changed it after A, else "other". Bulk commits (> archaeology.MAX_FILES numstat rows) are left out of
exposure, churn and rework for every class.
Outcomes per file:
  (a) judge findings born or worsened since A, each counted once (by id) on its primary file (files[0]);
  (b) rework: distinct fix commits (archaeology.FIX on the subject; counted commits only) touching the file at or after
      its ONE defining event and within 90 days, never the defining commit itself. Defining event = first AI-marked
      change after A (AI-touched files) or first change after A (other files). Files whose defining event is less than
      90 days before B are censored (left out of this outcome, and counted).
Control: strata = file-size decile (LOC at B, over all exposed files) x churn bucket (counted changes after A: 1, 2-3,
4-7, 8+) x existed at A (new files are "born" by construction); only strata holding both groups are used.
Lift = indirect standardisation to the AI-touched files: sum_s events_AI_s / sum_s (kLOC_AI_s * events_other_s /
kLOC_other_s), with a stratified bootstrap 95% CI (fixed seed). No lift below MIN_EVENTS events in either group.
Git facts are cached gzip-compressed in <out>/ai_risk_cache.json.gz, keyed by (realpath(repo), A, B, CACHE_VERSION,
rules fingerprint); stats are recomputed each run.
Callable without snapshots: build_ai_risk(repo, a, b, judge_json["findings"], out_dir).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import time
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np

from repojudge.analysis.analyze import role
from repojudge.core.ai_commits import (AUTOMATION_CLASSES, classification_fingerprint, count_lines_at, describe_commit,
                                       is_lockfile, list_files_at, read_ai_commit_log, shift_month,
                                       WINDOW_MONTHS_BEFORE_A)
from repojudge.core.parse import LANG_BY_EXT, lang_of
from repojudge.judge import ai_twin
from repojudge.judge.ai_twin import VERSION as AI_TWIN_VERSION, build_ai_twin
from repojudge.judge import heating_files
from repojudge.judge.heating_files import VERSION as HEATING_VERSION, build_heating_files
from repojudge.judge.archaeology import FIX, MAX_FILES

VERSION = 1
CACHE_VERSION = 3
CACHE_FILE = "ai_risk_cache.json.gz"   # git-ignored, like .llm_cache/
MIN_AI_COMMITS, MIN_AI_TOUCHED_FILES, MIN_EVENTS = 100, 50, 10
REWORK_SECONDS = 90 * 86400
BOOT_N, BOOT_SEED = 1000, 20250301
CHURN_BUCKETS = (1, 2, 4, 8)  # lower bounds: 1, 2-3, 4-7, 8+
COUNTED_GENEALOGY = ("born", "worsened")
FINDINGS_OUTCOME = ("findings_born_or_worsened", "Judge findings born or worsened since A (primary file), per kLOC")
REWORK_OUTCOME = ("rework_fixes_90d", "Fix commits within 90 days after the defining change, per kLOC")


@dataclass
class ExposedFile:
    path: str
    loc: int
    existed_at_a: bool
    is_ai_touched: bool = False
    changes: list = field(default_factory=list)   # [(unix time, sha, is_fix, is_ai_marked)] of counted commits after A


@dataclass
class StratumArrays:
    ai_events: np.ndarray
    ai_kloc: np.ndarray
    other_events: np.ndarray
    other_kloc: np.ndarray


def build_ai_risk(repo: str, a_sha: str, b_sha: str, findings: list[dict], out_dir, top_findings: list[dict] | None = None,
                  min_ai_commits: int = MIN_AI_COMMITS, min_ai_touched_files: int = MIN_AI_TOUCHED_FILES,
                  min_events: int = MIN_EVENTS, twin: bool = True, heating: bool = True) -> dict:
    """twin: also run the AI Twin Test (judge/ai_twin.py), stored under `twin`; heating: the "heating up since A" file
    list (judge/heating_files.py), stored under `heating_files`."""
    t0 = time.time()
    facts = load_cached_or_read_git_facts(repo, a_sha, b_sha, Path(out_dir))
    commits, files_at_a = facts["commits"], set(facts["files_at_a"])
    exposed = build_exposed_files(commits, facts["loc_at_b"], files_at_a)
    strata = assign_strata(exposed)
    counts = count_commits_and_files(commits, exposed, list_usable_strata(exposed, strata))
    thresholds = dict(min_ai_commits=min_ai_commits, min_ai_touched_files=min_ai_touched_files,
                      min_events_per_group=min_events)
    enough = has_enough_signal(counts, thresholds)
    outcomes = build_outcomes(exposed, strata, findings, facts["b"]["time"], min_events) if enough else []
    unknown = count_unknown_automation(commits)
    top = describe_top_findings(top_findings or [], commits, files_at_a)
    status = "ok" if enough else "too_little_signal"
    result = dict(version=VERSION, status=status, a=strip_commit_time(facts["a"]),
                  b=strip_commit_time(facts["b"]), thresholds=thresholds, counts=counts, unknown_automation=unknown,
                  instruction_files=facts["instruction_files"],
                  monthly=build_monthly_series(commits, facts["since"][:7], facts["b"]["date"][:7]), outcomes=outcomes,
                  top_findings=top, verdict=write_verdict(counts, thresholds, outcomes, enough, top),
                  caveats=write_caveats(counts, unknown), seconds=round(time.time() - t0, 2))
    if twin:
        result["twin"] = build_ai_twin_or_error(repo, a_sha, b_sha, out_dir, dict(status=status, outcomes=outcomes))
    if heating:
        result["heating_files"] = build_heating_files_or_error(repo, facts, findings, out_dir)
    return result


def build_heating_files_or_error(repo: str, facts: dict, findings: list[dict], out_dir) -> dict:
    """The heating-up list never breaks the AI-risk panel: a failure becomes {status: error}."""
    try:
        return build_heating_files(repo, facts, findings, out_dir)
    except Exception as e:  # noqa: BLE001 - git or data problems must not break the panel
        return dict(version=HEATING_VERSION, status="error", error=f"{type(e).__name__}: {e}")


def build_ai_twin_or_error(repo: str, a_sha: str, b_sha: str, out_dir, file_level: dict) -> dict:
    """The twin block never breaks the AI-risk panel: a failure becomes {status: error}."""
    try:
        return build_ai_twin(repo, a_sha, b_sha, out_dir, file_level=file_level)
    except Exception as e:  # noqa: BLE001 - git or data problems must not break the panel
        return dict(version=AI_TWIN_VERSION, status="error", error=f"{type(e).__name__}: {e}")


def strip_commit_time(commit: dict) -> dict:
    return dict(sha=commit["sha"], date=commit["date"])


# ---- git facts (cached) ----

def load_cached_or_read_git_facts(repo: str, a_sha: str, b_sha: str, out_dir: Path) -> dict:
    key = build_cache_key(repo, a_sha, b_sha)
    path = out_dir / CACHE_FILE
    cached = read_cached_facts(path, key)
    if cached is not None:
        return cached
    facts = read_git_facts(key["repo"], key["a"], key["b"])
    write_cached_facts(path, key, facts)
    return facts


def build_cache_key(repo: str, a_sha: str, b_sha: str) -> dict:
    real = os.path.realpath(repo)
    return dict(repo=real, a=describe_commit(real, a_sha)["sha"], b=describe_commit(real, b_sha)["sha"],
                version=CACHE_VERSION, fingerprint=build_rules_fingerprint())


def build_rules_fingerprint() -> str:
    """Classification regexes + source extensions + bulk limit: a cache made under other rules is never reused."""
    rules = [classification_fingerprint(), ",".join(sorted(LANG_BY_EXT)), str(MAX_FILES)]
    return hashlib.sha1("|".join(rules).encode()).hexdigest()


def read_cached_facts(path: Path, key: dict) -> dict | None:
    try:
        data = json.loads(gzip.decompress(path.read_bytes()))
    except (OSError, EOFError, ValueError):
        return None
    return data.get("facts") if isinstance(data, dict) and data.get("key") == key else None


def write_cached_facts(path: Path, key: dict, facts: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(dict(key=key, facts=facts), separators=(",", ":"), sort_keys=True).encode()
    path.write_bytes(gzip.compress(data, mtime=0))


def read_git_facts(repo: str, a_sha: str, b_sha: str) -> dict:
    """The commit log plus LOC at B of every production source file changed after A by a counted commit."""
    log = read_ai_commit_log(repo, a_sha, b_sha)
    candidates = list_exposure_candidates(log["commits"], list_files_at(repo, log["b"]["sha"]))
    return dict(log, loc_at_b=count_lines_at(repo, log["b"]["sha"], candidates))


def list_exposure_candidates(commits: list[dict], files_at_b: set[str]) -> list[str]:
    paths = {p for c in commits if is_counted_change(c) for p, _, _ in c["numstat"]}
    return sorted(p for p in paths if p in files_at_b and is_production_source(p))


def is_production_source(path: str) -> bool:
    """Production code the judge parses (no json / yaml / svg / md / locale files, no lockfiles)."""
    return role(path) == "prod" and lang_of(path) is not None and not is_lockfile(path)


def is_counted_change(commit: dict) -> bool:
    """A change after A by a human or AI-marked commit that is not a bulk commit (automation does not count)."""
    return commit["after_a"] and commit["class"] not in AUTOMATION_CLASSES and not is_bulk_commit(commit)


def is_bulk_commit(commit: dict) -> bool:
    """More than archaeology.MAX_FILES numstat rows: renames, formatting, lint fixes (left out for every class)."""
    return len(commit["numstat"]) > MAX_FILES


# ---- exposure and strata ----

def build_exposed_files(commits: list[dict], loc_at_b: dict[str, int], files_at_a: set[str]) -> dict[str, ExposedFile]:
    exposed: dict[str, ExposedFile] = {}
    for c in commits:
        if not is_counted_change(c):
            continue
        is_fix = bool(FIX.search(c["subject"]))
        for p in sorted({p for p, _, _ in c["numstat"]}):
            if loc_at_b.get(p, 0) <= 0:
                continue
            f = exposed.setdefault(p, ExposedFile(p, loc_at_b[p], existed_at_a=p in files_at_a))
            f.changes.append((c["time"], c["sha"], is_fix, c["is_ai_marked"]))
            f.is_ai_touched = f.is_ai_touched or c["is_ai_marked"]
    return dict(sorted(exposed.items()))


def assign_strata(exposed: dict[str, ExposedFile]) -> dict[str, tuple[int, int, bool]]:
    """path -> (size decile 0-9 over all exposed files, churn bucket 0-3, existed at A)."""
    edges = compute_decile_edges([f.loc for f in exposed.values()])
    return {p: (bisect_right(edges, f.loc), bucket_churn(len(f.changes)), f.existed_at_a) for p, f in exposed.items()}


def compute_decile_edges(values: list[int]) -> list[int]:
    s = sorted(values)
    return [s[len(s) * k // 10] for k in range(1, 10)] if s else []


def bucket_churn(n_changes: int) -> int:
    return bisect_right(CHURN_BUCKETS, n_changes) - 1


def list_usable_strata(exposed: dict[str, ExposedFile], strata: dict) -> dict[tuple, tuple[list[str], list[str]]]:
    """stratum -> (AI-touched paths, other paths), only strata with >= 1 file in each group."""
    groups: dict[tuple, tuple[list[str], list[str]]] = {}
    for p, f in exposed.items():
        groups.setdefault(strata[p], ([], []))[0 if f.is_ai_touched else 1].append(p)
    return {s: g for s, g in sorted(groups.items()) if g[0] and g[1]}


# ---- counts, top findings, monthly series ----

def count_commits_and_files(commits: list[dict], exposed: dict[str, ExposedFile], usable: dict) -> dict:
    after = [c for c in commits if c["after_a"]]
    by_class = Counter(c["class"] for c in after)
    n_ai = sum(f.is_ai_touched for f in exposed.values())
    bulk = [c for c in after if c["class"] not in AUTOMATION_CLASSES and is_bulk_commit(c)]
    return dict(commits_after_a=len(after), ai_marked_after_a=sum(c["is_ai_marked"] for c in after),
                ai_marked_before_a=sum(c["is_ai_marked"] for c in commits if not c["after_a"]),
                autofix_after_a=by_class["autofix"], bot_after_a=by_class["bot"], unknown_after_a=by_class["unknown"],
                ai_touched_files=n_ai, other_files=len(exposed) - n_ai,
                ai_touched_files_usable=sum(len(g[0]) for g in usable.values()),
                other_files_usable=sum(len(g[1]) for g in usable.values()),
                bulk_commits_excluded_after_a=len(bulk), bulk_ai_commits_excluded_after_a=sum(c["is_ai_marked"] for c in bulk),
                unknown_with_ai_coauthor_after_a=sum(c["has_ai_marker"] for c in after if c["class"] == "unknown"))


def has_enough_signal(counts: dict, thresholds: dict) -> bool:
    return (counts["ai_marked_after_a"] >= thresholds["min_ai_commits"]
            and counts["ai_touched_files_usable"] >= thresholds["min_ai_touched_files"])


def count_unknown_automation(commits: list[dict]) -> list[dict]:
    n = Counter(c["author"] for c in commits if c["after_a"] and c["class"] == "unknown")
    return [dict(author=a, commits=k) for a, k in sorted(n.items(), key=lambda x: (-x[1], x[0]))]


def describe_top_findings(top: list[dict], commits: list[dict], files_at_a: set[str]) -> list[dict]:
    """Per top card: its primary file and the counted commits (no automation, no bulk) that changed it after A."""
    primary = [(f.get("id"), (f.get("files") or [None])[0]) for f in top]
    touches = count_counted_changes_per_path(commits, {p for _, p in primary if p})
    return [dict(id=i, file=p, ai_touched=touches.get(p, (0, 0))[1] > 0, ai_commits_after_a=touches.get(p, (0, 0))[1],
                 commits_after_a=touches.get(p, (0, 0))[0], file_new_since_a=bool(p) and p not in files_at_a)
            for i, p in primary]


def count_counted_changes_per_path(commits: list[dict], paths: set[str]) -> dict[str, tuple[int, int]]:
    """path -> (counted commits after A, of them AI-marked)."""
    n = {p: [0, 0] for p in paths}
    for c in commits:
        if is_counted_change(c):
            for p in {p for p, _, _ in c["numstat"]} & paths:
                n[p][0] += 1
                n[p][1] += c["is_ai_marked"]
    return {p: (a, b) for p, (a, b) in n.items()}


def build_monthly_series(commits: list[dict], first: str, last: str) -> list[dict]:
    """Every month first..last (zero-filled). Line shares: added + deleted lines, lockfiles excluded."""
    months = list_months(first, last)
    rows = {m: Counter() for m in months}
    for c in commits:
        row = rows.get(c["date"][:7])
        if row is not None:
            add_commit_to_month(row, c)
    return [build_month_row(m, rows[m]) for m in months]


def list_months(first: str, last: str) -> list[str]:
    months = [first]
    while months[-1] < last:
        months.append(shift_month(months[-1], 1))
    return months


def add_commit_to_month(row: Counter, c: dict) -> None:
    lines = sum(a + d for p, a, d in c["numstat"] if not is_lockfile(p))
    row["commits"] += 1
    row["lines"] += lines
    row["ai"] += c["is_ai_marked"]
    row["ai_lines"] += lines if c["is_ai_marked"] else 0
    row["autofix"] += c["class"] == "autofix"
    row["bots"] += c["class"] == "bot"
    row["unknown"] += c["class"] == "unknown"


def build_month_row(month: str, r: Counter) -> dict:
    return dict(month=month, commits=r["commits"], ai=r["ai"], autofix=r["autofix"], bots=r["bots"],
                unknown=r["unknown"], ai_share_commits=round(r["ai"] / r["commits"], 4) if r["commits"] else 0.0,
                ai_share_lines=round(r["ai_lines"] / r["lines"], 4) if r["lines"] else 0.0)


# ---- outcomes ----

def build_outcomes(exposed: dict[str, ExposedFile], strata: dict, findings: list[dict], b_time: int,
                   min_events: int) -> list[dict]:
    uncensored = {p: f for p, f in exposed.items() if not is_censored(f, b_time)}
    findings_events = count_findings_born_or_worsened_per_primary_file(findings)
    rework_events = {p: count_rework_fixes(f.changes, find_defining_event(f)) for p, f in uncensored.items()}
    findings_row = build_outcome_row(*FINDINGS_OUTCOME, findings_events, exposed, list_usable_strata(exposed, strata), min_events)
    rework_row = build_outcome_row(*REWORK_OUTCOME, rework_events, uncensored, list_usable_strata(uncensored, strata), min_events)
    return [findings_row, dict(rework_row, n_files_censored=len(exposed) - len(uncensored))]


def count_findings_born_or_worsened_per_primary_file(findings: list[dict]) -> Counter:
    """Each born/worsened finding counts once (deduplicated by id) on its primary file, files[0]."""
    n, seen = Counter(), set()
    for i, f in enumerate(findings):
        key, files = f.get("id") or f"#{i}", f.get("files") or []
        if f.get("genealogy") in COUNTED_GENEALOGY and files and key not in seen:
            seen.add(key)
            n[files[0]] += 1
    return n


def find_defining_event(f: ExposedFile) -> tuple[int, str]:
    """(time, sha) of the first AI-marked change after A for an AI-touched file, else of the first change after A."""
    return min((t, sha) for t, sha, _, is_ai in f.changes if is_ai or not f.is_ai_touched)


def is_censored(f: ExposedFile, b_time: int) -> bool:
    """The 90-day rework window after the defining event does not fit before B."""
    return find_defining_event(f)[0] > b_time - REWORK_SECONDS


def count_rework_fixes(changes: list[tuple], defining: tuple[int, str]) -> int:
    """Distinct fix commits at or after the defining event and within 90 days, never the defining commit itself."""
    t0, sha0 = defining
    return len({sha for t, sha, is_fix, _ in changes if is_fix and sha != sha0 and t0 <= t <= t0 + REWORK_SECONDS})


def build_outcome_row(metric: str, label: str, events: dict, exposed: dict[str, ExposedFile], usable: dict,
                      min_events: int) -> dict:
    groups = build_stratum_arrays(events, exposed, usable)
    n_ai, n_other = count_group_events(groups)
    expected = compute_expected_ai_events(groups)
    note = describe_missing_lift(n_ai, n_other, expected, min_events)
    lift = None if note else compute_adjusted_lift(groups)
    ai_kloc = sum(g.ai_kloc.sum() for g in groups)
    return dict(metric=metric, label=label, ai_rate_per_kloc=round(compute_crude_rate(groups, "ai"), 3),
                other_rate_per_kloc=round(compute_crude_rate(groups, "other"), 3),
                expected_ai_rate_per_kloc=round(float(expected / ai_kloc), 3) if ai_kloc > 0 else 0.0,
                lift=round(lift, 3) if lift is not None else None, ci95=None if note else bootstrap_lift_ci(groups),
                n_ai_files=sum(len(g[0]) for g in usable.values()), n_other_files=sum(len(g[1]) for g in usable.values()),
                strata_used=len(groups), n_events_ai=n_ai, n_events_other=n_other, note=note)


def build_stratum_arrays(events: dict, exposed: dict[str, ExposedFile], usable: dict) -> list[StratumArrays]:
    ev = lambda ps: np.array([events.get(p, 0) for p in ps], dtype=float)
    kloc = lambda ps: np.array([exposed[p].loc / 1000 for p in ps], dtype=float)
    return [StratumArrays(ev(ai), kloc(ai), ev(other), kloc(other)) for ai, other in usable.values()]


def count_group_events(groups: list[StratumArrays]) -> tuple[int, int]:
    return int(sum(g.ai_events.sum() for g in groups)), int(sum(g.other_events.sum() for g in groups))


def describe_missing_lift(n_ai: int, n_other: int, expected: float, min_events: int) -> str | None:
    """Why no lift is reported, or None when it is."""
    if n_ai < min_events or n_other < min_events:
        return f"too few events (AI {n_ai}, other {n_other})"
    return "no expected events in the comparison files" if expected <= 0 else None


def compute_expected_ai_events(groups: list[StratumArrays]) -> float:
    """Events the AI-touched files would have at the other files' per-kLOC rate in the same stratum."""
    return float(sum(g.ai_kloc.sum() * g.other_events.sum() / g.other_kloc.sum() for g in groups))


def compute_adjusted_lift(groups: list[StratumArrays]) -> float | None:
    """Observed AI-touched events / expected events (indirect standardisation)."""
    expected = compute_expected_ai_events(groups)
    return float(sum(g.ai_events.sum() for g in groups) / expected) if expected > 0 else None


def compute_crude_rate(groups: list[StratumArrays], group: str) -> float:
    events = sum(getattr(g, f"{group}_events").sum() for g in groups)
    kloc = sum(getattr(g, f"{group}_kloc").sum() for g in groups)
    return float(events / kloc) if kloc > 0 else 0.0


def bootstrap_lift_ci(groups: list[StratumArrays], n: int = BOOT_N, seed: int = BOOT_SEED) -> list[float | None] | None:
    """Percentile 95% CI; files are resampled within each stratum and group. An infinite bound is None."""
    rng = np.random.default_rng(seed)
    observed, expected = np.zeros(n), np.zeros(n)
    for g in groups:
        ai_events, ai_kloc = resample_sums(rng, g.ai_events, g.ai_kloc, n)
        other_events, other_kloc = resample_sums(rng, g.other_events, g.other_kloc, n)
        observed += ai_events
        expected += ai_kloc * other_events / other_kloc
    return summarise_percentile_ci(compute_resample_lifts(observed, expected))


def resample_sums(rng, events: np.ndarray, kloc: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    idx = rng.integers(0, len(events), size=(n, len(events)))
    return events[idx].sum(axis=1), kloc[idx].sum(axis=1)


def compute_resample_lifts(observed: np.ndarray, expected: np.ndarray) -> np.ndarray:
    """observed / expected; +inf when only expected is 0; resamples with 0 / 0 (no events at all) are dropped."""
    safe = np.where(expected > 0, expected, 1.0)
    lifts = np.where(expected > 0, observed / safe, np.where(observed > 0, np.inf, np.nan))
    return lifts[~np.isnan(lifts)]


def summarise_percentile_ci(lifts: np.ndarray) -> list[float | None] | None:
    """2.5th / 97.5th percentile without interpolation (so +inf stays exact); +inf -> None."""
    if len(lifts) == 0:
        return None
    s = np.sort(lifts)
    lo, hi = s[int(np.floor(0.025 * (len(s) - 1)))], s[int(np.ceil(0.975 * (len(s) - 1)))]
    return [round_finite_or_none(lo), round_finite_or_none(hi)]


def round_finite_or_none(x: float) -> float | None:
    return round(float(x), 3) if np.isfinite(x) else None


# ---- verdict, caveats, judge.md ----

def write_verdict(counts: dict, thresholds: dict, outcomes: list[dict], enough: bool, top: list[dict]) -> str:
    share = counts["ai_marked_after_a"] / counts["commits_after_a"] if counts["commits_after_a"] else 0.0
    parts = [f"{counts['ai_marked_after_a']} of {counts['commits_after_a']} commits after A are AI-marked ({share:.1%}; "
             f"{counts['autofix_after_a']} of them Copilot Autofix)"]
    if top:
        parts.append(f"{sum(t['ai_touched'] for t in top)} of the top {len(top)} findings are in files that AI-marked "
                     f"commits changed after A (file level, not line level)")
    if not enough:
        parts.append(f"Too little signal to compare outcomes (needs >= {thresholds['min_ai_commits']} AI-marked commits "
                     f"after A and >= {thresholds['min_ai_touched_files']} AI-touched production source files in "
                     f"comparable strata; here {counts['ai_marked_after_a']} and {counts['ai_touched_files_usable']}). "
                     f"Counts only. Lower bound")
    else:
        parts.append("AI-touched production source files vs other files of the same size, churn and age: "
                     + "; ".join(describe_outcome(o) for o in outcomes) + ". Lower bound, signal not proof")
    return ". ".join(parts) + "."


def describe_outcome(o: dict) -> str:
    name = "findings born or worsened" if o["metric"] == FINDINGS_OUTCOME[0] else "rework fixes within 90 days"
    if o["note"]:
        return f"{name}: {o['note']}, no lift"
    if not o["ci95"]:
        return f"{name} {format_lift(o['lift'])} (no CI)"
    lo, hi = o["ci95"]
    lo_v = lo if lo is not None else float("inf")
    reading = "higher" if lo_v > 1 else "lower" if hi is not None and hi < 1 else "no clear difference"
    return f"{name} {format_lift(o['lift'])} the expected rate (95% CI {format_ci_bound(lo)}–{format_ci_bound(hi)}, {reading})"


def format_lift(x: float | None) -> str:
    """Lift as the Judge tab shows it: 2 decimals ("6.60x"); the stored number keeps 3."""
    return "-" if x is None else format_two_decimals_like_js(x) + "x"


def format_ci_bound(x: float | None) -> str:
    return "open" if x is None else format_two_decimals_like_js(x)


def format_two_decimals_like_js(x: float) -> str:
    """JS Number.toFixed(2), as the Judge table prints it: the exact binary value, ties rounded up (1.125 -> 1.13)."""
    return str(Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def write_caveats(counts: dict, unknown: list[dict]) -> list[str]:
    names = ", ".join(f"{u['author']} ({u['commits']})" for u in unknown) or "none"
    return ["Lower bound (unmarked AI use is invisible): 'other' files can contain AI-written code.",
            "Signal, not proof: an association after size, churn and age control, not a causal effect.",
            "AI may be used on newer or different features (new modules, other kinds of work); feature type is not controlled.",
            "A module about AI features is not the same as code written by AI.",
            f"Copilot Autofix security commits ({counts['autofix_after_a']}) count as AI-marked and are also reported apart.",
            f"Unknown automation ({names}; {counts['unknown_after_a']} commits) is counted in neither group; "
            f"{counts['unknown_with_ai_coauthor_after_a']} of its commits carry AI co-author trailers and are not "
            f"counted as AI-marked.",
            f"Bulk commits (> {MAX_FILES} files: renames, formatting, lint fixes) are left out of exposure, churn and "
            f"rework for every class: {counts['bulk_commits_excluded_after_a']} after A, "
            f"{counts['bulk_ai_commits_excluded_after_a']} of them AI-marked. Monthly shares still include them.",
            "Rework starts at each file's first AI-marked change (AI-touched) or first change (other); files whose "
            "90-day window does not fit before B are left out.",
            "Findings count once, on their primary file; only production source files (code the judge parses) are compared.",
            "The fix label is a keyword in the commit subject (fix, bug, hotfix, regression), not an issue-tracker label."]


def markdown_lines(ai_risk: dict | None) -> list[str]:
    """judge.md section "Bonus: AI-generated risk (lower bound)"; nothing when the key is missing or skipped."""
    if not ai_risk or ai_risk.get("status") == "skipped":
        return []
    L = ["", "## Bonus: AI-generated risk (lower bound)", ""]
    if ai_risk.get("status") == "error":
        return L + [f"- Not computed: {ai_risk.get('error')}"]
    c = ai_risk["counts"]
    L += [f"**Verdict:** {ai_risk['verdict']}", "",
          f"- AI-marked commits: {c['ai_marked_before_a']} {describe_baseline_window(ai_risk)}, {c['ai_marked_after_a']} after A "
          f"({c['autofix_after_a']} Copilot Autofix); bots {c['bot_after_a']}, unknown automation {c['unknown_after_a']}.",
          f"- Production source files changed after A: {c['ai_touched_files']} AI-touched, {c['other_files']} other "
          f"({c['ai_touched_files_usable']} / {c['other_files_usable']} in comparable size x churn x age strata); "
          f"{c['bulk_commits_excluded_after_a']} bulk commits left out.",
          "- AI-instruction files: " + (", ".join(f"`{x['path']}` {x['date']}" + (f" (#{x['pr']})" if x["pr"] else "")
                                                   for x in ai_risk["instruction_files"]) or "none")]
    L += build_outcome_table_lines(ai_risk["outcomes"])
    L += ["", "Caveats:"] + [f"- {x}" for x in ai_risk["caveats"]]
    return L + ai_twin.markdown_lines(ai_risk.get("twin")) + heating_files.markdown_lines(ai_risk.get("heating_files"))


def describe_baseline_window(ai_risk: dict) -> str:
    """The before-A window the baseline counts: from the first day of A's month minus 12 months up to A."""
    start = (ai_risk.get("monthly") or [{}])[0].get("month")
    since = f"from {start}-01 " if start else ""
    return f"{since}up to A ({WINDOW_MONTHS_BEFORE_A} full months before A's month, plus A's month up to A)"


def build_outcome_table_lines(outcomes: list[dict]) -> list[str]:
    if not outcomes:
        return []
    L = ["", "| Outcome | AI-touched per kLOC | expected per kLOC | other per kLOC | adjusted lift | 95% CI | events AI / other "
         "| files AI / other | strata | note |", "|---|---|---|---|---|---|---|---|---|---|"]
    for o in outcomes:
        ci = "-" if not o["ci95"] else "-".join("open" if x is None else str(x) for x in o["ci95"])
        lift = o["lift"] if o["lift"] is not None else "-"
        note = o["note"] or (f"{o['n_files_censored']} files censored" if "n_files_censored" in o else "")
        L.append(f"| {o['label']} | {o['ai_rate_per_kloc']} | {o['expected_ai_rate_per_kloc']} | {o['other_rate_per_kloc']} "
                 f"| {lift} | {ci} | {o['n_events_ai']} / {o['n_events_other']} | {o['n_ai_files']} / {o['n_other_files']} "
                 f"| {o['strata_used']} | {note} |")
    return L
