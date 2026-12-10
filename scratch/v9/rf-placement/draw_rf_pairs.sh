#!/bin/bash
# Run inside the assembly image using the chosen placement and a distinct output directory.
set -eu
run=$1
dest=$2
mkdir -p "$dest"
script=$(dirname "$0")/draw_signal.py
geometry=()
if [ -n "${3:-}" ]; then geometry=(--gds "$3"); fi
reserved=()
for net in LNA_SRC_N LNA_SRC_P RF_RX_P RF_RX_N LNA_TANK_N LNA_TANK_P LNA_TAIL LNA_VTK; do
    count=1
    case "$net" in LNA_TAIL|LNA_VTK) count=2;; esac
    branches=()
    for ((i=1;i<=count;i++)); do
        branch=()
        file="$dest/$net.json"
        if [ "$count" -gt 1 ]; then branch=(--branch "$i"); file="$dest/$net-$i.json"; fi
        if python3 "$script" "$run" "$net" "${branch[@]}" "${geometry[@]}" --pitch 0.5 --margin 160 --reserved "${reserved[@]}" > "$file"; then
            branches+=("$file")
        else
            code=$?
            if ! python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert "source_access" in d and "path" not in d' "$file"; then exit "$code"; fi
        fi
    done
    if [ "${#branches[@]}" -eq "$count" ]; then reserved+=("${branches[@]}"); fi
done
