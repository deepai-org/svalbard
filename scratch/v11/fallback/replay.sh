#!/usr/bin/env bash
# Replay recorded electrical diagnostics. Electrical failures are retained as evidence.
set -euo pipefail
root=$(realpath "${1:?provide the scratch/release root}")
cd "$(dirname "$0")"/../rf
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
python3 -B path_check.py --rtl
python3 -B pilot_check.py
for n in 4 16; do
    python3 -B spi_tx.py "$n" | cmp - "evidence/tx-select/tx$n.json"
done
python3 -B supply_check.py --rtl --release "$root"
python3 -B spi_obs.py | cmp - evidence/spi-obs.json
for case in nodes-ff nodes-ss keeper-ff; do
    python3 -B node_check.py "evidence/$case"
done
python3 -B bias_start.py
python3 -B obs_compare.py
for case in obs14 replay14-n0 replay14-n2 replay8-n2; do
    python3 -B observe_check.py "evidence/$case"
done
for case in txplay16 long16; do
    python3 -B tx_check.py "evidence/$case"
done
python3 -B r5_check.py long16
python3 -B ../peer/wired_clock.py
python3 -B ../peer/tx_replay.py
python3 -B ../peer/wired_match.py --case=v9-long
python3 -B ../peer/wired_match.py --case=v6
python3 -B ../peer/wired_match.py --case=v9-swap-short
python3 -B ../fallback/test_v11.py "$root"
