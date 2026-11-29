"""`repojudge robust <repo> [--against HEAD~20] [--fix-first-only]`: is the top-10 stable, and is Fix first?

Runs `repojudge analyze` twice on the same commit in separate processes with different hash seeds (catches
set/dict-order nondeterminism) and, with --against, once on a nearby commit (stability under a small real change).
When OUT/judge.json judged the same commit, it also runs `repojudge judge` twice the same way (`fix_first`): the
Fix-first top 5 the report shows (the judge top 5, DEC-003) must come out of both runs in the same order with the
same result hash. `--fix-first-only` runs just that part (after `repojudge judge --out OUT`).
The LLM is off in these runs: they test the deterministic pipeline (the judge's LLM text comes after its ranking and
is not hashed). The result is merged into OUT/run.json when that file exists (written by an earlier
`repojudge analyze --out OUT`).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from repojudge.commands.analyze import JUDGE_CACHES, record_run_info

JUDGE_SEEDS = (1, 2)            # PYTHONHASHSEED of the two Fix-first judge runs
JUDGE_TIMEOUT_S = 3600          # one judge run on a large repo (n8n) takes minutes
NOT_REUSED = ("judge.json", "llm_usage.json", ".llm_cache")   # each run ranks on its own, LLM off
LLM_KEYS = ("REPOJUDGE_LLM_URL", "REPOJUDGE_LLM_KEY", "CHECK24_LLM_API_KEY", "LLM_API_KEY", "ANTHROPIC_API_KEY")
FIX_FIRST_METHOD = ("`repojudge judge` in separate processes (PYTHONHASHSEED 1, 2), LLM off, GitHub answers and "
                    "caches frozen from OUT; top = the judge top 5 in DEC-003 order, hash = the judge result hash")


def run_robust(repo: str, rev: str = "HEAD", against: str | None = None, out: str | None = None,
               since: str | None = None, depth: int | None = None, window_months: int | None = None,
               fix_first_only: bool = False) -> dict:
    if fix_first_only:
        return run_fix_first_twice_and_record(repo, rev, out)
    flags = build_analyze_flags(since, depth, window_months)
    top_seed1 = analyze_in_fresh_process_and_read_top10(repo, rev, 1, flags)
    top_seed2 = analyze_in_fresh_process_and_read_top10(repo, rev, 2, flags)
    result = dict(same_commit=compare_top10(top_seed1, top_seed2), top10=top_seed1)
    if against:
        top_against = analyze_in_fresh_process_and_read_top10(repo, against, 1, flags)
        result["vs_" + against] = compare_top10(top_seed1, top_against)
        result["against_sha"] = resolve_sha(repo, against)
    result["head"] = resolve_sha(repo, rev)
    fix_first = judge_twice_if_judged(repo, out, result["head"])
    if fix_first:
        result["fix_first"] = fix_first
    record_robust_if_run_json_exists(out, result)
    return result


def build_analyze_flags(since: str | None, depth: int | None, window_months: int | None) -> list[str]:
    """The analyze options the user gave to robust, passed on unchanged to every analyze run."""
    flags = []
    if since:
        flags += ["--since", since]
    if depth:
        flags += ["--depth", str(depth)]
    if window_months:
        flags += ["--window-months", str(window_months)]
    return flags


def analyze_in_fresh_process_and_read_top10(repo: str, rev: str, seed: int, flags: list[str]) -> list[str]:
    """`repojudge analyze` in a new Python process (PYTHONHASHSEED=seed, LLM off) into a temp dir; top-10 finding ids."""
    d = tempfile.mkdtemp(prefix="repojudge_robust_")
    env = llm_off_env(seed)  # LLM off: test the pipeline
    cmd = [sys.executable, "-m", "repojudge", "analyze", repo, "--rev", rev, "--out", d] + flags
    subprocess.run(cmd, check=True, env=env, capture_output=True)
    r = json.loads(Path(d, "results.json").read_text())
    return [f["id"] for f in r["findings"][:10]]


def llm_off_env(seed: int) -> dict:
    """The environment of a robust run: PYTHONHASHSEED=seed and every LLM key blanked (an empty variable also stops
    llm/client.py load_dotenv from reading the key from a .env in the working directory)."""
    return dict(os.environ, PYTHONHASHSEED=str(seed), **{k: "" for k in LLM_KEYS})


def compare_top10(t1: list[str], t2: list[str]) -> dict:
    jac = len(set(t1) & set(t2)) / len(set(t1) | set(t2)) if t1 or t2 else 1.0
    return dict(top10_jaccard=round(jac, 3), same_order=t1 == t2)


def resolve_sha(repo: str, rev: str) -> str:
    return subprocess.run(["git", "-C", repo, "rev-parse", rev], capture_output=True, text=True).stdout.strip()


def record_robust_if_run_json_exists(out: str | None, result: dict) -> None:
    if out and Path(out, "run.json").exists():
        record_run_info(out, robust=result)


# ---------------------------------------------------------------- Fix first (the judge top 5), run twice


def run_fix_first_twice_and_record(repo: str, rev: str, out: str | None) -> dict:
    """--fix-first-only: the two judge runs for OUT/judge.json's commit, merged into run.json `robust.fix_first`
    (the analysis top-10 part of `robust` stays as recorded)."""
    head = resolve_sha(repo, rev)
    fix_first = judge_twice_if_judged(repo, out, head)
    if fix_first is None:
        raise SystemExit(f"repojudge robust --fix-first-only: no {Path(out or '.') / 'judge.json'} for {head[:10]} "
                         f"(run `repojudge judge {repo} --b {head} --out {out}` first)")
    if out and Path(out, "run.json").exists():
        robust = read_recorded_robust(out)
        robust["fix_first"] = fix_first
        record_run_info(out, robust=robust)
    return fix_first


def read_recorded_robust(out: str) -> dict:
    try:
        robust = json.loads(Path(out, "run.json").read_text()).get("robust")
    except (OSError, ValueError):
        return {}
    return robust if isinstance(robust, dict) else {}


def judge_twice_if_judged(repo: str, out: str | None, head: str) -> dict | None:
    """When OUT/judge.json judged `head`: `repojudge judge` for its A and B in two fresh processes, then compares
    each run's top 5 and result hash with each other and with OUT/judge.json. None without such a judge.json."""
    judged = read_judge_json_of_commit(out, head)
    if judged is None:
        return None
    runs = [judge_in_fresh_process(repo, out, judged, seed) for seed in JUDGE_SEEDS]
    return compare_fix_first_runs(head, judged, runs)


def read_judge_json_of_commit(out: str | None, head: str) -> dict | None:
    try:
        judged = json.loads(Path(out or ".", "judge.json").read_text())
    except (OSError, ValueError):
        return None
    return judged if (judged.get("b") or {}).get("sha") == head else None


def judge_in_fresh_process(repo: str, out: str, judged: dict, seed: int) -> dict:
    """One `repojudge judge` run (PYTHONHASHSEED=seed, LLM off, no network) into a temp dir that holds OUT's frozen
    GitHub answers, appeals and caches; returns its record: run id, start time, seed, pid, top 5 and result hash."""
    d = Path(tempfile.mkdtemp(prefix="repojudge_robust_judge_"))
    try:
        copy_frozen_judge_inputs(Path(out), d)
        env = llm_off_env(seed)  # LLM off: test the ranking
        started, t0 = datetime.now(timezone.utc).isoformat(timespec="microseconds"), time.time()
        proc = subprocess.Popen(judge_command(repo, judged, d), env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True)
        _, err = proc.communicate(timeout=JUDGE_TIMEOUT_S)
        if proc.returncode != 0:
            raise RuntimeError(f"robust judge run (seed {seed}) failed: {(err or '').strip().splitlines()[-1:]}")
        j = json.loads((d / "judge.json").read_text())
        return dict(run_id=uuid.uuid4().hex[:12], started=started, seed=seed, pid=proc.pid,
                    seconds=round(time.time() - t0, 1), a=j["a"]["sha"], b=j["b"]["sha"], top=j["top"], hash=j["hash"])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def copy_frozen_judge_inputs(src: Path, dst: Path) -> None:
    """OUT's frozen GitHub answers, appeals and caches (commands/analyze.py JUDGE_CACHES + appeals.json) into DST,
    without OUT's judge outputs and LLM cache."""
    for name in (*JUDGE_CACHES, "appeals.json"):
        p = src / name
        if name in NOT_REUSED or not p.exists():
            continue
        if p.is_dir():
            shutil.copytree(p, dst / name)
        else:
            shutil.copy2(p, dst / name)


def judge_command(repo: str, judged: dict, out: Path) -> list[str]:
    """The judge run that made judged (same A, B and analysis mode), offline: --no-gh and --no-osv read the frozen
    answers copied next to it."""
    mode = (judged.get("precision") or {}).get("used") or "fast"
    top = ["--top", str(judged["top_n"])] if judged.get("top_n") else []   # same Fix-first size (--top / repojudge.toml)
    return [sys.executable, "-m", "repojudge", "judge", repo, "--a", judged["a"]["sha"], "--b", judged["b"]["sha"],
            "--precision", mode, "--no-gh", "--no-osv", "--out", str(out)] + top


def compare_fix_first_runs(head: str, judged: dict, runs: list[dict]) -> dict:
    """run.json `robust.fix_first`: every run's top 5 (same ids, same order) and result hash against the first run's
    and against OUT/judge.json (what the report shows)."""
    same = all(r["top"] == runs[0]["top"] and r["hash"] == runs[0]["hash"] for r in runs)
    shown = all(r["top"] == judged.get("top") and r["hash"] == judged.get("hash") for r in runs)
    return dict(head=head, a=judged["a"]["sha"], runs=runs, identical=same, matches_judge_json=shown,
                judge_top=judged.get("top"), judge_hash=judged.get("hash"), method=FIX_FIRST_METHOD)
