#!/bin/zsh
# warm re-render, LLM off (LLM cache + kept run.json measurements): analyze, then judge re-render (judge.json kept)
# usage: scripts/rerender.sh <repo> <checkout>   e.g. scripts/rerender.sh artemis /private/tmp/ra/Artemis
set -e
cd "${0:A:h}/.."
unset CHECK24_LLM_API_KEY LLM_API_KEY ANTHROPIC_API_KEY REPOJUDGE_LLM_URL REPOJUDGE_LLM_KEY
t0=$(date +%s)
uv run repojudge analyze "$2" --out "out/$1" --llm-top 10 > "out/$1/render.log" 2>&1
t1=$(date +%s)
uv run python scripts/rerender_judge.py "out/$1" "$2" > "out/$1/judge_rerender.log" 2>&1
echo "rendered $1: analyze $((t1-t0))s, judge re-render $(($(date +%s)-t1))s"
