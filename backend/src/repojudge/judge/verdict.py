"""Build an honest before/after verdict from comparable measured signals.

How the verdict is built (deterministic, no LLM):
- Signals are ranked by a fixed priority of kinds, never by % change across unlike units:
    rules     import lines breaking module rules (added after A, or existing) and declared build dependencies
    tangle    size of the largest module cycle
    debt      self-admitted debt comments per 1,000 lines of production code
    locality  modules touched per commit: direction and wording come from commands/judge.py locality_change (Samet):
              a direction only when the Welch 95% interval of the mean difference excludes 0, no comparison below 30
              commits per side; the 5% materiality bar below still applies
  Within one kind the larger % change comes first; a change from 0 to N counts as the largest.
- Values are rounded for display first (counts exact, other values to 3 significant figures). The % change and the
  5% materiality bar are computed from the displayed values, so the numbers in one fact always agree.
- A change from 0 to N is a real change: it has no %, the fact says "rose 0 → N (none before)".
- Rating: "better" or "worse" when all kept signals agree, "mixed" when they disagree, "no material change" when no
  signal moved by 5% or more.
- The month in the sentence comes from the requested --a spec (e.g. 2025-03-01 -> March 2025), not from the commit
  it resolved to.
"""
from __future__ import annotations

import math
import re
from datetime import date


MIN_RELATIVE_CHANGE = 0.05
MAX_FACTS = 3
KIND_PRIORITY = ("rules", "tangle", "debt", "locality")
NO_MATERIAL_CHANGE = "no material change"
DATE_SPEC = re.compile(r"^(\d{4})-(\d{2})(?:-(\d{2}))?")


def build_verdict(repo: str, a_spec: str | None, a_date: str, bars: dict, decisions: dict) -> dict:
    """Return the rating, one plain sentence and up to three material facts, strongest first."""
    since = month_label(a_spec, a_date)
    strongest = sort_signals_by_priority(collect_material_signals(bars, decisions))[:MAX_FACTS]
    rating = rate_signals(strongest)
    return dict(rating=rating, sentence=build_sentence(display_name(repo), rating, since),
                facts=[signal["text"] for signal in strongest])


def collect_material_signals(bars: dict, decisions: dict) -> list[dict]:
    rules = decisions.get("rules_on_a") or {}
    tangle = bars.get("tangle_share") or {}
    signals = [build_added_rules_signal(rules), build_existing_rules_signal(rules), build_manifest_signal(rules),
               build_change_signal("tangle", "tangle", "Largest service-level tangle", tangle.get("size_a"),
                                   tangle.get("size_b"), unit="modules"),
               build_debt_density_signal(bars.get("self_admitted_debt") or {}),
               build_locality_signal(bars.get("change_locality") or {})]
    return [signal for signal in signals if signal]


def sort_signals_by_priority(signals: list[dict]) -> list[dict]:
    return sorted(signals, key=lambda s: (KIND_PRIORITY.index(s["kind"]), -signal_strength(s), s["key"]))


def signal_strength(signal: dict) -> float:
    return math.inf if signal["change"] is None else abs(signal["change"])


def rate_signals(signals: list[dict]) -> str:
    directions = {signal["direction"] for signal in signals}
    if not directions:
        return NO_MATERIAL_CHANGE
    return directions.pop() if len(directions) == 1 else "mixed"


def build_sentence(name: str, rating: str, since: str) -> str:
    if rating == NO_MATERIAL_CHANGE:
        return f"{name}: no measured change of {MIN_RELATIVE_CHANGE:.0%} or more since {since}."
    return f"{name} is {rating} since {since}."


def display_name(repo: str) -> str:
    return repo if repo.lower() == "n8n" else repo.capitalize()


# ---------------------------------------------------------------- one builder per signal

def build_added_rules_signal(rules: dict) -> dict | None:
    """Only the rows of rules added after A: their import lines at A (today's rule applied to A) and at B."""
    rows = [row for row in rules.get("rows") or [] if row.get("added_after_a")]
    n = len(rows)
    subject = f"{n} module rule{'s were' if n != 1 else ' was'} added; import lines breaking {'them' if n != 1 else 'it'}"
    return build_rule_rows_signal("rules_added", subject, rows)


def build_existing_rules_signal(rules: dict) -> dict | None:
    """Rules that already existed at A: did the team clean them up (or let them regress)?"""
    rows = [row for row in rules.get("rows") or [] if not row.get("added_after_a")]
    n = len(rows)
    subject = f"Import lines breaking the {n} existing module rule{'s' if n != 1 else ''}"
    return build_rule_rows_signal("rules_existing", subject, rows)


def build_rule_rows_signal(key: str, subject: str, rows: list[dict]) -> dict | None:
    if not rows:
        return None
    before = sum(int(row.get("violations_a") or 0) for row in rows)
    after = sum(int(row.get("violations_b") or 0) for row in rows)
    frozen = sum(int(row.get("frozen_b") or 0) for row in rows)
    return build_change_signal("rules", key, subject, before, after, suffix=frozen_lines_clause(frozen))


def frozen_lines_clause(frozen: int) -> str:
    """Frozen = import lines on the rule's own ignore list at B (judge/rules_on_a.py counts lines, not classes)."""
    if not frozen:
        return ""
    return f"; {format_number(frozen)} frozen import line{'s remain' if frozen != 1 else ' remains'}"


def build_manifest_signal(rules: dict) -> dict | None:
    manifest = rules.get("manifest") or {}
    subject = f"Import lines that break declared {manifest.get('kind', 'build')} dependencies"
    return build_change_signal("rules", "manifest", subject, manifest.get("lines_a"), manifest.get("lines_b"))


def build_debt_density_signal(debt: dict) -> dict | None:
    loc_a, loc_b = debt.get("loc_a"), debt.get("loc_b")
    if not loc_a or not loc_b:
        return None
    before, after = 1000 * (debt.get("a") or 0) / loc_a, 1000 * (debt.get("b") or 0) / loc_b
    return build_change_signal("debt", "debt_density", "Self-admitted debt density", before, after,
                               unit="comments per kLOC")


def build_locality_signal(locality: dict) -> dict | None:
    """Uses the locality statistics stored in judge.json (change = more | fewer | same | unknown, clause = its wording);
    'same' and 'unknown' name no direction, so they give no fact."""
    change, clause = locality.get("change"), locality.get("clause")
    before, after = (locality.get("before_a") or {}).get("mean"), (locality.get("a_to_b") or {}).get("mean")
    if change not in ("more", "fewer") or not clause or before is None or after is None or not is_material(before, after):
        return None
    return dict(kind="locality", key="locality", change=relative_change(before, after),
                direction="worse" if change == "more" else "better",
                text=f"{clause[:1].upper()}{clause[1:]} (95% interval excludes 0).")


def build_change_signal(kind: str, key: str, subject: str, before: float | int | None, after: float | int | None,
                        unit: str = "", suffix: str = "") -> dict | None:
    """All four kinds are better when lower. Returns None when the displayed change is under 5% (or a value is missing)."""
    if before is None or after is None:
        return None
    shown_before, shown_after = round_for_display(before), round_for_display(after)
    if not is_material(shown_before, shown_after):
        return None
    change = relative_change(shown_before, shown_after)
    unit_text = f" {unit}" if unit else ""
    text = (f"{subject} {trend_word(shown_after, shown_before)} {format_number(shown_before)} → "
            f"{format_number(shown_after)}{unit_text} ({format_change(change)}){suffix}.")
    return dict(kind=kind, key=key, change=change, direction="better" if shown_after < shown_before else "worse", text=text)


# ---------------------------------------------------------------- numbers

def round_for_display(value: float | int) -> float | int:
    """Counts stay exact; other values keep 3 significant figures (the integer part is never rounded)."""
    if isinstance(value, int) or float(value).is_integer():
        return int(value)
    return round(float(value), decimals_for_display(float(value)))


def decimals_for_display(value: float) -> int:
    return max(0, 2 - math.floor(math.log10(abs(value))))


def is_material(before: float | int, after: float | int) -> bool:
    if before == 0:
        return after != 0
    return abs(relative_change(before, after)) >= MIN_RELATIVE_CHANGE


def relative_change(before: float | int, after: float | int) -> float | None:
    """None for a change from 0: there is no percentage of nothing."""
    return None if before == 0 else (after - before) / before


def trend_word(after: float, before: float) -> str:
    return "fell" if after < before else "rose"


def format_number(value: float | int) -> str:
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:,.{decimals_for_display(value)}f}"


def format_change(change: float | None) -> str:
    if change is None:
        return "none before"
    return f"{'+' if change > 0 else '−'}{abs(change):.1%}"


# ---------------------------------------------------------------- month label

def month_label(a_spec: str | None, a_date: str) -> str:
    """'2025-03-01' -> 'March 2025'. A spec that is not a date (a SHA, a tag) falls back to the month of A's commit."""
    parsed = parse_month(a_spec or "") or parse_month(a_date or "")
    return parsed.strftime("%B %Y") if parsed else str(a_spec or a_date)


def parse_month(spec: str) -> date | None:
    match = DATE_SPEC.match(spec.strip())
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), 1)
    except ValueError:
        return None
