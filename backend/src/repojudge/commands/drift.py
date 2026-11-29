"""`repojudge drift <repo> [--from A] [--to B] [--snapshots K] | [--dates ...]`: architecture snapshots over time
(analysis/drift.py) + weekly line changes A..B -> OUT/drift.json (+ OUT/drift_dirs.json.gz); runtime -> OUT/run.json."""
from __future__ import annotations

import time

from repojudge.analysis.drift import DEFAULT_FROM, DEFAULT_SNAPSHOTS, run_drift
from repojudge.commands.analyze import record_run_info


def run_drift_and_record_seconds(repo: str, dates: list[str] | None, out: str, depth: int | None = None,
                                 window_months: int | None = None, frm: str | None = None, to: str | None = None,
                                 k: int | None = None) -> dict:
    t = time.time()
    d = run_drift(repo, dates, out, depth, window_months=window_months or 6, frm=frm or DEFAULT_FROM, to=to or "HEAD",
                  k=k or DEFAULT_SNAPSHOTS)
    record_run_info(out, drift_seconds=round(time.time() - t, 1))
    return d


def parse_dates(text: str | None) -> list[str] | None:
    """'2024-03-01, 2025-03-01,HEAD' -> ['2024-03-01', '2025-03-01', 'HEAD']; None = drift's default dates."""
    return [d.strip() for d in text.split(",") if d.strip()] if text else None
