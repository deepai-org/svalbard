#!/bin/bash
# K3 pad ring vs board (+NEG oxide) and K6 shuttle format (filled + unfilled) on wired v11.
set -uo pipefail
R=/home/ubuntu/svalbard-coord/scratch/integration/v11-wired-vf
B=/home/ubuntu/svalbard-coord/scratch/publish-v11/pt_wired/v11
k=/home/ubuntu/svalbard-coord/projects/programmable_transceiver_platform/integration/killers
out=/home/ubuntu/svalbard-coord/scratch/v11/k-wired/pads; mkdir -p $out
export PC=/home/ubuntu/svalbard/scratch/integration/signoff-run/pc183
rc=0
bash $k/k6_run.sh wired $B/pt_chip_top.gds $B/chip_smoke-summary.json $out/k6-filled > $out/k6-filled.log 2>&1 || rc=1
bash $k/k6_run.sh wired $R/chip/pt_chip_top.gds $B/chip_smoke-summary.json $out/k6-unfilled > $out/k6-unfilled.log 2>&1 || rc=1
if env NEG_OXIDE=1 bash $k/k3_padext.sh $R/chip/pt_chip_top.gds $out/k3-extract > $out/k3-extract.log 2>&1; then
 bash $k/k3_run.sh wired $R/chip/pt_chip_top.gds $B/pt_chip_top.gds $out/k3-extract $R/signoff/chip_smoke/extract --neg --out $out/k3.json > $out/k3.log 2>&1 || rc=1
else rc=1; fi
echo "pads exit $rc"; exit $rc
