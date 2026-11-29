#!/bin/zsh
# Machine-wide cap on parallel judge runs (all sessions). Usage: /tmp/hackatum-judge-slot.sh <command...>
# Waits for one of 3 slots (mkdir locks in /tmp/hackatum-judge-slots), runs the command, frees the slot.
D=/tmp/hackatum-judge-slots; mkdir -p $D
while true; do for i in 1 2 3; do if mkdir $D/slot$i 2>/dev/null; then echo $$ > $D/slot$i/pid; trap "rm -rf $D/slot$i" EXIT INT TERM; "$@"; exit $?; fi
  [ -f $D/slot$i/pid ] && ! kill -0 "$(cat $D/slot$i/pid)" 2>/dev/null && rm -rf $D/slot$i; done; sleep 10; done
