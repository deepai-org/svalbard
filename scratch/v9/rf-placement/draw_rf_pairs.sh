#!/bin/bash
# Run inside the assembly image, with the chosen placement and a distinct output directory.
set -eu
run=$1
dest=$2
mkdir -p "$dest"
script=$(dirname "$0")/draw_signal.py
reserved=()
for net in LNA_SRC_N LNA_SRC_P RF_RX_P RF_RX_N LNA_TANK_N LNA_TANK_P; do
    if python3 "$script" "$run" "$net" --pitch 0.5 --margin 160 --reserved "${reserved[@]}" > "$dest/$net.json"; then
        reserved+=("$dest/$net.json")
    else
        code=$?
        if ! python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert "source_access" in d and "path" not in d' "$dest/$net.json"; then exit "$code"; fi
    fi
done
