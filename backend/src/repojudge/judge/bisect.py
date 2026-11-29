"""Test bisection: the first bad commit between --good and --bad by RUNNING a test (`git bisect run`), "proven"
instead of SZZ's "suspected" (the syzbot / ClusterFuzz approach).

Safety: the user's repo is never written to. We make a shared clone under /tmp (`git clone --shared`: no object
copy, no change to the source repo), bisect there, and delete it afterwards. Each test step has a timeout; a step
that times out is skipped (exit 125, "cannot test this commit"), and the whole bisection has an overall timeout.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from repojudge.judge.archaeology import PR_NUM

STEP_TIMEOUT_S = 600
TOTAL_TIMEOUT_S = 3600
FIRST_BAD = re.compile(r"^([0-9a-f]{40}) is the first bad commit", re.M)
STEP_RUNNER = """import subprocess, sys
try:
    rc = subprocess.run(sys.argv[2], shell=True, timeout=float(sys.argv[1])).returncode
except subprocess.TimeoutExpired:
    rc = 125
sys.exit(rc if 0 <= rc < 128 else 1)  # signals / >= 128 would abort git bisect: count them as bad
"""


def _git(repo: str, *args: str, timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, encoding="utf-8", errors="replace",
                          timeout=timeout)


def make_throwaway_clone(repo: str, bad: str) -> tuple[Path, Path]:
    """(temp dir, clone) under /tmp: a shared clone checked out at `bad`; the source repo is untouched."""
    tmp = Path(tempfile.mkdtemp(prefix="repojudge_bisect_", dir="/tmp"))
    clone = tmp / "repo"
    subprocess.run(["git", "clone", "--quiet", "--shared", "--no-checkout", str(Path(repo).resolve()), str(clone)],
                   check=True, capture_output=True)
    _git(str(clone), "checkout", "--quiet", "--detach", bad).check_returncode()
    return tmp, clone


def write_step_runner(tmp: Path) -> Path:
    """The per-step wrapper lives next to the clone, not in it, so the work tree stays clean between steps."""
    p = tmp / "step.py"
    p.write_text(STEP_RUNNER)
    return p


def run_git_bisect(clone: Path, good: str, bad: str, runner: Path, test: str, step_timeout: float,
                   total_timeout: float) -> str:
    _git(str(clone), "bisect", "start", bad, good).check_returncode()
    try:
        p = _git(str(clone), "bisect", "run", sys.executable, str(runner), str(step_timeout), test, timeout=total_timeout)
        return p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return f"bisection stopped after {total_timeout:.0f} s"
    finally:
        _git(str(clone), "bisect", "reset", "--quiet")


def describe_first_bad(clone: Path, log: str, good: str, bad: str) -> dict:
    m = FIRST_BAD.search(log)
    steps = log.count("running ")
    if not m:
        return dict(status="no first bad commit found", good=good, bad=bad, steps=steps, log_tail=log[-800:])
    sha = m.group(1)
    subject = _git(str(clone), "log", "-1", "--format=%s", sha).stdout.strip()
    date = _git(str(clone), "log", "-1", "--format=%cI", sha).stdout.strip()
    pr = PR_NUM.search(subject)
    return dict(status="proven", first_bad=sha, subject=subject, date=date, pr=int(pr.group(1)) if pr else None,
                good=good, bad=bad, steps=steps)


def compare_with_szz(res: dict, szz_json: str | None) -> dict:
    """Does the proven first bad commit appear among SZZ's suspected introducers? (only if a szz.json is given)"""
    if not szz_json or res.get("status") != "proven":
        return res
    szz = json.loads(Path(szz_json).read_text())
    cands = {s for f in szz.get("fixes", []) for s in f["candidates"]}
    intro = {f["introducing"] for f in szz.get("fixes", []) if f.get("introducing")}
    return dict(res, szz=dict(in_candidates=res["first_bad"] in cands, is_r_szz_introducer=res["first_bad"] in intro))


def run_bisect(repo: str, good: str, bad: str, test: str, step_timeout: float = STEP_TIMEOUT_S,
               total_timeout: float = TOTAL_TIMEOUT_S, szz_json: str | None = None) -> dict:
    """First bad commit for `test` (exit 0 = good, 125 = skip, other = bad), found in a throwaway clone."""
    good_sha, bad_sha = (_git(repo, "rev-parse", r).stdout.strip() for r in (good, bad))
    tmp, clone = make_throwaway_clone(repo, bad_sha)
    try:
        log = run_git_bisect(clone, good_sha, bad_sha, write_step_runner(tmp), test, step_timeout, total_timeout)
        return compare_with_szz(describe_first_bad(clone, log, good_sha, bad_sha), szz_json)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def summary_line(res: dict) -> str:
    if res.get("status") != "proven":
        return f"bisect: {res.get('status')} ({res.get('steps', 0)} steps)"
    who = f"PR #{res['pr']}" if res.get("pr") else res["first_bad"][:10]
    agree = ""
    if "szz" in res:
        agree = "; SZZ agrees" if res["szz"]["in_candidates"] else "; SZZ did not suspect it"
    return f"first bad commit {res['first_bad'][:10]} ({who}, {res['date'][:10]}): {res['subject'][:90]} [{res['steps']} steps, proven{agree}]"
