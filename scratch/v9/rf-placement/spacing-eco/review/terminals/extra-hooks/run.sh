set -euo pipefail
trap 'echo $? > extra-hooks/done.exit' EXIT
test "$(cat release-stream/result.exit)" = 0
sha256sum --quiet -c killers/supply/inputs.sha256 routed-ports-input.sha256
python3 extra-hooks/targets.py >extra-hooks/probe-pins.json
sha256sum release-stream/fill/analog_filled.gds route/routed.def nets.json lef/{atb_leaf_s,pt_pdn,pt_txmix_q}.lef extra-hooks/{probe-pins.json,extract.py,targets.py,run.sh} > extra-hooks/inputs.sha256
while [ "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -lt 50331648 ];do sleep 30;done
docker run --rm --network none --cpus 1 --memory 6g --memory-swap 6g --user "$(id -u):$(id -g)" -v "$PWD/extra-hooks":/run -v "$PWD/release-stream/fill":/fill:ro --entrypoint python3 svalbard/librelane-gf180-guarded:2026.11 /run/extract.py --gds /fill/analog_filled.gds --output /run/result.json
sha256sum --quiet -c extra-hooks/inputs.sha256
