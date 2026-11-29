"""`repojudge fix-audit <repo> [--a 2025-03-01] [--b HEAD] [--out out]`: which commit removed each finding of A that
is gone at B, and was it a real fix or cosmetic (judge/fix_audit.py; deterministic, no LLM).
Writes OUT/<repo name>/fix_audit.json and fix_audit.md."""
from __future__ import annotations

import json
import time
from pathlib import Path

from repojudge.analysis.drift import shift_months
from repojudge.judge import antipatterns, archaeology, design, fix_audit
from repojudge.judge.snapshots import load_snapshot, resolve_rev
from repojudge.report.fix_audit_report import render_fix_audit_md


def run_fix_audit(repo: str, a: str = "2025-03-01", b: str = "HEAD", out: str = "out") -> dict:
    t0 = time.time()
    repo = str(Path(repo).resolve())
    sa, sb = load_snapshot(repo, a), load_snapshot(repo, b)
    bars = design.thresholds(sa)                                    # bars frozen on A, as in `judge`
    history_a, history_b = detect_history_findings(repo, sa, sb)
    audit = fix_audit.build_audit(repo, sa, sb, bars, design.detect(sa, bars), design.detect(sb, bars),
                                  history_a, history_b)
    result = build_result(repo, sa, sb, bars, audit, round(time.time() - t0, 1))
    write_json_and_md(result, Path(out) / Path(repo).name)
    return result


def detect_history_findings(repo: str, sa, sb) -> tuple[list[dict], list[dict]]:
    """Co-change findings at A (12 months before A) and at B (A..B), the same windows as `judge`."""
    pre_sha = resolve_rev_or_fallback(repo, shift_months(sa.date[:10], -12), sa.sha)
    pre, hist = archaeology.read_history(repo, pre_sha, sa.sha), archaeology.read_history(repo, sa.sha, sb.sha)
    return antipatterns.mo_antipatterns(sa, pre), antipatterns.mo_antipatterns(sb, hist)


def resolve_rev_or_fallback(repo: str, spec: str, fallback: str) -> str:
    """The commit `judge` uses for the window before A; `fallback` (empty window) when the repo is younger."""
    try:
        return resolve_rev(repo, spec)
    except SystemExit:
        return fallback


def build_result(repo: str, sa, sb, bars: dict, audit: dict, seconds: float) -> dict:
    snap = lambda s: dict(spec=s.spec, sha=s.sha, date=s.date[:10])
    return dict(repo=Path(repo).name, a=snap(sa), b=snap(sb), bars={k: round(v, 1) for k, v in bars.items()},
                approximations=list(fix_audit.APPROXIMATIONS), seconds=seconds, **audit)


def write_json_and_md(result: dict, outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "fix_audit.json").write_text(json.dumps(result, indent=1, ensure_ascii=False))
    (outdir / "fix_audit.md").write_text(render_fix_audit_md(result))


def run_fix_audit_and_print_summary(a) -> None:
    r = run_fix_audit(a.repo, a.a, a.b, a.out)
    print(render_summary_line(r))


def render_summary_line(r: dict) -> str:
    lb, c = r["summary"]["by_label"], r["counts"]
    return (f"{r['repo']}: {c['file_level_at_a']} file-level findings at A, {c['file_level_vanished']} gone at B "
            f"(+{c['renamed_persisting']} only renamed): real_fix {lb['real_fix']}, cosmetic {lb['cosmetic']}, "
            f"smell_moved {lb['smell_moved']}, code_deleted {lb['code_deleted']}, file_deleted {lb['file_deleted']}; "
            f"{r['seconds']} s")
