set -eu
cd "$(dirname "$0")"
trap 'echo $? > run.exit' EXIT
for mode in filled raw v8; do
 case $mode in
 filled) g=$(realpath ../wired/analog_filled.gds);;
 raw) g=/home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a/chip/pt_chip_top.gds;;
 v8) g=/home/ubuntu/svalbard/scratch/release/pt_wired/v8/pt_chip_top.gds;;
 esac
 docker run --rm --network none --memory 6g --memory-swap 6g --cpus 1 --user "$(id -u):$(id -g)" -v "$PWD:/out" -v "$g:/chip.gds:ro" -v "$(realpath ../wired/analog_ko.json):/boxes.json:ro" --entrypoint python3 svalbard/librelane-gf180-guarded:2026.11 /out/trace.py "$mode" > "$mode.json"
done
cmp filled.shapes raw.shapes
cmp filled.shapes v8.shapes
