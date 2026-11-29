"""`repojudge selftest <repo> --b B [--seed 7] --out DIR`: judge the judge on planted defects.

1 clone the repo into a throwaway dir (--shared --no-checkout; the source repo is never written)
2 plant 4 kinds of known defects and 4 kinds of harmless decoys into ONE commit on top of B (selftest/mutate.py, seeded, disjoint)
3 run the unchanged judge with A = B and B = the mutated commit (fast mode, no GitHub, no LLM)
4 match surviving findings to the plant labels by file + detector kind (tangles: by module); decoys must raise nothing
Output: DIR/selftest.json + DIR/selftest.md (the judge's own output for the mutated commit is in DIR/run/).
Copy selftest.json next to a judge.json to show the "Judge the judge" box in that report's Judge tab.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import time
from pathlib import Path

from repojudge.selftest.mutate import OPERATOR_NAMES, Plant, commit_plants_on_base, make_throwaway_clone, plan_plants
from repojudge.commands.judge import run_judge
from repojudge.judge.snapshots import load_snapshot, resolve_rev


def run_selftest(repo: str, b: str = "HEAD", seed: int = 7, out: str = "out/selftest", instances: int = 1,
                 quiet: bool = False) -> dict:
    t0 = time.time()
    repo = str(Path(repo).resolve())
    outp = Path(out)
    outp.mkdir(parents=True, exist_ok=True)
    clone = tempfile.mkdtemp(prefix="repojudge_selftest_")
    try:
        make_throwaway_clone(repo, clone)
        base = resolve_rev(clone, b)
        plants = plan_plants(load_snapshot(clone, base), seed, instances)
        mutated = commit_plants_on_base(clone, base, plants, f"selftest: planted design changes (seed {seed})")
        t_judge = time.time()
        judged = run_judge(clone, base, mutated, str(outp / "run"), precision="fast", use_gh=False, llm_top=0, quiet=True, call_graph=False,
                           ai_risk=False)["result"]
        t_judge = time.time() - t_judge
    finally:
        shutil.rmtree(clone, ignore_errors=True)
    report = build_report(Path(repo).name, base, mutated, seed, plants, judged)
    report["runtime"] = dict(total_seconds=round(time.time() - t0, 1), judge_seconds=round(t_judge, 1))
    write_report_files(outp, report)
    if not quiet:
        print(summary_line(report))
    return report


# ---------------------------------------------------------------- matching

def kinds_of(f: dict) -> list[str]:
    return f.get("detectors") or [f["kind"]]


def findings_on_file(findings: list[dict], path: str) -> list[dict]:
    return [f for f in findings if path in (f.get("files") or [])]


def is_tangle_with_module(f: dict, plant: Plant) -> bool:
    """Module tangles carry modules, not files: a cycle plant is matched by its module joining the tangle."""
    return plant.expect == "package_cycle" and f["kind"] == "package_cycle" and plant.module in f["facts"].get("modules", [])


def findings_for_plant(findings: list[dict], plant: Plant) -> list[dict]:
    return [f for f in findings if plant.file in (f.get("files") or []) or is_tangle_with_module(f, plant)]


def first_failed_gate(f: dict) -> dict:
    g = next((g for g in f.get("gates", []) if not g["passed"]), {})
    return dict(gate=g.get("gate", "?"), reason=f.get("reason", ""))


def finding_brief(f: dict, top: list[str]) -> dict:
    return dict(id=f["id"], title=f["title"], kinds=kinds_of(f), verdict=f["verdict"], position=f.get("position"),
                is_top5=f["id"] in top, genealogy=f.get("genealogy"), n_witnesses=f.get("n_witnesses"))


def match_defect(plant: Plant, judged: dict) -> dict:
    """Caught = a surviving finding on the planted file whose detectors include the expected kind."""
    hits = [f for f in findings_for_plant(judged["findings"], plant) if plant.expect in kinds_of(f)]
    if hits:
        best = min(hits, key=lambda f: f.get("position") or 10**9)
        return dict(plant.to_json(), caught=True, finding=finding_brief(best, judged["top"]), why_missed="")
    return dict(plant.to_json(), caught=False, finding=None, why_missed=explain_miss(plant, judged))


def explain_miss(plant: Plant, judged: dict) -> str:
    suppressed = [f for f in findings_for_plant(judged["appeals"], plant) if f["kind"] == plant.expect]
    if suppressed:
        g = first_failed_gate(suppressed[0])
        return f"detector fired but the {g['gate']} gate suppressed it: {g['reason']}"
    other = findings_on_file(judged["findings"], plant.file)
    if other:
        return "file flagged, but as " + ", ".join(sorted({k for f in other for k in kinds_of(f)})) + f", not {plant.expect}"
    return f"no {plant.expect} candidate: the detector's threshold was not crossed on this file"


def match_decoy(plant: Plant, judged: dict) -> dict:
    """False alarm = any surviving finding (not in Appeals) on the decoy file."""
    raised = findings_on_file(judged["findings"], plant.file)
    return dict(plant.to_json(), false_alarm=bool(raised), raised=[finding_brief(f, judged["top"]) for f in raised])


def collateral_findings(plants: list[Plant], judged: dict) -> list[dict]:
    """Surviving findings that belong to no plant (side effects of the plants, e.g. a changed module tangle)."""
    return [finding_brief(f, judged["top"]) for f in judged["findings"] if not any(findings_for_plant([f], p) for p in plants)]


# ---------------------------------------------------------------- report

def per_operator_recall(defects: list[dict]) -> dict:
    ops = sorted({d["operator"] for d in defects})
    return {op: dict(planted=sum(d["operator"] == op for d in defects),
                     caught=sum(d["operator"] == op and d["caught"] for d in defects)) for op in ops}


def build_report(repo_name: str, base: str, mutated: str, seed: int, plants: list[Plant], judged: dict) -> dict:
    defects = [match_defect(p, judged) for p in plants if not p.is_decoy]
    decoys = [match_decoy(p, judged) for p in plants if p.is_decoy]
    caught = [d for d in defects if d["caught"]]
    report = dict(
        repo=repo_name, base=base, mutated=mutated, seed=seed, judge_hash=judged["hash"],
        summary=dict(defects=len(defects), caught=len(caught), decoys=len(decoys),
                     false_alarms=sum(d["false_alarm"] for d in decoys),
                     caught_as_fix=sum(d["finding"]["verdict"] == "FIX" for d in caught),
                     caught_in_top5=sum(d["finding"]["is_top5"] for d in caught),
                     survivors=len(judged["findings"]), suppressed=len(judged["appeals"])),
        recall=per_operator_recall(defects), defects=defects, decoys=decoys,
        skipped_operators=sorted(set(OPERATOR_NAMES) - {p.operator for p in plants}),
        collateral=collateral_findings(plants, judged))
    report["hash"] = hashlib.sha256(json.dumps({k: v for k, v in report.items() if k != "runtime"},
                                               sort_keys=True).encode()).hexdigest()[:16]
    return report


def summary_line(r: dict) -> str:
    s = r["summary"]
    return (f"{r['repo']}: planted {s['defects']} known design defects and {s['decoys']} harmless decoys; "
            f"the judge caught {s['caught']}/{s['defects']} ({s['caught_as_fix']} as FIX, {s['caught_in_top5']} in top 5) "
            f"and raised {s['false_alarms']} false alarm(s) on decoys")


def markdown(r: dict) -> str:
    s = r["summary"]
    lines = [f"# Judge the judge: {r['repo']} (seed {r['seed']})", "",
             f"Base B `{r['base'][:10]}`, mutated commit `{r['mutated'][:10]}` (throwaway clone; source repo untouched).", "",
             f"**{summary_line(r)}.**", "",
             f"Judge on the mutated commit: {s['survivors']} surviving findings, {s['suppressed']} in Appeals. "
             f"Runtime {r['runtime']['total_seconds']} s (judge {r['runtime']['judge_seconds']} s). Hash `{r['hash']}`.", "",
             "## Planted defects", "", "| Operator | File | Expected | Caught | Verdict | Rank | Why missed |", "|---|---|---|---|---|---|---|"]
    for d in r["defects"]:
        f = d["finding"] or {}
        lines.append(f"| {d['operator']} | `{d['file'].rsplit('/', 1)[-1]}` ({d['module']}) | {d['expect']} | "
                     f"{'yes' if d['caught'] else 'no'} | {f.get('verdict', '-')} | {f.get('position', '-')}{' (top 5)' if f.get('is_top5') else ''} | {d['why_missed'] or '-'} |")
    lines += ["", "## Decoys (must raise nothing)", "", "| Decoy | File | False alarm | Raised |", "|---|---|---|---|"]
    for d in r["decoys"]:
        raised = "; ".join(f"{x['title']} [{x['verdict']}, {x['genealogy']}]" for x in d["raised"]) or "-"
        lines.append(f"| {d['operator']} | `{d['file'].rsplit('/', 1)[-1]}` ({d['module']}) | {'YES' if d['false_alarm'] else 'no'} | {raised} |")
    if r["skipped_operators"]:
        lines += ["", "Not planted (no free location in this repo): " + ", ".join(r["skipped_operators"]) + "."]
    lines += ["", "## What was planted", ""] + [f"- **{x['label']}** `{x['file']}`: {x['note']}" for x in r["defects"] + r["decoys"]]
    if r["collateral"]:
        lines += ["", "## Other surviving findings (touch no planted file)", ""] + \
                 [f"- {c['title']} [{c['verdict']}]" for c in r["collateral"][:10]]
    return "\n".join(lines) + "\n"


def write_report_files(outp: Path, report: dict) -> None:
    (outp / "selftest.json").write_text(json.dumps(report, indent=1, sort_keys=True))
    (outp / "selftest.md").write_text(markdown(report))
