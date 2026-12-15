#!/bin/bash
# K8 wells/latch-up (run_k8.py) on wired v11 + seeded negative controls. v9 six-a scanned 21992 MOS; v11 pt_pll_ring adds 4 (pt_vfloor).
set -uo pipefail
cd /home/ubuntu/svalbard-coord/scratch/v11/k-wired/k8
k=/home/ubuntu/svalbard-coord/projects/programmable_transceiver_platform/integration/killers/run_k8.py
r=/home/ubuntu/svalbard-coord/scratch/integration/v11-wired-vf; rc=0
for s in none spice_wrong_bulk gds_drop_ntap; do
 x=0; python3 $k wired $r --seed $s --out wired-$s.json > wired-$s.log 2>&1 || x=$?
 if [ $s = none ]; then [ $x = 0 ] && echo "K8 real PASS" || { echo "K8 real FAIL rc=$x"; rc=1; }; else [ $x = 1 ] && echo "K8 NEG $s DETECTED" || { echo "K8 NEG $s MISSED rc=$x"; rc=1; }; fi
 jq -c '{pass_, counts, n:(.p0_findings|length)}' wired-$s.json
done; exit $rc
