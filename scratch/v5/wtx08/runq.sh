#!/bin/bash
# ONE chain ngspice at a time; start only if available >= 60 GB; 20 GB address-space cap (coordinator rule 2026-12-07)
cd "$(dirname "$0")"
while true; do
  line=$(head -n1 queue.txt); [ -z "$line" ] && break
  av=$(free -g | awk '/^Mem/{print $7}')
  if [ "$av" -ge 60 ]; then
    sed -i 1d queue.txt; tag=$(python3 -c "import json,sys;print(json.loads(sys.argv[1])['tag'])" "$line")
    prlimit --as=$((20*1024**3)) nice -n 10 python3 w5.py "$line" > logs/$tag.log 2>&1 &
    p=$!; echo "$(date -u +%H:%M) start $tag pid $p" >> runq.log; wait $p
    echo "$(date -u +%H:%M) end $tag rc $?" >> runq.log
  else sleep 60; fi
done
echo "$(date -u +%H:%M) queue done" >> runq.log
