#!/bin/bash
# Full-die dummy fill with the shuttle PDK's fill scripts (792ef67: COMP, Poly2, Metal1-5), with a keep-out set.
#   run_fill.sh <kset: none|must|rf|analog|allblocks> [threads=2] [input gds rel. to run dir = chip/pt_chip_top.gds]
# Release set: analog for both chips (INT-40); pt_rf also gets the Metal1/Metal2 dense refill below (M1.4/M2.4).
# Output <run>/fill/<kset>_filled.gds, <kset>_fill.log (runtime, peak memory). One heavy job per call.
# With keep-out set analog: strip_fill.py then removes every dummy overlapping a protected box (<kset>_ko.json) and the
# INT-40 post-fill assertion (keepouts_check.py --fill-assert) must count 0 dummy polygons in them, else exit 1.
. "$(dirname "$0")/../env.sh"
K=$1; THR=${2:-2}; IN=${3:-chip/pt_chip_top.gds}
[ "$THR" -le 4 ] || { echo "threads > 4 not allowed"; exit 2; }
mkdir -p "$RUN/fill"
SRC=$IN
if [ "$K" != none ]; then
  python3 "$SO/fill/keepouts_check.py" --run "$RUN" || exit 1
  "$SO/kl.sh" fill/keepout.py -rd inp=$IN -rd out=fill/${K}_ko.gds -rd kset=$K || exit 1
  SRC=fill/${K}_ko.gds
fi
# pt_rf on set analog: Metal1/Metal2 dummies ignore DM.4-DM.7 (unchecked) so M1.4/M2.4 reach 30 % (INT-40; fill_wrap.rb)
# and are refilled 3/2/1 um dense (metal_dense, excluding Pad 37/0)
IA=; MG=; [ "$K" = analog ] && [ "$CHIP" = rf ] && { IA=1,2; MG=1,2; }
T0=$(date +%s)
docker run --rm --network none --cpus "$THR" --memory 40g --user "$(id -u):$(id -g)" -e HOME=/tmp -e OMP_NUM_THREADS=1 \
  -v "$RUN":/run -v "$SO":/so:ro -v "$PDK_LIVE/scripts":/pdkscripts:ro --entrypoint /bin/bash "$KL_IMAGE" -c \
  "export PATH=\$PATH:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout; cd /tmp; /usr/bin/time -v klayout -b -zz -r /so/fill/fill_wrap.rb -rd input=/run/$SRC -rd output=/run/fill/${K}_filled.gds -rd thr=$THR -rd ignore_active=$IA -rd metal_dense=$MG -rd pdkscripts=/pdkscripts" > "$RUN/fill/${K}_fill.log" 2>&1
RC=$?; T1=$(date +%s)
echo "exit=$RC seconds=$((T1-T0)) threads=$THR input=$SRC ignore_active=$IA metal_dense=$MG" >> "$RUN/fill/${K}_fill.log"
[ "$K" != none ] && rm -f "$RUN/fill/${K}_ko.gds"
grep -E "Maximum resident|exit=" "$RUN/fill/${K}_fill.log"; ls -la "$RUN/fill/${K}_filled.gds"
[ "$RC" = 0 ] || exit 1
if [ "$K" = analog ]; then
  "$SO/kl.sh" fill/strip_fill.py -rd inp=fill/${K}_filled.gds -rd boxes=fill/${K}_ko.json -rd out=fill/${K}_stripped.gds \
    && python3 "$SO/fill/keepouts_check.py" --fill-assert "$RUN/fill/${K}_stripped.assert.json" || exit 1
  mv "$RUN/fill/${K}_stripped.gds" "$RUN/fill/${K}_filled.gds"
fi
