"""`repojudge analyze`: the single-commit pipeline (history -> parse -> model -> rules -> analyze -> LLM -> report)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from repojudge.llm import client as llm_client
from repojudge.llm import finding_judge as llm
from repojudge.analysis.analyze import analyze
from repojudge.core import config
from repojudge.core.history import read_history
from repojudge.core.model import build_model
from repojudge.core.parse import parse_repo, read_blobs, read_configs
from repojudge.core.rules import detect_rules
from repojudge.report.render import github_base, snippets_for, write_all


def run(repo: str, rev: str = "HEAD", since: str | None = None, out: str | None = None,
        depth: int | None = None, llm_top: int = 10, quiet: bool = False, with_state: bool = False,
        window_months: int | None = None):
    t0 = time.time()
    load_start = load_sample()
    from repojudge.analysis.drift import WINDOW_MONTHS
    window_months = window_months or WINDOW_MONTHS
    cache = Path(out or ".") / ".llm_cache"
    cache_n = sum(1 for _ in cache.iterdir()) if cache.is_dir() else 0
    out_empty = not (Path(out or ".") / "results.json").exists()
    cold = cache_n == 0 and out_empty
    repo = str(Path(repo).resolve())
    if since is None:  # same trailing window as drift snapshots -> one number per commit everywhere
        from repojudge.analysis.drift import _gitdate, shift_months
        cdate = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%cI", rev],
                               check=True, capture_output=True, encoding="utf-8", errors="replace").stdout.strip()[:10]
        since = _gitdate(shift_months(cdate, -window_months))
    elif since == "all":
        since = None
    T = [("start", time.time())]
    hist = read_history(repo, rev, since)                       # 1 repository
    T.append(("1_repository", time.time()))
    blobs = read_blobs(repo, hist.head)                         # 2 parse (fixed commit)
    files = parse_repo(repo, hist.head, blobs)
    T.append(("2_parse", time.time()))
    ts = subprocess.run(["git", "-C", repo, "show", f"{hist.head}:tsconfig.json"], capture_output=True, encoding="utf-8", errors="replace")
    model = build_model(files, ts.stdout if ts.returncode == 0 else None, depth,  # 3 model
                        configs=read_configs(repo, hist.head))
    T.append(("3_model", time.time()))
    rules = detect_rules(blobs, files)                          # 4b declared dependency rules (arch tests)
    result = analyze(model, hist, rules, blobs)                 # 5 analyze
    T.append(("5_analyze", time.time()))
    snippets = snippets_for(result["findings"][:max(25, llm_top)], blobs)  # every judged finding gets its code
    n_calls = 0
    llm.USAGE.update(prompt_tokens=0, completion_tokens=0, cost=0.0)
    if llm.enabled() and llm_top > 0:                           # 6 LLM judge (optional)
        n_calls = llm.judge(result["findings"], snippets, cache, llm_top)
    T.append(("6_llm", time.time()))
    judged = [f["judgment"] for f in result["findings"] if f.get("judgment")]
    # results.json holds only what is identical on a cached re-run: statuses + the recorded cost of the
    # judgments shown. Per-run numbers (calls made now, tokens spent now) go to run.json.
    result["metrics"]["llm_enabled"] = llm.enabled()
    result["metrics"]["llm_model"] = os.environ.get("REPOJUDGE_LLM_MODEL", "") if llm.enabled() else ""
    result["metrics"]["llm_status"] = dict(sorted(Counter(j["status"] for j in judged).items()))
    result["metrics"]["llm_cost_usd"] = round(sum(j.get("cost") or 0.0 for j in judged), 6)
    run_log = dict(llm_calls_this_run=n_calls, llm_usage_this_run=dict(llm.USAGE, cost=round(llm.USAGE["cost"], 6)),
                   seconds=round(time.time() - t0, 1), repo_path=repo, head=hist.head, llm_top=llm_top,
                   window_months=window_months, cold_start=cold)
    remote = subprocess.run(["git", "-C", repo, "remote", "get-url", "origin"], capture_output=True, encoding="utf-8", errors="replace").stdout
    if out:                                                     # 4 visualize + 7 explain
        prev = {}
        try:
            prev = json.loads((Path(out) / "run.json").read_text())
        except (OSError, ValueError):
            pass
        for k in ("cold", "robust", "drift_seconds"):  # keep measurements of the same commit across warm re-renders
            if k in prev and prev.get("head") == hist.head:
                run_log[k] = prev[k]
        if cold:
            run_log["cold"] = dict(analyze_s=run_log["seconds"], date=time.strftime("%Y-%m-%d %H:%M"), head=hist.head,
                                   llm_cache_entries_at_start=cache_n, out_empty=out_empty,
                                   llm_usage=run_log.get("llm_usage_this_run"), llm_calls=run_log.get("llm_calls_this_run"),
                                   cpus=os.cpu_count(), load=[load_start, load_sample()])
        write_all(Path(out), Path(repo).name, result, model, snippets, github_base(remote, hist.head), run_info=run_log)
        T.append(("4+7_visualize_explain", time.time()))
        run_log["stages_s"] = {k: round(t - T[i][1], 1) for i, (k, t) in enumerate(T[1:])}
        run_log["stages_cache"] = "warm (LLM cache hit)" if not cold else "cold"
        (Path(out) / "run.json").write_text(json.dumps(run_log, indent=1, sort_keys=True))
    if not quiet:
        m = result["metrics"]
        print(f"{Path(repo).name}@{m['head'][:10]}: {m['n_files']} files, {m['loc']} LOC, {m['n_modules']} modules, "
              f"{len(result['findings'])} findings, LLM {m['llm_status'] or 'off'} "
              f"({n_calls} calls now, ${llm.USAGE['cost']:.4f}), {time.time() - t0:.1f}s", file=sys.stderr)
    return (result, model, hist) if with_state else result


def apply_run_settings(a) -> dict:
    """CLI args a (--top, --llm-model, --config) + environment (.env included) + repojudge.toml -> run settings
    (core/config.py); the LLM model / provider go into the environment the LLM client reads. Returns the settings."""
    llm_client.load_dotenv()                     # .env counts as environment: it beats repojudge.toml
    toml, _ = config.read_toml(getattr(a, "config", None))
    settings = config.resolve(getattr(a, "top", None), getattr(a, "llm_model", None), dict(os.environ), toml)
    config.apply_llm_env(settings)
    return settings


def load_sample() -> list[float]:
    """Machine load while a run is timed: os.getloadavg() (1, 5, 15 min), rounded. The acceptance harness (B10j)
    asks for a re-time when a cold run was timed under a load above 2x the CPU count."""
    if not hasattr(os, "getloadavg"):  # Windows has no load average (prototype guard, ziya/proto-serve)
        return [0.0, 0.0, 0.0]
    return [round(x, 2) for x in os.getloadavg()]


# what a judge run reuses when it is not cold: its outputs, its LLM cache and the caches of its outside-world calls
JUDGE_CACHES = ("judge.json", "llm_usage.json", ".llm_cache", "github_cache.json", "pr_texts.json", "depsdev_cache.json",
                "osv_cache.json", "exploit_cache.json", "ai_risk_cache.json.gz", "ai_twin_cache.json.gz",
                "ai_twin_commits_cache.json.gz", "heating_files_cache.json.gz", "tool_cache", "szz.json", "jit.json")


def judge_cold_state(out: str) -> dict:
    """Before a judge run: which judge outputs/caches already exist in OUT (the analyze LLM cache counts only if it has
    judge entries, so the cold analyze -> drift -> judge sequence in one folder still counts as cold)."""
    o = Path(out)
    present = [c for c in JUDGE_CACHES if (o / c).exists() and c != ".llm_cache"]
    return dict(caches=present, llm_cache_entries=sum(1 for _ in (o / ".llm_cache").iterdir()) if (o / ".llm_cache").is_dir() else 0,
                load_start=load_sample(), t0=time.time())


def record_cold_judge(out: str, result: dict, state: dict) -> bool:
    """After a judge run: if it was cold (no judge cache or output in OUT at its start, no LLM cache hit) and OUT/run.json
    holds the cold analyze timing of the same commit, store its runtime, load and LLM ledger as run.json cold.judge and
    the ledger as OUT/llm_usage_cold.json (acceptance B10j: the judge cold run has its own 10-minute budget, never added to B10)."""
    o = Path(out)
    try:
        run, ledger = json.loads((o / "run.json").read_text()), json.loads((o / "llm_usage.json").read_text())
    except (OSError, ValueError):
        return False
    cold = run.get("cold")
    if (not isinstance(cold, dict) or cold.get("head") != (result.get("b") or {}).get("sha") or state["caches"]
            or ledger.get("cache_hits")):
        return False
    (o / "llm_usage_cold.json").write_text(json.dumps(ledger, indent=1, sort_keys=True))
    cold["judge"] = dict(seconds=round(time.time() - state["t0"], 1), judge_seconds=result.get("seconds"), head=cold["head"],
                         date=time.strftime("%Y-%m-%d %H:%M"), caches_at_start=state["caches"],
                         llm_cache_entries_at_start=state["llm_cache_entries"], load=[state["load_start"], load_sample()],
                         llm=dict({k: ledger.get(k) for k in ("calls", "cache_hits", "errors", "tokens_in", "tokens_out", "usd", "model")},
                                  ledger="llm_usage_cold.json"))
    (o / "run.json").write_text(json.dumps(run, indent=1, sort_keys=True))
    return True


def record_run_info(out: str | None, **kv) -> None:
    """merge measurements into OUT/run.json (per-run numbers; results.json stays deterministic)"""
    if not out:
        return
    p = Path(out) / "run.json"
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError):
        d = {}
    d.update(kv)
    if "drift_seconds" in kv and isinstance(d.get("cold"), dict) and "drift_s" not in d["cold"] and d.get("cold_start"):
        d["cold"]["drift_s"] = kv["drift_seconds"]
        d["cold"]["seconds"] = round(d["cold"]["analyze_s"] + kv["drift_seconds"], 1)
        d["cold"].setdefault("load", []).append(load_sample())  # load at the end of the timed drift
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=1, sort_keys=True))
