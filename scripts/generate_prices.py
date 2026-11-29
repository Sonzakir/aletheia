"""Generate repojudge's CHECK24 price table from the challenge markdown export."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+|—)\s*\|$")


def parse_prices(source: Path) -> dict[str, dict]:
    prices = {}
    for line in source.read_text().splitlines():
        match = ROW.match(line)
        if not match or match.group(1) == "model":
            continue
        model, providers, input_price, output_price = match.groups()
        prices[model] = {
            "providers": [provider.strip() for provider in providers.split(",")],
            "input": float(input_price),
            "output": None if output_price == "—" else float(output_price),
        }
    return dict(sorted(prices.items()))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prices = parse_prices(args.source)
    if len(prices) != 157:
        raise SystemExit(f"expected 157 models, parsed {len(prices)}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(prices, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
