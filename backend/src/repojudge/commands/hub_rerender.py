"""Last step of a `repojudge hub` job: rebuild OUT/index.html from OUT/judge.json + snapshot B (no judge pipeline, no
LLM), so drift.json, fix_audit.json, selftest.json, run.json robust and judge.json drift_judgment written after
`judge` show in the report. judge.json/.md/.sarif stay as they are (same as scripts/rerender_judge.py).
usage: python -c "import sys; from repojudge.commands.hub_rerender import main; main(sys.argv[1:])" OUT REPO
(never `python -m` this file on Windows: see hub_jobs.RERENDER)."""
from __future__ import annotations

import json
import time
from pathlib import Path


def rerender(out: str, repo: str) -> float:
    from repojudge.judge.snapshots import load_snapshot
    from repojudge.report.judge_report import write_judge
    t0, o = time.time(), Path(out)
    result = json.loads((o / "judge.json").read_text(encoding="utf-8"))
    keep = {n: (o / n).read_bytes() for n in ("judge.json", "judge.md", "judge.sarif") if (o / n).exists()}
    write_judge(o, result, load_snapshot(repo, result["b"]["sha"]), repo)
    for n, b in keep.items():
        (o / n).write_bytes(b)
    return round(time.time() - t0, 1)


def main(args: list[str]) -> None:
    print(f"re-render: {rerender(args[0], args[1])}s")
