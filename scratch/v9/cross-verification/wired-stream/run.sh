set -eu
cd "$(dirname "$0")"
trap 'echo $? > completion.exit' EXIT
w=/home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a
p=projects/programmable_transceiver_platform/analog
for mode in raw filled; do
 g=$w/chip/pt_chip_top.gds
 if [[ $mode == filled ]];then g=$(realpath ../../killers/k10/wired/analog_filled.gds);fi
 docker run --rm --network none --memory 6g --memory-swap 6g --cpus 1 -v "$PWD:/scripts:ro" -v "$w/chip/manifest.json:/manifest.json:ro" -v "$g:/chip.gds:ro" -v "/home/ubuntu/svalbard-coord/scratch/timing/handoff:/handoff:ro" -v "/home/ubuntu/svalbard-coord/$p:/coord:ro" --entrypoint python3 svalbard/librelane-gf180-guarded:2026.11 /scripts/compare.py > "$mode.json"
done
jq -e '.instances|length==10 and all(.[];.deltas=={})' raw.json filled.json
