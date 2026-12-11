#!/bin/bash
# Evaluate the same carrier table and DACs with v9 DAC-to-filter and filter-to-mixer routing.
set -euo pipefail
tools=$(cd "$(dirname "$0")" && pwd)
ref=$tools/../../v8/rf-chain
rcx=$(realpath "$1")
cd "$rcx"
filters=$rcx/candidate-filters
packet=$rcx/trap-sweep/packet
out=$rcx/trap-sweep/routed-command
mkdir "$out"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for manifest in "$filters"/{inputs,results}.sha256 "$packet"/{packet-inputs,results}.sha256;do
 sha256sum --quiet -c "$manifest"
done
sha256sum "$tools"/{routed_filters.sh,filter_packets.py,filter_codes.py} "$ref/tx_metrics.py" "$filters"/{inputs,results}.sha256 "$packet"/{packet-inputs,results}.sha256 "$packet"/*.dat "$filters"/v9b-filter-*/*/{*.sp,*.dat} "$ref"/dac/released-dac-{i,q}.json top_max.spef tx-route-loads.json > "$out/inputs.sha256"
for group in "$filters"/v9b-filter-{codes,code2};do
 for code in $(jq -r 'keys[]' "$group/summary.json");do
  python3 "$ref/tx_metrics.py" "$packet" "$ref/dac/released-dac-i.json" "$ref/dac/released-dac-q.json" --calibrate-iq --filters "$group/$code" --levels 0 .03 .1 .2 .4 .7 .9 1.0 1.2 1.5 1.8 --rms .50 >"$out/code-$code.json"
  jq -e '.cases| length==1 and .[0].input_rms_V==0.5 and (.[0].meets_joint_MCS7_screen|type=="boolean")' "$out/code-$code.json"
 done
 python3 "$tools/filter_packets.py" "$group" --carrier "$packet" --output "$out/$(basename "$group").json"
done
sha256sum --quiet -c "$out/inputs.sha256"
sha256sum "$out/inputs.sha256" "$out"/code-{0,1,2,3,7,15}.json "$out"/v9b-filter-{codes,code2}.json > "$out/results.sha256"
