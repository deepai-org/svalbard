set -eu
cd "$(dirname "$0")"
trap 'echo $? > xor.exit' EXIT
for c in wired rf;do
 r=$(realpath ../..)
 if [[ $c == wired ]];then r=/home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a;fi
 for m in filled raw;do
  f=$r/chip/pt_chip_top.gds
  if [[ $m == filled ]];then f=$(realpath ../../killers/k10/$c/analog_filled.gds);fi
  docker run --rm --network none --memory 6g --memory-swap 6g --cpus 1 -v "$PWD:/work:ro" -v "$f:/chip.gds:ro" -v "$r/chip/manifest.json:/manifest.json:ro" --entrypoint python3 svalbard/librelane-gf180-guarded:2026.11 /work/ring_xor.py > "$c-$m.json"
 done
done
