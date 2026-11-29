"""Step 4 gate "user appeal": a finding a user marked "not useful" goes to Appeals with the user's reason.

Input `appeals.json` (written by the Judge tab's appeal button, or by hand):
    {"version": 1, "appeals": [{"id": "<finding id>", "reason": "<text>", "by": "<name>", "at": "<ISO date>"}]}
Only findings shown to users (survivors of the automatic gates) can be appealed. appeal_stats is the "not useful" rate
that Google's Tricorder keeps below 10% per analyzer (Sadowski et al., CACM 2018): rate = appealed / shown.
"""
from __future__ import annotations

import json
from pathlib import Path

APPEALS_VERSION = 1
TRICORDER_MAX_RATE = 0.10


def resolve_appeals_path(out: Path, appeals: str | None) -> Path | None:
    """--appeals PATH if given, else <out>/appeals.json when it exists, else None."""
    if appeals:
        return Path(appeals)
    default = Path(out) / "appeals.json"
    return default if default.exists() else None


def read_appeals(path: Path | None) -> dict[str, dict]:
    """finding id -> {reason, by, at}; the first entry per id wins. Raises ValueError on a malformed file."""
    if path is None:
        return {}
    data = json.loads(Path(path).read_text())
    if not isinstance(data, dict) or data.get("version") != APPEALS_VERSION or not isinstance(data.get("appeals"), list):
        raise ValueError(f"{path}: expected {{\"version\": {APPEALS_VERSION}, \"appeals\": [...]}}")
    out = {}
    for a in data["appeals"]:
        if not isinstance(a, dict) or not a.get("id"):
            raise ValueError(f"{path}: every appeal needs an \"id\"")
        out.setdefault(str(a["id"]), dict(reason=str(a.get("reason") or "not useful"), by=str(a.get("by") or "anonymous"),
                                          at=str(a.get("at") or "")))
    return out


def appeal_reason(a: dict) -> str:
    return f"appealed: {a['reason']} ({a['by']}, {a['at']})"


def split_appealed_findings(shown: list[dict], appeals: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """(kept, appealed): appealed findings get verdict SUPPRESSED, the user's reason and a failed 'user appeal' gate."""
    kept, appealed = [], []
    for f in shown:
        a = appeals.get(f["id"])
        if a is None:
            kept.append(f)
            continue
        appealed.append(dict(f, verdict="SUPPRESSED", reason=appeal_reason(a), appeal=a,
                             gates=list(f.get("gates") or []) + [dict(gate="user appeal", passed=False, note=appeal_reason(a))]))
    return kept, appealed


def appeal_stats(n_shown: int, n_appealed: int) -> dict:
    return dict(shown=n_shown, appealed=n_appealed, rate=round(n_appealed / n_shown, 4) if n_shown else 0.0)


def unmatched_appeal_ids(appeals: dict[str, dict], shown: list[dict]) -> list[str]:
    """Appeals whose id no shown finding carries (e.g. the code changed and the finding is gone)."""
    ids = {f["id"] for f in shown}
    return sorted(i for i in appeals if i not in ids)
