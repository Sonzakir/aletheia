"""Retro-validation: does the ranking at a past snapshot predict FUTURE bug-fix commits? (deterministic)

    snapshot S = last commit (committer date) before --at, checked out as a detached git worktree;
    repojudge runs on S with its usual 6-month trailing history window (log starts at S: no future leakage).
    label     = per snapshot file, #non-merge commits in (at, at + horizon] whose subject matches FIX_RE
                (second label: Artemis-style "<Area>: Fix ..." subjects, FIX_CONV_RE); renames followed FORWARD.
    rankings  = production files at S only (role == prod): ours (hotspot score for every file), our finding
                ranking (files in rank order of first mention in finding evidence), baselines: random (mean of
                RANDOM_SEEDS fixed seeds), largest NLOC, most churn and most commits in the prior window.
    metrics   = precision@k (share of top-k with >=1 future fix), recall@50, Spearman(score, #fixes);
                cycle membership rate ratio (fixes per kLOC inside vs outside the SCC) + bootstrap 95% CI.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import time
from collections import Counter
from pathlib import Path

from scipy.stats import spearmanr

from repojudge.analysis.analyze import role
from repojudge.analysis.drift import _gitdate, shift_months
from repojudge.commands.analyze import run
from repojudge.core.history import _rename_source, _rename_target, git

FIX_RE = re.compile(r"(?i)\b(fix|bug|hotfix|regression)\b")
FIX_CONV_RE = re.compile(r"^[^:]{1,60}:\s*(Fix|Hotfix)\b")
KS = (10, 20, 50)
RANDOM_SEEDS = range(100)
BOOT_N, BOOT_SEED = 2000, 0


def future_labels(repo: str, snap: str, start: str, end: str, snap_files: set[str]) -> dict:
    """Oldest-first walk of S..E (E = last commit before `end`); renames carry a snapshot file forward."""
    tip = git(repo, "rev-list", "-1", f"--before={_gitdate(end)}", "HEAD").strip()
    out = git(repo, "-c", "diff.renameLimit=0", "log", f"{snap}..{tip}", "--reverse", "--no-merges", "--numstat",
              "-M", f"--since={_gitdate(start)}", f"--until={_gitdate(end)}", "--format=@@%H\t%s")
    name = {p: p for p in snap_files}  # current path -> snapshot path
    fix, conv, anyc = Counter(), Counter(), Counter()
    n = n_fix = n_conv = 0
    is_fix = is_conv = False
    touched: set[str] = set()

    def flush():
        for s in touched:
            anyc[s] += 1
            fix[s] += is_fix
            conv[s] += is_conv

    for line in out.splitlines():
        if line.startswith("@@"):
            flush()
            touched = set()
            subj = line.split("\t", 1)[1] if "\t" in line else ""
            is_fix, is_conv = bool(FIX_RE.search(subj)), bool(FIX_CONV_RE.search(subj))
            n, n_fix, n_conv = n + 1, n_fix + is_fix, n_conv + is_conv
        elif line.strip():
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            path = parts[2]
            if " => " in path:
                old, new = _rename_source(path), _rename_target(path)
                if old in name and old != new:
                    name[new] = name.pop(old)
                path = new
            if path in name:
                touched.add(name[path])
    flush()
    return dict(fix=fix, conv=conv, any=anyc, n_commits=n, n_fix_commits=n_fix, n_conv_fix_commits=n_conv, tip=tip)


def _prec(order: list[str], y: dict, k: int) -> float:
    top = order[:k]
    return sum(1 for p in top if y.get(p, 0) > 0) / len(top) if top else 0.0


def _recall(order: list[str], y: dict, k: int) -> float:
    pos = sum(1 for v in y.values() if v > 0)
    return sum(1 for p in order[:k] if y.get(p, 0) > 0) / pos if pos else 0.0


def _rho(score: dict, y: dict, files: list[str]):
    r = spearmanr([score[p] for p in files], [y.get(p, 0) for p in files]).statistic
    return None if r is None or math.isnan(r) else round(float(r), 4)


def evaluate(files: list[str], scores: dict[str, dict], y: dict) -> dict:
    """scores: ranking name -> {file: score}; ties broken by path (deterministic)."""
    out = {}
    for name, sc in scores.items():
        order = sorted(files, key=lambda p: (-sc[p], p))
        out[name] = dict(**{f"p@{k}": round(_prec(order, y, k), 4) for k in KS},
                         **{"recall@50": round(_recall(order, y, 50), 4), "spearman": _rho(sc, y, files)},
                         top10=order[:10])
    rnd = []
    for s in RANDOM_SEEDS:
        order = sorted(files)
        random.Random(s).shuffle(order)
        rnd.append(order)
    out["random"] = dict(**{f"p@{k}": round(sum(_prec(o, y, k) for o in rnd) / len(rnd), 4) for k in KS},
                         **{"recall@50": round(sum(_recall(o, y, 50) for o in rnd) / len(rnd), 4), "spearman": 0.0},
                         seeds=f"mean of {len(rnd)} seeds 0..{len(rnd) - 1}")
    return out


def rate_ratio(inside: list[str], outside: list[str], y: dict, kloc: dict) -> dict:
    """(fixes/kLOC inside) / (fixes/kLOC outside); bootstrap over files within each group, fixed seed."""
    def rate(fs):
        k = sum(kloc[p] for p in fs)
        return sum(y.get(p, 0) for p in fs) / k if k else 0.0
    if not inside or not outside:
        return dict(n_inside=len(inside), n_outside=len(outside), ratio=None, ci95=None)
    ro = rate(outside)
    ratio = rate(inside) / ro if ro else None
    rng = random.Random(BOOT_SEED)
    boots = []
    for _ in range(BOOT_N):
        bi = [inside[rng.randrange(len(inside))] for _ in inside]
        bo = [outside[rng.randrange(len(outside))] for _ in outside]
        r_o = rate(bo)
        if r_o:
            boots.append(rate(bi) / r_o)
    boots.sort()
    ci = [round(boots[int(0.025 * len(boots))], 3), round(boots[int(0.975 * len(boots)) - 1], 3)] if boots else None
    return dict(n_inside=len(inside), n_outside=len(outside), rate_inside=round(rate(inside), 4),
                rate_outside=round(ro, 4), ratio=round(ratio, 3) if ratio else None, ci95=ci,
                bootstrap=f"{BOOT_N} resamples of files per group, seed {BOOT_SEED}")


def run_retro(repo: str, at: str, horizon: int = 6, out: str = "out/retro", wt: str | None = None) -> dict:
    t0 = time.time()
    repo = str(Path(repo).resolve())
    snap = git(repo, "rev-list", "-1", f"--before={_gitdate(at)}", "HEAD").strip()
    wt = wt or str(Path(repo).parent / f"{Path(repo).name.lower()}-{at[:7]}")
    if not Path(wt).exists():
        git(repo, "worktree", "add", "--detach", wt, snap)
    assert git(wt, "rev-parse", "HEAD").strip() == snap, f"worktree {wt} is not at snapshot {snap}"
    os.environ["REPOJUDGE_LLM_URL"] = ""  # deterministic pipeline only
    result, model, hist = run(wt, "HEAD", out=None, quiet=True, with_state=True)
    t_snap = time.time() - t0
    end = shift_months(at, horizon)
    prod = sorted(p for p in model.files if role(p) == "prod")
    lab = future_labels(repo, snap, at, end, set(model.files))
    t_lab = time.time() - t0 - t_snap

    dec = {p: sum(max(0, f.ccn - 1) for f in model.files[p].functions) for p in prod}
    c = hist.commits
    ours = {p: math.sqrt(math.log2(1 + c.get(p, 0) / 10) * math.log2(1 + dec[p] / 25)) for p in prod}
    first = {}
    for f in result["findings"]:  # already in rank order
        for e in f["evidence"]:
            first.setdefault(e["file"], f["rank"])
    big = len(result["findings"]) + 1
    scores = {"ours_hotspot": ours,
              "ours_findings": {p: -first.get(p, big) for p in prod},
              "largest_nloc": {p: sum(f.nloc for f in model.files[p].functions) for p in prod},
              "most_churn_prior": {p: hist.churn.get(p, 0) for p in prod},
              "most_commits_prior": {p: c.get(p, 0) for p in prod}}
    labels = {"fix_regex": lab["fix"], "fix_convention": lab["conv"]}
    metrics = {ln: evaluate(prod, scores, {p: y.get(p, 0) for p in prod}) for ln, y in labels.items()}

    kloc = {p: max(model.files[p].loc, 1) / 1000 for p in prod}
    cyc = {}
    for es in ("violation", "all"):
        mods = set()
        for f in result["findings"]:
            if (f["kind"] == "cycle" and "part_of_cycle" not in f["facts"]
                    and f["facts"].get("edge_set", "all") == es):
                mods |= set(f["facts"]["modules"])
        inside = [p for p in prod if model.module_of[p] in mods]
        outside = [p for p in prod if model.module_of[p] not in mods]
        cyc[es] = dict(modules=len(mods), **rate_ratio(inside, outside, lab["fix"], kloc))
    # file level: files that contain an import on a cut edge of an all-edge cycle (what we tell people to change)
    cut_pairs = {(c["src"], c["dst"]) for f in result["findings"] if f["kind"] == "cycle"
                 and "part_of_cycle" not in f["facts"] and f["facts"].get("edge_set", "all") == "all"
                 for c in f["facts"]["cuts"]}
    cut_files = {a for (a, b) in model.edge_lines if (model.module_of[a], model.module_of[b]) in cut_pairs}
    inside = [p for p in prod if p in cut_files]
    cyc["cut_edge_files"] = dict(modules=None, **rate_ratio(inside, [p for p in prod if p not in cut_files],
                                                            lab["fix"], kloc))
    res = dict(repo=Path(repo).name, at=at, horizon_months=horizon, snapshot=snap, worktree=wt,
               history_window=dict(since=_gitdate(shift_months(git(wt, "log", "-1", "--format=%cI").strip()[:10], -6)),
                                   until=snap, n_commits=hist.n_commits),
               future_window=dict(after=_gitdate(at), until=_gitdate(end), tip=lab["tip"], n_commits=lab["n_commits"],
                                  n_fix_regex=lab["n_fix_commits"], n_fix_convention=lab["n_conv_fix_commits"]),
               fix_regex=FIX_RE.pattern, fix_convention_regex=FIX_CONV_RE.pattern,
               n_prod_files=len(prod),
               prod_files_with_future_fix={ln: sum(1 for p in prod if y.get(p, 0) > 0) for ln, y in labels.items()},
               prod_files_with_any_future_commit=sum(1 for p in prod if lab["any"].get(p, 0) > 0),
               metrics=metrics, cycle_rate_ratio=cyc,
               runtime_s=dict(snapshot_analysis=round(t_snap, 1), labels=round(t_lab, 1),
                              total=round(time.time() - t0, 1)))
    Path(out).mkdir(parents=True, exist_ok=True)
    Path(out, "retro.json").write_text(json.dumps(res, indent=1, sort_keys=True))
    Path(out, "retro.md").write_text(markdown(res))
    return res


def markdown(r: dict) -> str:
    fw = r["future_window"]
    lines = [f"# Retro-validation {r['repo']} @ {r['snapshot'][:10]} (snapshot before {r['at']}, horizon {r['horizon_months']} months)",
             "", f"Future window: {fw['n_commits']} non-merge commits, {fw['n_fix_regex']} match `{r['fix_regex']}`, "
             f"{fw['n_fix_convention']} match `{r['fix_convention_regex']}`. {r['n_prod_files']} production files, "
             f"{r['prod_files_with_future_fix']['fix_regex']} with >=1 future fix (regex label).", ""]
    for ln, m in r["metrics"].items():
        lines += [f"## label: {ln}", "", "| ranking | p@10 | p@20 | p@50 | recall@50 | Spearman |", "|---|---|---|---|---|---|"]
        for name, v in m.items():
            lines.append(f"| {name} | {v['p@10']:.2f} | {v['p@20']:.2f} | {v['p@50']:.2f} | {v['recall@50']:.3f} | "
                         f"{v['spearman'] if v['spearman'] is not None else 'n/a'} |")
        lines.append("")
    lines += ["## cycle membership (fixes per kLOC, regex label)", ""]
    for es, c in r["cycle_rate_ratio"].items():
        lines.append(f"- {es} ({c['modules']} modules, {c['n_inside']} files inside, {c['n_outside']} outside): "
                     f"ratio {c['ratio']}, 95% CI {c['ci95']}")
    return "\n".join(lines) + "\n"
