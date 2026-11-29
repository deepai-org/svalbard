#!/bin/bash
# Pre-route abstract pin check (INT-38 guard): every LEF pin rect of every block on metal of its own net only.
#   SIGNOFF_CHIP=rf|wired abstract_pins.sh <assembly run dir> <out dir>      -> <out>/abstract_pins.json, exit 0 = PASS
#   SIGNOFF_CHIP=rf|wired abstract_pins.sh <assembly run dir> <out dir> selftest
#        negative control: fixtures/por_int38_bad.lef (the por.lef that shorted vcap to VSS, fpw-18) must FAIL;
#        fixtures/por_int38_good.lef (the same with the three vcap rects removed) must PASS. Needs a run with a por master.
set -u; SO=$(cd "$(dirname "$0")/.." && pwd)
A=$(cd "$1" && pwd); O=$(mkdir -p "$2" && cd "$2" && pwd); export SIGNOFF_RUN=$O
case "$A" in /home/ubuntu/svalbard/*) R=/ext/${A#/home/ubuntu/svalbard/};; *) echo "run dir must be under the data checkout"; exit 2;; esac
export KL_EXTRA="-v /home/ubuntu/svalbard:/ext:ro"
cp "$SO/lvs/fixtures/"por_int38_*.lef "$O/"
k() { "$SO/kl.sh" lvs/abstract_pins.py -rd run=$R "$@"; }
if [ "${3:-}" = selftest ]; then
  rc=0
  k -rd only=por -rd lef=por:/run/por_int38_bad.lef -rd out=/run/neg.json > "$O/neg.log" 2>&1 && { echo "negative control (old por.lef): NOT detected"; rc=1; } || echo "negative control (old por.lef): detected"
  k -rd only=por -rd lef=por:/run/por_int38_good.lef -rd out=/run/pos.json > "$O/pos.log" 2>&1 && echo "positive control (vcap rects removed): pass" || { echo "positive control: FAIL"; rc=1; }
  echo "abstract_pins selftest: $([ $rc = 0 ] && echo PASS || echo FAIL)"; exit $rc
fi
k -rd out=/run/abstract_pins.json | tee "$O/abstract_pins.log" | grep -E "^ABSTRACT|other net" | head -30; exit ${PIPESTATUS[0]}
