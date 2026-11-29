"""Step 6 "what if": for every ranked finding, the concrete fix, its measured effect, and the rank it would take after.

All of it is computed by the tool from the facts the detectors measured, never by the LLM (contrastive explanation:
Miller, AIJ 2019). One action per finding: the single fix that clears the most of its detectors (ties: the lead detector):
    controllers   brain: move the repository calls / most complex methods into the service until WMC is under the role
                  bar frozen on A; promiscuous: split by route group until every part is under the Aniche bar
    god class     extract the most complex methods until WMC < 47 (the metric delta), or cut fan-out to 5
    repositories  fat: one repository per entity; brain: query complexity under the role bar
    services      meddling: persistence API calls -> repository methods; layer leak: web types -> controller
    architecture  unstable interface: a stable interface for its co-changing dependents; crossing: split in/out;
                  hidden coupling: an explicit interface/import; rule divergence: remove the imports / declare the
                  dependency; tangle: cut the best edge; spreading module: a module-access rule
rank_after: the finding is re-ranked with the criteria it would have after the fix (ranking.position_after). A merged
card keeps its other detectors; a tangle keeps its smaller cycle; when nothing that still has >= 2 witnesses remains,
the finding leaves the ranking and rank_after is None.
"""
from __future__ import annotations

import math

from repojudge.judge import ranking
from repojudge.judge.antipatterns import CR_CO, UI_CO, largest_scc, module_graph

GOD_WMC, GOD_FAN_OUT, GOD_ATFD = 47, 5, 5
MAX_NAMES = 3


def file_name(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def type_name(fqn_or_path: str) -> str:
    """'de.x.FooService' -> 'FooService'; 'a/b/Foo.java' -> 'Foo'; 'a/foo.service.ts' -> 'foo.service'."""
    last = fqn_or_path.rsplit("/", 1)[-1]
    return last.rsplit(".", 1)[0] if last.endswith((".java", ".ts", ".tsx")) else last.rsplit(".", 1)[-1]


def listed(names: list[str], n: int = MAX_NAMES) -> str:
    head = ", ".join(names[:n])
    return head + (f" and {len(names) - n} more" if len(names) > n else "")


def methods_to_extract(sb, path: str, need: int) -> tuple[list[str], int]:
    """The fewest most-complex methods whose cyclomatic complexity sums to >= need (ties: by name)."""
    fns = sorted((sb.files[path].functions if path in sb.files else []), key=lambda fn: (-fn.ccn, fn.name, fn.start))
    picked, total = [], 0
    for fn in fns:
        if total >= need:
            break
        picked.append(fn.name.rsplit("::", 1)[-1].rsplit(".", 1)[-1] + "()")
        total += fn.ccn
    return picked, total


def target_service(sb, path: str) -> str:
    """The controller's own service (FooResource -> FooService) if it injects one, else a new one by that name."""
    c = sb.classes.get(path)
    stem = type_name(path)
    for suffix in ("Resource", "Controller"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
    if stem.endswith("Service"):
        return "a separate service class"
    own = stem + "Service"
    injected = [type_name(s) for s in (c.services if c else [])]
    return own if own in injected else f"a new {own}"


# ------------------------------------------------------------------ one builder per lead kind
# Each returns (action, effect, also_fixed): also_fixed = other detectors on the same file whose definition the same
# change satisfies (e.g. moving logic out of a brain controller can take its WMC under the god-class bar too).
NONE = frozenset()

def what_if_brain_controller(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    p, fx = f["files"][0], f["facts"]
    bar = math.floor(fx.get("bar", bars.get("controller_wmc", 0)))
    need = fx["wmc"] - bar
    svc = target_service(sb, p)
    repos = [type_name(r) for r in (sb.classes[p].repositories if p in sb.classes else [])]
    picked, moved = methods_to_extract(sb, p, need)
    what = (f"the {len(repos)} repository call site(s) ({listed(repos)}) and the logic around them" if repos
            else f"the logic of {listed(picked)}")
    after = fx["wmc"] - moved
    also = frozenset({"god_class"}) if after < GOD_WMC else NONE
    return (f"move {what} from {file_name(p)} into {svc}",
            f"WMC {fx['wmc']} -> {after} (moving {listed(picked)} = {moved} complexity points) is under the role bar "
            f"{bar} frozen on A: no longer a brain controller" + (f", and under the god-class bar {GOD_WMC}" if also else ""), also)


def what_if_promiscuous_controller(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    p, fx = f["files"][0], f["facts"]
    parts = max(2, math.ceil(fx["routes"] / 10), math.ceil(fx["services"] / 3))
    return (f"split {file_name(p)} into {parts} controllers by route group, each with <= 10 routes and <= 3 injected services",
            f"{fx['routes']} routes / {fx['services']} services -> about {math.ceil(fx['routes'] / parts)} / "
            f"{math.ceil(fx['services'] / parts)} per controller: every part is under the Aniche et al. bar (> 10 routes or > 3 services)",
            NONE)


def what_if_god_class(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    p, fx = f["files"][0], f["facts"]
    need, other_exit = fx["wmc"] - (GOD_WMC - 1), god_class_other_exit(fx)
    also = frozenset({"brain_controller"}) if GOD_WMC - 1 <= bars.get("controller_wmc", 0) else NONE
    if need > GOD_WMC - 1:   # one extraction would create a second god class: split into parts under the bar
        parts = math.ceil(fx["wmc"] / (GOD_WMC - 1))
        return (f"split {file_name(p)} ({fx['methods']} methods, WMC {fx['wmc']}) into {parts} classes along its method groups",
                f"WMC about {math.ceil(fx['wmc'] / parts)} per class (< {GOD_WMC}, Lanza-Marinescu bar): no longer a god class"
                + other_exit, also)
    picked, moved = methods_to_extract(sb, p, need)
    return (f"split {file_name(p)}: extract {listed(picked)} ({len(picked)} method(s), {moved} complexity points) into a new class",
            f"WMC {fx['wmc']} -> {fx['wmc'] - moved} (< {GOD_WMC}, Lanza-Marinescu bar): no longer a god class" + other_exit, also)


def god_class_other_exit(fx: dict) -> str:
    """The second way out of the rule that flagged it: ATFD (exact Lanza-Marinescu, precise mode) or fan-out
    (approximation); named only when it is close (<= 3 steps)."""
    if fx.get("atfd") is not None:
        cut = fx["atfd"] - GOD_ATFD
        return f"; the other exit is ATFD {fx['atfd']} -> {GOD_ATFD} ({cut} fewer foreign attributes used)" if cut <= 3 else ""
    cut = fx["fan_out"] - GOD_FAN_OUT
    return f"; the other exit is fan-out {fx['fan_out']} -> {GOD_FAN_OUT} ({cut} fewer dependencies)" if cut <= 3 else ""


def what_if_fat_repository(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    p, fx = f["files"][0], f["facts"]
    ents = [type_name(e) for e in fx.get("entity_types", [])]
    return (f"split {file_name(p)} into {fx['entities']} repositories, one per entity ({listed(ents)})",
            f"entities per repository {fx['entities']} -> 1 (Aniche et al. bar: > 1): no longer a fat repository", NONE)


def what_if_brain_repository(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    p, fx = f["files"][0], f["facts"]
    bar = math.floor(fx.get("bar", bars.get("repository_query", 0)))
    return (f"move query logic out of the @Query strings of {file_name(p)} (into a service or smaller queries)",
            f"@Query complexity {fx['query_complexity']} -> <= {bar} (role bar frozen on A, {fx['query_complexity'] - bar} SQL "
            "tokens less): no longer a brain repository", NONE)


def what_if_meddling_service(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    p, lines = f["files"][0], f["facts"].get("lines", [])
    return (f"replace the {len(lines)} direct persistence API import(s) of {file_name(p)} (line(s) {listed([str(x) for x in lines], 5)}) "
            "with repository methods",
            "the service reaches the database only through repositories: no longer a meddling service", NONE)


def what_if_layer_leak(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    p, lines = f["files"][0], f["facts"].get("lines", [])
    return (f"return domain / DTO types from {file_name(p)} and move its {len(lines)} HTTP/web import(s) "
            f"(line(s) {listed([str(x) for x in lines], 5)}) into the controller",
            "the service layer holds no web types (Spring layering: web > service > repository)", NONE)


def what_if_unstable_interface(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    p, fx = f["files"][0], f["facts"]
    ex = [file_name(x) for x in fx.get("examples", [])]
    return (f"put a stable interface in front of {file_name(p)} and point its {fx['co_changing_dependents']} co-changing "
            f"dependents ({listed(ex)}) at it",
            f"co-changing dependents {fx['co_changing_dependents']} -> 0 (bar {UI_CO}): no longer an unstable interface; "
            f"its {fx['fan_in']} dependents no longer recompile and retest with every change to it; the crossing (if any) goes too",
            frozenset({"crossing"}))


def what_if_crossing(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    p, fx = f["files"][0], f["facts"]
    return (f"split {file_name(p)} into an inbound API for its {fx['fan_in']} dependents and an outbound part for its "
            f"{fx['fan_out']} dependencies",
            f"change stops crossing it both ways (co-changes in {fx['co_in']} / out {fx['co_out']} -> one side < {CR_CO}): "
            "no longer a crossing", NONE)


def what_if_modularity_violation(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    a, b = f["files"][:2]
    ma, mb = f["facts"].get("modules", ["?", "?"])
    return (f"make the coupling explicit: add an interface or an import between {file_name(a)} ({ma}) and {file_name(b)} ({mb}), "
            "or move the shared logic into one module",
            f"the {f['facts']['co_changes']} co-changes get a visible dependency: no longer hidden coupling", NONE)


def what_if_rule_divergence(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    fx = f["facts"]
    rule = str(fx.get("rule") or "")
    if rule.startswith(("undeclared-dependency", "transitive-only")):
        return (f"declare {fx['target_module']} in {fx.get('manifest') or 'the build manifest'} of {fx['from_unit']}, or remove "
                f"the {fx['import_lines']} import(s) in its {fx['importers']} file(s)",
                f"rule clean: {fx['from_unit']} declares every module it imports (0 divergences {fx['from_unit']} -> {fx['target_module']})", NONE)
    if rule.startswith("leaves-package"):
        return (f"import {fx['target_module']} by its package name instead of the {fx['import_lines']} relative path(s)",
                f"rule clean: no import of {fx['from_unit']} leaves its package", NONE)
    targets = [file_name(t) for t in fx.get("targets", [])]
    tm = type_name(fx.get("target_module", "?"))
    return (f"remove the {fx.get('import_lines', len(targets))} import(s) of {tm} internals ({listed(targets)}) from "
            f"{file_name(f['files'][0])}, or reach them through {tm}'s api package",
            f"rule clean: {file_name(f['files'][0])} no longer breaks the module rule of {tm}", NONE)


def what_if_package_cycle(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    cf = f.get("counterfactual") or {}
    if not cf.get("cut"):
        n = len(f["facts"].get("modules", []))
        return ("no single edge cut shrinks this tangle: plan a staged decoupling", f"the {n}-module tangle stays until then", NONE)
    return (f"cut the dependency {cf['cut'][0]} -> {cf['cut'][1]} ({cf['lines']} import line(s))",
            f"the tangle shrinks from {cf['largest']} to {cf['largest'] - cf['frees']} modules", NONE)


def what_if_spreading_module(f: dict, sb, bars: dict) -> tuple[str, str, frozenset]:
    fx = f["facts"]
    m = f["module"].split("/", 1)[-1]
    return (f"add a module-access rule for {m} (like the {len(sb.rules.modules)} guarded modules) and route its "
            f"{fx['consumers_b']} consumer modules through {m}'s api package",
            f"its growth is governed: {len(fx.get('counted_new', []))} new consumer module(s) are checked by a team rule", NONE)


WHAT_IF = dict(brain_controller=what_if_brain_controller, promiscuous_controller=what_if_promiscuous_controller,
               god_class=what_if_god_class, fat_repository=what_if_fat_repository, brain_repository=what_if_brain_repository,
               meddling_service=what_if_meddling_service, layer_leak=what_if_layer_leak,
               unstable_interface=what_if_unstable_interface, crossing=what_if_crossing,
               modularity_violation=what_if_modularity_violation, rule_divergence=what_if_rule_divergence,
               package_cycle=what_if_package_cycle, spreading_module=what_if_spreading_module)


# ------------------------------------------------------------------ the finding after the fix, and its new rank

def choose_fix(card: dict, sb, bars: dict) -> tuple[dict, str, str, frozenset]:
    """(part, action, effect, also_fixed) of the single fix that clears the most detectors on the card; ties go to
    the card's lead detector (parts are lead first)."""
    parts = card.get("_parts") or [card]
    kinds = {x["kind"] for x in parts}
    best = None
    for part in parts:
        if part["kind"] not in WHAT_IF:
            continue
        action, effect, also = WHAT_IF[part["kind"]](dict(part, counterfactual=card.get("counterfactual") or part.get("counterfactual")),
                                                     sb, bars)
        cleared = 1 + len((also - {part["kind"]}) & kinds)
        if best is None or cleared > best[0]:
            best = (cleared, part, action, effect, also)
    return best[1:] if best else (None, "", "", NONE)


def build_card_after_fix(card: dict, sb, merge, also_fixed: frozenset = NONE, fixed_part: dict | None = None) -> dict | None:
    """The finding as it would be after fixing fixed_part (default: the lead detector) and the detectors in
    also_fixed; None when nothing rankable remains."""
    if card["kind"] == "package_cycle":
        return build_tangle_after_cut(card, sb)
    parts = card.get("_parts") or []
    fixed_id = (fixed_part or (parts[0] if parts else card))["id"]
    rest = [x for x in parts if x["id"] != fixed_id and x["kind"] not in also_fixed]
    if not rest:
        return None
    after = merge([dict(x) for x in rest])[0]
    return after if after["n_witnesses"] >= 2 else None


def build_tangle_after_cut(card: dict, sb) -> dict | None:
    cut = (card.get("counterfactual") or {}).get("cut")
    if not cut:
        return None
    g = module_graph(sb)
    if g.has_edge(*cut):
        g.remove_edge(*cut)
    left = largest_scc(g)
    return dict(card, facts=dict(card["facts"], modules=left)) if len(left) >= 2 else None


def rank_after_fix(card: dict, rk: dict, sb, counters, months: float, merge, also_fixed: frozenset = NONE,
                   fixed_part: dict | None = None) -> tuple[int | None, dict | None]:
    after = build_card_after_fix(card, sb, merge, also_fixed, fixed_part)
    if after is None:
        return None, None
    crit = ranking.criteria(after, sb, *counters, months)
    return ranking.position_after(card["id"], crit, rk), after


def describe_rank_change(card: dict, after: dict | None, rank_after: int | None) -> str:
    pos = card.get("position")
    if rank_after is None:
        return f"it leaves the ranking (#{pos} -> out)"
    if card["kind"] == "package_cycle":
        return f"the smaller tangle moves from #{pos} to #{rank_after}"
    left = ", ".join(after.get("detectors") or [after["kind"]])
    if rank_after == pos:
        return f"the card keeps {left} and stays #{pos}: its witnesses, change cost and blast radius do not change"
    return f"the card keeps {left} and moves from #{pos} to #{rank_after}"


def build_what_if(card: dict, rk: dict, sb, bars: dict, counters, months: float, merge) -> dict | None:
    part, action, effect, also = choose_fix(card, sb, bars)
    if part is None:
        return None
    rank_after, after = rank_after_fix(card, rk, sb, counters, months, merge, also, part)
    return dict(action=action, effect=f"{effect}; {describe_rank_change(card, after, rank_after)}",
                rank_after=rank_after, computed_by="tool")


def attach_what_ifs(survivors: list[dict], rk: dict, sb, hist, bars: dict, merge) -> int:
    """Sets finding['what_if'] on every ranked finding that has a builder; returns how many got one."""
    counters, months = ranking.history_counters(hist), hist.months()
    n = 0
    for f in survivors:
        w = build_what_if(f, rk, sb, bars, counters, months, merge)
        if w:
            f["what_if"] = w
            n += 1
    return n
