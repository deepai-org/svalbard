#!/bin/bash
set -eu
status_dir=$1
rcx_dir=$2
tx_dir=$(cd "$(dirname "$0")" && pwd)
trap 'echo "$?" > "$status_dir/driven-lo.exit"' EXIT
while ! test -s "$status_dir/extraction.exit"; do sleep 15; done
test "$(cat "$status_dir/extraction.exit")" = 0
mkdir -p "$rcx_dir/driven-lo"
cd "$rcx_dir/driven-lo"
python3 "$tx_dir/driven_lo.py" ../carrier/tx-0.1.sp "$tx_dir/../../v8/rf-chain/decks/tx_stage1.sp" bench.sp
ngspice -b bench.sp > bench.log 2>&1
python3 "$tx_dir/driven_lo_metrics.py" driven-lo.dat > metrics.json
sha256sum bench.sp driven-lo.dat metrics.json ../top_max.spef ../tx-route-loads.json > results.sha256
