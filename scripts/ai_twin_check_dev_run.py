"""Check that judge/ai_twin.py is a faithful port of the frozen pre-registration script (twin_all.py).

Runs the PORTED pipeline (build_ai_twin) with the FROZEN rules from judge/ai_twin_rules.build_frozen_rules (the
script's AI-marker regexes and order, its hand-written areas for n8n / keycloak / artemis, "after A" = committer time
>= 2025-03-01 UTC, history from 2024-08-01) and prints the same numbers as the frozen outputs (n8n_all.out,
keycloak.out, the Artemis out-of-sample run), so the two can be compared line by line.

usage: uv run python scripts/ai_twin_check_dev_run.py <repo dir> <B rev> [--a 2025-03-01] [--out DIR]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from repojudge.judge.ai_twin import build_ai_twin
from repojudge.judge.ai_twin_rules import build_frozen_rules
from repojudge.judge.snapshots import resolve_rev

FROZEN_AFTER_A, FROZEN_HISTORY = "2025-03-01 00:00:00 +0000", "2024-08-01 00:00:00 +0000"   # twin_all.py A_TS, --since


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo"), ap.add_argument("b"), ap.add_argument("--a", default="2025-03-01")
    ap.add_argument("--out", default="/tmp/ai-twin-dev-check")
    a = ap.parse_args()
    name = Path(a.repo).resolve().name
    b = subprocess.run(["git", "-C", a.repo, "rev-parse", a.b], capture_output=True, text=True, check=True).stdout.strip()
    r = build_ai_twin(a.repo, resolve_rev(a.repo, a.a), b, Path(a.out) / name, rules=build_frozen_rules(name))
    print_like_frozen_output(name, r)
    return 0


def print_like_frozen_output(name: str, r: dict) -> None:
    c = r["counts"]
    same = r["after_a_from"] == FROZEN_AFTER_A and r["history_from"] == FROZEN_HISTORY
    print(f"== {name} (port, frozen rules) after A from {r['after_a_from']}, history from {r['history_from']} "
          f"({'same days as the frozen script' if same else 'NOT the frozen script days'})")
    print(f"commits read: {c['commits_read']}; after A: {c['commits_after_a']}; AI-marked {c['ai_after_a']} "
          f"(AI tool as author {c['ai_tool_author_after_a']}); bot {c['bot_after_a']}; autofix {c['autofix_after_a']}; "
          f"unmarked {c['unmarked_after_a']}")
    print(f"match strict: {c['strict_matches']}/{c['eligible_ai']} = {c['match_rate']:.0%}; distinct twins {c['distinct_twins']}; "
          f"loose {c['loose_matches']}/{c['eligible_ai']}; pairs with full 30d window: {c['pairs_full_window']}")
    print(f"O1 blame jobs: {r['run']['blame_jobs']} ({r['run']['blame_cached']} cached) in {r['run']['blame_seconds']}s")
    for t in r["twin"]:
        print(f"{t['metric'].upper()} twin: n={t['n']} AI={t['ai_mean']} twin={t['twin_mean']} diff={t['diff']:+.3f} "
              f"CI95 pairs[{t['ci_pairs'][0]:+.3f},{t['ci_pairs'][1]:+.3f}] by author[{t['ci_author'][0]:+.3f},{t['ci_author'][1]:+.3f}] authors={t['n_authors']}")
    for n in r["naive"]:
        print(f"NAIVE {n['metric'].upper()}: AI n={n['n_ai']} {n['ai_mean']} vs unmarked n={n['n_unmarked']} {n['unmarked_mean']} "
              f"diff={n['diff']:+.3f} CI95[{n['ci'][0]:+.3f},{n['ci'][1]:+.3f}]")
    v = r["verdict"]
    print("verdict:", v["state"], "mde", v["mde_pts"], "pts; reasons:", "; ".join(v["reasons"]) or "-")


if __name__ == "__main__":
    sys.exit(main())
