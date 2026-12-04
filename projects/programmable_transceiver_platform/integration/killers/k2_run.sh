#!/bin/bash
# K2 runner: k2_run.sh <rf|wired> <run dir> <out dir> [real|break|short|all|ir|onecut|irall]
#   real/break/short: k2_supply.py (continuity, shorts, islands) and its two seeded defects; all = the three
#   ir/onecut: k2_hookir.py (hook joint to grid vs design current, PDN-13) and its seeded defect; irall = both
# Runs in the LibreLane GF180 image (K2_CPUS, default 2), run dir mounted read-only. Exit 0 only if every real run PASSes
# and every seeded defect FAILs. Currents: island_trunks.HEAVY (full table, no exemptions), written to <out>/heavy_<chip>.json.
K=$(cd "$(dirname "$0")" && pwd); C=$1; RUN=$(cd "$2" && pwd); O=$(mkdir -p "$3" && cd "$3" && pwd); M=${4:-all}
IMG=${ASM_IMAGE:-svalbard/librelane-gf180-guarded:2026.11}
python3 - "$K/../assembly/island_trunks.py" "$C" "$O/heavy_$C.json" <<'P'
import sys, json
t = open(sys.argv[1]).read(); s = t[t.index('HEAVY = {'):]; d = 0
for j, ch in enumerate(s):
    d += ch == '{'; d -= ch == '}'
    if ch == '}' and d == 0: break
H = eval(s[len('HEAVY = '):j + 1]); json.dump({f'{a}.{b}': v for (a, b), v in H[sys.argv[2]].items()}, open(sys.argv[3], 'w'))
P
one() { local scr=k2_supply.py arg=""; case $1 in ir|onecut) scr=k2_hookir.py; arg="/out/heavy_$C.json";; esac
  docker run --rm --name "k2-$C-$1-$$" --network none --cpus "${K2_CPUS:-2}" --memory 40g --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -e NEG="$(case $1 in real|ir) ;; *) echo $1;; esac)" -v "$RUN":/in:ro -v "$O":/out -v "$K":/k:ro --entrypoint /bin/bash "$IMG" \
  -c "export PATH=/foss/tools/bin:/foss/tools/klayout:\$PATH; python3 /k/$scr $C /in $arg /out/k2_${C}_$1.json" 2>&1 | tee "$O/k2_${C}_$1.log" | tail -40; }
case $M in all) L="real break short";; irall) L="ir onecut";; *) L=$M;; esac
rc=0
for m in $L; do
  one $m; r=$(grep -o "K2\(IR\)\? $C [a-z]* \(PASS\|FAIL\)" "$O/k2_${C}_$m.log" | awk '{print $4}')
  case $m in real|ir) [ "$r" = PASS ] || rc=1;; *) [ "$r" = FAIL ] && echo "NEG $m DETECTED" || { echo "NEG $m MISSED"; rc=1; };; esac
done
exit $rc
