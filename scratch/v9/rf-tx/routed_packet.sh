#!/bin/bash
set -eu
status_dir=$1
rcx_dir=$2
tx_dir=$(cd "$(dirname "$0")" && pwd)
trap 'echo "$?" > "$status_dir/packet.exit"' EXIT
while ! test -s "$status_dir/extraction.exit"; do sleep 15; done
test "$(cat "$status_dir/extraction.exit")" = 0
cd "$rcx_dir/carrier"
mkdir -p signed-settled
for arm in in qp qn; do
    ngspice -b "$arm.sp" > "$arm.log" 2>&1
done
while ! test -s "$status_dir/carrier-sweep.exit"; do sleep 15; done
test "$(cat "$status_dir/carrier-sweep.exit")" = 0
packet_dir="$rcx_dir/packet"
python3 "$tx_dir/packet_inputs.py" "$rcx_dir/carrier-sweep/probes" signed-settled "$packet_dir"
input_manifest="$packet_dir/packet-inputs.sha256"
sha256sum "$tx_dir/baseline-replay.json" "$tx_dir"/../../v8/rf-chain/dac/released-dac-{i,q}.json > "$input_manifest"
# Hash the exact two-column transients consumed by the packet evaluator.
sha256sum "$packet_dir"/tx-{0,0.03,0.1,0.2,0.4,0.7,0.9,1.0,1.2,1.5,1.8}.dat \
    "$packet_dir"/{in,qp,qn}.dat >> "$input_manifest"
for filters in "$tx_dir"/filter-codes/measured/{v9b-filter-codes,v9b-filter-code2}; do
    sha256sum "$filters/summary.json" "$filters"/*/bbfilter_{i,q}.dat >> "$input_manifest"
    python3 "$tx_dir/filter_packets.py" "$filters" --carrier "$packet_dir" --output "$packet_dir/$(basename "$filters").json"
done
sha256sum --check --status "$input_manifest"
sha256sum "$rcx_dir"/{top_max.spef,tx-route-loads.json} "$packet_dir"/*.json > "$packet_dir/results.sha256"
