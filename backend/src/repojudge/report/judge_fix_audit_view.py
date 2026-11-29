"""Fix Audit panel payload (D.fix_audit): fix_audit.json (judge/fix_audit.py) slimmed to what
frontend/js/judge/fix_audit.js draws. Cases with a fix verdict are kept; measurement effects and renames are only counted."""
from __future__ import annotations

import json
from pathlib import Path

SHOWN_LABELS = ("real_fix", "cosmetic", "smell_moved", "code_deleted", "file_deleted", "unresolved")   # panel order


def load_fix_audit_view(out: Path) -> dict | None:
    """D.fix_audit from <out>/fix_audit.json, or None when the file is absent or unreadable."""
    path = Path(out) / "fix_audit.json"
    if not path.is_file():
        return None
    try:
        return build_fix_audit_view(json.loads(path.read_text()))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def build_fix_audit_view(audit: dict) -> dict:
    summary = audit.get("summary") or {}
    return dict(repo=audit.get("repo"), a=audit.get("a"), b=audit.get("b"), seconds=audit.get("seconds"),
                by_label=summary.get("by_label") or {}, ai=summary.get("ai") or {},
                first_parent_commits=audit.get("first_parent_commits"), consistency_at_a=audit.get("consistency_at_a"),
                cases=sort_shown_cases([slim_case(c) for c in audit.get("cases") or [] if c.get("label") in SHOWN_LABELS]))


def sort_shown_cases(cases: list[dict]) -> list[dict]:
    """Real fixes, then cosmetic, then smell moved, ...; within a label the audit's own order (stable sort)."""
    return sorted(cases, key=lambda c: SHOWN_LABELS.index(c["label"]))


def slim_case(c: dict) -> dict:
    metric = c.get("metric")
    return dict(label=c["label"], kind=c.get("kind"), title=(c.get("finding_at_a") or {}).get("title"),
                file_at_a=c.get("file_at_a"), file_at_b=c.get("file_at_b"), metric=metric,
                before=metric_value(c.get("metric_before"), metric), after=metric_value(c.get("metric_after"), metric),
                commit=slim_commit(c.get("commit")), reason=c.get("reason"),
                evidence=[{k: e.get(k) for k in ("file", "line", "rev", "why")} for e in c.get("evidence") or []])


def metric_value(values: dict | None, metric: str | None):
    return (values or {}).get(metric) if metric else None


def slim_commit(commit: dict | None) -> dict | None:
    if not commit:
        return None
    return {k: commit.get(k) for k in ("sha", "short", "pr", "date", "subject", "is_ai", "ai_class")}
