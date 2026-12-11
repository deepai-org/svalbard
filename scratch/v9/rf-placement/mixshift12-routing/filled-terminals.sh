#!/bin/bash
set -eu
run_dir=$(realpath "$1")
scripts=$(cd "$(dirname "$0")" && pwd)
cd "$run_dir"
sha256sum fill/analog_filled.gds probe-pins.json pin-probes.json > filled-terminal-inputs.sha256
docker run --rm --network none --cpus 1 --memory 12g --user "$(id -u):$(id -g)" \
    -v "$run_dir":/run -v "$scripts":/scripts:ro \
    --entrypoint python3 svalbard/librelane-gf180-guarded:2026.11 \
    /scripts/extract_terminals.py --gds /run/fill/analog_filled.gds --output /run/filled-pin-probes.json
python3 "$scripts/validate-pins.py" pin-probes.json probe-pins.json filled-pin-probes.json filled-pins-audit.json
sha256sum -c filled-terminal-inputs.sha256
