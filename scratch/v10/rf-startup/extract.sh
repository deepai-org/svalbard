#!/bin/bash
set -euo pipefail
out=$(realpath "$1")
repo=$(git rev-parse --show-toplevel)
tool=$repo/scratch/reviews/rc_audit/rcx.py
analog=$repo/projects/programmable_transceiver_platform/analog
export SV_ANALOG_IMAGE=sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
for block in pll_vreg2 cdr prescale_hf clockmux; do
 case "$block" in
 pll_vreg2) ref=$analog/pll_vreg/generated/pt_pll_vreg2_r3_rf.ext.spice;;
 cdr) ref=$analog/wired_rx/generated/cdr.ext.spice;;
 prescale_hf) ref=$analog/timing/generated/prescale.ext.spice;;
 clockmux) ref=$repo/scratch/timing/handoff/clockmux.ext.spice;;
 esac
 top=$(jq -er ".cells.$block.cell" filled.json)
 gds=$repo/$(jq -er ".cells.$block.gds" filled.json)
 test "$(sha256sum "$gds" | cut -d' ' -f1)" = "$(jq -er ".cells.$block.sha" filled.json)"
 test "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -gt 62914560
 test "$(df -B1 "$out"|awk 'NR==2 {print $4}')" -gt 32212254720
 test ! -e "$out/$block"
 sha256sum "$tool" "$ref" "$gds" >"$out/$block.sha256"
 nice -n 15 prlimit --as=2147483648 python3 "$tool" "$gds" "$top" "$out/$block" --ref "$ref" --recipe diag >"$out/$block.log" 2>&1
 sha256sum --quiet -c "$out/$block.sha256"
 sha256sum "$out/$block/$top.rc.spice"
done
