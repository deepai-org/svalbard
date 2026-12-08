#!/bin/bash
# runq.sh <queue> : read-back LVS (rb_lvs2.py) per line, docker --memory 12g each; 2 lanes
Q=$1; D=$(dirname $(readlink -f $0)); RB=/home/ubuntu/svalbard-v6a-audit/scratch/evidence-audit/rb_lvs2.py
IMG=sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305
lane() { while read n g t r c; do python3 $RB $n $g $t $r $c --work $D/lvs --image $IMG --timeout 3600 >> $D/lvs/summary.jsonl 2>>$D/lvs/err.log; done; }
mkdir -p $D/lvs
awk 'NR%2==1' $Q | lane & awk 'NR%2==0' $Q | lane & wait
