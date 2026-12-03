#!/bin/bash
# Pre-route in-context check (run.sh stage 'preroute', after place / lint, before route; minutes, not a route):
#   preroute.sh <rf|wired> [only=<inst,...>] [neg=<v4_overlap|v3_overlap|m5_space|ring_via> negblk=<inst>]
#   preroute.sh <rf|wired> selftest
# 1. windows   preroute_win.py build: one window per block / custom pad of placed.gds (bbox + 15 um) with all top-level
#              metal drawn before routing (provider ring, pt_pdn grid, island bars, plates, landings, pads, neighbours);
#              BEOL layers only (Metal2-5, Via2-5, MetalTop, Pad)
# 2. DRC       the signoff deck (shuttle PDK 792ef67, as signoff/drc/run_drc.sh), BEOL rule decks: beol,-antenna,-density,-cup
# 3. classify  preroute_win.py attr: markers per window; 'context' = touches top-level metal or a second instance (gated),
#              'internal' = the block alone (block owner's DRC, reported only); clip-edge artefacts dropped
# 4. supplies  grid_conn.py on placed.gds: every block / pad VDD / VSS pin on a pad-fed grid piece, except pins whose only
#              feed is a router hook (place.json hooks, drawn by the route)
# 5. labels   label_check.py on run masters.json: every top-cell port label of a LEF-backed block on its LEF pin, every LEF pin
#              labelled (gated); blocks without a LEF: nets labelled at sites > 25 um apart listed for review (each label is a
#              chip-abstract pin site and an extraction port; RFT-07 stale-label case)
# 6. abstract signoff/lvs/abstract_pins.sh (INT-38): every LEF pin rect of every block on metal of its own net only (by-net
#              extraction of the block GDS), gated; the run dir must sit under the data checkout /home/ubuntu/svalbard
# Verdict 'PREROUTE PASS' / 'PREROUTE FAIL' (exit 1): any context marker whose rule is not in PREROUTE_ACCEPT (comma list),
# or any unfed supply that no hook will feed. Window cache: each window's result is stored under a hash of its content
# (every top-level instance's kept shapes in it, relative to the window, + deck + margin) in PREROUTE_CACHE (default
# <data root>/scratch/integration/preroute-cache); a rerun checks only windows whose content changed. SUPPLIES=0 skips step 4.
# Output: $RUN/preroute/{result.json,summary.txt}. One heavy job (4 cpus, PREROUTE_CPUS).
set -u
A=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$A/../../../.." && pwd); SO=$A/../signoff
CHIP=${1:?rf|wired}; shift
RUN=${ASM_RUN:-$ROOT/scratch/integration/assembly-$CHIP}; O=$RUN/preroute; mkdir -p "$O"
DATA=${ASM_DATA:-$ROOT}
PDK_LIVE=${PDK_LIVE:-$DATA/scratch/integration/signoff-gap/precheck/pdk_792ef67}
KL_IMAGE=${KL_IMAGE:-sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305}
W=${PREROUTE_CPUS:-4}
CACHE=${PREROUTE_CACHE:-$DATA/scratch/integration/preroute-cache}; mkdir -p "$CACHE"
DECKID=$(cat "$PDK_LIVE"/drc/rule_decks/{metal,via,metaltop,mslot}.rb "$PDK_LIVE"/drc/gf180mcu.drc "$A/preroute_win.py" 2>/dev/null | sha256sum | cut -c1-16)
kl() { docker run --rm --network none --cpus "$W" --memory 24g --user "$(id -u):$(id -g)" -e HOME=/tmp -e OMP_NUM_THREADS=1 \
        -v "$RUN":/run:ro -v "$O":/o -v "$A":/a:ro -v "$PDK_LIVE/drc":/deck:ro -v "$CACHE":/c --entrypoint /bin/bash "$KL_IMAGE" -c \
        "export PATH=\$PATH:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout; cd /tmp; klayout -b -zz $*"; }

lc() { docker run --rm --network none --cpus 1 --memory 8g --user "$(id -u):$(id -g)" -v "$DATA":/repo:ro -v "$RUN":/run:ro -v "$A":/a:ro -v "$O":/o \
        --entrypoint /bin/bash "$KL_IMAGE" -c "export PATH=\$PATH:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout; klayout -b -zz -r /a/label_check.py -rd root=/repo -rd masters=/run/masters.json $*"; }

one() {   # one(tag, extra build -rd args): windows -> DRC -> classify; prints the context count
  local T=$1; shift; local D=$O/$T; mkdir -p "$D"; local t0=$(date +%s); local X=""; for a_ in "$@"; do X="$X -rd $a_"; done
  kl -r /a/preroute_win.py -rd mode=build -rd inp=/run/placed.gds -rd out=/o/$T/win.gds -rd win=/o/$T/win.json -rd cache=/c -rd deckid=$DECKID $X > "$D/build.log" 2>&1 || { tail -5 "$D/build.log"; return 2; }
  local t1=$(date +%s)
  if grep -q "(0 to check" "$D/build.log"; then echo "all windows cached" > "$D/drc.log"; : > "$D/report.lyrdb"; else
  kl -r /deck/gf180mcu.drc -rd input=/o/$T/win.gds -rd topcell=PREROUTE_WINDOWS -rd report=/o/$T/report.lyrdb \
     "-rd decks='${DK:-beol,-antenna,-density,-cup}'" -rd variant=gf180mcuD -rd workers=$W -rd threads=$W > "$D/drc.log" 2>&1
  grep -q "DRC Total Run time" "$D/drc.log" || { echo "$T: DRC did not finish"; tail -5 "$D/drc.log"; return 2; }; fi
  local t2=$(date +%s)
  kl -r /a/preroute_win.py -rd mode=attr $X -rd wgds=/o/$T/win.gds -rd inp=/run/placed.gds -rd win=/o/$T/win.json -rd rdb=/o/$T/report.lyrdb -rd res=/o/$T/result.json -rd cache=/c > "$D/attr.log" 2>&1 || { tail -5 "$D/attr.log"; return 2; }
  local t3=$(date +%s); rm -f "$D/win.gds"; gzip -f "$D/report.lyrdb"
  echo "$T: windows $((t1-t0)) s ($(grep -o '([0-9]* to check, [0-9]* cached' "$D/build.log" | tr -d '(')), DRC $((t2-t1)) s, classify $((t3-t2)) s; $(grep -m1 '^windows' "$D/attr.log" | sed 's/.*); //')"
}

gate() {  # gate(tag): context markers not accepted -> count
  python3 - "$O/$1/result.json" "${PREROUTE_ACCEPT:-}" <<'EOF'
import json, sys
r = json.load(open(sys.argv[1])); acc = {a for a in sys.argv[2].split(',') if a}
bad = [c for c in r['by_class'] if c['cls'] == 'context' and c['rule'] not in acc]
for c in bad[:30]: print(f"   {c['n']:6d} {c['rule']:10s} {c['owners']}")
print(sum(c['n'] for c in bad))
EOF
}

supplies() {   # supplies([tag]) ; NEG_LAND=<inst> drops that block's direct landing (negative control)
  local G=${1:-grid_conn}
  python3 - "$RUN" <<'EOF'
import json, sys
R = sys.argv[1] + '/'
p = json.load(open(R + 'place.json')); pads = json.load(open(R + 'pads.json'))
I = [dict(name=n, master=b['master'], cell=b['master'], trans=b['trans'], kind=b.get('kind', 'block'), bbox=b['bbox']) for n, b in p['blocks'].items()]
I += [dict(name=n, master=v['master'], cell=v['master'], trans=v['trans'], kind='pad', bbox=v['bbox']) for n, v in pads['pads'].items()]
json.dump(dict(top='pt_chip_top', instances=I), open(R + 'preroute/manifest.json', 'w'))
EOF
  ASM_RUN=$RUN GC_GDS=placed.gds GC_MAN=preroute/manifest.json bash "$A/tool.sh" "$CHIP" python3 /repo/scratch/integration/m1-pdn/grid_conn.py > "$O/$G.txt" 2>&1
  python3 - "$RUN" "$G" <<'EOF'
import json, sys
R = sys.argv[1] + '/'
t = open(R + 'preroute/' + sys.argv[2] + '.txt').read()
if '\nJSON\n' not in t: print('grid_conn failed'); print(t[-600:]); print(-1); sys.exit()
g = json.loads(t.split('\nJSON\n')[1].splitlines()[0]); p = json.load(open(R + 'place.json'))
hooked = {(h['inst'], h['net'].split('__')[0]) for h in p.get('hooks', [])}
bad = [u for u in g['unfed'] if (u['inst'], u['net']) not in hooked]
li = p.get('lo_island', {}).get('bbox')      # the VDD_LO island bar is fed by lo_vreg VOUT (Via4), not by a switch VISL: LVS checks it
LP = p.get('lo_island', {}).get('pieces', [])      # named VDD_LO pieces (island, decap_vddlo_a/b) with their evidence (kl_place)
VO = sum(b_.get('via4', 0) for b_ in p.get('island_bars', []) if b_.get('net') == 'VDD_LO')
def _named(pc):
    # a VDD_LO row piece (Metal5-dominant) lying inside one named piece that shows a routed pin window or Via4 onto VOUT
    if pc['m5_mm2'] <= pc['m4_mm2']: return None
    for q in LP:
        b = q['bbox']
        if pc['bbox'][0] >= b[0]-2 and pc['bbox'][2] <= b[2]+2 and pc['bbox'][1] >= b[1]-2 and pc['bbox'][3] <= b[3]+2 and (q['pin_window'] or (q['name'] == 'island' and VO > 0)):
            return q['name'] + (' (pin window)' if q['pin_window'] else '') + (f' (VOUT Via4 {VO})' if q['name'] == 'island' and VO else '')
    return None
_pcs = {pc['id']: pc for pc in g.get('pieces', [])}
for u in [u for u in bad if u['inst'] == 'ISLAND_BAR']:
    ev = [_named(_pcs[i]) for i in u['pins'] if i in _pcs]
    if ev and all(ev): print('   VDD_LO piece', u['pins'], 'fed by', ev)
bad = [u for u in bad if not (u['inst'] == 'ISLAND_BAR' and all(_named(_pcs[i]) for i in u['pins'] if i in _pcs) and any(i in _pcs for i in u['pins']))]
print(f"   unfed before routing {len(g['unfed'])}, of them fed by a router hook {len(g['unfed']) - len(bad)}, island bars fed {g['island_bars']['ok']}")
for u in bad[:20]: print('   UNFED', u['inst'], u['net'], u['master'], u['pins'][:4])
print(len(bad))
EOF
}

if [ "${1:-}" = selftest ]; then
  # DRC: one clean block window must pass; the same window with one drawn fault per class must fail; the pad_txpad window
  # with a PAD-16 replica (a cut 0.13 um off a provider-ring Via4) must fail. Supplies: a block whose only feed is its
  # direct landing (place.json direct_landings, no router hook) must turn up unfed when that landing is removed.
  CLEAN=${PREROUTE_CLEAN:-pt_vthdac}; PADW=${PREROUTE_PADW:-pad_txpad}; FAIL=0
  CACHE=$O/st_cache; rm -rf "$CACHE"; mkdir -p "$CACHE"      # fresh: every selftest window is really checked
  one st_clean only=$CLEAN >/dev/null; n=$(gate st_clean | tail -1); echo "clean window $CLEAN: context $n $([ "$n" = 0 ] && echo PASS || { echo 'FAIL (must be 0)'; FAIL=1; })"
  for neg in v4_overlap v3_overlap m5_space; do
    one st_$neg only=$CLEAN neg=$neg negblk=$CLEAN >/dev/null; n=$(gate st_$neg | tail -1)
    echo "negative $neg in $CLEAN: context $n $([ "$n" -gt 0 ] && echo 'fails (PASS)' || { echo 'NOT DETECTED (FAIL)'; FAIL=1; })"
  done
  one st_ring_via only=$PADW neg=ring_via negblk=$PADW >/dev/null; n=$(gate st_ring_via | tail -1)
  echo "negative ring_via (PAD-16 replica) in $PADW: context $n $([ "$n" -gt 0 ] && echo 'fails (PASS)' || { echo 'NOT DETECTED (FAIL)'; FAIL=1; })"
  if [ "${SUPPLIES:-1}" != 0 ]; then
    NL=$(python3 -c "
import json; p = json.load(open('$RUN/place.json')); h = {(x['inst'], x['net'].split('__')[0]) for x in p.get('hooks', [])}
print(next(d['inst'] for d in p.get('direct_landings', []) if (d['inst'], d['net']) not in h and d.get('via4', 0) > 0))")
    n=$(NEG_LAND=$NL supplies st_neg_land | tail -1)
    echo "negative supply landing removed ($NL): unfed $n $([ "$n" -gt 0 ] && echo 'fails (PASS)' || { echo 'NOT DETECTED (FAIL)'; FAIL=1; })"
  fi
  # pad keep-out tier 1 (foreign metal): a placement with grid Metal4 under openings must fail, the fixed one must pass
  # (fp-plan-code db6f5817); tier 2 (test pads' own non-stock metal, pt_char_rffet*) is reported in the chip verdict
  for pk in "${PREROUTE_PK_BAD:-$DATA/scratch/integration/plan-rf18}:fail" "${PREROUTE_PK_GOOD:-$DATA/scratch/integration/plan-rf19}:pass"; do
    d_=${pk%:*}; want=${pk##*:}; [ -f "$d_/placed.gds" ] || { echo "pad keep-out $want case: $d_ missing (skipped)"; continue; }
    r_=$(docker run --rm --network none --cpus 1 --memory 16g --user "$(id -u):$(id -g)" -v "$d_":/r:ro -v "$A":/a:ro -v "$O":/o --entrypoint /bin/bash "$KL_IMAGE" -c \
         "export PATH=\$PATH:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout; klayout -b -zz -r /a/pad_keepout.py -rd inp=/r/placed.gds -rd out=/o/st_pk_$want.json" | grep 'PAD KEEPOUT TIER1' | sed 's/ TIER1//')
    ok_=0; { [ "$want" = fail ] && [ "$r_" = "PAD KEEPOUT FAIL" ]; } && ok_=1; { [ "$want" = pass ] && [ "$r_" = "PAD KEEPOUT PASS" ]; } && ok_=1
    echo "pad keep-out on $(basename "$d_") must $want: $r_ $([ $ok_ = 1 ] && echo '(PASS)' || { echo '(FAIL)'; FAIL=1; })"
  done
  r_=$(lc -rd selftest=1 | grep 'LABEL CHECK SELFTEST'); echo "port labels (stray label must fail, clean block must pass): $r_"; case "$r_" in *PASS*) ;; *) FAIL=1 ;; esac
  r_=$(SIGNOFF_CHIP=$CHIP bash "$SO/lvs/abstract_pins.sh" "$RUN" "$O/abstract_pins_st" selftest 2>&1 | tail -1); echo "abstract pins (INT-38 old por.lef must fail, fixed must pass): $r_"; case "$r_" in *PASS*) ;; *) FAIL=1 ;; esac
  [ $FAIL = 0 ] && echo "PREROUTE SELFTEST PASS" || { echo "PREROUTE SELFTEST FAIL"; exit 1; }
  exit 0
fi

drawn() {   # windows around kl_place's own drawn shapes (antenna diode cells: FEOL no block owner signs), ALL layers, full deck
  DK='all,-antenna,-density,-cup' one drawn drawn=1 margin=${DRAWN_MARGIN:-4} || return 2
  gate drawn | tee "$O/gate_drawn.txt" | tail -1
}
if [ "${1:-}" = drawn ]; then      # preroute.sh <chip> drawn : that step alone (the drawn-shape DRC of INT-41 / INT-42)
  ND_=$(drawn | tail -1); sed '$d' "$O/gate_drawn.txt"; echo "drawn-shape windows: context markers $ND_"
  [ "$ND_" = 0 ] && { echo "DRAWN DRC PASS"; exit 0; } || { echo "DRAWN DRC FAIL"; exit 1; }
fi
bash "$A/../py_compile_check.sh" > /dev/null || { bash "$A/../py_compile_check.sh"; echo "PREROUTE FAIL (python syntax)"; exit 1; }
T0=$(date +%s)
one chip "$@" || { echo "PREROUTE FAIL (tool)"; exit 1; }
echo "context markers not accepted (rule, owners):"; NC=$(gate chip | tee "$O/gate.txt" | tail -1); sed '$d' "$O/gate.txt"
echo "antenna diode cells, all layers:"; NDR=$(drawn | tail -1); sed '$d' "$O/gate_drawn.txt"
echo "pad keep-out (CUP.1a):"; kl -r /a/pad_keepout.py -rd inp=/run/placed.gds -rd out=/o/pad_keepout.json > "$O/pad_keepout.log" 2>&1
NK=$(python3 -c "import json; print(json.load(open('$O/pad_keepout.json'))['violations'])" 2>/dev/null || echo -1); sed -n '1,8p' "$O/pad_keepout.log"
echo "port labels (label_check.py):"; lc -rd out=/o/label_check.json > "$O/label_check.log" 2>&1; NL_=$?; head -1 "$O/label_check.log"
echo "abstract pins (INT-38, signoff/lvs/abstract_pins.sh):"; SIGNOFF_CHIP=$CHIP bash "$SO/lvs/abstract_pins.sh" "$RUN" "$O/abstract_pins" > "$O/abstract_pins.txt" 2>&1; NA_=$?; tail -3 "$O/abstract_pins.txt"
NS=0; case " $* " in *only=*|*neg=*) ;; *) [ "${SUPPLIES:-1}" = 0 ] && { echo "supplies: skipped (SUPPLIES=0)"; } || { echo "supplies:"; NS=$(supplies | tee "$O/supplies.txt" | tail -1); sed '$d' "$O/supplies.txt"; } ;; esac
echo "LVPWELL diodes (INT-37, every block GDS this run read):"; NV=0
python3 -c "import json; print('\\n'.join(sorted({d['gds'] for d in json.load(open('$RUN/masters.json')).values() if d.get('gds') and not d['gds'].startswith('/foss')})))" > "$O/int37_gds.txt"
(cd "$DATA" && python3 "$A/../../verification/diode_lvpwell_check.py" $(cat "$O/int37_gds.txt")) > "$O/int37.log" 2>&1 || NV=1; grep -E "^FAIL|^diode_lvpwell_check" "$O/int37.log" | cut -c1-160
ND=0; bash "$A/tool.sh" "$CHIP" -c 1 python3 /asm/check_devices.py > "$O/devices.log" 2>&1 || ND=1; echo "devices: $(tail -1 "$O/devices.log")"      # no empty block cells (2026-11-29)
echo "chip $CHIP run $(basename "$RUN"): context $NC, drawn-shape context $NDR, unfed $NS, pad keep-out $NK, port labels $([ $NL_ = 0 ] && echo ok || echo FAIL), abstract pins $([ $NA_ = 0 ] && echo ok || echo FAIL), empty cells $ND, LVPWELL diodes $([ $NV = 0 ] && echo ok || echo FAIL), $(( $(date +%s)-T0 )) s" | tee "$O/summary.txt"
[ "$NC" = 0 ] && [ "$NDR" = 0 ] && [ "$NS" = 0 ] && [ "$NK" = 0 ] && [ "$NL_" = 0 ] && [ "$NA_" = 0 ] && [ "$ND" = 0 ] && [ "$NV" = 0 ] && echo "PREROUTE PASS" || { echo "PREROUTE FAIL"; exit 1; }
