#!/bin/bash
# K6 wrapper (tool image, 1 cpu):  k6_run.sh <rf|wired> <chip gds> [chip_smoke-summary.json] [out dir]
# Precheck tree: PC (default <main checkout>/scratch/integration/signoff-run/pc182 = precheck 1.8.2).
set -u
K=$(cd "$(dirname "$0")" && pwd); P=$(cd "$K/.." && cd .. && pwd)
DATA=$(git -C "$K" worktree list --porcelain | head -1 | sed 's/^worktree //')
PC=${PC:-$DATA/scratch/integration/signoff-run/pc182}
CHIP=$1; G=$(realpath "$2"); SM=${3:-}; OUT=$(realpath -m "${4:-$PWD}"); mkdir -p "$OUT"
SMA=""; MS=""; [ -n "$SM" ] && { SM=$(realpath "$SM"); MS="-v $SM:/in/smoke.json:ro"; SMA="--smoke /in/smoke.json"; }
exec docker run --rm --name "k6-$CHIP-$$" --network none --cpus 1 --memory 24g --user "$(id -u):$(id -g)" -e HOME=/tmp -e K6_TMP=/out \
  -v "$K":/k:ro -v "$P":/p:ro -v "$PC":/pc:ro -v "$G":/in/chip.gds:ro $MS -v "$OUT":/out \
  --entrypoint /bin/bash svalbard/librelane-gf180-guarded:2026.11 -c \
  "export PATH=/foss/tools/bin:/foss/tools/klayout:\$PATH; python3 /k/k6_shuttle.py --chip $CHIP --gds /in/chip.gds --pc /pc \
   --macro-dir /p/integration/macro --regmap /p/spec/register-map.json $SMA --out /out/k6-$CHIP.json"
