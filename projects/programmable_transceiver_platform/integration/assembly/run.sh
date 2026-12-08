#!/bin/bash
# Chip assembly of one chip, stage by stage, one heavy job at a time:   run.sh <rf|wired> [stage ...]
#   stages: abstract floorplan place lint preroute route stream antenna report drc lvs check signoff fill precheck      (default: abstract .. report)
# Run directory scratch/integration/assembly-<chip> (ASM_RUN overrides); only the latest run is kept (each stage
# overwrites its outputs). The sign-off flows (integration/signoff, SIGNOFF_CHIP=<chip>) read chip/pt_chip_top.gds from it.
set -e
A=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$A/../../../.." && pwd)
CHIP=${1:?rf|wired}; shift
KSET=analog      # release fill keep-out set, both chips (INT-40)
[ -n "$ASM_RUN" ] || { echo "set ASM_RUN to your own run directory (default would be $ROOT/scratch/integration/assembly-$CHIP)"; exit 2; }
RUN=$ASM_RUN; mkdir -p "$RUN/route"
STAGES=${*:-abstract floorplan place route stream report}
bash "$A/../py_compile_check.sh" > /dev/null || { bash "$A/../py_compile_check.sh"; exit 1; }      # fail fast on a syntax error in integration/*.py
export OMP_NUM_THREADS=1 SIGNOFF_CHIP=$CHIP SIGNOFF_RUN=$RUN
for S in $STAGES; do
  T0=$(date +%s); echo "== $CHIP $S"
  case $S in
    abstract)  "$A/tool.sh" "$CHIP" -c 2 python3 /asm/kl_abstract.py > "$RUN/abstract.log" 2>&1; tail -1 "$RUN/abstract.log" | cut -c1-400
               python3 "$A/gds_sources.py" "$RUN" | tee "$RUN/gds_sources.txt" | tail -12 | cut -c1-300; [ "${PIPESTATUS[0]}" = 0 ] || { echo "block GDS read from a non-published source not in chips/gds_sources.txt"; exit 1; }
               # every block GDS read must equal origin/main (DATA_REF): a stale data tree fed the v3 s2 builds v1 cells (PAD-18 regression)
               git -C "$A" fetch -q origin main 2>/dev/null; python3 "$A/data_tree_check.py" "$RUN" | tee "$RUN/data_tree.txt" | tail -8 | cut -c1-300; [ "${PIPESTATUS[0]}" = 0 ] || { echo "block GDS differ from ${DATA_REF:-origin/main}: build from a current data tree"; exit 1; } ;;
    floorplan) echo "   floorplan: $([ "${PLAN_FP:-1}" = 1 ] && echo "plan fp_plan/${CHIP}_place.json" || echo "packer (PLAN_FP=0)")"; nice -n 10 python3 "$A/floorplan.py" "$CHIP" | grep -v '^pass2' | cut -c1-600 ;;
    place)     "$A/tool.sh" "$CHIP" -c 2 python3 /asm/kl_place.py > "$RUN/place.log" 2>&1; head -2 "$RUN/place.log" | cut -c1-600 ;;
    preroute)  bash "$A/preroute.sh" "$CHIP" ;;      # pre-route in-context DRC windows + supply check (minutes; preroute.sh)
    lint)      bash "$A/tool.sh" $CHIP python3 /asm/pdn_live.py && bash "$A/tool.sh" $CHIP python3 /asm/check_devices.py && python3 "$A/place_lint.py" "$RUN" && { [ "${PRESHORT:-1}" = 0 ] || bash "$0" "$CHIP" preshort; } ;;
    preshort)  # placed-GDS short check (coordinator 2026-12-02, after v1w-9): the placed chip without router wiring (unrouted DEF)
               # through LVS by name; any short not on chips/<chip>/lvs_allowed_shorts.txt fails before routing (signal nets are
               # open here by design; only shorts count). Output: preroute/ (GDS, manifest), lvs/pre/lvs.json
               T0=$(date +%s); mkdir -p "$RUN/lvs"
               bash "$A/tool.sh" $CHIP -c 1 sh -c 'DEF=/run/design.def CHIP_DIR=preroute python3 /asm/kl_stream.py' > "$RUN/preshort.log" 2>&1 || exit 1
               python3 "$A/../signoff/lvs/gen_netlist.py" "$RUN/lvs/pt_chip_top.ref.spice" --chip "$CHIP" > /dev/null 2>&1 || exit 1
               python3 "$A/lvs_decap.py" "$RUN/lvs/pt_chip_top.ref.spice" "$RUN/preroute/manifest.json" >> "$RUN/preshort.log" 2>&1 || { echo "lvs_decap failed"; exit 1; }
               SIGNOFF_CHIP=$CHIP SIGNOFF_RUN=$RUN "$A/../signoff/kl.sh" -c 2 lvs/top_lvs.py -rd gds=preroute/pt_chip_top.gds -rd top=pt_chip_top -rd ref=lvs/pt_chip_top.ref.spice -rd chip=$CHIP \
                 -rd out=lvs/pre -rd manifest=preroute/manifest.json -rd flatten=retained_provider_ring,pt_pdn,pt_direct_land,pt_antdiode,pt_antdiode_s,pt_top_wiring,pt_island_bar,VIA_* >> "$RUN/preshort.log" 2>&1 \
                 || echo "   top_lvs rc $? (opens expected here; the gate below judges shorts)"
               [ "$RUN/lvs/pre/lvs.json" -nt "$RUN/preroute/pt_chip_top.gds" ] || { echo "top_lvs wrote no fresh lvs/pre/lvs.json"; exit 1; }
               RC=0; LVSJ=lvs/pre/lvs.json python3 "$A/lvs_short_gate.py" --opens-ok "$RUN" "$CHIP" > "$RUN/lvs/preshort_gate.txt" 2>&1 || RC=$?; cat "$RUN/lvs/preshort_gate.txt" >> "$RUN/preshort.log"; tail -1 "$RUN/lvs/preshort_gate.txt"
               echo "preshort $(( $(date +%s) - T0 )) s" | tee -a "$RUN/preshort.log"; exit $RC ;;      # pre-route placement lint (also the first step of route)
    route)     python3 "$A/place_lint.py" "$RUN" > "$RUN/place_lint.log" 2>&1 || { tail -12 "$RUN/place_lint.log"; echo "place lint failed: no route (PLACE_LINT=0 overrides)"; [ "${PLACE_LINT:-1}" = 0 ] || exit 1; }
               rm -f "$RUN"/route/{routed.def,groute.def,drt.rpt,congestion.rpt,unreachable.txt}; touch "$RUN/route/unreachable.txt"
               for k in 1 2 3 4 5 6; do      # pin-access passes: every pin without an access point is taken off its net (reported)
                 "$A/tool.sh" "$CHIP" -c 4 bash -c "SIG_M1=${SIG_M1:-1} PA_ONLY=1 openroad -exit /asm/route.tcl" > "$RUN/route/pa$k.log" 2>&1 || echo "   pin-access pass $k rc $? (judged by PA CLEAN / unreachable pins below)"
                 grep -q "PA CLEAN" "$RUN/route/pa$k.log" && break
                 N0=$(wc -l < "$RUN/route/unreachable.txt")
                 sed -n 's/.*No access point for \([^ ]*\) .*/\1/p' "$RUN/route/pa$k.log" >> "$RUN/route/unreachable.txt"
                 [ "$(wc -l < "$RUN/route/unreachable.txt")" -gt "$N0" ] || { echo "pin access fails without a named pin"; break; }
               done
               echo "   unreachable pins: $(wc -l < "$RUN/route/unreachable.txt")"
               "$A/tool.sh" "$CHIP" -c 4 bash -c "SIG_M1=${SIG_M1:-1} NDR=${NDR:-1} HOOK_W=${HOOK_W:-0.56} DRT_ITERS=${DRT_ITERS:-64} openroad -exit /asm/route.tcl" > "$RUN/route/route.log" 2>&1 || { echo "route rc $?: stop"; exit 1; }
               grep -E "GRT-0228|ERROR|ROUTE DONE|Number of violations|ANTENNA PASS" "$RUN/route/route.log" | tail -3
               [ -s "$RUN/route/routed.def" ] || { echo "route wrote no routed.def: stop"; exit 1; }
               python3 "$A/kl_stream.py" --stamp "$RUN" "$A/hookmc_vias.lef"
               python3 "$A/route_gate.py" "$RUN" | tee "$RUN/route/route_gate.txt" | tail -4; [ "${PIPESTATUS[0]}" = 0 ] || { echo "route gate failed: DRT shorts (ROUTE_GATE=0 overrides)"; [ "${ROUTE_GATE:-1}" = 0 ] || exit 1; }
               # v2 R/C (PDN-18 / INT-39, spec/v2-plan.md): the plan targets (route_rc_limits.txt) are reported only; the no-regression
               # ratchet (route_rc_ratchet_v2.txt: per net the worse of the v1 and v2 builds for R, Metal1 and single-cut vias) fails the stage
               python3 "$A/route_rc_gate.py" "$RUN" "$CHIP" --json "$RUN/route/route_rc_targets.json" > "$RUN/route/route_rc_targets.txt" 2>&1 || true; echo "   v2 targets (report only): $(tail -1 "$RUN/route/route_rc_targets.txt")"
               python3 "$A/route_rc_gate.py" "$RUN" "$CHIP" --limits route_rc_ratchet_v2.txt --json "$RUN/route/route_rc_gate.json" > "$RUN/route/route_rc_gate.txt" 2>&1; RG=$?; grep -v "^  ok" "$RUN/route/route_rc_gate.txt" | tail -30 | cut -c1-300
               [ $RG = 0 ] || { echo "route R/C ratchet failed (a protected net is worse than both v1 and v2)"; exit 1; } ;;
    stream)    "$A/tool.sh" "$CHIP" -c 2 python3 /asm/kl_stream.py > "$RUN/stream.log" 2>&1 || { tail -20 "$RUN/stream.log"; echo "stream failed"; exit 1; }; tail -1 "$RUN/stream.log" | cut -c1-400
               [ "${ANT_GATE:-1}" = 0 ] || bash "$0" "$CHIP" antenna ;;      # v4 Item 0: post-route chip_antenna gate before lvs/drc/fill/precheck
    antenna)   "$A/../signoff/drc/run_drc.sh" chip/pt_chip_top.gds pt_chip_top antenna chip_antenna live "${ANT_WORKERS:-4}"
               python3 -c "import json,sys; c=json.load(open('$RUN/drc/chip_antenna/counts.json')); n=c.get('total'); print(f'ANTENNA GATE {\"PASS\" if n==0 else \"FAIL\"}: total={n} rules={c.get(\"rules\", {})}'); sys.exit(0 if n==0 else 1)" ;;
    report)    python3 "$A/report.py" "$CHIP" > "$RUN/report.log"; head -30 "$RUN/report.log" ;;
    drc)       "$A/../signoff/drc/run_all.sh" chip/pt_chip_top.gds pt_chip_top chip live 2 ;;
    lvs)       python3 "$A/../signoff/lvs/gen_netlist.py" "$RUN/lvs/pt_chip_top.ref.spice" --chip "$CHIP" 2>/dev/null || { mkdir -p "$RUN/lvs"; python3 "$A/../signoff/lvs/gen_netlist.py" "$RUN/lvs/pt_chip_top.ref.spice" --chip "$CHIP"; }
               python3 "$A/lvs_decap.py" "$RUN/lvs/pt_chip_top.ref.spice" "$RUN/chip/manifest.json" || exit 1
               "$A/../signoff/kl.sh" -c 2 lvs/top_lvs.py -rd gds=chip/pt_chip_top.gds -rd top=pt_chip_top -rd ref=lvs/pt_chip_top.ref.spice -rd chip=$CHIP \
                 -rd out=lvs/chip -rd manifest=chip/manifest.json -rd flatten=retained_provider_ring,pt_pdn,pt_direct_land,pt_antdiode,pt_antdiode_s,pt_top_wiring,pt_island_bar,VIA_* > "$RUN/lvs/lvs.log" 2>&1 \
                 || echo "   top_lvs rc $?: by-name findings judged by lvs_short_gate below; KLayout black-box compare reported (INT-41)"
               [ "$RUN/lvs/chip/lvs.json" -nt "$RUN/chip/pt_chip_top.gds" ] || { echo "top_lvs wrote no fresh lvs/chip/lvs.json"; exit 1; }
               tail -5 "$RUN/lvs/lvs.log"
               # the macro's VDD/VSS stripes are not conn pins, so LVS by name cannot see them (PDS-25): place's check
               grep -o "macro supply [A-Z ]*OPEN\|macro supply OK" "$RUN/place.log" || echo "macro supply: NOT CHECKED (rerun place)"
               PS=0; "$A/tool.sh" "$CHIP" -c 1 python3 /asm/check_padsup.py > "$RUN/lvs/padsup.log" 2>&1 || PS=$?; tail -1 "$RUN/lvs/padsup.log"
               CC=0; python3 "$A/check_conn.py" "$CHIP" || CC=$?      # the connectivity gate fails the lvs stage (KH-1..3)
               DV=0; "$A/tool.sh" "$CHIP" -c 1 python3 /asm/check_devices.py chip/pt_chip_top.gds > "$RUN/lvs/devices.log" 2>&1 || DV=$?; tail -1 "$RUN/lvs/devices.log"      # no empty block cells (decap placeholders, 2026-11-29)
               LS=0; python3 "$A/lvs_short_gate.py" "$RUN" "$CHIP" || LS=$?      # any open, split, stray net or unlisted short / internal join fails the stage (v1w-9, INT-41)
               WM=0; "$A/tool.sh" "$CHIP" -c 1 python3 /asm/kl_wellmerge.py "$CHIP" > "$RUN/lvs/wellmerge.log" 2>&1 || WM=$?; tail -1 "$RUN/lvs/wellmerge.log"      # NWELL/DNWELL merged across blocks (INT-41)
               [ $PS -eq 0 ] && [ $CC -eq 0 ] && [ $DV -eq 0 ] && [ $LS -eq 0 ] && [ $WM -eq 0 ] || exit 1 ;;      # pad supply gate (check_padsup.py) fails it too
    check)     python3 "$A/check_conn.py" "$CHIP" ;;      # connectivity gate (KH-1..3): unwired macro / pad core pins, non-port single-pin nets, unbound LVS instances
    signoff)   "$A/../signoff/signoff.sh" "$CHIP" "$RUN" ${SIGNOFF_ARGS:-} ;;      # every check vs signoff/baseline/<chip>.json; fails the stage on a fail or regression
    fill)      "$A/../signoff/fill/run_fill.sh" $KSET 2 chip/pt_chip_top.gds      # release fill keep-out set analog (INT-40)
               "$A/../signoff/drc/run_drc.sh" fill/${KSET}_filled.gds pt_chip_top density chip_filled_density live 2 ;;
    precheck)  rm -rf "$RUN/precheck"      # the shuttle's own precheck on the filled chip (about 3 h, 4 threads)
               PC=0; env -u OMP_NUM_THREADS "$A/../signoff/precheck/run_precheck.sh" "$RUN/fill/${KSET}_filled.gds" pt_chip_top "$RUN/precheck" 4 > "$RUN/precheck.out" 2>&1 || PC=$?
               python3 "$A/../signoff/precheck/summarise.py" "$RUN/precheck" | tail -25; [ $PC -eq 0 ] || { echo "precheck rc $PC"; exit 1; } ;;
    *) echo "unknown stage $S"; exit 2 ;;
  esac
  echo "   ($(( $(date +%s)-T0 )) s)"
done
