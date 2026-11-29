#!/bin/zsh
# Durable continuation (launchd: ~/Library/LaunchAgents/com.soner.hackatum-resume.plist).
# Starts a headless Claude session only if: no STOP file, no headless run alive, and the interactive
# session's HEARTBEAT is older than 15 min (it is touched every 4 min while that session's process lives).
set -u
O=/Users/fazlisonerkiraz/Vaults/HackaTUM-counterproof/orchestration
export PATH=/Users/fazlisonerkiraz/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
mkdir -p $O/logs
log() { echo "$(date '+%F %T') $*" >> $O/logs/resume.log; }
[ -f $O/STOP ] && { log "STOP file present, skip"; exit 0; }
if [ -f $O/resume.pid ] && kill -0 "$(cat $O/resume.pid)" 2>/dev/null; then log "headless run alive (pid $(cat $O/resume.pid)), skip"; exit 0; fi
if [ -f $O/HEARTBEAT ]; then
  age=$(( $(date +%s) - $(stat -f %m $O/HEARTBEAT) ))
  if [ $age -lt 900 ]; then log "heartbeat fresh (${age}s), skip"; exit 0; fi
fi
log "heartbeat stale -> starting headless resume"
echo $$ > $O/resume.pid
cd /Users/fazlisonerkiraz/Vaults/HackaTUM
( while kill -0 $$ 2>/dev/null; do touch $O/HEARTBEAT; sleep 240; done ) &
caffeinate -i claude -p "$(cat $O/RESUME_PROMPT.md)" --permission-mode auto --model opus \
  --add-dir /Users/fazlisonerkiraz/Vaults/HackaTUM-counterproof --add-dir /Users/fazlisonerkiraz/hackatum-repos \
  --output-format text > $O/logs/headless-$(date +%Y%m%d-%H%M).log 2>&1
log "headless run ended rc=$?"
rm -f $O/resume.pid
