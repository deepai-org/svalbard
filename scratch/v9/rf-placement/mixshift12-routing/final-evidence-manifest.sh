#!/bin/bash
set -eu
run_dir=$(realpath "$1")
rcx_dir=$(realpath "$2")
scripts=$(cd "$(dirname "$0")/.." && pwd)
cd "$run_dir"
bash "$scripts/mixshift12-routing/filled-widths.sh" "$run_dir"
python3 "$scripts/check_streamed_straps.py" final-stream-check > final-stream-check/strap-comparison.json
jq -e --slurpfile fixed fixed_names.json '
  .passed and all(.metrics_v8_candidate | to_entries[] |
    select(.key as $k | $fixed[0] | index($k)); .value.m1_um[1] == 0)
' strict.json > /dev/null
filled_sha=$(sha256sum fill/analog_filled.gds | cut -d' ' -f1)
jq -e --arg sha "$filled_sha" '.gds_sha256 == $sha and .lo01_geometry_pass == true' \
    filled-stream-check/lo01.json > /dev/null
sha256sum -c filled-drc-input.sha256
sha256sum -c filled-terminal-inputs.sha256
sha256sum -c final-stream-check/inputs.sha256
sha256sum -c filled-stream-check/inputs.sha256
sha256sum -c "$rcx_dir/bootpath/input.sha256"
sha256sum -c "$rcx_dir/packet/packet-inputs.sha256"
sha256sum -c "$rcx_dir/packet/results.sha256"
(cd "$rcx_dir/driven-lo" && sha256sum -c results.sha256)
files=(fixed_names.json final-stream-check/inputs.sha256 filled-stream-check/inputs.sha256
       chip/pt_chip_top.gds fill/analog_filled.gds route/routed.def strict.json
       routed-frozen.json final-pins-audit.json filled-pins-audit.json
       final-lo-extraction.json fill/ribbon-check.json fill/tx-model-provenance.json
       filled-stream-check/lo01.json filled-stream-check/strap-comparison.json filled-stream-check/widths.json
       final-stream-check/strap-comparison.json final-stream-check/widths.json "$rcx_dir"/top_{min,max}.spef
       "$rcx_dir/packet/packet-inputs.sha256" "$rcx_dir/packet/results.sha256"
       "$rcx_dir/tx-route-loads.json" "$rcx_dir/rx/metrics.json" "$rcx_dir/packet/"*.json
       "$rcx_dir/driven-lo/metrics.json" "$rcx_dir/rx-loads.json")
if test -e filled-lo-extraction.json; then files+=(filled-lo-extraction.json); fi
if test -e "$rcx_dir/rx-baseband-loads.json"; then
    files+=("$rcx_dir/rx-baseband-loads.json" "$rcx_dir/rx-baseband.spice" "$rcx_dir/rx-baseband-coupled.spice")
fi
if test -e layout-smoke/rx-path.json; then
    sha256sum -c layout-smoke/rx-path-inputs.sha256
    files+=(layout-smoke/rx-path.json layout-smoke/rx-path-inputs.sha256)
fi
for file in "${files[@]}"; do test -s "$file"; done
sha256sum "${files[@]}" > final-evidence.sha256.tmp
mv final-evidence.sha256.tmp final-evidence.sha256
