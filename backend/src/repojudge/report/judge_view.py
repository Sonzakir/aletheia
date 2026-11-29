"""Step 6 helper - the Judge home, computed at build time from snapshot B (deterministic, no LLM):
a compact map of the declared modules folded into at most 9 group boxes (actual import links, with the
repo's own rule breaks marked), a 5-step "Start here" tour where every step cites a file:line, and the
size-capped code snippets that every clickable citation in the Judge tab opens in the in-app code panel.
Snippet order: tour, top-5, appeals and ranked findings first (MAX_SNIPPETS); module-passport front doors and
change-journey hops after them with their own cap (MAX_PASSPORT_SNIPPETS), so passports never displace a finding's code.
The payload is the judge result itself plus this view: passports and the quiz pass through untouched."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from itertools import chain, zip_longest

from repojudge.core.rules import classify_edge

OWN_BOXES = 8           # groups drawn as their own box; everything else folds into one "other" box (<= 9 boxes)
MAX_LINKS = 14          # links drawn on the compact map: rule-breaking first, then between named boxes, then by lines
SNIPPET_LINES = 40      # max lines embedded per cited range (incl. context)
SNIPPET_CONTEXT = 3
MAX_SNIPPETS = 60       # max embedded cited ranges of the tour and the findings in the whole Judge tab
MAX_PASSPORT_SNIPPETS = 40   # passport front doors + journey hops, on top of MAX_SNIPPETS (never instead of them)
PASSPORT_DOORS = 5      # front doors per passport offered to the snippet pool
PASSPORT_HOPS = 2       # journey hops per (journey, target module) offered to the snippet pool
OTHER = "(other)"
STATUSES = ("violation", "frozen", "sanctioned", "unconstrained")
_DECL = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:(?:public|protected|private|abstract|final|sealed|static)\s+)*"
                   r"(?:class|interface|enum|record)\s+\w")


def build_judge_view(r: dict, sb) -> dict:
    modules = measure_declared_modules(sb)
    links, file_in = count_module_links_by_rule_status(sb)
    group_of = assign_modules_to_groups(modules, links, pinned_modules(r))
    tour = build_start_here_tour(r, sb, modules, links, file_in)
    cited = collect_cited_evidence(r, tour)
    cited += collect_passport_evidence(r, cited, sb.blobs)
    code = embed_cited_snippets(cited, sb.blobs)
    add_passport_quote_snippets(code, r)
    return dict(map=build_group_map(r, sb, modules, links, group_of), tour=tour,
                code=code,
                file_module={e["file"]: sb.declared.get(e["file"]) for e in cited})


# ---------------------------------------------------------------- measure

def group_key(module: str) -> str:
    """server/exam and client/exam are the same feature: one box."""
    return module.split("/", 1)[1] if module.startswith(("server/", "client/")) else module


def measure_declared_modules(sb) -> dict:
    """declared module -> loc, files, largest file (production files only)."""
    out = defaultdict(lambda: dict(loc=0, files=0, largest=None))
    for p in sb.prod():
        d = out[sb.declared[p]]
        d["loc"] += sb.files[p].loc
        d["files"] += 1
        if d["largest"] is None or (sb.files[p].loc, p) > (sb.files[d["largest"]].loc, d["largest"]):
            d["largest"] = p
    return dict(sorted(out.items()))


def count_module_links_by_rule_status(sb) -> tuple[dict, Counter]:
    """(module a, module b) -> Counter(status -> import lines) over production cross-module imports,
    using the repo's own rules (rules.classify_edge); plus incoming cross-module import lines per file."""
    links, file_in = defaultdict(Counter), Counter()
    for (a, b), lines in sorted(sb.model.edge_lines.items()):
        if sb.roles.get(a) != "prod" or sb.roles.get(b) != "prod" or sb.declared[a] == sb.declared[b]:
            continue
        status = classify_edge(sb.rules, sb.model.files[a], sb.model.files[b])[0]
        links[(sb.declared[a], sb.declared[b])][status] += len(lines)
        file_in[b] += len(lines)
    return dict(links), file_in


def pinned_modules(r: dict) -> list[str]:
    byid = {f["id"]: f for f in r.get("findings") or []}
    return [byid[i]["module"] for i in (r.get("top") or [])[:3] if i in byid and byid[i].get("module")]


def most_depended_on(links: dict, key=lambda m: m) -> str | None:
    into = Counter()
    for (a, b), st in links.items():
        if key(a) != key(b):
            into[key(b)] += sum(st.values())
    return min(into, key=lambda m: (-into[m], m)) if into else None


# ---------------------------------------------------------------- map

def assign_modules_to_groups(modules: dict, links: dict, pinned: list[str]) -> dict:
    """declared module -> box id. Boxes: groups of the top-3 findings, the most depended-on group, then the
    largest groups by LOC; the rest folds into one "other" box."""
    loc = Counter()
    for m, d in modules.items():
        loc[group_key(m)] += d["loc"]
    by_size = sorted(loc, key=lambda g: (-loc[g], g))
    if len(by_size) <= OWN_BOXES + 1:
        return {m: group_key(m) for m in modules}
    hub = most_depended_on(links, group_key)
    own = list(dict.fromkeys([group_key(m) for m in pinned] + ([hub] if hub else []) + by_size))[:OWN_BOXES]
    return {m: group_key(m) if group_key(m) in own else OTHER for m in modules}


def build_group_map(r: dict, sb, modules: dict, links: dict, group_of: dict) -> dict:
    locked = {"server/" + m.package.rsplit(".", 1)[-1] for m in sb.rules.modules}
    return dict(groups=summarize_groups(modules, links, group_of, locked), links=summarize_group_links(r, links, group_of),
                module_group=group_of, pins=pin_top_findings(r, group_of), hub=most_depended_on_named_group(links, group_of),
                rule_source=sb.rules.source, n_module_rules=len(sb.rules.modules))


def most_depended_on_named_group(links: dict, group_of: dict) -> str | None:
    named = {(a, b): st for (a, b), st in links.items() if group_of.get(b, OTHER) != OTHER}
    return most_depended_on(named, lambda m: group_of.get(m, OTHER))


def summarize_groups(modules: dict, links: dict, group_of: dict, locked: set) -> list[dict]:
    into, out = Counter(), Counter()
    for (a, b), st in links.items():
        ga, gb = group_of.get(a, OTHER), group_of.get(b, OTHER)
        if ga != gb:
            out[ga] += sum(st.values())
            into[gb] += sum(st.values())
    groups = defaultdict(list)
    for m in modules:
        groups[group_of[m]].append(m)
    res = []
    for g, ms in groups.items():
        ms = sorted(ms, key=lambda m: (-modules[m]["loc"], m))
        res.append(dict(id=g, label="other" if g == OTHER else g,
                        loc=sum(modules[m]["loc"] for m in ms), files=sum(modules[m]["files"] for m in ms),
                        in_lines=into[g], out_lines=out[g], locked=sum(m in locked for m in ms),
                        members=[[m, modules[m]["loc"], modules[m]["files"], m in locked] for m in ms[:40]],
                        n_members=len(ms)))
    return sorted(res, key=lambda d: (d["id"] == OTHER, -d["loc"], d["id"]))


def summarize_group_links(r: dict, links: dict, group_of: dict) -> dict:
    agg = defaultdict(Counter)
    for (a, b), st in links.items():
        ga, gb = group_of.get(a, OTHER), group_of.get(b, OTHER)
        if ga != gb:
            agg[(ga, gb)].update(st)
            agg[(ga, gb)]["pairs"] += 1
    added = ((r.get("change") or {}).get("matrix") or {}).get("added") or []
    for a, b, _ in added:
        ga, gb = group_of.get(a, OTHER), group_of.get(b, OTHER)
        if (ga, gb) in agg:
            agg[(ga, gb)]["new_pairs"] += 1
    rows = [dict(a=ga, b=gb, lines=sum(st[s] for s in STATUSES), **{s: st[s] for s in STATUSES},
                 pairs=st["pairs"], new_pairs=st["new_pairs"]) for (ga, gb), st in agg.items()]
    rows.sort(key=lambda x: (-(x["violation"] > 0), OTHER in (x["a"], x["b"]), -x["lines"], x["a"], x["b"]))
    return dict(shown=rows[:MAX_LINKS], total=len(rows), breaking=sum(x["violation"] > 0 for x in rows))


def pin_top_findings(r: dict, group_of: dict) -> list[dict]:
    byid = {f["id"]: f for f in r.get("findings") or []}
    return [dict(rank=n, id=i, title=byid[i]["title"], verdict=byid[i].get("verdict"),
                 group=group_of.get(byid[i].get("module"), OTHER))
            for n, i in enumerate((r.get("top") or [])[:3], 1) if i in byid]


# ---------------------------------------------------------------- tour

def build_start_here_tour(r: dict, sb, modules: dict, links: dict, file_in: Counter) -> list[dict]:
    return [step_largest_module(sb, modules), step_most_depended_on(sb, modules, links, file_in), step_top_finding(r),
            step_locked_decision(r), step_tempting_appeal(r)]


def make_step(kind: str, title: str, text: str, evidence: dict | None, module: str | None = None) -> dict:
    return dict(kind=kind, title=title, text=text, evidence=evidence, module=module)


def locate_declaration(sb, path: str, why: str, span: int = 14) -> dict:
    """Cite the first class/interface/enum/record line of a file (line 1 if none)."""
    lines = sb.blobs.get(path, b"").decode("utf-8", "replace").splitlines()
    start = next((i for i, ln in enumerate(lines, 1) if _DECL.match(ln)), 1)
    return dict(file=path, start=start, end=max(start, min(len(lines), start + span)), why=why)


def step_largest_module(sb, modules: dict) -> dict:
    if not modules:
        return make_step("largest", "Largest module", "No production module found.", None)
    m = min(modules, key=lambda x: (-modules[x]["loc"], x))
    d = modules[m]
    return make_step("largest", f"Largest module: {m}", f"{d['files']:,} files, {d['loc']:,} lines of code. Start with its biggest file.",
                     locate_declaration(sb, d["largest"], f"largest file of {m} ({sb.files[d['largest']].loc:,} LOC)"), m)


def step_most_depended_on(sb, modules: dict, links: dict, file_in: Counter) -> dict:
    hub = most_depended_on(links)
    if hub is None:
        return make_step("hub", "Most depended-on module", "No imports between modules found.", None)
    users = sorted({a for a, b in links if b == hub})
    lines = sum(sum(st.values()) for (a, b), st in links.items() if b == hub)
    files = [p for p in sb.prod() if sb.declared[p] == hub]
    top = min(files, key=lambda p: (-file_in[p], p))
    return make_step("hub", f"Most depended-on module: {hub}",
                     f"{lines:,} import lines from {len(users)} other modules point here; read its most-imported file.",
                     locate_declaration(sb, top, f"imported by {file_in[top]:,} import lines from other modules"), hub)


def step_top_finding(r: dict) -> dict:
    byid = {f["id"]: f for f in r.get("findings") or []}
    f = byid.get((r.get("top") or [None])[0])
    if not f:
        return make_step("finding", "Top finding", "No finding survived the gates.", None)
    ev = (f.get("evidence") or [None])[0]
    return make_step("finding", f"First ranked: {f['title']}", f"{f.get('verdict')}: {f.get('principle', '')}.", ev, f.get("module"))


def step_locked_decision(r: dict) -> dict:
    guards = sorted(((r.get("decisions") or {}).get("guards_added") or []),
                    key=lambda g: (str(g["facts"].get("date") or "9999"), g["module"]))
    g = next((g for g in guards if g["facts"].get("test")), None)
    if not g:
        return make_step("decision", "Locked decision", "No module boundary was locked by a new rule between A and B.", None)
    fx = g["facts"]
    pr = f" in PR #{fx['pr']}" if fx.get("pr") else ""
    return make_step("decision", g["title"],
                     f"Locked{pr} on {fx.get('date') or 'an unknown date'}: other modules may only use "
                     f"{', '.join(fx.get('allowed') or []) or 'its declared packages'} ({fx.get('exceptions', 0)} allowed exceptions on the rule's own ignore list).",
                     dict(file=fx["test"], start=int(fx.get("line") or 1), end=int(fx.get("line") or 1) + 8, why="the rule, as a test"),
                     "server/" + g["module"].rsplit(".", 1)[-1])


def step_tempting_appeal(r: dict) -> dict:
    apps = sorted(r.get("appeals") or [], key=lambda f: (-(f.get("n_witnesses") or 0), -(f.get("dev_severity") or 0), f["id"]))
    f = next((f for f in apps if f.get("evidence")), None)
    if not f:
        return make_step("appeal", "Appeal", "No candidate was rejected.", None)
    return make_step("appeal", f"Rejected on appeal: {f['title']}", f"Why rejected: {f.get('reason', 'no reason recorded')}.",
                     f["evidence"][0], f.get("module"))


# ---------------------------------------------------------------- code snippets

def collect_cited_evidence(r: dict, tour: list[dict]) -> list[dict]:
    """Citations in the order the Judge tab shows them: tour, top-5 cards, most tempting appeals, ranked table."""
    byid = {f["id"]: f for f in r.get("findings") or []}
    top = [byid[i] for i in r.get("top") or [] if i in byid]
    apps = sorted(r.get("appeals") or [], key=lambda f: (-(f.get("n_witnesses") or 0), -(f.get("dev_severity") or 0), f["id"]))
    pool = [s["evidence"] for s in tour if s["evidence"]]
    pool += [e for f in top for e in (f.get("evidence") or [])[:6]]
    pool += [f["evidence"][0] for f in apps[:8] if f.get("evidence")]
    pool += [f["evidence"][0] for f in r.get("findings") or [] if f.get("evidence")]
    out, seen = [], set()
    for e in pool:
        k = (e["file"], int(e["start"]), int(e["end"]))
        if k not in seen:
            seen.add(k)
            out.append(e)
        if len(out) >= MAX_SNIPPETS:
            break
    return out


def embed_cited_snippets(cited: list[dict], blobs: dict) -> dict:
    """'file:start:end' -> {s: first line no, t: text, a: cited start, b: cited end}; <= SNIPPET_LINES lines each."""
    out = {}
    for e in cited:
        if e["file"] not in blobs:
            continue
        lines = blobs[e["file"]].decode("utf-8", "replace").splitlines()
        a, b = int(e["start"]), int(e["end"])
        s = max(1, a - SNIPPET_CONTEXT)
        last = min(len(lines), max(a, b) + SNIPPET_CONTEXT, s + SNIPPET_LINES - 1)
        if last >= s:
            out[f"{e['file']}:{a}:{b}"] = dict(s=s, t="\n".join(lines[s - 1:last]), a=a, b=b)
    return out


def collect_passport_evidence(r: dict, taken: list[dict], blobs: dict) -> list[dict]:
    """Passport front doors and journey hops in source files, round-robin over the passports (biggest first: every
    module's first citation before any module's second); ranges already cited are skipped; <= MAX_PASSPORT_SNIPPETS."""
    passports = sorted(list_passports(r), key=lambda p: (-int(((p.get("size") or {}).get("files")) or 0), str(p.get("module"))))
    seen = {evidence_key(e) for e in taken}
    out = []
    for e in chain.from_iterable(zip_longest(*(list_passport_citations(p) for p in passports))):
        if e is None or e["file"] not in blobs or evidence_key(e) in seen:
            continue
        seen.add(evidence_key(e))
        out.append(e)
        if len(out) >= MAX_PASSPORT_SNIPPETS:
            break
    return out


def list_passports(r: dict) -> list[dict]:
    return [p for p in (r.get("module_passports") or {}).get("items") or [] if isinstance(p, dict)]


def list_passport_citations(passport: dict) -> list[dict]:
    """One passport's clickable code: the purpose quote, its front doors, then the first hops of its change journeys."""
    packet = passport.get("packet") or {}
    quote = passport.get("quote") or {}
    out = [make_line_citation(quote.get("file"), quote.get("line"), "purpose evidence")]
    out += [make_line_citation(d.get("file"), d.get("line"), "front-door endpoint")
            for d in (packet.get("front_doors") or [])[:PASSPORT_DOORS] if isinstance(d, dict)]
    out += [make_line_citation(h.get("file"), h.get("line"), f"change-journey hop {h.get('depth')}")
            for j in packet.get("change_journeys") or [] if isinstance(j, dict)
            for g in j.get("modules") or [] if isinstance(g, dict)
            for h in (g.get("hops") or [])[:PASSPORT_HOPS] if isinstance(h, dict)]
    return [c for c in out if c is not None]


def make_line_citation(file, line, why: str) -> dict | None:
    n = parse_line(line)
    return dict(file=file, start=n, end=n, why=why) if file and n else None


def parse_line(value) -> int | None:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n >= 1 else None


def evidence_key(e: dict) -> tuple:
    return e["file"], int(e["start"]), int(e["end"])


def add_passport_quote_snippets(code: dict, r: dict) -> None:
    """Documentation blobs are not part of the source snapshot; preserve the exact quoted line for the code panel."""
    for passport in list_passports(r):
        quote = passport.get("quote") or {}
        line = parse_line(quote.get("line"))
        if quote.get("file") and line and quote.get("text"):
            code.setdefault(f"{quote['file']}:{line}:{line}", dict(s=line, t=quote["text"], a=line, b=line))


# ---------------------------------------------------------------- PR X-ray for the page (frontend/js/judge/pr_xray.js)

def slim_pr_xray_for_page(r: dict) -> dict:
    """judge.json pr_xray + call_coupling cut to what the PR X-ray panel shows (no per-method blast radius, no removed
    calls, no file lists): the page keeps the exact totals, the lists stay capped as judge/pr_xray.py wrote them."""
    out = {}
    if isinstance(r.get("pr_xray"), dict):
        out["pr_xray"] = slim_pr_xray(r["pr_xray"])
    if isinstance(r.get("call_coupling"), dict):
        out["call_coupling"] = slim_call_coupling(r["call_coupling"])
    return out


def slim_pr_xray(x: dict) -> dict:
    keep = {k: x.get(k) for k in ("status", "version", "prs", "parses", "seconds", "callers_as_of", "limits", "analyzers_summary")}
    return dict(keep, items=[slim_pr_xray_item(it) for it in x.get("items") or [] if isinstance(it, dict)])


def slim_pr_xray_item(it: dict) -> dict:
    head = {k: it.get(k) for k in ("pr", "sha", "date", "subject", "status", "analyzers")}
    if it.get("status") != "ran":
        return head
    m, c = it.get("methods") or {}, it.get("calls") or {}
    t = (it.get("blast_radius") or {}).get("total") or {}
    return dict(head, java_files=(it.get("java_files") or {}).get("total", 0),
                methods=dict(production=m.get("production") or {}, n=sum(m.get(k, 0) for k in ("changed", "added", "removed")),
                             items=[{k: e.get(k) for k in ("change", "file", "start", "key", "role")} for e in m.get("items") or []]),
                calls={**{k: c.get(k) for k in ("new", "new_cross_module", "new_cross_module_pairs", "new_module_edges",
                                                "new_module_edges_closing_cycle", "new_cross_module_breaking_team_rule")},
                       "cross_module_items": [slim_cross_module_call(e) for e in c.get("cross_module_items") or []]},
                endpoints={**{k: t.get(k) for k in ("endpoints_reached", "endpoints_reached_exact", "closest_endpoint_depth_exact",
                                                   "transitive_callers_exact")},
                           "items": [{k: e.get(k) for k in ("verb", "path", "file", "line", "exact", "depth")} for e in t.get("endpoints") or []]})


def slim_cross_module_call(e: dict) -> dict:
    sites = e.get("call_sites_at_pr_commit") or []
    return dict({k: e.get(k) for k in ("caller", "callee", "from", "to", "new_module_edge", "closes_cycle", "cycle_path",
                                       "breaks_team_rule", "sites_added")},
                site=sites[0] if sites else None, team_rule=(e.get("team_rule") or {}).get("status"))


def slim_call_coupling(cc: dict) -> dict:
    g = cc.get("graph") or {}
    keep = {k: cc.get(k) for k in ("status", "cross_module_call_sites", "module_pairs_with_calls", "mutual_pairs",
                                   "mutual_pairs_types_only", "types_only_mutual_pairs", "note")}
    return dict(keep, graph={k: g.get(k) for k in ("status", "methods", "edges", "syntax_error_files", "files_parsed", "cached", "seconds")})
