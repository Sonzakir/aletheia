"""`repojudge judge <repo> --a A --b B`: Counterproof on top of repojudge (Steps 1-6 of the team plan).

Output (in --out): judge.json, judge.md, judge.sarif, github_cache.json (frozen), plus repojudge's own
results.json / report.md / index.html for commit B, with a new "Judge" tab.
run_judge_command wires the CLI flags (and repojudge.toml, core/config.py) into run_judge and prints the top N.
"""
from __future__ import annotations

import hashlib
import json
import random
import subprocess
import time
from collections import Counter
from pathlib import Path

from repojudge.llm import finding_judge as llm
from repojudge.llm import fix_plan as llm_fix_plan, szz_rerank as llm4szz
from repojudge.analysis.drift import _gitdate, shift_months
from repojudge.commands.analyze import apply_run_settings, judge_cold_state, record_cold_judge
from repojudge.integrations import callgraph
from repojudge.integrations import external_tools as tools
from repojudge.integrations.github import GitHub, _slug as github_slug
from repojudge.integrations.depsdev import DepsDev
from repojudge.integrations.exploit import ExploitSignals
from repojudge.integrations.osv import OSV
from repojudge.judge import antipatterns, appeals as user_appeals, archaeology, decisions, deliberate, design, docs, dsm, gates, \
    fix_plan, jit, manifest_rules, module_passport, module_quiz, origin, ranking, rules_on_a, szz, vulnerabilities, whatif
from repojudge.judge.ai_risk import VERSION as AI_RISK_VERSION, build_ai_risk
from repojudge.judge.decision_questions import attach_decision_questions
from repojudge.judge.guardrails import build_and_write_guardrails
from repojudge.judge import call_coupling, intent_check, pr_xray
from repojudge.judge import evidence
from repojudge.judge.snapshots import git, load_snapshot, resolve_rev
from repojudge.judge.verdict import build_verdict
from repojudge.llm.usage import DEFAULT_BUDGET_USD, Usage, build_cost_plan, call as llm_call, estimate_whole_repo_cost, prompt_sha, \
    summarize_cost_plan, summarize_top_citations, verify_citations
from repojudge.llm.module_purpose import attach_purposes

LLM_SAMPLES = 3
TOP_CITED = 20   # judge.json citations.top_20: line-1 counter over the first 20 findings


def _fid(kind: str, key: str) -> str:
    return kind + ":" + hashlib.sha1(key.encode()).hexdigest()[:8]


def _candidates(snap, hist, bars, parent=None, other=None, new_modules=None, manifests=None, metrics=None) -> list[dict]:
    """metrics: DesigniteJava class metrics of this snapshot (precise mode) for the exact God Class rule."""
    c = design.detect(snap, bars, metrics) + antipatterns.mo_antipatterns(snap, hist) + antipatterns.rule_divergences(snap) \
        + antipatterns.package_cycle(snap) + manifest_rules.manifest_divergences(snap, manifests)
    if other is not None:
        c += antipatterns.spreading_modules(other, snap, parent, new_modules)
    manifest_rules.annotate_declared_couplings(c, manifests)
    evidence.refine_design_evidence(c, snap)  # class-level smells cite the counted lines, not the file header
    for f in c:
        f["id"] = _fid(f["kind"], f["key"])
    return sorted(c, key=lambda f: f["id"])


def _locality(snap, commits, lift=lambda m: m) -> dict:
    """Change locality on a fixed partition: mean declared server/client modules per feature commit."""
    vals = []
    for cm in commits:
        if cm.subject.startswith("Development") or len(cm.files) > archaeology.MAX_FILES:
            continue
        mods = {lift(snap.declared[f]) for f in cm.files if f in snap.declared and snap.roles.get(f) == "prod"}
        if mods:
            vals.append(len(mods))
    n = len(vals)
    mean = sum(vals) / n if n else None
    sd = (sum((v - mean) ** 2 for v in vals) / (n - 1)) ** 0.5 if n > 1 else None
    return dict(mean=round(mean, 3) if n else None, single_module_share=round(sum(v == 1 for v in vals) / n, 3) if n else None,
                n=n, sd=round(sd, 3) if sd is not None else None)


LOCALITY_MIN_N = 30
LOCALITY_NOTE = ("95% interval of the difference in means (Welch, normal approximation); covers sampling noise only: "
                 "commits of one PR are not independent (interval optimistic), and the two windows differ in length "
                 "and module map")


def locality_change(a: dict, b: dict) -> tuple[str, str | None]:
    """('more' | 'fewer' | 'same' | 'unknown', verdict clause). A direction is named only when the 95% interval of
    the mean difference excludes 0; fewer than LOCALITY_MIN_N commits on either side -> no comparison."""
    if not a.get("n") or not b.get("n") or a["n"] < LOCALITY_MIN_N or b["n"] < LOCALITY_MIN_N or a.get("sd") is None \
            or b.get("sd") is None:
        return "unknown", None
    diff = b["mean"] - a["mean"]
    se = (a["sd"] ** 2 / a["n"] + b["sd"] ** 2 / b["n"]) ** 0.5
    span = f"{a['mean']} -> {b['mean']} modules per commit"
    if abs(diff) <= 1.96 * se:
        return "same", f"change locality about the same ({span})"
    return ("more", f"changes touch more modules ({span})") if diff > 0 else \
        ("fewer", f"changes touch fewer modules ({span})")


def _change_view(sa, sb, parent) -> dict:
    lift = lambda m: parent.get(m, m)
    ea, eb, files_a, files_b = Counter(), Counter(), {}, {}
    for snap, e, fs in ((sa, ea, files_a), (sb, eb, files_b)):
        for (a, b), lines in snap.model.edge_lines.items():
            if snap.roles.get(a) == "prod" and snap.roles.get(b) == "prod" and snap.declared[a] != snap.declared[b]:
                e[(snap.declared[a], snap.declared[b])] += len(lines)
                fs.setdefault((snap.declared[a], snap.declared[b]), Counter())[a] += len(lines)
    new = sorted(set(eb) - set(ea))
    inherited = [p for p in new if (lift(p[0]), lift(p[1])) in ea or lift(p[0]) == lift(p[1])]
    involves_new = [p for p in new if p not in inherited and (p[0] not in {x for x, _ in ea} | {y for _, y in ea}
                                                              or p[1] not in {x for x, _ in ea} | {y for _, y in ea})]
    genuine = [p for p in new if p not in inherited and p not in involves_new]
    gone = sorted(set(ea) - set(eb))
    mods_a, mods_b = sorted({m for p in ea for m in p}), sorted({m for p in eb for m in p})
    return dict(pairs_a=len(ea), pairs_b=len(eb), new_pairs=len(new), removed_pairs=len(gone),
                new_explained_by_extraction=len(inherited), new_involving_new_modules=len(involves_new),
                new_between_old_modules=len(genuine), genuine_examples=[[a, b, eb[(a, b)]] for a, b in genuine[:25]],
                modules_a=len(mods_a), modules_b=len(mods_b),
                matrix=dict(modules=mods_b, added=[[a, b, eb[(a, b)]] for a, b in new][:400],
                            removed=[[a, b, ea[(a, b)]] for a, b in gone][:400]),
                dsm=dsm.build_delta_dsm(ea, eb, files_a, files_b, _prod_modules(sa), _prod_modules(sb)))


def _prod_modules(snap) -> set[str]:
    return {snap.declared[p] for p in snap.prod() if p in snap.declared}


def _llm_paragraphs(top: list[dict], blobs, cache: Path, usage: Usage, call=llm_call) -> int:
    """Self-consistency over LLM_SAMPLES cached samples; a sample counts only if every citation is inside the
    evidence it was sent (repojudge's citation guard). Abstains when fewer than 2 samples are valid.
    Returns the number of real API calls; every call, cache hit and error is in the usage ledger."""
    if not usage.is_calling_enabled():
        return 0
    from repojudge.report.render import snippets_for
    snippets = snippets_for(top, blobs)
    cache.mkdir(parents=True, exist_ok=True)
    calls_before = usage.calls
    for f in top:
        pkt = llm.packet(f, snippets)
        samples = [_read_cached_or_request_sample(f, pkt, i, cache, usage, call) for i in range(LLM_SAMPLES)]
        f["judgment"] = _build_self_consistent_judgment(pkt, samples)
    return usage.calls - calls_before


def _read_cached_or_request_sample(f: dict, pkt: dict, i: int, cache: Path, usage: Usage, call) -> dict | None:
    """None when the budget is spent or the call failed (the failure is recorded in the ledger)."""
    sha = prompt_sha(dict(pkt, sample=i))
    cp = cache / (hashlib.sha256(json.dumps(dict(pkt=pkt, sys=llm.SYSTEM, i=i), sort_keys=True).encode()).hexdigest()[:16] + ".json")
    if cp.exists():
        usage.add_cache_hit(f["id"], i, sha)
        return json.loads(cp.read_text())
    if not usage.can_spend():
        return None
    t0 = time.time()
    try:
        j, u = call(dict(pkt, sample=i))
    except Exception as e:  # noqa: BLE001 - network must not break the deterministic report
        usage.add_error(f["id"], i, sha, str(e), getattr(e, "usage", None))  # refusals are billed: keep their tokens
        return None
    usage.add(u, f["id"], i, sha, int((time.time() - t0) * 1000))
    cp.write_text(json.dumps(j, sort_keys=True))
    return j


def _build_self_consistent_judgment(pkt: dict, samples: list) -> dict:
    answered = [j for j in samples if isinstance(j, dict) and j.get("judgment")]
    valid = [j for j in answered if _is_grounded(j, pkt)]
    base = dict(agreement=f"{len(valid)}/{LLM_SAMPLES}", dropped_bad_citation=len(answered) - len(valid))
    return dict(valid[0], status="ok", **base) if len(valid) >= 2 else dict(status="abstained", **base)


def _is_grounded(j: dict, pkt: dict) -> bool:
    """Citations inside the lines the model was shown, and no numbers that the packet does not support."""
    try:
        return llm.cited_ok(j, pkt) and not llm.bad_numbers(j, pkt)
    except Exception:  # noqa: BLE001 - malformed citation fields count as invalid
        return False


def _write_cost_plan(outp: Path, top: list[dict], blobs, cfg=None) -> dict:
    """llm_plan.json: the exact prompts for the top findings and their estimated cost (no network)."""
    from repojudge.report.render import snippets_for
    plan = build_cost_plan(top, snippets_for(top, blobs), LLM_SAMPLES, cfg)
    (outp / "llm_plan.json").write_text(json.dumps(plan, indent=1, sort_keys=True))
    return plan


def _pr_numbers_fetched_later(cands: list[dict], births: list[dict]) -> list[int]:
    """Exactly the PRs gh.pr() is later asked for (spreading-module births and new modules), so the cache, which
    szz reads for labels, holds the same keys as with serial fetching."""
    spreading = {f["module"] for f in cands if f["kind"] == "spreading_module"}
    first_birth = {}
    for d in births:
        first_birth.setdefault(d["module"], d)
    wanted = [first_birth[m] for m in sorted(spreading) if m in first_birth] + [d for d in births if d["status"] == "new"]
    return [d["facts"]["pr"] for d in wanted if d["facts"].get("pr")]


def run_judge(repo: str, a: str = "2025-03-01", b: str = "HEAD", out: str = "out", precision: str = "auto",
              use_gh: bool = True, llm_top: int = 5, quiet: bool = False, llm_dry_run: bool = False,
              llm_budget_usd: float | None = DEFAULT_BUDGET_USD, appeals_path: str | None = None,
              ai_risk: bool = True, show_authors: bool = False, origin_top: int = 20, use_osv: bool | None = None,
              fix_plan_top: int = 5, top_n: int = ranking.TOP_K, call_graph: bool = True) -> dict:
    """appeals_path: an appeals.json of user appeals (default: <out>/appeals.json when it exists).
    top_n: Fix-first size = the greedy non-overlapping top N of the DEC-003 order (--top, default 5).
    call_graph: build the Java call graph at B (call-level coupling on findings); selftest turns it off."""
    t0 = time.time()
    repo = str(Path(repo).resolve())
    outp = Path(out)
    outp.mkdir(parents=True, exist_ok=True)
    sa, sb = load_snapshot(repo, a), load_snapshot(repo, b)                       # Step 1
    hist = archaeology.read_history(repo, sa.sha, sb.sha)                       # Step 2
    try:                                                                       # 12 months of history before A
        pre_sha = resolve_rev(repo, _gitdate(shift_months(sa.date[:10], -12))[:10])
    except SystemExit:                                                         # younger repo: from its first commit
        pre_sha = git(repo, "rev-list", "--max-parents=0", sa.sha).split()[-1]
    pre = archaeology.read_history(repo, pre_sha, sa.sha)
    doc_b = docs.doc_rules(repo, sb.sha)
    births = decisions.module_births(sa, sb, hist)                              # Step 3 (decisions)
    parent = {d["module"]: d["facts"]["parent"] for d in births if d["status"] == "extracted" and d["facts"]["parent"]}
    bars = design.thresholds(sa)                                                # thresholds frozen on A
    man_a, man_b = manifest_rules.read_manifests(repo, sa.sha), manifest_rules.read_manifests(repo, sb.sha)
    zone = tools.impact_zone(sb, hist)
    mode = tools.choose_mode(precision, zone)
    ext = tools.run_snapshot_tools(repo, sa, sb, mode, outp / "tool_cache")     # precise: Designite, ARCADE, archlint
    prev = _candidates(sa, pre, bars, manifests=man_a, metrics=tools.class_metrics(ext, "A"))   # Step 3 at A (genealogy)
    new_mods = {d["module"] for d in births if d["status"] == "new"}
    cands = _candidates(sb, hist, bars, parent, other=sa, new_modules=new_mods, manifests=man_b,
                        metrics=tools.class_metrics(ext, "B"))                  # Step 3 at B
    ext = tools.run_lineage_tool(repo, ext, cands, sa, hist, outp / "tool_cache")  # precise: RefactoringMiner
    lineage = tools.lineage_facts(ext)
    gh = GitHub(repo, outp / "github_cache.json", enabled=use_gh)
    open_files = gh.open_pr_files()
    gh.prefetch_prs(_pr_numbers_fetched_later(cands, births))                 # one parallel fetch instead of N serial ones
    prs = {}
    for f in cands:
        if f["kind"] == "spreading_module":
            bd = next((d for d in births if d["module"] == f["module"]), None)
            info = gh.pr(bd["facts"]["pr"]) if bd else None
            if info:
                prs[f["key"]] = info
    hs = gates.history_stats(hist, sb)                                          # Step 4
    prior = gates.fix_prior(prev, cands, sb)
    deliberate_of = deliberate.build_deliberate_finder(sb, hist, deliberate.read_commit_messages(repo, sa.sha, sb.sha), prs)
    judged = gates.judge_all(cands, prev, sb, hist, hs, doc_b, lambda fs: decisions.satd_in(sb, fs), parent, bars, prs,
                             prior=prior, deliberate_of=deliberate_of, lineage=lineage)
    shown = _merge_per_file([f for f in judged if f["verdict"] != "SUPPRESSED"])
    appeal_input = user_appeals.read_appeals(user_appeals.resolve_appeals_path(outp, appeals_path))
    survivors, appealed = user_appeals.split_appealed_findings(shown, appeal_input)
    appeals = sorted((f for f in judged if f["verdict"] == "SUPPRESSED"), key=lambda f: (f["level"], f["kind"], f["id"])) \
        + sorted(appealed, key=lambda f: f["id"])
    tools.annotate_tool_agreement(survivors + appeals, ext)                     # empty in fast mode
    rk = ranking.rank(survivors, sb, hist, open_files, top_n=top_n)             # Step 5
    byid = {f["id"]: f for f in survivors}
    top = [byid[i] for i in rk["top"]]
    for f in survivors:
        f["rank"] = rk["per"][f["id"]]
        f["position"] = rk["order"].index(f["id"]) + 1
    whatif.attach_what_ifs(survivors, rk, sb, hist, bars, _merge_per_file)       # Step 6 what-if (tool, not LLM)
    attach_decision_questions(survivors)
    cite = verify_citations(survivors + appeals, sb)
    cite["top_20"] = summarize_top_citations([_slim(f) for f in sorted(survivors, key=lambda f: f["position"])[:TOP_CITED]])
    usage = Usage(budget_usd=llm_budget_usd, dry_run=llm_dry_run)
    plan = _write_cost_plan(outp, top[:llm_top], sb.blobs, usage.cfg) if llm_top else None
    n_llm = _llm_paragraphs(top[:llm_top], sb.blobs, outp / ".llm_cache", usage) if llm_top else 0
    n_origin = origin.attach_origins(sorted(survivors, key=lambda f: f["position"])[:origin_top], repo, hist, show_authors)
    online = use_gh if use_osv is None else use_osv                     # CLI: --no-osv; selftest: offline
    osv = OSV(outp / "osv_cache.json", enabled=online)
    signals = ExploitSignals(outp / "exploit_cache.json", enabled=online)
    depsdev = DepsDev(outp / "depsdev_cache.json", enabled=online)
    security = vulnerabilities.analyze(repo, sa, sb, osv, signals, depsdev)
    osv.save(), signals.save(), depsdev.save()
    fix_plans = _fix_plans(top[:fix_plan_top], sb, outp, usage) if fix_plan_top > 0 else None   # after origin + what-if

    # robustness: leave-one-criterion-out RBO, input-order metamorphic check
    base10 = rk["order"][:10]
    loo, loo_kept = {}, {}
    all_changes, months = hist.change_count(), hist.months()                  # once, not per finding per criterion
    for j, name in enumerate(rk["criteria"]):
        crit = {i: tuple(v for k, v in enumerate(ranking.criteria(byid[i], sb, all_changes, Counter(), Counter(), months)) if k != j)
                for i in byid}
        loo_top10 = [i for fr in ranking.pareto_fronts(sorted(byid), crit) for i in fr][:10]
        loo[name] = ranking.rbo(base10, loo_top10)
        loo_kept[name] = len(set(base10) & set(loo_top10))   # plain-words twin of the RBO: "x of 10 stay in the top 10"
    shuffled = list(survivors)
    random.Random(3).shuffle(shuffled)
    same_input_order = ranking.rank(shuffled, sb, hist, open_files, with_bootstrap=False)["order"][:10] == base10

    # drift bars (each with numerator / denominator, no composite)
    server = lambda s: sorted({m for p, m in s.declared.items() if m.startswith("server/") and s.roles.get(p) == "prod"})
    pc_a, pc_b = antipatterns.package_cycle(sa), antipatterns.package_cycle(sb)
    ai_top = [c for c in hist.commits if c.ai_trailer and set(c.files) & {p for f in top for p in f["files"]}]
    touching = [c for c in hist.commits if set(c.files) & {p for f in top for p in f["files"]}]
    bars_out = dict(
        guard_coverage=dict(a=len(sa.rules.modules), b=len(sb.rules.modules), of_a=len(server(sa)), of_b=len(server(sb))),
        tangle_share=dict(a=pc_a[0]["facts"]["share"] if pc_a else 0, b=pc_b[0]["facts"]["share"] if pc_b else 0,
                          size_a=len(pc_a[0]["facts"]["modules"]) if pc_a else 0, size_b=len(pc_b[0]["facts"]["modules"]) if pc_b else 0),
        change_locality=dict(before_a=_locality(sa, pre.commits), a_to_b=_locality(sb, hist.commits, lambda m: parent.get(m, m)),
                             note=LOCALITY_NOTE),
        spreading_modules=dict(a=0, b=sum(1 for f in survivors if f["kind"] == "spreading_module")),
        self_admitted_debt=dict(a=decisions.satd(sa)["total"], b=decisions.satd(sb)["total"],
                                loc_a=sum(sa.files[p].loc for p in sa.prod()), loc_b=sum(sb.files[p].loc for p in sb.prod())),
        ai_trailer_share=dict(commits_touching_top=len(touching), with_ai_trailer=len(ai_top),
                              note="lower bound: co-author trailers undercount AI use (~30x, Khosravani & Mockus 2026)"),
    )
    migr = decisions.migrations(sa, sb, [r.text for r in doc_b if r.enforced])
    guards = decisions.guards_added(sa, sb, hist)
    gh.prefetch_prs(g["facts"].get("pr") for g in guards)
    for g in guards:
        info = gh.pr(g["facts"].get("pr"))
        if info:
            g["pr"] = info
    for d in births:
        info = gh.pr(d["facts"].get("pr")) if d["status"] == "new" else None
        if info:
            d["pr"] = info
    spreading_dec = [dict(kind="spreading_module", id=f["id"], title=f["title"], status=f["verdict"], verdict="decision needed",
                          module=f["module"], facts=f["facts"]) for f in survivors if f["kind"] == "spreading_module"]
    gh.save()
    szz_res = szz.run_szz(repo, hist, outp, gh.data)                            # bug archaeology: evidence only (DEC-002)
    szz.annotate_findings_with_szz(survivors, szz_res, hist.renames)
    jit_res = jit.run_jit(repo, pre_sha, hist, szz_res, sb.declared, gh.data, outp, sb.date)  # change risk, text only
    jit.annotate_findings_with_open_pr_risk(survivors, jit_res)
    l4s = llm4szz.rerank_top_findings(top[:llm_top], szz_res, outp, usage)   # LLM4SZZ: top findings only, cached
    said_vs_did = _said_vs_did_block(repo, sa, sb, births, outp, usage, use_gh)   # after LLM4SZZ (budget), before the ledger
    passports = module_passport.build_module_passports(repo, sa, sb, births, man_b, survivors, show_authors)
    passport_stats = attach_purposes(passports, outp / ".llm_cache" / "module-purpose", usage)   # last LLM user, own cap
    quiz = module_quiz.build_module_quiz(passports)
    (outp / "llm_usage.json").write_text(json.dumps(dict(usage.ledger_json(), said_vs_did=intent_check.feature_usage(usage),
                                                         module_passports=_select_passport_usage(passport_stats)),
                                                    indent=1, sort_keys=True))

    t_calls = time.time()
    graph_b = _build_call_graph_at_b(repo, sb, outp, call_graph)                 # Java only; cached per sha
    coupling = call_coupling.build_call_coupling_and_time(survivors + appeals, sb, graph_b, t_calls)  # fields only
    xray = pr_xray.build_pr_xray(repo, sb, graph_b, jit_res.get("latest_commits") or [], tools.ToolCache(outp / "tool_cache"))

    cv = _change_view(sa, sb, parent)
    n_fix = sum(f["verdict"] == "FIX" for f in survivors)
    n_dec = sum(f["verdict"].startswith("DECISION") for f in survivors)
    cl = bars_out["change_locality"]
    cl["change"], cl["clause"] = locality_change(cl["before_a"], cl["a_to_b"])   # Welch 95% interval; the verdict uses it
    rules_at_a = dict(_strip_file_sets(rules_on_a.apply_rules_of_b_to_a(sa, sb, guards)),
                      manifest=rules_on_a.apply_manifest_rules_to_a(repo, sb.sha, prev, cands, man_a, man_b))
    verdict = build_verdict(Path(repo).name, a, sa.date, bars_out, dict(rules_on_a=rules_at_a))   # month from the --a spec

    result = dict(
        repo=Path(repo).name, a=dict(spec=a, sha=sa.sha, date=sa.date), b=dict(spec=b, sha=sb.sha, date=sb.date),
        verdict=verdict["sentence"], verdict_rating=verdict["rating"], verdict_facts=verdict["facts"],
        precision=dict(requested=precision, used=mode, impact_zone=len(zone), auto_limit=tools.AUTO_LIMIT,
                       tools=_tool_rows(ext, sorted(survivors, key=lambda f: f["position"]), judged, lineage)),
        funnel=dict(candidates=len(cands), survived=len(survivors), suppressed=len(appeals), fix=n_fix, decision=n_dec,
                    by_level=dict(Counter(f["level"] for f in survivors)), by_kind_candidates=dict(Counter(f["kind"] for f in cands))),
        top=[f["id"] for f in top], top_n=top_n, findings=[_slim(f) for f in sorted(survivors, key=lambda f: f["position"])],
        appeals=[_slim(f, appeal=True) for f in appeals], thresholds=bars,
        decisions=dict(module_births=births, guards_added=guards, migrations=migr, spreading=spreading_dec,
                       manifest_rules=manifest_rules.summarize(man_a, man_b),
                       rules_on_a=rules_at_a,
                       doc_rules=dict(total=len(doc_b), enforced=sum(r.enforced for r in doc_b),
                                      templated=[dict(file=r.file, line=r.line, text=r.text, enforced=r.enforced, kinds=r.kinds)
                                                 for r in doc_b if r.kinds][:40]),
                       satd=dict(a=decisions.satd(sa)["total"], b=decisions.satd(sb)["total"], examples_b=decisions.satd(sb)["examples"][:15])),
        fix_prior=prior, gate_rules=dict(team_prior=gates.team_prior_rule(), tricorder_max_rate=user_appeals.TRICORDER_MAX_RATE),
        gate_effects=_gate_effects(judged, appealed),
        appeal_stats=user_appeals.appeal_stats(len(shown), len(appealed)),
        appeals_unmatched=user_appeals.unmatched_appeal_ids(appeal_input, shown), bars=bars_out, change=cv,
        robustness=dict(rbo_leave_one_criterion_out=loo, top10_kept_leave_one_criterion_out=loo_kept,
                        input_order_invariant=same_input_order, seeds="fixed (SMAA 7, bootstrap 11)",
                        smaa_samples=ranking.SMAA_N, bootstrap_samples=ranking.BOOT_N, head_size=rk["head_size"], n_tiers=rk["n_tiers"]),
        history=dict(commits=len(hist.commits), fix_commits=sum(c.is_fix for c in hist.commits), months=hist.months(),
                     import_events=dict(Counter(e.kind for e in hist.events)), pre_a_commits=len(pre.commits)),
        szz=szz_res["summary"], llm4szz=l4s, jit=jit_res, open_prs=gh.pr_titles(), llm_calls=n_llm, llm_enabled=usage.cfg is not None, llm_usage=usage.to_json(),
        llm_plan=summarize_cost_plan(plan) if plan else None,
        whole_repo_cost=estimate_whole_repo_cost(sb.blobs),   # receipt: "paste the whole repo" baseline, no LLM call
        citations=cite, origin=dict(covered=n_origin, top=origin_top, authors=show_authors, pr_slug=_slug_of(repo)),
        module_passports=dict(items=passports, summary=passport_stats, header=passport_stats["header"]),   # not hashed
        module_quiz=quiz,
        security=security, fix_plan=fix_plans,
        seconds=round(time.time() - t0, 1))
    result["hash"] = hashlib.sha256(json.dumps([result["top"], [f["id"] for f in result["findings"]],
                                                [f["id"] for f in result["appeals"]]], sort_keys=True).encode()).hexdigest()[:16]
    result["said_vs_did"] = said_vs_did                                   # not hashed: the ranking is unchanged
    result["call_coupling"] = coupling                                    # not hashed: call sites are fields only
    result["pr_xray"] = xray                                              # not hashed: per-PR facts, no finding
    result["ai_risk"] = (_build_ai_risk_or_error(repo, sa.sha, sb.sha, [f for f in judged if f["verdict"] != "SUPPRESSED"], top, outp)
                         if ai_risk else dict(version=AI_RISK_VERSION, status="skipped"))  # after the hash: ids and hash unchanged
    guards = build_and_write_guardrails(outp, result, sb, man_b, repo)   # adds fields only; ids and hash unchanged
    (outp / "judge.json").write_text(json.dumps(result, indent=1, sort_keys=True, default=str))
    from repojudge.report.judge_report import write_judge
    write_judge(outp, result, sb, repo, guardrails=guards)
    if not quiet:
        print(f"{result['verdict']}  [{len(cands)} candidates -> {len(survivors)} survived, {len(appeals)} in Appeals; "
              f"{result['seconds']}s; hash {result['hash']}; citations {cite['verified']}/{cite['citations']} verified; "
              f"{result['llm_usage']['status']}: {result['llm_usage']['calls']} calls, {result['llm_usage']['tokens_in']}+{result['llm_usage']['tokens_out']} tokens, "
              f"USD {result['llm_usage']['usd']}]")
        print(build_passports_line(passport_stats))
    return dict(result=result, sb=sb)


def _build_call_graph_at_b(repo: str, sb, outp: Path, enabled: bool) -> callgraph.CallGraph:
    if not enabled:
        return callgraph.CallGraph(callgraph.status_only("skipped (call graph turned off)"), sb.declared)
    return callgraph.build_call_graph(repo, sb.sha, tools.ToolCache(outp / "tool_cache"), sb.declared)


def build_passports_line(stats: dict) -> str:
    """'passports: N (quoted Q, LLM L, none X); quotes checked K/C, dropped D' (+ the LLM-off header)."""
    line = (f"passports: {stats['total']} (quoted {stats['quoted']}, LLM {stats['llm']}, none {stats['none']}); "
            f"quotes checked {stats['quotes_kept']}/{stats['quotes_checked']}, dropped {stats['dropped']}")
    return f"{line}; {stats['header']}" if stats.get("llm_off") else line


def _select_passport_usage(stats: dict) -> dict:
    """The passport rows of the shared ledger, for llm_usage.json."""
    return {k: stats[k] for k in ("calls", "cache_hits", "errors", "tokens_in", "tokens_out", "usd", "max_calls", "prompt_version")}


def _tool_rows(ext: dict, ranked: list[dict], judged: list[dict], lineage: dict) -> dict:
    """judge.json / judge.md: per tool status, findings, runtime, agreement with our top 20, and small A/B facts."""
    top20 = tools.agreement_with_top(ranked, 20)
    rows = {}
    for t in tools.TOOLS:
        e = ext.get(t) or {}
        row = {k: e.get(k) for k in ("status", "findings", "seconds", "version", "cached", "note")}
        row["agrees_with_top20"] = top20.get(tools.LABEL[t])
        row["facts"] = _tool_facts(t, e.get("runs") or {})
        rows[tools.LABEL[t]] = row
    if lineage:
        origins = lineage.get("class_origins", {})
        rows["RefactoringMiner"]["facts"].update(
            lineage_moves_suppressing=sum(1 for f in judged if "RefactoringMiner:" in (f.get("reason") or "")),
            genealogy_via_class_move=sum(1 for f in judged if f["key"] in origins and f.get("genealogy") != "born"))
    return rows


def _tool_facts(tool: str, runs: dict) -> dict:
    keep = dict(designite=("modules", "god_classes", "findings"), arcade=("components", "smells_by_type", "findings"),
                archlint=("smells_by_type", "grade", "root"), refactoringminer=("commits_mined", "commits_wanted", "findings"))[tool]
    return {side: {k: r.get(k) for k in keep if k in r} for side, r in sorted(runs.items())}


def _build_ai_risk_or_error(repo: str, a_sha: str, b_sha: str, findings: list[dict], top: list[dict], outp: Path) -> dict:
    """Bonus AI-generated risk on the un-slimmed, un-merged judged findings (each keeps its own genealogy and all
    its files) and the top cards; a failure here is recorded, never raised, so it cannot break the judge."""
    try:
        return build_ai_risk(repo, a_sha, b_sha, findings, outp, top_findings=top)
    except Exception as e:  # noqa: BLE001 - the bonus panel must not crash the deterministic report
        return dict(version=AI_RISK_VERSION, status="error", error=f"{type(e).__name__}: {e}")


def _gate_effects(judged: list[dict], appealed: list[dict]) -> dict:
    """How many findings each of the newer gates moved: team prior (-> Appeals), deliberate (-> DECISION (deliberate)),
    user appeal (-> Appeals). Counted before the per-file merge, except user appeals (they act on the shown cards)."""
    prior = [f for f in judged if _first_failed_gate(f) == "team prior"]
    dlb = [f for f in judged if f["verdict"] == "DECISION (deliberate)"]
    return dict(team_prior=dict(total=len(prior), by_kind=dict(sorted(Counter(f["kind"] for f in prior).items()))),
                deliberate=dict(total=len(dlb), by_source=dict(sorted(Counter(f["deliberate"]["source"] for f in dlb).items())),
                                by_kind=dict(sorted(Counter(f["kind"] for f in dlb).items()))),
                user_appeal=dict(total=len(appealed)))


def _first_failed_gate(f: dict) -> str | None:
    return next((g["gate"] for g in f.get("gates", []) if not g["passed"]), None)


def _strip_file_sets(roa: dict) -> dict:
    return dict(roa, rows=[{k: v for k, v in r.items() if k != "files"} for r in roa["rows"]])


VERDICT_ORDER = {"FIX": 0, "DECISION (deliberate)": 1, "DECISION NEEDED": 2}
GROUPABLE = {"unstable_interface", "crossing", "modularity_violation", "promiscuous_controller", "brain_controller",
             "meddling_service", "fat_repository", "brain_repository", "layer_leak", "god_class", "rule_divergence"}


def _merge_per_file(fs: list[dict]) -> list[dict]:
    """One card per file: several detectors flagging the same file = triangulation (Lefever et al. 2021:
    detectors disagree, so agreement is information). Spreading modules / tangles stay separate."""
    groups, out = {}, []
    for f in fs:
        if f["kind"] in GROUPABLE and f["files"]:
            groups.setdefault(f["files"][0], []).append(f)
        else:
            out.append(f)
    for p, g in sorted(groups.items()):
        if len(g) == 1:
            g[0]["detectors"] = [g[0]["kind"]]
            out.append(g[0])
            continue
        g = sorted(g, key=lambda f: (VERDICT_ORDER.get(f["verdict"], 9), -f["n_witnesses"], f["kind"]))
        lead = dict(g[0])
        names = [x["title"].split(":")[0].lower() for x in g]
        lead["detectors"] = list(dict.fromkeys(x["kind"] for x in g))
        lead["hidden_coupling_partners"] = sum(1 for x in g if x["kind"] == "modularity_violation")
        lead["title"] = f"{p.rsplit('/', 1)[-1]}: " + ", ".join(dict.fromkeys(names))
        lead["principle"] = "; ".join(dict.fromkeys(x["principle"] for x in g))
        lead["paper"] = "; ".join(dict.fromkeys(x["paper"] for x in g))
        lead["files"] = list(dict.fromkeys(q for x in g for q in x["files"]))
        # 1st item of every merged smell first (the LLM packet reads the first few), hidden coupling last, no repeats
        lead["evidence"] = evidence.dedupe(
            evidence.interleave([x["evidence"] for x in g if x["kind"] != "modularity_violation"])
            + evidence.interleave([x["evidence"] for x in g if x["kind"] == "modularity_violation"]))[:10]
        lead["facts"] = {x["kind"]: x["facts"] for x in g}
        w = dict(lead["witnesses"])
        for x in g:
            for k, v in x["witnesses"].items():
                w[k] = w.get(k) or v
        w["science"] = dict(type="published definitions", source=lead["paper"], detectors_agreeing=len(lead["detectors"]))
        lead["witnesses"], lead["n_witnesses"] = w, sum(1 for v in w.values() if v)
        lead["id"] = "file:" + hashlib.sha1(p.encode()).hexdigest()[:8]
        lead["dev_severity"] = max(x["dev_severity"] for x in g)
        lead["_parts"] = g   # the merged findings, lead first (what-if re-merges the rest); never written out
        out.append(lead)
    return sorted(out, key=lambda f: f["id"])


def _slug_of(repo: str) -> str | None:
    remote = subprocess.run(["git", "-C", repo, "remote", "get-url", "origin"], capture_output=True,
                            encoding="utf-8", errors="replace").stdout
    return github_slug(remote)


def _fix_plans(top: list[dict], sb, outp: Path, usage: Usage) -> dict:
    """AI fix plan per top finding (judge/fix_plan builds the packet, llm/fix_plan asks + checks). Same ledger, cache
    and budget as the LLM judge; without a key only fix_plan_plan.json (prompts + cost preview) is written."""
    from repojudge.report.render import snippets_for
    snippets = snippets_for(top, sb.blobs)
    packets = [fix_plan.build_packet(f, snippets, sb) for f in top]
    results, summary = llm_fix_plan.plan_findings(packets, outp, usage)
    fix_plan.attach(top, results)
    return summary


def _slim(f: dict, appeal: bool = False) -> dict:
    keep = ("id", "level", "kind", "title", "module", "principle", "paper", "dev_severity", "facts", "evidence", "files",
            "genealogy", "witnesses", "n_witnesses", "gates", "verdict", "reason", "better_example", "deliberate",
            "counterfactual", "tool_agreement", "tool_evidence", "rank", "position", "judgment", "detectors", "hidden_coupling_partners",
            "origin", "what_if", "decision_question", "appeal", "szz", "jit_open_pr", "fix_plan", "call_sites")
    d = {k: f.get(k) for k in keep if k in f}
    d["files"] = (f.get("files") or [])[:12]
    d["evidence"] = (f.get("evidence") or [])[:8]
    if appeal:
        d.pop("rank", None)
    return d


def run_judge_command(a) -> dict:
    """a: parsed CLI args. --appeals PATH (default <out>/appeals.json if it exists) feeds the user-appeal gate.
    --top / --llm-model / --config: run settings (CLI > env > repojudge.toml > defaults, core/config.py).
    A cold run (no judge cache in --out) after a cold analyze of the same commit is timed into run.json cold.judge."""
    settings = apply_run_settings(a)
    state = judge_cold_state(a.out)
    r = run_judge(a.repo, a.a, a.b, a.out, a.precision, not a.no_gh, a.llm_top,
                  llm_dry_run=a.llm_dry_run, llm_budget_usd=a.llm_budget_usd, appeals_path=a.appeals,
                  show_authors=a.show_authors, origin_top=a.origin_top,
                  use_osv=not a.no_osv, top_n=settings["top_n"],
                  fix_plan_top=0 if a.no_fix_plan else max(0, a.fix_plan_top))["result"]
    record_cold_judge(a.out, r, state)
    print_top_findings(r)
    return r


def print_top_findings(r: dict) -> None:
    byid = {f["id"]: f for f in r["findings"]}
    for i, fid in enumerate(r["top"], 1):
        f = byid[fid]
        e = (f["evidence"] or [{"file": "", "start": 0}])[0]
        print(f"{i}. [{f['verdict']}] {f['title']}  ({f['n_witnesses']}/3 witnesses, top5 {round(100 * f['rank']['p_top5'])}/100)  ->  {e['file']}:{e['start']}")


def _said_vs_did_block(repo: str, sa, sb, births: list[dict], outp: Path, usage: Usage, use_gh: bool) -> dict:
    """Said vs. Did (judge/intent_check.py). A failure there must not stop the judge: it becomes the panel's error state."""
    try:
        slug = _slug_of(repo)
        return intent_check.build_said_vs_did(repo, sa, sb, births, outp, usage, slug if use_gh else None, expected_slug=slug)
    except Exception as e:  # noqa: BLE001 - shown in judge.json / the UI instead of crashing the run
        return dict(status="error", error=f"{type(e).__name__}: {e}")
