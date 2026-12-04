#!/bin/bash
# K3 runner: k3_run.sh <rf|wired> <unfilled chip GDS> <filled chip GDS|-> <ext dir> [layout dir|-] [--neg] [--out json]
# Runs k3_padring.py in the project tool image (KLayout python), 1 cpu, paths mounted read-only at the same location.
# The COB board file is scratch/cob/repo/run-1/1x1-cob/1x1-mezzanine.kicad_pcb of the main checkout (sha pinned in
# spec/package-channel-<chip>.json); K3_KICAD overrides.
set -u
H=$(cd "$(dirname "$0")" && pwd); C=$1; G=$(readlink -f "$2"); F=$3; E=$(readlink -f "$4"); L=${5:--}; shift 5 || shift $#
KI=${K3_KICAD:-/home/ubuntu/svalbard/scratch/cob/repo/run-1/1x1-cob/1x1-mezzanine.kicad_pcb}
M="-v $H/../..:$H/../..:ro -v $(dirname $G):$(dirname $G):ro -v $E:$E:ro -v $(dirname $KI):$(dirname $KI):ro -v /tmp:/tmp"
A="--chip $C --gds $G --ext $E --kicad $KI"
[ "$F" != - ] && { F=$(readlink -f "$F"); M="$M -v $(dirname $F):$(dirname $F):ro"; A="$A --filled $F"; }
[ "$L" != - ] && { L=$(readlink -f "$L"); M="$M -v $L:$L:ro"; A="$A --layout $L"; }
OUTD=""; for x in "$@"; do case "$x" in /*) OUTD="-v $(dirname $x):$(dirname $x)";; esac; done
exec docker run --rm --name "k3-$C-$$" --network none --cpus 1 --memory 24g --user "$(id -u):$(id -g)" -e HOME=/tmp $M $OUTD \
  --entrypoint /bin/bash svalbard/librelane-gf180-guarded:2026.11 -c 'export PATH=/foss/tools/bin:/foss/tools/klayout:$PATH; exec python3 "$@"' k3 "$H/k3_padring.py" $A "$@"
