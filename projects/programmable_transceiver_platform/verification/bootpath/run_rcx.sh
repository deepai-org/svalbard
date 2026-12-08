#!/bin/bash
# Run OpenRCX on <asm_run>/route/routed.def -> <out_dir>/top_{max,min}.spef.
# Tries the unmodified routed.def first; if OpenRCX crashes (makeCcap SIGSEGV on HOOKMC* Metal1 +
# zero-extension supply-hook stubs, as on v5rel-wired VSS__HK242), automatically falls back to a
# sanitized copy stripping ONLY offending VDD__/VSS__ supply-hook geometry (signal/bootpath nets
# untouched) and records rcx_sanitized.json.
# Usage: run_rcx.sh <rf|wired> <asm_run> <out_dir>
set -u
CHIP=${1:?rf|wired}; RUN=$(realpath "${2:?asm_run}"); OUT=$(realpath -m "${3:?out_dir}")
BP=$(cd "$(dirname "$0")" && pwd)
ASM=$(cd "$BP/../../integration/assembly" && pwd)
IMG=${ASM_IMAGE:-svalbard/librelane-gf180-guarded:2026.11}
mkdir -p "$OUT"
rm -f "$OUT/top_max.spef" "$OUT/top_min.spef" "$OUT/rcx_sanitized.json" "$OUT/routed_rcx_sanitized.def"

run_or() {
  local def_in="$1" log_out="$2"
  docker run --rm --network none --cpus 2 --memory "${RCX_MEM:-16g}" --user "$(id -u):$(id -g)" \
    -e HOME=/tmp -e OMP_NUM_THREADS=1 -e RCX_DEF="$def_in" \
    -v "$RUN:/run:ro" -v "$ASM:/asm:ro" -v "$BP:/bp:ro" -v "$OUT:/o" \
    --entrypoint /bin/bash "$IMG" -c \
    'export PATH=/foss/tools/bin:/foss/tools/klayout:$PATH; exec openroad -exit /bp/rcx.tcl' > "$log_out" 2>&1
}

run_or "/run/route/routed.def" "$OUT/rcx.log"
RC=$?
if [ "$RC" -eq 0 ] && [ -s "$OUT/top_max.spef" ] && [ -s "$OUT/top_min.spef" ]; then
  echo "run_rcx $CHIP: PASS (native routed.def, 0 nets sanitized)"
  exit 0
fi

echo "run_rcx $CHIP: native OpenRCX failed (rc=$RC); retrying with supply-hook-only sanitizer..."
python3 "$BP/sanitize_rcx_def.py" "$RUN/route/routed.def" "$OUT/routed_rcx_sanitized.def" --json "$OUT/rcx_sanitized.json" || exit 1
run_or "/o/routed_rcx_sanitized.def" "$OUT/rcx_sanitized.log"
RC2=$?
if [ "$RC2" -eq 0 ] && [ -s "$OUT/top_max.spef" ] && [ -s "$OUT/top_min.spef" ]; then
  echo "run_rcx $CHIP: PASS (sanitized supply-hook copy; see $OUT/rcx_sanitized.json)"
  exit 0
fi
echo "run_rcx $CHIP: FAIL (native rc=$RC, sanitized rc=$RC2)"
tail -20 "$OUT/rcx_sanitized.log"
exit 1
