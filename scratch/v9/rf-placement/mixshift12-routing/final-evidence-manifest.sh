#!/bin/bash
set -eu
run_dir=$(realpath "$1")
rcx_dir=$(realpath "$2")
cd "$run_dir"
sha256sum -c filled-drc-input.sha256
sha256sum -c filled-terminal-inputs.sha256
sha256sum -c final-stream-check/inputs.sha256
sha256sum -c "$rcx_dir/bootpath/input.sha256"
sha256sum -c "$rcx_dir/packet/results.sha256"
(cd "$rcx_dir/driven-lo" && sha256sum -c results.sha256)
files=(chip/pt_chip_top.gds fill/analog_filled.gds route/routed.def strict.json
       routed-frozen.json final-pins-audit.json filled-pins-audit.json
       final-lo-extraction.json fill/ribbon-check.json fill/tx-model-provenance.json
       final-stream-check/widths.json "$rcx_dir"/top_{min,max}.spef
       "$rcx_dir/tx-route-loads.json" "$rcx_dir/rx/metrics.json" "$rcx_dir/packet/"*.json
       "$rcx_dir/driven-lo/metrics.json" "$rcx_dir/rx-loads.json")
for file in "${files[@]}"; do test -s "$file"; done
sha256sum "${files[@]}" > final-evidence.sha256.tmp
mv final-evidence.sha256.tmp final-evidence.sha256
