"""Step 5 - ranking without invented weights (DEC-003).

1 Pareto tiers (Deb et al. 2002): A above B only if A is at least as bad on every criterion and worse on one.
2 SMAA (Lahdelma et al. EJOR 1998): sample weight vectors uniformly (Dirichlet(1..1)) over rank-transformed
  criteria; report P(top-5) and P(#1) - "we did not choose the weights, we averaged over all of them".
3 Rank intervals by m-out-of-n bootstrap over the A..B commits (Hall & Miller 2009): history criteria are
  recomputed on each resample; 2.5-97.5% rank interval; "uncertain" if it crosses rank 5.
4 Greedy non-overlapping top N (Xiao et al. TSE 2022): skip a finding whose files overlap >= 50% with a pick.
  N = `repojudge judge --top N` / repojudge.toml [judge] top_n (default 5, core/config.py). Only this cut-off (and
  the "uncertain" flag: interval crosses rank N) moves with N; P(top-5) stays a top-5 count because it orders the
  findings (DEC-003), so the order is the same for every N and --top 5 reproduces the default run exactly.
5 Open-PR boost (Sae-Lim et al. ICPC 2016): within the same tier, findings an open PR touches come first.
Criteria are fixed BEFORE runs: witnesses (+ 0.1 per agreeing external tool in precise mode: never more than one
witness, so it only orders findings with the same witness count), interest (changes/month), trend (2nd half - 1st half), blast radius,
fix effort (files to touch; lower is better, so it enters negated). All seeds fixed -> deterministic.
"""
from __future__ import annotations

import random
from collections import Counter
from functools import lru_cache

import numpy as np

CRITERIA = ("witnesses", "interest", "trend", "blast", "neg_effort")
SMAA_N, BOOT_N, TOP_K = 4000, 200, 5
HEAD_N = 40  # SMAA + bootstrap run on the leading Pareto tiers (>= HEAD_N findings); the tail keeps its tier order


def _blast(f: dict, sb) -> int:
    if f["kind"] == "spreading_module":
        return f["facts"].get("consumers_b", 0)
    if f["kind"] == "package_cycle":
        return len(f["facts"].get("modules", []))
    return max((sb.classes[p].fan_in for p in f["files"] if p in sb.classes), default=0)


def criteria(f: dict, sb, chg: Counter, first: Counter, second: Counter, months: float) -> tuple:
    files = f["files"] or []
    interest = sum(chg.get(p, 0) for p in files[:10]) / months
    trend = sum(second.get(p, 0) - first.get(p, 0) for p in files[:10])
    effort = max(1, len(files)) if f["kind"] not in ("promiscuous_controller", "brain_controller") else \
        max(1, f["facts"].get("services", 0) + f["facts"].get("repositories", 0))
    return (witness_strength(f), round(interest, 4), trend, _blast(f, sb), -effort)


def witness_strength(f: dict) -> float:
    """Witness count; each external tool that agrees (precise mode) adds 0.1 (at most 3 tools -> < 1 witness)."""
    agree = f.get("tool_agreement") or []
    return f["n_witnesses"] + round(len(agree) / 10, 1) if agree else f["n_witnesses"]


def pareto_fronts(items: list[str], crit: dict) -> list[list[str]]:
    rest, fronts = sorted(items), []
    while rest:
        front = [i for i in rest if not any(
            all(a >= b for a, b in zip(crit[j], crit[i])) and crit[j] != crit[i] for j in rest)]
        fronts.append(front)
        rest = [i for i in rest if i not in front]
    return fronts


def _rank_norm(items, crit):
    k = len(next(iter(crit.values())))
    out = {i: [0.0] * k for i in items}
    for j in range(k):
        vals = sorted(crit[i][j] for i in items)
        first, last = {}, {}
        for r, v in enumerate(vals):
            first.setdefault(v, r)
            last[v] = r
        for i in items:  # ties share the average rank, so a dominated finding can never outscore its dominator
            v = crit[i][j]
            out[i][j] = ((first[v] + last[v]) / 2) / max(1, len(vals) - 1)
    return out


def smaa(items: list[str], crit: dict, n: int = SMAA_N, seed: int = 7) -> dict:
    if not items:
        return {}
    rng = random.Random(seed)
    rk = _rank_norm(items, crit)
    k = len(next(iter(crit.values())))
    top, first = Counter(), Counter()
    for _ in range(n):
        g = [rng.expovariate(1.0) for _ in range(k)]
        s = sum(g)
        w = [x / s for x in g]
        order = sorted(items, key=lambda i: (-sum(a * b for a, b in zip(w, rk[i])), i))
        top.update(order[:TOP_K])
        first[order[0]] += 1
    return {i: dict(p_top5=round(top[i] / n, 3), p_first=round(first[i] / n, 3)) for i in items}


@lru_cache(maxsize=4)
def _smaa_weights(n: int, k: int, seed: int) -> np.ndarray:
    """The exact weight vectors smaa() draws (same rng calls, same order), as an n x k matrix."""
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        g = [rng.expovariate(1.0) for _ in range(k)]
        s = sum(g)
        rows.append([x / s for x in g])
    return np.array(rows)


def smaa_fast(items: list[str], crit: dict, n: int = SMAA_N, seed: int = 7) -> dict:
    """Same result as smaa(), vectorised: scores are accumulated criterion by criterion in the same order as smaa's
    Python sum (identical floating point), ties broken by id through a stable sort over id-sorted items."""
    if not items:
        return {}
    ids = sorted(items)
    rk = _rank_norm(ids, crit)
    k = len(next(iter(crit.values())))
    w, r = _smaa_weights(n, k, seed), np.array([rk[i] for i in ids])
    scores = np.zeros((n, len(ids)))
    for j in range(k):
        scores = scores + w[:, j:j + 1] * r[:, j]
    ordered = np.argsort(-scores, axis=1, kind="stable")
    top = np.bincount(ordered[:, :TOP_K].ravel(), minlength=len(ids))
    first = np.bincount(ordered[:, 0], minlength=len(ids))
    return {i: dict(p_top5=round(int(top[x]) / n, 3), p_first=round(int(first[x]) / n, 3)) for x, i in enumerate(ids)}


def dominates(a: tuple, b: tuple) -> bool:
    """Pareto: a is at least as bad as b on every criterion and differs on one."""
    return all(x >= y for x, y in zip(a, b)) and a != b


def history_counters(hist) -> tuple[Counter, Counter, Counter]:
    """Change counts over A..B, over its first half and over its second half (interest and trend criteria)."""
    half = sorted(c.date for c in hist.commits)[len(hist.commits) // 2] if hist.commits else ""
    return (hist.change_count(), hist.change_count([c for c in hist.commits if c.date < half]),
            hist.change_count([c for c in hist.commits if c.date >= half]))


def position_after(i: str, new_crit: tuple, rk: dict) -> int:
    """1-based position finding i would take in rk's order if its criteria were new_crit, the others unchanged.
    Tier = 1 + the worst tier among the findings that dominate it (non-dominated sorting). Inside the SMAA head, P(top-5)
    and P(#1) are recomputed by SMAA over the head (same seed and samples as rank()); in the tail P stays 0, as for
    every tail finding. With new_crit equal to its own criteria this returns its current position."""
    per = rk["per"]
    crit = {j: tuple(per[j]["criteria"][c] for c in CRITERIA) for j in per}
    others = [j for j in sorted(per) if j != i]
    tier = 1 + max((per[j]["tier"] for j in others if dominates(crit[j], new_crit)), default=0)
    head = [j for j in others if per[j]["in_head"]]
    is_boosted = lambda j: bool(per[j]["open_prs"]) if j in per else False
    if tier <= max((per[j]["tier"] for j in head), default=0):
        return _position_in_rerun_head(i, new_crit, tier, head, crit, per, is_boosted)
    mine = (tier, -is_boosted(i), 0.0, 0.0, i)
    return 1 + sum(1 for j in others if (per[j]["tier"], -is_boosted(j), -per[j]["p_top5"], -per[j]["p_first"], j) < mine)


def _position_in_rerun_head(i, new_crit, tier, head, crit, per, is_boosted) -> int:
    hc = {j: crit[j] for j in head}
    hc[i] = new_crit
    sm = smaa_fast(sorted(hc), hc)
    tiers = {j: per[j]["tier"] for j in head}
    tiers[i] = tier
    ordered = sorted(hc, key=lambda j: (tiers[j], -is_boosted(j), -sm[j]["p_top5"], -sm[j]["p_first"], j))
    return ordered.index(i) + 1


def order(items: list[str], crit: dict, sm: dict, boost: dict) -> list[str]:
    tier = {i: t for t, fr in enumerate(pareto_fronts(items, crit)) for i in fr}
    return sorted(items, key=lambda i: (tier[i], -bool(boost.get(i)), -sm[i]["p_top5"], -sm[i]["p_first"], i)), tier


def bootstrap_intervals(items, findings: dict, sb, hist, boost, n: int = BOOT_N, seed: int = 11) -> dict:
    """m-out-of-n resampling of commits (m = n^0.9); history criteria recomputed; ranks from the same ordering."""
    rng = random.Random(seed)
    commits = hist.commits
    if not commits or not items:
        return {i: dict(lo=None, hi=None) for i in items}
    m = max(10, int(len(commits) ** 0.9))
    ranks = {i: [] for i in items}
    half = sorted(c.date for c in commits)[len(commits) // 2]
    months = hist.months()                                     # span of the full history: same for every resample
    for _ in range(n):
        samp = [commits[rng.randrange(len(commits))] for _ in range(m)]
        scale = len(commits) / m
        chg = Counter({k: v * scale for k, v in hist.change_count(samp).items()})
        first = Counter({k: v * scale for k, v in hist.change_count([c for c in samp if c.date < half]).items()})
        second = Counter({k: v * scale for k, v in hist.change_count([c for c in samp if c.date >= half]).items()})
        crit = {i: criteria(findings[i], sb, chg, first, second, months) for i in items}
        sm = smaa(items, crit, n=300, seed=rng.randrange(10 ** 6))
        o, _ = order(items, crit, sm, boost)
        for r, i in enumerate(o, 1):
            ranks[i].append(r)
    out = {}
    for i, rs in ranks.items():
        rs = sorted(rs)
        lo, hi = rs[int(0.025 * (len(rs) - 1))], rs[int(0.975 * (len(rs) - 1))]
        out[i] = dict(lo=lo, hi=hi, p_top5_boot=round(sum(r <= TOP_K for r in rs) / len(rs), 3))
    return out


def greedy_top(ordered: list[str], findings: dict, k: int = TOP_K) -> list[str]:
    picked, used = [], []
    for i in ordered:
        fs = set(findings[i]["files"] or [i])
        if any(len(fs & u) >= 0.5 * max(1, min(len(fs), len(u))) for u in used):
            continue
        picked.append(i)
        used.append(fs)
        if len(picked) == k:
            break
    return picked


def rank(survivors: list[dict], sb, hist, open_pr_files: dict | None = None, with_bootstrap: bool = True,
         top_n: int = TOP_K) -> dict:
    """Returns dict(order=[ids], top=[ids], per={id: {...}}) for findings that survived the gates; top = the greedy
    non-overlapping top_n of the order (the order itself does not depend on top_n)."""
    open_pr_files = open_pr_files or {}
    fs = {f["id"]: f for f in survivors}
    items = sorted(fs)
    chg, first, second = history_counters(hist)
    months = hist.months()
    crit = {i: criteria(fs[i], sb, chg, first, second, months) for i in items}
    boost = {i: sorted({pr for p in fs[i]["files"] for pr in open_pr_files.get(p, [])}) for i in items}
    fronts = pareto_fronts(items, crit)
    head = []
    for fr in fronts:
        head += fr
        if len(head) >= HEAD_N:
            break
    sm = {i: dict(p_top5=0.0, p_first=0.0) for i in items}
    sm.update(smaa(head, {i: crit[i] for i in head}))
    o, tier = order(items, crit, sm, boost)
    bi = bootstrap_intervals(head, fs, sb, hist, boost) if with_bootstrap else {}
    top = greedy_top(o, fs, top_n)
    per = {i: dict(criteria=dict(zip(CRITERIA, crit[i])), tier=tier[i] + 1, **sm[i], **bi.get(i, {}),
                   open_prs=boost[i], in_head=i in head) for i in items}
    for i in items:
        lo_hi = per[i].get("hi")
        per[i]["uncertain"] = bool(lo_hi and per[i].get("lo") and per[i]["lo"] <= top_n < lo_hi)
    # contrastive sentence between neighbours (template, no LLM)
    for a, b in zip(top, top[1:]):
        ca, cb = crit[a], crit[b]
        worse = [n for n, x, y in zip(CRITERIA, ca, cb) if x > y]
        per[a]["vs_next"] = f"ranks above #{top.index(b) + 1}: worse on {', '.join(worse) or 'the same criteria'}" \
            + (f"; in the top 5 in {round(100 * sm[a]['p_top5'])} vs {round(100 * sm[b]['p_top5'])} of 100 weightings")
    return dict(order=o, top=top, per=per, criteria=list(CRITERIA), head_size=len(head), n_tiers=len(fronts), top_n=top_n)


def rbo(s: list, t: list, p: float = 0.9) -> float:
    """Extrapolated rank-biased overlap (Webber, Moffat, Zobel, TOIS 2010) of two (prefix) rankings."""
    k = max(len(s), len(t))
    if k == 0:
        return 1.0
    acc, a_d = 0.0, 0.0
    for d in range(1, k + 1):
        a_d = len(set(s[:d]) & set(t[:d])) / d
        acc += a_d * p ** d
    return round(a_d * p ** k + (1 - p) / p * acc, 4)
