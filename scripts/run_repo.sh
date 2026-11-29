#!/bin/zsh
# Full pipeline for one repo: cold analyze (LLM top 10) -> drift -> robust (2 procs + HEAD~20) -> warm re-render with drift.
# usage: scripts/run_repo.sh <name> <repo path>
set -e
cd "${0:A:h}/.."
[ -f .env ] && source .env
name=$1; repo=$2; out=out/$name
rm -rf "$out"; mkdir -p "$out"
uv run repojudge analyze "$repo" --out "$out" --llm-top 10 > "$out/analyze.log" 2>&1
uv run repojudge drift "$repo" --out "$out" > "$out/drift.log" 2>&1
uv run repojudge robust "$repo" --against HEAD~20 --out "$out" > "$out/robust.log" 2>&1
uv run repojudge analyze "$repo" --out "$out" --llm-top 10 > "$out/render.log" 2>&1
echo "DONE $name"; cat "$out/run.json"
