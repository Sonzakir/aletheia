"""`repojudge bisect <repo> --good A --bad B --test "<cmd>"`: first bad commit by running the test (judge/bisect.py),
printed as one summary line plus the JSON result."""
from __future__ import annotations

import json

from repojudge.judge.bisect import run_bisect, summary_line


def run_bisect_and_print(repo: str, good: str, bad: str, test: str, step_timeout: float, szz_json: str | None) -> dict:
    res = run_bisect(repo, good, bad, test, step_timeout, szz_json=szz_json)
    print(summary_line(res))
    print(json.dumps(res, indent=1, sort_keys=True))
    return res
