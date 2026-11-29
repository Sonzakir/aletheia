#!/bin/zsh
# Durable continuation for orchestrator v2 (launchd: ~/Library/LaunchAgents/com.soner.hackatum-resume.plist).
# Fires Sat 28 Nov 12:15 .. Sun 29 Nov 09:15 every 30 min (5-hour quota windows can run out any time; 03:40 reset). Starts ONE headless Claude run only if:
#   no STOP file, no headless run alive, before the hard stop time, and ACTIVITY (touched by the orchestrator
#   at every checkpoint) is older than 50 min. ACTIVITY = real progress, not process liveness (v1 bug).
# Dry run: DRY_RUN=1 zsh resume.sh  (logs the decision, starts nothing)
set -u
O=/Users/fazlisonerkiraz/Vaults/HackaTUM-wt/orch/orchestration
export PATH=/Users/fazlisonerkiraz/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
mkdir -p $O/logs
log() { echo "$(date '+%F %T') $*" >> $O/logs/resume.log; }
STALE_AFTER=${STALE_AFTER:-3000}
HARD_STOP=202611291000   # YYYYMMDDhhmm, Devpost deadline
[ "$(date +%Y%m%d%H%M)" -ge $HARD_STOP ] && { log "past hard stop, skip"; exit 0; }
[ -f $O/STOP ] && { log "STOP file present, skip"; exit 0; }
if [ -f $O/resume.pid ] && kill -0 "$(cat $O/resume.pid)" 2>/dev/null; then log "headless run alive (pid $(cat $O/resume.pid)), skip"; exit 0; fi
if [ -f $O/ACTIVITY ]; then
  age=$(( $(date +%s) - $(stat -f %m $O/ACTIVITY) ))
  if [ $age -lt $STALE_AFTER ]; then log "activity fresh (${age}s), skip"; exit 0; fi
  log "activity stale (${age}s)"
fi
# Any session still making progress (files changed in worktrees or vault notes in the window)? Then don't start a duplicate.
ref=/tmp/hackatum-resume-ref.$$; touch -t "$(date -v-$((STALE_AFTER/60))M +%Y%m%d%H%M.%S)" $ref
recent=$(find /Users/fazlisonerkiraz/Vaults/HackaTUM-wt /Users/fazlisonerkiraz/Vaults/HackaTUM/06-Agents /Users/fazlisonerkiraz/Vaults/HackaTUM/00-Hub \
  -newer $ref -type f -not -path '*/.git/*' -not -path '*/logs/*' -not -path '*/node_modules/*' -not -path '*/.venv/*' -not -name ACTIVITY -print -quit 2>/dev/null)
rm -f $ref
[ -n "$recent" ] && { log "other progress in window ($recent), skip"; exit 0; }
if [ "${DRY_RUN:-0}" = 1 ]; then log "DRY_RUN: would start headless resume now"; exit 0; fi
log "starting headless resume"
echo $$ > $O/resume.pid
touch $O/ACTIVITY
cd /Users/fazlisonerkiraz/Vaults/HackaTUM
caffeinate -i claude -p "$(cat $O/RESUME_PROMPT.md)" --permission-mode auto --model opus \
  --add-dir /Users/fazlisonerkiraz/Vaults/HackaTUM-wt --add-dir /Users/fazlisonerkiraz/hackatum-repos \
  --add-dir /Users/fazlisonerkiraz/Vaults/HackaTUM-counterproof \
  --output-format text > $O/logs/headless-$(date +%Y%m%d-%H%M).log 2>&1
rc=$?
log "headless run ended rc=$rc"
rm -f $O/resume.pid
