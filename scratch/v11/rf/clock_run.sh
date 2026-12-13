#!/bin/bash
set -eu
cd "$1"
test ! -e sim.exit && test ! -e tb.cir.log || exit 1
test "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -gt 62914560
test "$(df -B1 .|awk 'NR==2 {print $4}')" -gt 32212254720
trap 'echo $? > sim.exit' EXIT
docker run --rm --network none --name "v11b-$(basename "$PWD")" --cpus 0.25 --memory 512m --memory-swap 512m --ulimit fsize=134217728:134217728 -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 --entrypoint /bin/sh -v "$PWD:/work" -w /work "$(jq -r .image inputs.json)" -c 'exec /foss/tools/bin/ngspice -b tb.cir >tb.cir.log 2>&1'
test -s tran.txt
