#!/bin/zsh
# usage: run_codex.sh <feature>   (worktree ~/Vaults/HackaTUM-wt/<feature>, brief orchestration/briefs/<feature>.md)
# Runs Codex inside its workspace-write sandbox (writes: its worktree, the uv cache, tmp; network on for uv/gh).
O=/Users/fazlisonerkiraz/Vaults/HackaTUM-counterproof/orchestration
f=$1; W=~/Vaults/HackaTUM-wt/$f
cat $O/briefs/_common.md $O/briefs/$f.md | /Users/fazlisonerkiraz/.local/bin/codex exec -C $W -s workspace-write \
  -c sandbox_workspace_write.network_access=true --add-dir /Users/fazlisonerkiraz/.cache/uv \
  -o $O/logs/codex-$f.last.md - > $O/logs/codex-$f.log 2>&1
echo "codex $f exit=$? $(date '+%H:%M')"
