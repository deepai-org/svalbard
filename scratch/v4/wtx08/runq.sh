#!/bin/bash
# start queued rows when one of the 5 running rows finishes (cap 5)
cd /home/ubuntu/svalbard-v4s/scratch/v4/wtx08
while [ -s queue.txt ]; do
  n=0; for p in $(awk '{print $2}' pids.txt); do kill -0 $p 2>/dev/null && n=$((n+1)); done
  if [ $n -lt 5 ]; then j=$(head -1 queue.txt); sed -i 1d queue.txt; t=$(python3 -c "import json,sys;print(json.loads(sys.argv[1])['tag'])" "$j")
    nohup python3 wtx08.py "$j" > logs/$t.log 2>&1 & echo "$t $!" >> pids.txt; fi
  sleep 30; done
