#!/bin/bash
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
run=/tmp/v9b-route-staging/rf813-clean-v2
for tag in raw filled;do
  test "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -gt 62914560
  test "$(df -B1 .|awk 'NR==2 {print $4}')" -gt 32212254720
  gds=$run/chip/pt_chip_top.gds
  if [[ $tag == filled ]];then gds=/home/ubuntu/svalbard/scratch/release/pt_rf/v9/pt_chip_top.gds;fi
  docker run --rm --network none --cpus .5 --memory 3g --memory-swap 3g \
    -v "$repo:/repo:ro" -v "$run/chip/manifest.json:/manifest.json:ro" \
    -v "$run/masters.json:/masters.json:ro" -v "$gds:/chip.gds:ro" \
    --entrypoint python3 svalbard/librelane-gf180-guarded:2026.11 \
    /repo/scratch/v10/rf-startup/bind.py > "$tag.json.tmp"
  mv "$tag.json.tmp" "$tag.json"
done
diff <(jq '.cells' raw.json) <(jq '.cells' filled.json)
