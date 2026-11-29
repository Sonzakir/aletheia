"""Step 6 - explain: judge.md (martini glass: verdict -> top 5 -> evidence -> appeals), judge.sarif (SARIF 2.1.0:
rank, suppressions = Appeals, fixes, properties), and the repojudge index.html with a "Judge" tab."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from repojudge.analysis.analyze import analyze
from repojudge.analysis.drift import WINDOW_MONTHS, _gitdate, shift_months
from repojudge.core.history import read_history
from repojudge.report.render import github_base, snippets_for, write_all
from repojudge.judge import fix_plan as llm_fix_plan
from repojudge.judge import ai_risk, card_facts, jit, origin, rules_on_a, szz, vulnerabilities
from repojudge.judge.decision_questions import decision_note
from repojudge.judge.fix_first import add_judge_top_to_results
from repojudge.judge import intent_check
from repojudge.judge.snapshots import git
from repojudge.report.judge_view import build_judge_view, slim_pr_xray_for_page


def _w(f: dict) -> str:
    w = f.get("witnesses") or {}
    return " · ".join(k for k in ("team", "science", "history") if w.get(k)) or "none"


def _pr_url(r: dict):
    slug = (r.get("origin") or {}).get("pr_slug")
    return (lambda n: f"https://github.com/{slug}/pull/{int(n)}") if slug else None


# ---------------------------------------------------------------- plain words (same rules as frontend/js/judge/judge.js)

_MARKUP_COMMENT = re.compile(r"<!--.*?-->|\{/\*.*?\*/\}", re.S)
_MARKUP_TAG = re.compile(r"</[A-Za-z][\w.:-]*\s*>"                          # closing tags: </Callout>, </summary>
                         r"|(?<![\w$])<[A-Za-z][\w.:-]*(?:\s[^<>]*)?/?>")    # opening tags: <Callout variant={...}>; not List<String>
CRITERION_TEXT = dict(witnesses="more independent sources (witnesses)", interest="more changes per month (interest)",
                      trend="changes speeding up (trend)", blast="more code depends on it (blast radius)",
                      neg_effort="cheaper to fix (effort)")
CRITERION_NAME = dict(witnesses="independent sources", interest="change cost", trend="trend", blast="blast radius",
                      neg_effort="effort")
GENEALOGY_TEXT = dict(born="new since A", worsened="already there at A, worse now", persisting="already there at A, about the same",
                      improved="already there at A, better now")
ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def plain_quote(text) -> str:
    """Quoted repo prose as plain text: MDX/JSX components (<Callout variant={...}>), HTML tags and comments, and
    markdown bold markers removed, whitespace collapsed. The words themselves are never changed."""
    t = _MARKUP_COMMENT.sub(" ", str(text or ""))
    t = _MARKUP_TAG.sub(" ", t).replace("**", "")
    return " ".join(t.split())


def plain_criteria(text: str) -> str:
    """'ranks above #2: worse on interest, trend; ...' -> 'ranks above #2 on: more changes per month (interest), ...'."""
    def name_criteria(m):
        names = [n.strip() for n in m.group(1).split(",")]
        if names == ["the same criteria"]:
            return " ties on every criterion"
        return " on: " + ", ".join(CRITERION_TEXT.get(n, n) for n in names)
    return re.sub(r": worse on ([^;]+)", name_criteria, str(text))


def is_quote_about_subject(quote, f: dict) -> bool:
    """A PR sentence counts as being about the finding only when it names the finding's module or one of its files."""
    text = plain_quote(quote).lower()
    module = str(f.get("module") or "").rsplit("/", 1)[-1].rsplit(".", 1)[-1]
    terms = {module} | {p.rsplit("/", 1)[-1].split(".", 1)[0] for p in f.get("files") or []}
    return any(re.search(r"\b" + re.escape(t.lower()), text) for t in terms if len(t) > 3)


def deliberate_quote_text(f: dict) -> str:
    """The documented trade-off, quoted; an off-topic PR sentence (names neither the module nor its files) is not quoted."""
    d = f["deliberate"]
    if d.get("source") == "PR text" and not is_quote_about_subject(d.get("quote"), f):
        return (f"{d.get('cite')}: its trade-off sentence names neither the module nor its files, so it is not quoted here "
                "(weak evidence)")
    return f"“{plain_quote(d.get('quote'))}” ({d.get('cite')})"


def ab_definition_line(r: dict) -> str:
    """'A = last commit before 2025-03-01 (`93eba08f05`, 2025-02-28) · B = analysed commit (`d8fc451956`, 2026-11-27).'"""
    a, b = r["a"], r["b"]
    spec = str(a.get("spec") or "")
    what = f"last commit before {spec}" if ISO_DAY.fullmatch(spec) else f"commit {spec}" if spec else "earlier commit"
    return (f"A = {what} (`{a['sha'][:10]}`, {a['date'][:10]}) · "
            f"B = analysed commit (`{b['sha'][:10]}`, {b['date'][:10]}).")


def count_merged_candidates(fu: dict) -> int:
    """Candidates that passed the gates but became part of another finding's same-file card (as in the hero strip)."""
    if fu.get("merged") is not None:
        return fu["merged"]
    return max(0, fu.get("candidates", 0) - fu.get("survived", 0) - fu.get("suppressed", 0))


def funnel_line(r: dict) -> str:
    fu = r["funnel"]
    merged = count_merged_candidates(fu)
    return (f"Funnel: {fu['candidates']:,} candidates -> {fu['suppressed']:,} rejected with a reason (Appeals) -> "
            f"{merged:,} merged into same-file cards -> {fu['survived']:,} survived the checks ({fu['fix']} FIX, "
            f"{fu['decision']} DECISION) -> top {len(r.get('top') or [])} below "
            f"({fu['candidates']:,} − {fu['suppressed']:,} − {merged:,} = {fu['survived']:,}).")


def boundary_line(d: dict, bars: dict | None) -> str:
    guards = d.get("guards_added") or []
    if guards:
        return (f"- **Boundaries locked:** {len(guards)} new module-access rule(s): "
                + ", ".join(g["module"].rsplit(".", 1)[-1] for g in guards))
    return f"- **Boundaries locked:** none for this repo ({explain_no_new_boundary(d, bars)})."


def explain_no_new_boundary(d: dict, bars: dict | None) -> str:
    n_rules = (((bars or {}).get("guard_coverage")) or {}).get("b") or 0
    if n_rules:
        return f"all {n_rules} module-access rules already existed at A"
    kind = (((d.get("rules_on_a") or {}).get("manifest")) or {}).get("kind")
    where = f"; its dependency rules live in the {kind} build files, see below" if kind else ""
    return "the repo has no module-access tests (ArchUnit-style) at A or B" + where


def module_births_line(births: list[dict]) -> str:
    new = [x for x in births if x["status"] == "new"]
    extracted = sum(x["status"] == "extracted" for x in births)
    names = Counter(x["module"].split("/", 1)[-1] for x in new)
    twins = sorted(n for n, k in names.items() if k > 1)
    once = (f" ({len(names)} features: {', '.join(twins)} each have a server and a client module, shown once in the Judge tab)"
            if twins else "")
    return f"- **Modules:** {len(new)} new declared modules{once}, {extracted} extracted from existing ones (lineage, not drift)."


def module_rule_bar_line(gc: dict) -> str:
    if not gc.get("a") and not gc.get("b"):
        return "- Module rules: none for this repo (no module-access tests at A or B)"
    return f"- Module rules: {gc['a']}/{gc['of_a']} -> {gc['b']}/{gc['of_b']} server modules"


def tangle_bar_line(ts: dict) -> str:
    if not ts.get("size_a") and not ts.get("size_b"):
        return ("- Largest service-level tangle: none for this repo (no group of modules depends on each other in a cycle "
                "via services or repositories, at A or B)")
    return f"- Largest service-level tangle: {ts['size_a']} modules ({ts['a']:.0%}) -> {ts['size_b']} ({ts['b']:.0%})"


def stability_line(rb: dict) -> str:
    """Leave-one-criterion-out check in plain words: 'x of 10 stay' when the run counted it, else the RBO with its scale."""
    kept = rb.get("top10_kept_leave_one_criterion_out")
    rbo = rb.get("rbo_leave_one_criterion_out") or {}
    if kept:
        return ("- Drop one ranking criterion, and this many of today's top 10 stay in the top 10: "
                + ", ".join(f"without {CRITERION_NAME.get(k, k)} {v} of 10" for k, v in kept.items())
                + " (rank-biased overlap, 1 = same order: " + ", ".join(f"{k} {v}" for k, v in rbo.items()) + ").")
    return ("- Top-10 agreement when one ranking criterion is dropped (rank-biased overlap: 1 = same order, 0 = nothing "
            "in common): " + ", ".join(f"without {CRITERION_NAME.get(k, k)} {v}" for k, v in rbo.items()) + ".")


def markdown(r: dict) -> str:
    L = [f"# Judge: {r['repo']}", "", f"**Verdict:** {r['verdict']}", "",
         *[f"- {fact}" for fact in r.get("verdict_facts") or []], "",
         ab_definition_line(r), "",
         f"Precision: {r['precision']['used']} (impact zone {r['precision']['impact_zone']} files). Result hash `{r['hash']}`.", "",
         funnel_line(r), ""]
    byid = {f["id"]: f for f in r["findings"]}
    ranked_top = [(n, byid[i]) for n, i in enumerate(r["top"], 1)]
    fixes = [(n, f) for n, f in ranked_top if f["verdict"] == "FIX"]
    decisions = [(n, f) for n, f in ranked_top if f["verdict"] == "DECISION NEEDED"]
    recorded = [(n, f) for n, f in ranked_top if f["verdict"] == "DECISION (deliberate)"]
    headline = f"## Top {len(ranked_top)}: {len(fixes)} fix + {len(decisions)} decide"
    if recorded:
        headline += f" + {len(recorded)} recorded"
    L += [headline, ""]
    for label, group in (("Fix", fixes), ("Decide", decisions), ("Recorded", recorded)):
        if label == "Recorded" and not group:
            continue
        L += [f"### {label} ({len(group)})", ""]
        for n, f in group:
            L += _top_finding_lines(n, f, r)
    L += build_module_passport_lines(r)
    L += _guardrail_lines(r)
    L += _bug_archaeology_lines(r, [byid[i] for i in r["top"]])
    L += jit.markdown_lines(r.get("jit"))
    L += build_pr_xray_lines(r)
    L += _tool_lines(r)
    L += vulnerabilities.markdown_lines(r.get("security"), _pr_url(r))
    L += llm_fix_plan.summary_lines(r.get("fix_plan"))
    L += _new_gate_lines(r)
    L += _what_if_lines(r)
    d = r["decisions"]
    L += ["## Decisions between A and B (drift is not automatically bad)", ""]
    for m in d["migrations"]:
        fx = m["facts"]
        L.append(f"- **{m['title']}**: {m['status']} — old {fx['old_a']} -> {fx['old_b']} uses, new {fx['new_a']} -> {fx['new_b']}"
                 + (f"; locked by {plain_quote(fx['locked_by'][0])}" if fx["locked_by"] else "") + f" → {m['verdict']}")
    L.append(boundary_line(d, r.get("bars")))
    L.append(module_births_line(d["module_births"]))
    for s in d["spreading"]:
        L.append(f"- **Decision needed:** {s['title']}.")
    L.append(f"- **Self-admitted debt (TODO/FIXME/HACK):** {d['satd']['a']} -> {d['satd']['b']} comments.")
    L.append(f"- **Written rules in docs:** {d['doc_rules']['total']} rule-like sentences, {d['doc_rules']['enforced']} name an enforcement mechanism.")
    L += rules_on_a.markdown_lines(d.get("rules_on_a"))   # bonus tables after the decision bullets, not in between
    L += intent_check.markdown_lines(r.get("said_vs_did"), _pr_url(r))
    b = r["bars"]
    L += ["", "## Before / after bars (each with its own denominator, no composite score)", "",
          module_rule_bar_line(b["guard_coverage"]),
          tangle_bar_line(b["tangle_share"]),
          f"- Change locality: {b['change_locality']['before_a']['mean']} -> {b['change_locality']['a_to_b']['mean']} modules per feature commit",
          "- AI-marked commits: see 'Bonus: AI-generated risk (lower bound)'",
          "", "## Change A -> B", "",
          f"{r['change']['pairs_a']} -> {r['change']['pairs_b']} module dependency pairs: {r['change']['new_explained_by_extraction']} explained by extraction, "
          f"{r['change']['new_involving_new_modules']} involve new modules, {r['change']['new_between_old_modules']} new between old modules; "
          f"{r['change']['removed_pairs']} removed.", "",
          "## Appeals (rejected candidates and why)", ""]
    user = [f for f in r["appeals"] if f.get("appeal")]
    rest = [f for f in r["appeals"] if not f.get("appeal")]
    for f in user + rest[:60]:
        L.append(f"- {f['title']} — {plain_quote(f['reason'])}")
    if len(rest) > 60:
        L.append(f"- … {len(rest) - 60} more in judge.json")
    L += ai_risk.markdown_lines(r.get("ai_risk"))
    rb = r["robustness"]
    u = r.get("llm_usage") or {}
    L += ["", "## Token usage (this analysis)", "",
          f"- Status: {u.get('status', 'LLM off (no key)')}; model {u.get('model') or '-'}; calls {u.get('calls', 0)} "
          f"(+{u.get('cache_hits', 0)} cache hits, {u.get('errors', 0)} errors); tokens in {u.get('tokens_in', 0)}, "
          f"out {u.get('tokens_out', 0)}; cost USD {u.get('usd') if u.get('usd') is not None else 0}; budget USD {u.get('budget_usd')}"
          f"{' (budget reached, calls stopped)' if u.get('budget_stopped') else ''}. {u.get('scope', '')}.",
          *_cost_plan_lines(r.get("llm_plan")),
          f"- Citations: {r['citations']['verified']}/{r['citations']['citations']} cited file:line ranges verified at B "
          f"({r['citations']['invalid_dropped']} dropped).",
          *_line_one_citation_lines(r["citations"])]
    L += ["", "## Robustness", "", f"- Result hash `{r['hash']}`; seeds {rb['seeds']}; input order invariant: {rb['input_order_invariant']}.",
          stability_line(rb)]
    return "\n".join(L) + "\n"


def build_pr_xray_lines(r: dict) -> list[str]:
    """'PR X-ray': one table row per recent PR (judge.json pr_xray) + the call-coupling receipt."""
    x, cc = r.get("pr_xray"), r.get("call_coupling") or {}
    if not x:
        return []
    L = ["## PR X-ray (Java call graph)", ""]
    if x["status"] != "ran":
        return L + [f"- Not run: {x['status']}.", ""]
    g = cc.get("graph") or {}
    L += [f"Call graph at B: {g.get('methods', 0)} methods, {g.get('edges', 0)} exact call edges, "
          f"{g.get('syntax_error_files', 0)} files with syntax errors{' (cached)' if g.get('cached') else ''}. "
          f"Blast radius = production callers as of B `{x['callers_as_of']['sha'][:10]}`. {x['prs']} PRs, "
          f"{x['parses']} changed-file parses, {x['seconds']} s.", "",
          "| PR | Java files | methods changed / added / removed (production) | new calls (cross-module) | new module edges "
          "| new module edges closing a cycle (path back at B) | caller->callee pairs breaking a team rule | endpoints reached exact / with override (closest exact depth) |",
          "|---|---|---|---|---|---|---|---|"]
    L += [build_pr_xray_row(it) for it in x["items"]]
    L += [""] + build_analyzer_lines(x) + build_call_coupling_lines(cc) + [f"- Limits: {' '.join(x['limits'])}", ""]
    return L


def build_pr_xray_row(it: dict) -> str:
    name = f"#{it['pr']}" if it.get("pr") else it["sha"]
    if it["status"] != "ran":
        return f"| {name} `{it['sha']}` | {it['status']} | | | | | | |"
    m, c, t = it["methods"]["production"], it["calls"], (it["blast_radius"] or {}).get("total") or {}
    depth = t.get("closest_endpoint_depth_exact")
    return (f"| {name} `{it['sha']}` | {it['java_files']['total']} | {m['changed']} / {m['added']} / {m['removed']} "
            f"| {c['new']} ({c['new_cross_module']}) | {', '.join(c['new_module_edges']) or '-'} | {'; '.join(f'{e} (back: {path})' for e, path in c['new_module_edges_closing_cycle']) or '-'} "
            f"| {c['new_cross_module_breaking_team_rule']} | {t.get('endpoints_reached_exact', 0)} / {t.get('endpoints_reached', 0)} "
            f"({'-' if depth is None else depth}) |")


def build_analyzer_lines(x: dict) -> list[str]:
    """Static analysis on changed methods: totals per tool + one line per PR with new warnings."""
    s = x.get("analyzers_summary")
    if not s:
        return []
    tools = "; ".join(f"{t['name']} {t['version']} ({t['label']}, {t['rules']} rules): {t['new_total']} new, {t['fixed_total']} fixed "
                      f"over {t['prs_ran']} PRs" for t in s["tools"].values())
    L = [f"- Static analysis on changed methods only ({s['seconds']} s): {tools}."]
    for it in x["items"]:
        a = it.get("analyzers") or {}
        if a.get("new_total"):
            name = f"#{it['pr']}" if it.get("pr") else it["sha"]
            ex = "; ".join(f"{w['rule']} ({w['label']}) {w['file']}:{w['line']}" for w in a["new"][:3])
            L.append(f"  - {name}: {a['new_total']} new, {a['fixed_total']} fixed. {ex}")
    return L


def build_call_coupling_lines(cc: dict) -> list[str]:
    if cc.get("status") != "ran":
        return [f"- Call-level coupling: {cc.get('status', 'not run')}."]
    return [f"- Call-level coupling: {cc['cross_module_call_sites']} cross-module call sites over {cc['module_pairs_with_calls']} "
            f"module pairs; {cc['mutual_pairs_types_only']} of {cc['mutual_pairs']} mutually importing module pairs have a "
            f"types-only direction (imports, no calls)."]


RUNG_TEXT = dict(manifest="quoted (manifest)", quoted="quoted", llm="summarised by LLM", none="no purpose found")


def build_module_passport_lines(r: dict) -> list[str]:
    """'Modules at a glance': the LLM header and the quote receipt, then one row per module, biggest first.
    A maintainer column only with --show-authors (same rule as 'Caused by PR')."""
    data = r.get("module_passports") or {}
    items = [p for p in data.get("items") or [] if isinstance(p, dict)]
    if not items:
        return []
    show_authors = bool((r.get("origin") or {}).get("authors"))
    return ["## Modules at a glance", "", *build_passport_receipt_lines(data), *build_passport_table_lines(items, show_authors), ""]


def build_passport_receipt_lines(data: dict) -> list[str]:
    stats = data.get("summary") or {}
    header = stats.get("header") or data.get("header")
    lines = [f"**{header}**" if stats.get("llm_off") else header, ""] if header else []
    return lines + [f"{stats.get('total', 0)} passports: quoted {stats.get('quoted', 0)}, LLM {stats.get('llm', 0)}, "
                    f"no purpose {stats.get('none', 0)}; quotes checked {stats.get('quotes_kept', 0)}/"
                    f"{stats.get('quotes_checked', 0)}, dropped {stats.get('dropped', 0)}.", ""]


def build_passport_table_lines(items: list[dict], show_authors: bool) -> list[str]:
    with_maintainer = show_authors and any(p.get("maintainer") for p in items)
    head = "| Module | Purpose | Rung | Born / extracted | In / out | Rule breaks |" + (" Maintainer |" if with_maintainer else "")
    rule = "|---|---|---|---|---:|---:|" + ("---|" if with_maintainer else "")
    order = sorted(items, key=lambda p: (-int((p.get("size") or {}).get("files") or 0), str(p.get("module"))))
    return [head, rule, *(build_passport_row(p, with_maintainer) for p in order)]


def build_passport_row(p: dict, with_maintainer: bool) -> str:
    pkt = p.get("packet") or {}
    edges = pkt.get("edges") or {}
    cells = [f"`{p.get('module')}`", describe_passport_purpose(p), RUNG_TEXT.get(p.get("rung"), str(p.get("rung") or "none")),
             describe_passport_birth(pkt), f"{len(edges.get('incoming') or [])} / {len(edges.get('out') or [])}",
             str(sum(len(x.get("rule_breaks") or []) for x in edges.get("out") or []))]
    if with_maintainer:
        cells.append(make_table_cell(p.get("maintainer") or "-"))
    return "| " + " | ".join(cells) + " |"


def describe_passport_purpose(p: dict) -> str:
    """The purpose in plain words, with the quote's file:line when there is something to click."""
    if not p.get("purpose"):
        return "No purpose found"
    quote = p.get("quote") or {}
    where = f" (`{quote['file']}:{quote['line']}`)" if quote.get("file") and quote.get("line") else ""
    return make_table_cell(p["purpose"]) + where


def describe_passport_birth(pkt: dict) -> str:
    birth, files = pkt.get("birth") or {}, pkt.get("files") or {}
    if birth.get("status") == "extracted":
        text = f"extracted from {birth['parent']} after A" if birth.get("parent") else "extracted after A"
    elif birth.get("status") == "new":
        text = "born after A" + (f" (PR #{birth['pr']})" if birth.get("pr") else "")
    else:
        text = "existed at A"
    return text + (f", files {files.get('a', 0)} → {files['b']}" if "b" in files else "")


def make_table_cell(text) -> str:
    return plain_quote(text).replace("|", "\\|")


def _top_finding_lines(n: int, f: dict, r: dict) -> list[str]:
    L = []
    rk = f.get("rank") or {}
    L.append(f"#### {n}. {f['title']}  — {f['verdict']}")
    L.append(f"- **Claim:** {f['principle']} ({f['paper']}).")
    L.append(f"- **Grounds:** " + "; ".join(f"`{e['file']}:{e['start']}` {e['why']}" for e in f["evidence"][:3]))
    L.append(f"- **Backed by {f['n_witnesses']} of 3 independent sources (witnesses):** {_w(f)}")
    if r["precision"]["used"] == "precise":
        L.append(f"- **External tools agreeing:** {_agreement_text(f)}")
    w = f.get("witnesses") or {}
    if w.get("team"):
        L.append(f"  - team: {w['team']['type']}: “{plain_quote(w['team']['source'])[:160]}”")
    if w.get("history"):
        L.append(f"  - history: {w['history']['why']}")
    elif f.get("szz"):
        L.append(f"  - bug archaeology (extra evidence, not a witness): {f['szz']['text']}")
    if f.get("better_example"):
        label = "Fix like the repo already does" if f["verdict"] == "FIX" else "Existing pattern in this repo"
        L.append(f"- **{label}:** {f['better_example']['text']}")
    if rk.get("open_prs"):
        L.append(f"- **Fix it while you're there:** open PR(s) {', '.join('#' + str(p) for p in rk['open_prs'])} touch this code.")
    if f.get("jit_open_pr"):
        L.append(f"- **Review with care:** {f['jit_open_pr']['text']}.")
    if f.get("what_if"):
        L.append(f"- **What if (computed by the tool, not the LLM):** {f['what_if']['action']} -> {f['what_if']['effect']}.")
    elif f.get("counterfactual", {}).get("cut"):
        cf = f["counterfactual"]
        L.append(f"- **What if:** cutting {cf['cut'][0]} -> {cf['cut'][1]} ({cf['lines']} import lines) frees {cf['frees']} module(s).")
    if f.get("deliberate"):
        L.append(f"- **Deliberate ({f['deliberate']['source']}):** {deliberate_quote_text(f)}.")
    L.append("- **Gates:** " + gate_line(f))
    L.append(f"- **Certainty:** top 5 in {round(100 * rk.get('p_top5', 0))} of 100 random weightings of the 5 criteria, "
             f"#1 in {round(100 * rk.get('p_first', 0))}; rank range {rk.get('lo')}–{rk.get('hi')} when the change history is resampled"
             + (" (wide: rank uncertain)" if rk.get("uncertain") else "") + f"; Pareto tier {rk.get('tier')} (1 = nothing beats it on every criterion).")
    if rk.get("vs_next"):
        L.append(f"- **Why above the next:** {plain_criteria(rk['vs_next'])}.")
    if (f.get("judgment") or {}).get("status") == "ok":
        L.append(f"- **LLM judgment ({f['judgment']['agreement']} samples agree, citations checked):** {f['judgment'].get('judgment')}")
    if f.get("guardrail"):
        L.append(f"- **Lock it in:** {f['guardrail']['summary']} (`{f['guardrail']['path']}`).")
    L += _decision_lines(f)
    L.append(f"- **Since A (genealogy):** {GENEALOGY_TEXT.get(f.get('genealogy'), f.get('genealogy'))}.")
    L += origin.markdown_lines(f, _pr_url(r))
    L += llm_fix_plan.markdown_lines(f)
    L.append("")
    return L


def _decision_lines(f: dict) -> list[str]:
    """Same text as the Judge tab (frontend/js/judge/judge.js cardDecision): the question, or why there is none."""
    q = f.get("decision_question")
    if q:
        return [f"- **Decision:** {q['prompt']}"] + [f"  - **{o['label']}:** the tool will {o['action']}." for o in q["options"]]
    note = decision_note(f)
    return [f"- **Decision:** {note}"] if note else []


def _bug_archaeology_lines(r: dict, top: list[dict]) -> list[str]:
    """SZZ section (suspected) with the LLM4SZZ re-rank status as its last bullet."""
    return szz.markdown_lines(r.get("szz"), top, r.get("llm4szz"))


def _agreement_text(f: dict) -> str:
    ev = f.get("tool_evidence") or {}
    return "; ".join(f"{t} ({', '.join(s)})" for t, s in sorted(ev.items())) or "none"


def _tool_lines(r: dict) -> list[str]:
    """judge.md section: per external tool ran / findings / runtime / agreement with our top 20."""
    rows = r["precision"].get("tools") or {}
    L = ["## External tools (triangulation)", ""]
    if r["precision"]["used"] != "precise":
        return L + [f"Skipped: precision {r['precision']['used']} (run with `--precision precise`; install with "
                    "`scripts/install_tools.sh`).", ""]
    L += ["| Tool | Ran | Findings at B | Runtime | Agrees with top 20 | Note |", "|---|---|---|---|---|---|"]
    for name, row in rows.items():
        top = "-" if row.get("agrees_with_top20") is None else row["agrees_with_top20"]
        secs = f"{row.get('seconds') or 0:.0f} s" + (" (cached)" if row.get("cached") else "")
        L.append(f"| {name} | {row.get('status')} | {row.get('findings') or 0} | {secs} | {top} | {row.get('note') or ''} |")
    L.append("")
    L += [f"- {line}" for line in _tool_fact_lines(rows)]
    return L + ["- Agreement = the tool flags one of the finding's files with a smell of the same concern (size, coupling, "
                "cycle, layering); each agreeing tool adds 0.1 to the witness criterion of the ranking.", ""]


def _tool_fact_lines(rows: dict) -> list[str]:
    out = []
    arc = (rows.get("ARCADE") or {}).get("facts") or {}
    if arc.get("A") and arc.get("B"):
        types = sorted(set(arc["A"].get("smells_by_type", {})) | set(arc["B"].get("smells_by_type", {})))
        out.append(f"ARCADE A -> B: {arc['A'].get('components')} -> {arc['B'].get('components')} recovered components; "
                   + ", ".join(f"{t} {arc['A'].get('smells_by_type', {}).get(t, 0)} -> {arc['B'].get('smells_by_type', {}).get(t, 0)}" for t in types))
    des = (rows.get("DesigniteJava") or {}).get("facts") or {}
    if des.get("A") and des.get("B"):
        out.append(f"DesigniteJava Lanza-Marinescu God Classes (WMC>=47, TCC<1/3, ATFD>5): {des['A'].get('god_classes')} at A -> "
                   f"{des['B'].get('god_classes')} at B")
    rm = (rows.get("RefactoringMiner") or {}).get("facts") or {}
    if rm.get("lineage_moves_suppressing") is not None:
        out.append(f"RefactoringMiner lineage: {rm['lineage_moves_suppressing']} candidate(s) suppressed because their 'new' "
                   f"imports came with moved code; {rm['genealogy_via_class_move']} genealogy match(es) through a moved / renamed class")
    return out


def gate_line(f: dict) -> str:
    """Every gate the finding went through, with its note: 'contract ok (…) · lineage ok (…) · deliberate NO (…)'."""
    return " · ".join(f"{g['gate']} {'ok' if g['passed'] else 'NO'} ({plain_quote(g['note'])})" for g in f.get("gates") or [])


def _new_gate_lines(r: dict) -> list[str]:
    """judge.md section: what the team-prior, deliberate and user-appeal gates moved in this run."""
    ge, rule, st = r.get("gate_effects") or {}, (r.get("gate_rules") or {}).get("team_prior") or {}, r.get("appeal_stats") or {}
    if not ge:
        return []
    tp, dl = ge["team_prior"], ge["deliberate"]
    kinds = ", ".join(f"{k} {n} ({_prior_numbers(r, k)})" for k, n in tp["by_kind"].items()) or "none"
    L = ["## Gates that use the team's own behaviour", "",
         f"- **Team-fix prior** (threshold: >= {rule.get('min_at_a')} instances at A, < {rule.get('max_rate', 0):.0%} fixed by B, "
         f">= {rule.get('min_months')} months; never against a team-rule witness): {tp['total']} finding(s) to Appeals: {kinds}.",
         f"- **Deliberate trade-off** (PR text, code comment, commit message): {dl['total']} finding(s) became DECISION (deliberate)"
         + (": " + ", ".join(f"{k} {n}" for k, n in dl["by_source"].items()) if dl["by_source"] else "") + "."]
    for f in [x for x in r["findings"] if x.get("deliberate")][:5]:
        L.append(f"  - {f['title']}: {deliberate_quote_text(f)}")
    rate = st.get("rate", 0)
    L.append(f"- **User appeals** (\"not useful\"): {st.get('appealed', 0)} of {st.get('shown', 0)} shown findings "
             f"({rate:.1%}; Google's Tricorder keeps this under {(r.get('gate_rules') or {}).get('tricorder_max_rate', 0.1):.0%})"
             + (f"; {len(r['appeals_unmatched'])} appeal(s) match no shown finding: {', '.join(r['appeals_unmatched'][:5])}"
                if r.get("appeals_unmatched") else "") + ".")
    return L + [""]


def _prior_numbers(r: dict, kind: str) -> str:
    p = (r.get("fix_prior") or {}).get(kind) or {}
    return f"team fixed {p.get('resolved')} of {p.get('at_a')} at A"


def _what_if_lines(r: dict, n: int = 15) -> list[str]:
    """judge.md section: the tool-computed what-if of the first n ranked findings."""
    rows = [f for f in r["findings"] if f.get("what_if")][:n]
    if not rows:
        return []
    L = [f"## What if: the fix and its effect, first {len(rows)} ranked findings (computed by the tool, not the LLM)", ""]
    for f in rows:
        w = f["what_if"]
        L.append(f"- #{f.get('position')} {f['title']}: {w['action']} -> {w['effect']}.")
    return L + [""]


def _guardrail_lines(r: dict) -> list[str]:
    """judge.md section: one ready-to-merge rule per top-ranked FIX finding / finishing migration (guardrails/)."""
    items = [x for x in r["findings"] + r["decisions"]["migrations"] if x.get("guardrail")]
    L = ["## Guardrails: lock in each fix", ""]
    if not items:
        return L + ["No top-ranked FIX finding has a fitting template in the repo's own enforcement mechanism.", ""]
    L.append(f"{len(items)} ready-to-merge rule(s) in the repo's own mechanism; index: `guardrails/guardrails.md`.")
    L.append("")
    for x in items:
        g = x["guardrail"]
        L.append(f"- **{x['title']}** ({g['mechanism']}): {g['summary']} — `{g['path']}`")
    return L + [""]


def sarif(r: dict, fixes: dict | None = None) -> dict:
    """fixes: finding id -> SARIF fix object of its guardrail (machine-applicable change in the repo's own mechanism)."""
    fixes = fixes or {}
    res = []
    for f in r["findings"] + r["appeals"]:
        e = (f.get("evidence") or [{}])[0]
        item = dict(ruleId=f["kind"], level="error" if f["verdict"] == "FIX" else "warning" if f["verdict"] != "SUPPRESSED" else "note",
                    message=dict(text=f"{f['title']} — {f.get('principle', '')}"),
                    locations=[dict(physicalLocation=dict(artifactLocation=dict(uri=e.get("file", "")),
                                                          region=dict(startLine=max(1, int(e.get("start", 1) or 1)))))] if e else [],
                    partialFingerprints=dict(judgeId=f["id"]),
                    properties=dict(verdict=f["verdict"], witnesses=f.get("n_witnesses"), genealogy=f.get("genealogy"),
                                    p_top5=(f.get("rank") or {}).get("p_top5"), rank_interval=[(f.get("rank") or {}).get("lo"), (f.get("rank") or {}).get("hi")]))
        if f.get("rank"):
            item["rank"] = round(100 * (f["rank"].get("p_top5") or 0), 1)
        if f["verdict"] == "SUPPRESSED":
            item["suppressions"] = [dict(kind="external", status="accepted", justification=f.get("reason", ""))]
        if f.get("better_example"):
            item["fixes"] = [dict(description=dict(text=f["better_example"]["text"]))]
        if fixes.get(f["id"]):
            item.setdefault("fixes", []).append(fixes[f["id"]])
        res.append(item)
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [dict(tool=dict(driver=dict(name="repojudge-judge", informationUri="https://github.com/", rules=[])), results=res)]}


def write_judge(out: Path, r: dict, sb, repo: str, guardrails: list | None = None) -> None:
    out = Path(out)
    card_facts.enrich_top_cards(r, sb, repo)   # per-file churn, constructor parameters, strongest cited span (adds fields only)
    (out / "judge.md").write_text(markdown(r))
    fixes = {g.finding_id: g.sarif_fix() for g in guardrails or [] if g.sarif_fix()}
    (out / "judge.sarif").write_text(json.dumps(sarif(r, fixes), indent=1, sort_keys=True))
    # repojudge's own analysis of B (map, findings, scores) + the Judge tab, reusing B's parse/model
    since = _gitdate(shift_months(sb.date[:10], -WINDOW_MONTHS))
    hist6 = read_history(repo, sb.sha, since)
    res = analyze(sb.model, hist6, sb.rules, sb.blobs)
    res["metrics"]["llm_calls"] = r.get("llm_calls", 0)
    res["metrics"]["llm_enabled"] = r.get("llm_enabled", False)
    add_judge_top_to_results(res, r, sb.model.module_of)  # D2: Fix first = the judge top 5, one results entry each
    snippets = snippets_for(res["findings"][:25], sb.blobs)
    remote = git(repo, "remote", "get-url", "origin", check=False)
    judge = dict(r, view=build_judge_view(r, sb), **slim_pr_xray_for_page(r))  # map, tour, cited code; PR X-ray slimmed for the page; not judge.json/hash
    write_all(out, r["repo"], res, sb.model, snippets, github_base(remote, sb.sha), judge=judge, blobs=sb.blobs,
              run_info=read_run_info_of_commit(out, sb.sha))


def read_run_info_of_commit(out: Path, sha: str) -> dict | None:
    """OUT/run.json (written by `repojudge analyze` / `robust` / `drift` into the same folder) when it measured this
    commit: the HTML then keeps its run-twice badge, cold timing and token numbers. None for another commit."""
    try:
        info = json.loads((Path(out) / "run.json").read_text())
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) and info.get("head") == sha else None


def _line_one_citation_lines(cite: dict) -> list[str]:
    """How many citations still start at line 1 (usually a file header): the top findings per kind, then all findings."""
    top = cite.get("top_20")
    if not top:
        return []
    kinds = ", ".join(f"{k} {v}" for k, v in top["at_line_1_by_kind"].items())
    return [f"- Line-1 citations (usually a file header): top {top['findings']} findings {top['at_line_1']}/{top['citations']} "
            f"({kinds}); all findings and appeals {cite.get('at_line_1', 0)}/{cite['verified']}."]


def _cost_plan_lines(plan: dict | None) -> list[str]:
    """Estimated cost of the LLM step before any call is made (llm_plan.json holds the exact prompts)."""
    if not plan:
        return []
    est = ", ".join(f"{m} USD {v}" for m, v in plan["est_usd"].items())
    lines = [f"- Cost preview (no calls): {plan['calls']} calls, ~{plan['est_tokens_in']} in / ~{plan['est_tokens_out']} out tokens; "
             f"{est} ({plan['heuristic']}). Prompts: `llm_plan.json`."]
    if plan.get("est_usd_direct"):
        direct = ", ".join(f"{m} USD {v}" for m, v in plan["est_usd_direct"].items())
        lines.append(f"- Cost preview at Anthropic API prices (anthropic-direct, active model {plan.get('direct_model')}): {direct}.")
    return lines
