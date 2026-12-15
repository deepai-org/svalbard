#!/bin/bash
# K1 (full-chip connectivity) + K9 (structural polarity) on wired v11, with seeded negative controls.
set -uo pipefail
R=/home/ubuntu/svalbard-coord/scratch/integration/v11-wired-vf
repo=/home/ubuntu/svalbard-coord
tools=$repo/projects/programmable_transceiver_platform/integration/killers
smoke=/home/ubuntu/svalbard-coord/scratch/publish-v11/pt_wired/v11/chip_smoke-summary.json
out=/home/ubuntu/svalbard-coord/scratch/v11/k-wired/binding; mkdir -p $out
hash=$(sha256sum $R/chip/pt_chip_top.gds | cut -d' ' -f1); fail=0
for seed in none disconnect_c_pin unbind_provider_pad non_bond_single_pin; do
 args=(); [ $seed = none ] && args+=(--dump-conn $out/connectivity.json)
 rc=0; python3 $tools/run_k1.py wired $R --repo $repo/projects/programmable_transceiver_platform --threads 1 --seed-defect $seed --out $out/k1-$seed.json "${args[@]}" > $out/k1-$seed.log 2>&1 || rc=$?
 jq -e --arg sha $hash '.gds_sha256==$sha' $out/k1-$seed.json >/dev/null || { echo "K1 $seed sha mismatch"; fail=1; }
 if [ $seed = none ]; then [ $rc = 0 ] || { echo "K1 real FAIL rc=$rc"; fail=1; }; else [ $rc = 1 ] && echo "K1 NEG $seed DETECTED" || { echo "K1 NEG $seed MISSED rc=$rc"; fail=1; }; fi
done
for seed in none flip_output_oe swap_diff_pn bad_por_bypass_pull island_en_tied_vdd; do
 rc=0; python3 $tools/run_k9.py wired $out/connectivity.json --chip-smoke $smoke --seed $seed --out $out/k9-$seed.json > $out/k9-$seed.log 2>&1 || rc=$?
 if [ $seed = none ]; then [ $rc = 0 ] && echo "K9 real PASS" || { echo "K9 real FAIL rc=$rc"; fail=1; }; else [ $rc = 1 ] && echo "K9 NEG $seed DETECTED" || { echo "K9 NEG $seed MISSED rc=$rc"; fail=1; }; fi
done
echo "binding exit $fail"; exit $fail
