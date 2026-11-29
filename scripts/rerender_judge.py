"""Judge re-render (no judge pipeline, no LLM): judge.json of OUT + snapshot B -> report/judge_report.write_judge,
which rewrites results.json, report.md and index.html with this checkout's code. judge.json/.md/.sarif are kept as they are.
usage: uv run python scripts/rerender_judge.py out/<repo> <checkout>"""
import json
import sys
import time
from pathlib import Path

from repojudge.judge.snapshots import load_snapshot
from repojudge.report.judge_report import write_judge

def main():
    out, repo = Path(sys.argv[1]), sys.argv[2]
    t0 = time.time()
    r = json.loads((out / "judge.json").read_text())
    keep = {n: (out / n).read_bytes() for n in ("judge.json", "judge.md", "judge.sarif")}
    sb = load_snapshot(repo, r["b"]["sha"])
    write_judge(out, r, sb, repo)
    for n, b in keep.items():
        (out / n).write_bytes(b)
    print(f"judge re-render {out.name}: {time.time() - t0:.1f}s, b={sb.sha[:10]}")


if __name__ == "__main__":   # parse_repo spawns worker processes that re-import this file
    main()
