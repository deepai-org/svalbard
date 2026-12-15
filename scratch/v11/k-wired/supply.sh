#!/bin/bash
# K2 supply continuity/shorts/islands + hook IR on wired v11, with seeded break/short/onecut controls.
set -uo pipefail
k=/home/ubuntu/svalbard-coord/projects/programmable_transceiver_platform/integration/killers
R=/home/ubuntu/svalbard-coord/scratch/integration/v11-wired-vf
out=/home/ubuntu/svalbard-coord/scratch/v11/k-wired/supply; mkdir -p $out
K2_CPUS=1 bash $k/k2_run.sh wired $R $out all > $out/supply.log 2>&1; a=$?
K2_CPUS=1 bash $k/k2_run.sh wired $R $out irall > $out/ir.log 2>&1; b=$?
grep -hE 'K2(IR)? wired|NEG' $out/supply.log $out/ir.log
echo "supply exit $a ir exit $b"; [ $a = 0 ] && [ $b = 0 ]
