"""Blind Future Trial probe: judge frozen at T0 vs what the team resolved by B. Research only, no product changes.
usage: python probe.py <repo> <A> <T0> <B> <outdir>
"""
import json
import random
import subprocess
import sys
import time
from collections import Counter

from repojudge.analysis.drift import _gitdate, shift_months
from repojudge.judge import antipatterns, archaeology, design, gates, manifest_rules, ranking, rules_on_a
from repojudge.judge import run as R
from repojudge.judge.snapshots import load_snapshot, resolve_rev

repo, A, T0, B, out = sys.argv[1:6]
t_start = time.time()
cap = {}

_orig_rank, _orig_judge, _orig_cands, _orig_hist = ranking.rank, gates.judge_all, R._candidates, archaeology.read_history


def cap_rank(surv, *a, **k):
    r = _orig_rank(surv, *a, **k)
    cap.setdefault("surv", surv)
    cap.setdefault("rk", r)
    return r


def cap_judge(*a, **k):
    r = _orig_judge(*a, **k)
    cap.setdefault("judged", r)
    return r


def cap_cands(*a, **k):
    r = _orig_cands(*a, **k)
    cap.setdefault("cands_calls", []).append(r)
    return r


def cap_hist(*a, **k):
    r = _orig_hist(*a, **k)
    cap.setdefault("hists", []).append(r)
    return r


ranking.rank, gates.judge_all, R._candidates, archaeology.read_history = cap_rank, cap_judge, cap_cands, cap_hist
res = R.run_judge(repo, A, T0, out=out + "/judge", use_gh=False, llm_top=0, quiet=True)
ranking.rank, gates.judge_all, R._candidates, archaeology.read_history = _orig_rank, _orig_judge, _orig_cands, _orig_hist
result, sT = res["result"], res["sb"]
hist_T = cap["hists"][0]                      # A..T0 (12 months before T0)
bars = result["thresholds"]
t_judge = time.time() - t_start
print("judge at T0:", result["hash"], result["funnel"]["candidates"], result["funnel"]["survived"], f"{t_judge:.0f}s", flush=True)

# ---- future side (B) ----
t1 = time.time()
sB = load_snapshot(repo, B)
b12 = resolve_rev(repo, shift_months(sB.date[:10], -12))
hist_B = archaeology.read_history(repo, b12, sB.sha)      # same 12-month trailing window as the T0 run
man_B = manifest_rules.read_manifests(repo, sB.sha)
cands_B = R._candidates(sB, hist_B, bars, manifests=man_B)   # judge's own detectors at B, T0's frozen bars
keys_B = {(f["kind"], f["key"]) for f in cands_B}
design_B = {(f["kind"], f["key"]) for f in design.detect(sB, bars)}
rd_B = {(f["kind"], f["key"]) for f in antipatterns.rule_divergences(sB)}
md_B = {(f["kind"], f["key"]) for f in manifest_rules.manifest_divergences(sB, man_B)} if man_B.is_usable() else set()

# renames T0 -> B
diff = subprocess.run(["git", "-C", repo, "-c", "diff.renameLimit=0", "diff", "-M", "--name-status", "--diff-filter=RD",
                       sT.sha, sB.sha], capture_output=True, encoding="utf-8", errors="replace").stdout
ren, deleted = {}, set()
for line in diff.splitlines():
    p = line.split("\t")
    if p[0].startswith("R"):
        ren[p[1]] = p[2]
    elif p[0] == "D":
        deleted.add(p[1])


byname_B = {}
for q in sB.files:
    byname_B.setdefault(q.rsplit("/", 1)[-1], []).append(q)
lineage_stats = Counter()


def m(p):
    if p in ren:
        lineage_stats["git_rename"] += 1
        return ren[p]
    if p in sB.files and p not in deleted:
        return p
    c = [q for q in byname_B.get(p.rsplit("/", 1)[-1], []) if q not in sT.files]
    if len(c) == 1:                     # moved with heavy edits: unique new file with the same name (judge genealogy rule)
        lineage_stats["basename"] += 1
        return c[0]
    lineage_stats["gone"] += 1
    return None


chg_B = hist_B.change_count()
prodB = set(sB.prod())


def fan(snap, p):
    g = snap.model.file_graph
    if p not in g:
        return 0, 0
    pr = set(snap.prod())
    return sum(1 for q in g.predecessors(p) if q in pr), sum(1 for q in g.successors(p) if q in pr)


# rules added after T0 (team decision): T0 files that break a module-access rule only B has
added_pk = {mm.package for mm in sB.rules.modules} - {mm.package for mm in sT.rules.modules}
breaks_T = rules_on_a.count_rule_breaks(sT, sB.rules)
locked_files = {f for pk, row in breaks_T.items() if pk in added_pk for f in row["files"]}

DESIGN = set(design.PAPER)


def outcome(f):
    """-> dict(o1 static, o2 judge re-detect, o3 locked by later rule, status)."""
    k, key = f["kind"], f["key"]
    files = [x for x in key.split("|")] if k in ("modularity_violation", "rule_divergence") else [key]
    if k in ("package_cycle", "spreading_module"):
        files = f["files"][:1] or [key]
    if k == "rule_divergence" and key.count("|") == 2:      # build-manifest divergence: key = unit|unit|rule
        units_B = {u.name for u in man_B.units} if man_B.is_usable() else set()
        ua, ub, _ = key.split("|")
        ex = ua in units_B and ub in units_B
        res = (k, key) not in md_B
        return dict(kind=k, key=key, p=f["files"][0] if f["files"] else key, pB=None, locked=False,
                    status="exists" if ex else "deleted", o1=ex and res, o2=ex and res, active=True, manifest=True)
    p = files[0]
    pb = m(p)
    o = dict(kind=k, key=key, p=p, pB=pb, locked=p in locked_files)
    if k == "spreading_module":
        root = f["module"].split("/", 1)[-1]
        ruled = any(mm.package.endswith("." + root) for mm in sB.rules.modules)
        o.update(status="exists", o1=ruled, o2=ruled, active=True)
        return o
    if k == "package_cycle":
        cf = f.get("counterfactual") or {}
        gB = antipatterns.module_graph(sB)
        scc = antipatterns.largest_scc(gB)
        o.update(status="exists", o1=bool(cf.get("cut")) and not gB.has_edge(*cf["cut"]), o2=not scc,
                 note=f"largest tangle T0 {len(f['facts']['modules'])} -> B {len(scc)}")
        return o
    if k == "modularity_violation":
        qb = m(files[1])
        if pb is None or qb is None:
            o.update(status="deleted", o1=False, o2=False)
            return o
        g = sB.model.file_graph
        explicit = g.has_edge(pb, qb) or g.has_edge(qb, pb) or sB.declared.get(pb) == sB.declared.get(qb)
        a2, b2 = sorted([pb, qb])
        o.update(status="exists", o1=explicit, o2=(k, f"{a2}|{b2}") not in keys_B,
                 active=chg_B.get(pb, 0) > 0 and chg_B.get(qb, 0) > 0)
        return o
    if pb is None:
        o.update(status="deleted", o1=False, o2=False)
        return o
    o["status"] = "exists"
    o["active"] = chg_B.get(pb, 0) > 0
    if k in DESIGN:
        o["o1"] = (k, pb) not in design_B
    elif k == "unstable_interface":
        o["o1"] = fan(sB, pb)[0] < antipatterns.UI_FANIN
    elif k == "crossing":
        fi, fo = fan(sB, pb)
        o["o1"] = fi < antipatterns.CR_FAN or fo < antipatterns.CR_FAN
    elif k == "rule_divergence":
        tm = f["facts"]["target_module"]
        o["o1"] = (k, f"{pb}|{tm}") not in rd_B and any(mm.package == tm for mm in sB.rules.modules)
    elif k in ("undeclared_dependency", "leaves_package", "transitive_only") or k.startswith("manifest"):
        o["o1"] = (k, key.replace(p, pb)) not in md_B
    else:
        o["o1"] = (k, key.replace(p, pb)) not in keys_B
    o["o2"] = (k, key.replace(p, pb)) not in keys_B
    return o


judged = cap["judged"]
cands = {f["id"]: f for f in judged}
outc = {i: outcome(f) for i, f in cands.items()}
t_future = time.time() - t1

# ---- units and rankers ----
surv, rk = cap["surv"], cap["rk"]
sv = {f["id"]: f for f in surv}
chg_T = hist_T.change_count()


def lead(card):
    return (card.get("_parts") or [card])[0]


def feats(f):
    p = f["files"][0] if f["files"] else None
    fi = fan(sT, p)[0] if p else 0
    ch = sum(chg_T.get(q, 0) for q in f["files"][:1])
    kp = (result["fix_prior"] or {}).get(f["kind"], {}).get("rate", 0.0)
    return dict(churn=ch, loc=sT.files[p].loc if p in sT.files else 0, fanin=fi, kindprior=(kp, ch))


def prec(order, y, k):
    top = order[:k]
    return sum(y[i] for i in top) / len(top) if top else 0.0


KS = (5, 10, 20)


def evaluate(units, y, ours_order):
    ids = sorted(units)
    out = dict(n=len(ids), pos=sum(y[i] for i in ids), base=round(sum(y[i] for i in ids) / max(1, len(ids)), 3))
    ft = {i: feats(units[i]) for i in ids}
    rows = {"ours": ours_order}
    for b in ("churn", "loc", "fanin"):
        rows[b] = sorted(ids, key=lambda i: (-ft[i][b], i))
    rows["kindprior"] = sorted(ids, key=lambda i: (-ft[i]["kindprior"][0], -ft[i]["kindprior"][1], i))
    out["rows"] = {n: {f"p@{k}": round(prec(o, y, k), 3) for k in KS} for n, o in rows.items()}
    rnd = []
    for s in range(100):
        o = list(ids)
        random.Random(s).shuffle(o)
        rnd.append(o)
    out["rows"]["random"] = {f"p@{k}": round(sum(prec(o, y, k) for o in rnd) / 100, 3) for k in KS}
    return out


# Eval 1: survivor cards (what the judge shows), outcome of the card's lead finding
card_y = {}
for i, c in sv.items():
    lo = outc.get(lead(c)["id"]) or outcome(lead(c))
    card_y[i] = lo
labels = {}
for name, fn in (("O1_static", lambda o: o["status"] == "exists" and o["o1"]),
                 ("O1_or_deleted", lambda o: o["status"] == "deleted" or o["o1"]),
                 ("O2_judge_redetect", lambda o: o["status"] == "exists" and o["o2"]),
                 ("O2_active_only", lambda o: o["status"] == "exists" and o["o2"] and o.get("active", True)),
                 ("O3_rule_locked", lambda o: o["locked"])):
    labels[name] = fn
ev = {}
for name, fn in labels.items():
    y = {i: int(bool(fn(card_y[i]))) for i in sv}
    ev["cards:" + name] = evaluate(sv, y, rk["order"])
# Eval 2: all candidates before the gates (unmerged); ours = shown cards in rank order, parts expanded, then suppressed
ours2 = []
for i in rk["order"]:
    for p in (sv[i].get("_parts") or [sv[i]]):
        if p["id"] not in ours2:
            ours2.append(p["id"])
ours2 += sorted(set(cands) - set(ours2))
for name, fn in labels.items():
    y = {i: int(bool(fn(outc[i]))) for i in cands}
    ev["all:" + name] = evaluate(cands, y, ours2)
# greedy top-5 (the headline cards)
top5 = [dict(id=i, title=sv[i]["title"], lead=card_y[i]) for i in rk["top"]]
top20 = [dict(pos=n + 1, id=i, title=sv[i]["title"], verdict=sv[i]["verdict"], lead=card_y[i])
         for n, i in enumerate(rk["order"][:20])]
by_kind = {}
for i, o in outc.items():
    d = by_kind.setdefault(o["kind"], Counter())
    d["n"] += 1
    d["deleted"] += o["status"] == "deleted"
    d["o1"] += o["status"] == "exists" and bool(o["o1"])
    d["o2"] += o["status"] == "exists" and bool(o["o2"])
    d["o3"] += bool(o["locked"])
summary = dict(repo=repo, A=A, T0=sT.sha, T0_date=sT.date, B=sB.sha, B_date=sB.date, B_window_from=b12, hash=result["hash"],
               funnel=result["funnel"], added_rules_after_T0=sorted(added_pk), locked_files=len(locked_files),
               renames=len(ren), deleted=len(deleted), lineage=dict(lineage_stats), fix_prior_T0=result["fix_prior"], eval=ev, top5=top5, top20=top20,
               by_kind={k: dict(v) for k, v in sorted(by_kind.items())},
               seconds=dict(judge_T0=round(t_judge), future_side=round(t_future), total=round(time.time() - t_start)))
json.dump(summary, open(out + "/probe.json", "w"), indent=1, default=str)
json.dump({i: dict(o, title=cands[i]["title"], verdict=cands[i]["verdict"]) for i, o in outc.items()},
          open(out + "/outcomes.json", "w"), indent=1, default=str)
for k, v in ev.items():
    print(k, "n", v["n"], "pos", v["pos"], "base", v["base"], json.dumps(v["rows"]))
print("by_kind", json.dumps(summary["by_kind"]))
print("seconds", summary["seconds"], "added rules", len(added_pk), "locked files", len(locked_files))
