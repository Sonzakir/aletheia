"""Pattern-tier recall on the hand-labelled Artemis claims (docs/reports/said-vs-did-gold-artemis.json).

usage: uv run python scripts/said_vs_did_recall.py <out folder of a judge run> [--bodies all_bodies.json]
PR text comes from the run's frozen pr_texts.json; PRs not in it are read from --bodies (raw GraphQL rows) if given.
A gold claim is found when a pattern claim of the same PR quotes the same sentence and has the same kind, the same
target module and (when the gold names one) the same source module; breaks_cycle compares the unordered pair.
Every quote must be verbatim (a substring of the PR text).
"""
import json
import sys
from pathlib import Path

from repojudge.integrations.github_graphql import build_row
from repojudge.judge.intent_patterns import extract_pattern_claims

GOLD = Path(__file__).resolve().parents[1] / "docs/reports/said-vs-did-gold-artemis.json"


def load_texts(out: Path, bodies: Path | None) -> dict[int, dict]:
    rows = {int(k): v for k, v in json.loads((out / "pr_texts.json").read_text())["prs"].items() if v}
    if bodies:
        for k, v in json.loads(bodies.read_text()).items():
            rows.setdefault(int(k), build_row(v))
    return rows


def matches(gold: dict, claim: dict) -> bool:
    """Same sentence (the gold snippet inside the quote, or the other way round), same kind, same modules."""
    quote, sentence = claim["quote"].lower(), gold["sentence"].lower()
    if claim["kind"] != gold["kind"] or not (sentence in quote or quote in sentence):
        return False
    if gold["kind"] == "breaks_cycle":
        return {claim["from"], claim["to"]} == {gold["from"], gold["to"]}
    return claim["to"] == gold["to"] and (gold["from"] is None or claim["from"] == gold["from"])


def main(argv: list[str]) -> None:
    out = Path(argv[0])
    bodies = Path(argv[argv.index("--bodies") + 1]) if "--bodies" in argv else None
    modules = json.loads((out / "judge.json").read_text())["said_vs_did"]["module_names"]
    texts, gold = load_texts(out, bodies), json.loads(GOLD.read_text())["claims"]
    found = verbatim_bad = 0
    for g in gold:
        row = texts.get(g["pr"])
        text = (row["title"] + "\n" + row["intent_text"]) if row else ""
        claims = extract_pattern_claims(text, modules)
        verbatim_bad += sum(c["quote"] not in text for c in claims)
        hit = next((c for c in claims if matches(g, c)), None)
        found += hit is not None
        print(f"{'FOUND ' if hit else 'missed'} #{g['pr']} {g['kind']} {g['from']} -> {g['to']}"
              + ("" if row else "  (no PR text)") + (f"  | {hit['quote'][:90]}" if hit else ""))
    print(f"pattern tier: {found}/{len(gold)} hand-labelled claims found; non-verbatim quotes: {verbatim_bad}")


if __name__ == "__main__":
    main(sys.argv[1:])
