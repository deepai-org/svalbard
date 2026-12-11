set -euo pipefail
cd "$(dirname "$0")"
args=()
while read -r p;do args+=(-v "$p:$p:ro");done < <(jq -r '.[].gds' v9-exclusions.json)
docker run --rm --network none --cpus 1 --memory 6g --memory-swap 6g -v /home/ubuntu/svalbard/scratch/release:/release:ro -v "$PWD:/work:ro" -v "$PWD/../v8-exclusions.json:/v8-exclusions.json:ro" -w /work "${args[@]}" --entrypoint python3 svalbard/librelane-gf180-guarded:2026.11 compare.py > comparison.json
