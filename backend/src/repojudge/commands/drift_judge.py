"""`repojudge drift-judge <repo> --out OUT`: one LLM judgment "better or worse after AI, and why" on numbered facts
from OUT/judge.json + OUT/drift.json (llm/drift_judgment.py), validated deterministically, written to
judge.json['drift_judgment'] without re-running the judge; its ledger goes to llm_usage.json['drift_judgment']."""
from __future__ import annotations

import json
from pathlib import Path

from repojudge.llm import drift_judgment
from repojudge.llm.usage import Usage

CACHE_SUBDIR = "drift-judgment"


def run_drift_judge(out: str, call=None, usage: Usage | None = None) -> dict:
    o = Path(out)
    judge, drift = read_json(o / "judge.json"), read_json(o / "drift.json")
    packet = drift_judgment.build_packet(judge, drift)
    usage = usage or Usage()
    result = drift_judgment.judge_drift(packet, o / ".llm_cache" / CACHE_SUBDIR, usage, call)
    judge["drift_judgment"] = result
    (o / "judge.json").write_text(json.dumps(judge, indent=1, sort_keys=True, default=str))
    record_ledger(o / "llm_usage.json", usage)
    return result


def read_json(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"{path} missing: run `repojudge judge` and `repojudge drift` with this --out first")
    return json.loads(path.read_text())


def record_ledger(path: Path, usage: Usage) -> None:
    try:
        ledger = json.loads(path.read_text()) if path.is_file() else {}
    except ValueError:
        ledger = {}
    ledger["drift_judgment"] = usage.ledger_json()
    path.write_text(json.dumps(ledger, indent=1, sort_keys=True))
