"""Fix first = the judge's top N (DEC-003 order; N = `judge --top`, default 5), written into the single-commit
results the report reads (D2).

Each top card becomes one entry of the results `findings` list (results.json): same id, title and kind as the card,
and the card's evidence in the card's order, so evidence[0] is the card's file:line. The entry is marked
`fix_first` = its place in the judge top (1..N); report/render.fix_first() returns the marked entries in that order,
and results.json fix_first.n records N (the payload's `fix_n`).

Where the cards go: right after the analysis top 10. results.json findings[:10] stays the analysis top 10 (the
`robust` check and the LLM top-10 rule compare exactly these), and the HTML embeds cited code in list order until a
size budget is full, so cards placed early always keep their code. Adds entries and fields only: the judge ranking
and its hash are unchanged.

May import: core, llm, analysis, integrations (judge rules, docs/ARCHITECTURE.md).
"""
from __future__ import annotations

ANALYSIS_HEAD = 10     # results.json findings[:10] = the analysis top 10 (robust + LLM top-10 compare these)
CONTROLLER_KINDS = ("promiscuous_controller", "brain_controller")
SOURCE = "judge"


def add_judge_top_to_results(res: dict, judge: dict, module_of: dict[str, str]) -> dict:
    """Insert one results entry per judge top card (judge order) after the analysis top 10, record the mapping in
    res['fix_first'] and the counts in res['metrics']['findings_count']. Re-running on the same res replaces the
    cards instead of adding them twice. Returns res['fix_first']."""
    analysis = [f for f in res["findings"] if f.get("source") != SOURCE]
    cards, unmapped = build_card_entries(judge, module_of, {f["id"] for f in analysis})
    at = min(ANALYSIS_HEAD, len(analysis))
    res["findings"] = analysis[:at] + cards + analysis[at:]
    n = top_size(judge)
    res["fix_first"] = dict(source=f"judge top {n} (DEC-003 order)", n=n, judge_hash=judge.get("hash"),
                            ids=[c["id"] for c in cards], positions=[at + k + 1 for k in range(len(cards))],
                            unmapped=unmapped)
    res["metrics"]["findings_count"] = count_findings(len(analysis), len(cards), judge)
    if judge.get("llm_enabled"):  # the LLM judgments shown are the cards' (the analysis LLM did not run here)
        res["metrics"]["llm_status"] = judgment_statuses(cards)
        res["metrics"]["llm_model"] = (judge.get("llm_usage") or {}).get("model") or ""
    return res["fix_first"]


def top_size(judge: dict) -> int:
    """N of the judge top: judge.json top_n (`judge --top`), else the size of its top (judge.json before top_n)."""
    n = judge.get("top_n")
    return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else len(judge.get("top") or [])


def judgment_statuses(cards: list[dict]) -> dict[str, int]:
    """status -> count over the cards' LLM judgments (ok / abstained); cards without one are not counted."""
    out: dict[str, int] = {}
    for c in cards:
        st = ((c["judge"].get("judgment") or {}).get("status"))
        if st:
            out[st] = out.get(st, 0) + 1
    return dict(sorted(out.items()))


def build_card_entries(judge: dict, module_of: dict[str, str], taken: set[str]) -> tuple[list[dict], list[str]]:
    """Results entries for the judge top cards, in judge order; ids of cards without a verified citation (they
    cannot be shown at a file:line, so they are left out and listed)."""
    byid = {f["id"]: f for f in judge.get("findings") or []}
    top = list(judge.get("top") or [])
    cards, unmapped = [], []
    for k, jid in enumerate(top, 1):
        card = byid.get(jid)
        if not card or not card.get("evidence"):
            unmapped.append(jid)
            continue
        cards.append(results_entry_for_card(card, k, len(top), module_of, taken))
    return cards, unmapped


def results_entry_for_card(card: dict, k: int, n: int, module_of: dict[str, str], taken: set[str]) -> dict:
    """One results entry for judge top card #k of n. score/severity are None: the judge ranks weight-free."""
    evidence = [dict(file=e["file"], start=int(e["start"]), end=int(e["end"]), why=e.get("why") or "")
                for e in card["evidence"]]
    files = [e["file"] for e in evidence] + list(card.get("files") or [])
    rk = card.get("rank") or {}
    return dict(
        id=card["id"] if card["id"] not in taken else f"{SOURCE}:{card['id']}",
        kind=card["kind"], title=card["title"], source=SOURCE, fix_first=k, role="prod",
        evidence=evidence, facts=card.get("facts") or {},
        modules=list(dict.fromkeys(module_of[p] for p in files if p in module_of)),
        primary_file=evidence[0]["file"], primary_module=module_of.get(evidence[0]["file"]),
        score=None, severity=None, rank_reason=rank_sentence(card, k, n),
        judge=dict(id=card["id"], top=k, of=n, position=card.get("position"), verdict=card.get("verdict"),
                   n_witnesses=card.get("n_witnesses"),
                   witnesses=[w for w in ("team", "science", "history") if (card.get("witnesses") or {}).get(w)],
                   tier=rk.get("tier"), p_top5=rk.get("p_top5"), p_first=rk.get("p_first"),
                   rank_interval=[rk.get("lo"), rk.get("hi")], module=card.get("module"),
                   detectors=card.get("detectors") or [card["kind"]], effort=effort_basis(card),
                   judgment=card.get("judgment"), what_if=card.get("what_if")))


def rank_sentence(card: dict, k: int, n: int) -> str:
    """Why this card is Fix first #k, in the judge's own terms (no weights, no score)."""
    rk = card.get("rank") or {}
    p = rk.get("p_top5")
    parts = [f"Fix first #{k} of {n} from the judge (DEC-003 order, weight-free)"]
    if rk.get("tier") is not None:
        parts.append(f"Pareto tier {rk['tier']}")
    if p is not None:
        parts.append(f"in the top 5 in {round(100 * p)} of 100 criterion weightings (SMAA)")
    if rk.get("lo") is not None and rk.get("hi") is not None:
        parts.append(f"rank interval {rk['lo']}–{rk['hi']} over history resamples")
    parts.append(f"{card.get('n_witnesses')}/3 witnesses, verdict {card.get('verdict')}")
    return "; ".join(parts)


def effort_basis(card: dict) -> dict:
    """Size fact behind the S/M/L effort (report/render.effort_of maps it): the judge's effort criterion (DEC-003
    neg_effort: files to touch), or for controllers the injected services + repositories, read from every
    controller detector of the card (a merged card nests its facts per detector)."""
    if card["kind"] in CONTROLLER_KINDS:
        facts = card.get("facts") or {}
        parts = [facts[d] for d in CONTROLLER_KINDS if isinstance(facts.get(d), dict)] or [facts]
        n = max(p.get("services") or 0 for p in parts) + max(p.get("repositories") or 0 for p in parts)
        return dict(n=max(1, n), basis="injected services and repositories")
    neg = ((card.get("rank") or {}).get("criteria") or {}).get("neg_effort")
    n = -neg if isinstance(neg, (int, float)) else len(card.get("files") or []) or 1
    return dict(n=int(n), basis="files to touch")


def count_findings(n_analysis: int, n_cards: int, judge: dict) -> dict:
    """The one findings count for the UI (`findings` = entries of results.json) and what it is made of; the judge's
    funnel numbers are stages of the A/B judge, not a second findings count."""
    fu = judge.get("funnel") or {}
    return dict(findings=n_analysis + n_cards, from_analysis=n_analysis, from_judge_top=n_cards,
                judge_funnel=dict(candidates=fu.get("candidates"), survived=fu.get("survived"),
                                  rejected=fu.get("suppressed")))
