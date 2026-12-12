set -euo pipefail
cd "$(dirname "$0")"
stage=/tmp/v9b-route-staging/rf813-clean-v2
root=/home/ubuntu/svalbard/scratch
d=/tmp/v9b-publish-main/scratch/v9/precheck
old=$root/integration/signoff-run/pc182/pdk/ciel/gf180mcu/versions/90e033ba34bd5ee3091c8ea0d61c04c5f038fd74
new=$root/integration/signoff-run/pc183/pdk/ciel/gf180mcu/versions/18519922fbe66f4bb44388c662ab9bb1daa19f53
img=svalbard/librelane-gf180-guarded:2026.11
args=()
for p in "$old" "$new" "$d";do args+=(-v "$p:$p:ro");done
files=("$root/release/.wired-loop-f2ddf435/pt_wired/v9/pt_chip_top.gds" "$root/release/.rf-clean-813/pt_rf/v9/pt_chip_top.gds" /home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a/chip/pt_chip_top.gds "$stage/chip/pt_chip_top.gds")
for p in "${files[@]}";do test -f "$p";args+=(-v "$p:$p:ro");done
sha256sum "$d/excluded_cells.py" "$old"/gf180mcuD/libs.tech/librelane/gf180mcu_as_sc_mcu7t3v3/*_exclude.cells "$new"/gf180mcuD/libs.tech/librelane/gf180mcu_as_sc_mcu7t3v3/*_exclude.cells "${files[@]}" > inputs.sha256
docker run --rm --cpus 1 --memory 6g --memory-swap 6g --network none "${args[@]}" --entrypoint python3 "$img" "$d/excluded_cells.py" "$old" "$new" "${files[@]}" > v9-exclusions.json
sha256sum --quiet -c inputs.sha256
