#!/bin/bash
set -eu
run_dir=$(realpath "$1")
src=$(cd "$(dirname "$0")/../../../.." && pwd)
cd "$run_dir"
out=filled-stream-check
mkdir -p "$out"
sha256sum fill/analog_filled.gds route/routed.def fixed_names.json pads.json > "$out/inputs.sha256"
docker run --rm --network none --cpus 1 --memory 12g --user "$(id -u):$(id -g)" \
    -v "$src":/src:ro -v "$run_dir":/run:ro -v "$run_dir/$out":/out \
    --entrypoint /bin/bash svalbard/librelane-gf180-guarded:2026.11 -c '
    set -eu
    cd /src/scratch/v9/rf-placement
    python3 placed_lo.py /run/fill/analog_filled.gds /run/pads.json > /out/lo01.json
    python3 strap_paths.py /run /run/fill/analog_filled.gds --extract-dir /out > /out/paths.json
    mapfile -t names < <(python3 -c "import json; print(*json.load(open(\"/run/fixed_names.json\")), sep=chr(10))")
    test "${#names[@]}" -gt 0
    python3 stream_widths.py /run/fill/analog_filled.gds /run/route/routed.def "${names[@]}" > /out/widths.json'
for net in RF_TX_N RF_TX_P VREG_CDR VREG_TX; do
    python3 "$src/scratch/v9/rf-placement/strap_resistance.py" "$out/$net.json" --pitch 0.5 > "$out/$net-resistance.json"
done
python3 "$src/scratch/v9/rf-placement/check_streamed_straps.py" "$out" > "$out/strap-comparison.json"
sha256sum -c "$out/inputs.sha256"
