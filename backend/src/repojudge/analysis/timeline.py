"""Timeline between two commits A..B (git only): K evenly spaced drift snapshots (always incl. the commit just before
the AI marker when it lies inside A..B) and one weekly line-change series from a single `git log --numstat` pass.

Weekly series: code files only (core.parse.lang_of, the language set the parser reads; generated files excluded),
merges skipped (their lines are in the merged commits). Bulk commits (> BULK_FILES numstat rows: moves, formatting)
are counted and flagged `bulk`, never dropped."""
from __future__ import annotations

import re
import subprocess
from collections import defaultdict
from datetime import date, timedelta

from repojudge.core.history import _rename_target
from repojudge.core.parse import lang_of

BULK_FILES = 60  # = judge.archaeology.MAX_FILES (analysis must not import judge; a test keeps them equal)
TOP_PER_WEEK = 3
TITLE_MAX = 90
GENERATED_RE = re.compile(r"(^|/)(__generated__|generated|gen)/|\.generated\.|\.g\.dart$|_pb2\.py$|\.pb\.[jt]s$")
PR_RE = re.compile(r"\(#(\d+)\)")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, encoding="utf-8",
                          errors="replace").stdout


def resolve_point(repo: str, spec: str, base: str = "HEAD") -> tuple[str, str, str]:
    """'YYYY-MM-DD' (last first-parent commit of `base` before that day) or any rev -> (sha, label date, commit date)."""
    if DATE_RE.fullmatch(spec):
        sha = _git(repo, "rev-list", "-1", "--first-parent", f"--before={spec} 00:00:00 +0000", base).strip()
        if not sha:
            raise ValueError(f"no commit before {spec}")
        label = spec
    else:
        sha = _git(repo, "rev-parse", f"{spec}^{{commit}}").strip()
        label = None
    cdate = _git(repo, "log", "-1", "--format=%cI", sha).strip()
    return sha, label or cdate[:10], cdate


def spaced_dates(d0: str, d1: str, k: int, marker: str | None) -> list[str]:
    """k dates from d0 to d1 (both kept), evenly spaced; the interior date nearest the marker becomes the marker when
    d0 < marker < d1 (so 'the commit just before the marker' is always a snapshot)."""
    a, b = date.fromisoformat(d0), date.fromisoformat(d1)
    k = max(2, k)
    out = [(a + timedelta(days=round(i * (b - a).days / (k - 1)))).isoformat() for i in range(k)]
    if marker and d0 < marker < d1 and marker not in out:
        if k > 2:
            m = date.fromisoformat(marker)
            i = min(range(1, k - 1), key=lambda j: (abs((date.fromisoformat(out[j]) - m).days), j))
            out[i] = marker
        else:
            out.insert(1, marker)
    return sorted(set(out))


def timeline_snaps(repo: str, frm: str, to: str, k: int, marker: str, window_since) -> list[dict]:
    """Drift snapshot list (drift.select_snapshots format) for A..B. window_since: label date -> window start."""
    b_sha, b_label, b_cdate = resolve_point(repo, to)
    a_sha, a_label, a_cdate = resolve_point(repo, frm, b_sha)
    snaps = []
    for d in spaced_dates(a_label, b_label, k, marker):
        if d == a_label:
            sha, cdate = a_sha, a_cdate
        elif d == b_label:
            sha, cdate = b_sha, b_cdate
        else:
            sha, _, cdate = resolve_point(repo, d, b_sha)
        snaps.append(dict(date=d, sha=sha, commit_date=cdate, window_since=window_since(d)))
    return snaps


def is_code(path: str) -> bool:
    return bool(lang_of(path)) and not GENERATED_RE.search(path)


def _monday(d: str) -> date:
    x = date.fromisoformat(d[:10])
    return x - timedelta(days=x.weekday())


def weekly_series(repo: str, a_sha: str, b_sha: str, a_date: str, b_date: str) -> dict:
    """One `git log A..B --no-merges --numstat` pass -> per week (Monday): added, deleted, net, commits, top 3."""
    out = _git(repo, "log", f"{a_sha}..{b_sha}", "--no-merges", "--numstat", "--format=%x1e%H%x1f%cI%x1f%s%x1f")
    weeks: dict = defaultdict(lambda: dict(added=0, deleted=0, commits=0, cs=[]))
    total, start, end = 0, _monday(a_date), _monday(b_date)
    for rec in out.split("\x1e")[1:]:
        sha, cdate, title, rest = (rec.split("\x1f", 3) + [""] * 4)[:4]
        rows = [ln.split("\t") for ln in rest.splitlines() if ln.count("\t") == 2]
        add = dele = 0
        code = False
        for ad, de, p in rows:
            if is_code(_rename_target(p)):
                code = True
                add += int(ad) if ad.isdigit() else 0
                dele += int(de) if de.isdigit() else 0
        if not code:
            continue
        total += 1
        w = weeks[min(max(_monday(cdate), start), end).isoformat()]  # older/newer commit dates: edge weeks
        w["added"] += add
        w["deleted"] += dele
        w["commits"] += 1
        pr = PR_RE.search(title)
        c = dict(sha=sha[:10], title=title.strip()[:TITLE_MAX], pr=int(pr.group(1)) if pr else None,
                 added=add, deleted=dele)
        if len(rows) > BULK_FILES:
            c["bulk"] = True
        w["cs"].append(c)
    series, wk = [], start
    while wk <= end:
        w = weeks.get(wk.isoformat(), dict(added=0, deleted=0, commits=0, cs=[]))
        top = sorted(w["cs"], key=lambda c: (-(c["added"] + c["deleted"]), c["sha"]))[:TOP_PER_WEEK]
        series.append(dict(week=wk.isoformat(), added=w["added"], deleted=w["deleted"], net=w["added"] - w["deleted"],
                           commits=w["commits"], top=top))
        wk += timedelta(days=7)
    return dict(weekly=series, commits_total=total)
