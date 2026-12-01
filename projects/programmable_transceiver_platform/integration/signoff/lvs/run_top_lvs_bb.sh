#!/bin/bash
# Black-box-pin-accurate top LVS (top_lvs_bb.py) of one assembled chip: one command, exit code + summary JSON.
#   SIGNOFF_CHIP=rf|wired [KH_CONN=1] run_top_lvs_bb.sh <assembly run dir> <out dir> [controls]
# Reference: <run>/lvs/pt_chip_top.ref.spice (written by the assembly lvs stage from the same tree as the GDS); if absent it is
# generated here with gen_netlist.py (same KH_CONN as the run). Layout: <run>/chip/pt_chip_top.gds, manifest beside it.
# "controls": (a) reference with txsum VDD<->VSS swapped, (b) a Metal4 box BRIDGE=l/d:x1,y1,x2,y2 (um, default a box across
# two pins chosen by the caller) drawn on the top cell; both must FAIL.
# Output: <out>/summary.json {pass, chip, gds sha256, findings_by_kind, controls} and <out>/pos/lvs_bb.json (every finding with
# its location). Exit 0 only if the positive run passes (and, with controls, both controls are detected).
set -u; SO=$(cd "$(dirname "$0")/.." && pwd); ROOT=$(cd "$SO/../../../.." && pwd)
A=$(cd "$1" && pwd); O=$(mkdir -p "$2" && cd "$2" && pwd); export SIGNOFF_RUN=$O
case "$A" in "$ROOT"/*) G=/repo/${A#$ROOT/}/chip/pt_chip_top.gds;; /home/ubuntu/svalbard/*) G=/ext/${A#/home/ubuntu/svalbard/}/chip/pt_chip_top.gds;
   export KL_EXTRA="-v /home/ubuntu/svalbard:/ext:ro";; *) echo "run dir not mountable"; exit 2;; esac
cp "$A/chip/manifest.json" "$O/manifest.json"; SHA=$(sha256sum "$A/chip/pt_chip_top.gds" | cut -d' ' -f1)
if [ -f "$A/lvs/pt_chip_top.ref.spice" ]; then cp "$A/lvs/pt_chip_top.ref.spice" "$O/ref.spice"
else python3 "$SO/lvs/gen_netlist.py" "$O/ref.spice" --chip "$SIGNOFF_CHIP" || exit 2; fi
kl() { "$SO/kl.sh" -c 2 lvs/top_lvs_bb.py -rd gds=$G -rd manifest=manifest.json "$@"; }
kl -rd ref=ref.spice -rd out=pos > "$O/pos.log" 2>&1; rc=$?; grep "^LVS-BB" "$O/pos.log" || { tail -5 "$O/pos.log"; rc=2; }
CTL='{}'
if [ "${3:-}" = controls ]; then
  python3 - "$O/ref.spice" "$O/ref_swap.spice" <<'PY' || exit 2
import sys; L=open(sys.argv[1]).read().split('\n'); sub={}
for l in L:
    if l.startswith('.subckt'): t=l.split(); sub[t[1]]=t[2:]
out=[]; done=0
for l in L:
    t=l.split()
    if t and t[0]=='Xtxsum':
        p=sub[t[-1]]; n=t[1:-1]; i,j=p.index('VDD'),p.index('VSS'); n[i],n[j]=n[j],n[i]; l=' '.join([t[0]]+n+[t[-1]]); done=1
    out.append(l)
assert done; open(sys.argv[2],'w').write('\n'.join(out))
PY
  kl -rd ref=ref_swap.spice -rd out=neg_swap > "$O/neg_swap.log" 2>&1 && { s=missed; rc=1; } || s=detected; echo "control swap: $s"
  kl -rd ref=ref.spice -rd out=neg_bridge -rd bridge="${BRIDGE:?BRIDGE=l/d:x1,y1,x2,y2}" > "$O/neg_bridge.log" 2>&1 && { b=missed; rc=1; } || b=detected; echo "control bridge: $b"
  CTL="{\"swap_txsum_VDD_VSS\": \"$s\", \"bridge $BRIDGE\": \"$b\"}"
fi
python3 - "$O" "$SHA" "$SIGNOFF_CHIP" "$rc" "$CTL" <<'PY'
import json, sys; o, sha, chip, rc, ctl = sys.argv[1:]
try: r = json.load(open(o+'/pos/lvs_bb.json'))
except Exception: r = {}
json.dump(dict(chip=chip, gds_sha256=sha, **{'pass': rc == '0'}, lvs_pass=r.get('pass'), findings_by_kind=r.get('findings_by_kind'),
               pins_checked=r.get('pins_checked'), instances_bound=r.get('instances_bound'), controls=json.loads(ctl), detail=o+'/pos/lvs_bb.json'),
          open(o+'/summary.json', 'w'), indent=1)
PY
exit $rc
