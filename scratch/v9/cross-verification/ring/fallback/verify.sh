set -euo pipefail
cd "$(dirname "$0")"/..
trap 'echo $? > fallback/verify.exit' EXIT
test "$(cat fallback/trial.exit)" = 0
for c in wired rf;do
 r=$(realpath ../..)
 if [[ $c == wired ]];then r=/home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a;fi
 docker run --rm --network none --memory 6g --memory-swap 6g --cpus 1 -v "$PWD:/work:ro" -v "$PWD/fallback/$c-trial.gds:/chip.gds:ro" -v "$r/chip/manifest.json:/manifest.json:ro" --entrypoint python3 svalbard/librelane-gf180-guarded:2026.11 /work/fallback/verify.py > "fallback/$c-xor.json"
 jq -e --arg sha "$(jq -r .trial fallback/$c-trial.json)" '.sha256[2]==$sha and (.layers|length)==26 and ([.layers[].stream_xor]|add)==0 and ([.layers[].v9_xor|select(.>0)]|length)==6' "fallback/$c-xor.json"
done
