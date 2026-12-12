#!/bin/bash
# Run in a new output directory, with absolute paths.
set -euo pipefail
src=$1
w=$2
release=$3
coord=$4
handoff=$5
python3 - "$src" <<'PY'
from pathlib import Path
import sys
s=Path(sys.argv[1]).read_text()
s=s[:s.index('refs=')]+"""refs={n:f'wired_rx/generated/{n}.gds' for n in ('vthdac','slicer')}
refs['wrx_cap']='wrx_cap_r8.gds'
"""+s[s.index('manifest='):]
s=s[:s.index('    path=')]+"""    path=(Path('/handoff') if name=='wrx_cap' else Path('/coord'))/rel
"""+s[s.index('    ref=read(path)'):]
Path('compare.py').write_text(s)
PY
for mode in raw filled; do
 g=$w/chip/pt_chip_top.gds
 if [[ $mode == filled ]];then g=$release/pt_chip_top.gds;fi
 docker run --rm --network none --memory 6g --memory-swap 6g --cpus 1 -v "$PWD:/scripts:ro" -v "$w/chip/manifest.json:/manifest.json:ro" -v "$g:/chip.gds:ro" -v "$coord:/coord:ro" -v "$handoff:/handoff:ro" --entrypoint python3 svalbard/librelane-gf180-guarded:2026.11 /scripts/compare.py > "$mode.json"
 jq -e '.instances|length==3 and all(.[];.deltas=={})' "$mode.json"
done
