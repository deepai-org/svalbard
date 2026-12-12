#!/bin/bash
# Replay stage substitutions against one checked extraction, with the filter and packet inputs pinned.
set -euo pipefail
tool=$(dirname "$(realpath "$0")")
cd "$(realpath "$1")"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
files=(boundary-inputs.sha256 candidate-filters/{inputs,results}.sha256 trap-sweep/routed-command/{inputs,results}.sha256 trap-sweep/packet/results.sha256)
sha256sum --quiet -c "${files[@]}"
out=trap-sweep/stages
mkdir "$out"
sha256sum "${files[@]}" power-boundary.jsonl tx-route-loads.json "$tool"/{stage_boundary.py,replay_boundary.sh} "$tool"/../../v8/rf-chain/{tx_metrics.py,dac/released-dac-{i,q}.json} "$tool"/../../../projects/programmable_transceiver_platform/analog/rf_tx/tx_modulation.py > "$out/inputs.sha256"
for code in 0 1 2 3; do
    python3 "$tool/stage_boundary.py" "$code" --rcx "$PWD" > "$out/code-$code.tmp"
    jq -e 'length==7 and .physical.inside_table and .fixed_command_linear.inside_table and ((.physical.pout_dBm+10)|fabs)<1e-5' "$out/code-$code.tmp" >/dev/null
    mv "$out/code-$code.tmp" "$out/code-$code.json"
done
sha256sum --quiet -c "$out/inputs.sha256" "${files[@]}"
sha256sum "$out"/{inputs.sha256,code-{0,1,2,3}.json} > "$out/results.sha256"
