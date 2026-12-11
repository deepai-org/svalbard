set -euo pipefail
cd "$(dirname "$0")"
r=/home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a
p=/tmp/v9b-release-integration/projects/programmable_transceiver_platform
img=svalbard/librelane-gf180-guarded:2026.11
for kind in native narrow intermediate; do
 mkdir -p "$kind/route"
 cp "../replay/$kind/probe.def" "$kind/route/routed.def"
 for f in place.json nets.json lef;do ln -s "$r/$f" "$kind/$f";done
 python3 "$p/integration/assembly/route_rc_gate.py" "$kind" wired --full-precision --json "$kind/sheet.json" > "$kind/sheet.log" || test -s "$kind/sheet.json"
 for corner in max min;do
  sed "s/foreach c {max min}/foreach c {$corner}/" "$p/verification/bootpath/rcx.tcl" > "$kind/$corner.tcl"
  rc=0
  docker run --rm --network none --cpus 1 --memory 6g --memory-swap 6g --user "$(id -u):$(id -g)" -e HOME=/tmp -e OMP_NUM_THREADS=1 -e RCX_DEF=/o/route/routed.def -v "$r:/run:ro" -v "$p/integration/assembly:/asm:ro" -v "$PWD/$kind:/o" --entrypoint bash "$img" -c "export PATH=/foss/tools/bin:/foss/tools/klayout:\$PATH; exec openroad -exit /o/$corner.tcl" > "$kind/$corner.log" 2>&1 || rc=$?
  echo "$rc" > "$kind/$corner.exit"
 done
done
