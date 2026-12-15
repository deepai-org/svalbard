#!/bin/bash
# K10 fill shorts / pad-opening dummies on the released wired v11 filled GDS (+ seeded control).
set -uo pipefail
cd /home/ubuntu/svalbard-coord/scratch/v11/k-wired/k10
tool=/home/ubuntu/svalbard-coord/projects/programmable_transceiver_platform/integration/signoff/fill/fill_short_check.py
B=/home/ubuntu/svalbard-coord/scratch/publish-v11/pt_wired/v11; rc=0
jq -e '.total==0 and .stripped and .boxes>0' $B/analog_stripped.assert.json >/dev/null || { echo "stripped assert FAIL"; rc=1; }
x=0; python3 $tool $B/pt_chip_top.gds --boxes $B/analog_ko.json --cpus 1 --json real.json > real.log 2>&1 || x=$?
[ $x = 0 ] && jq -e '.fail==0 and .in_boxes==0 and .in_pad==0 and (.touch|add)==0' real.json >/dev/null && echo "K10 real PASS" || { echo "K10 real FAIL rc=$x"; rc=1; }
x=0; python3 $tool $B/pt_chip_top.gds --boxes $B/analog_ko.json --cpus 1 --json seeded.json --seed > seeded.log 2>&1 || x=$?
[ $x = 1 ] && echo "K10 NEG DETECTED" || { echo "K10 NEG MISSED rc=$x"; rc=1; }
jq -c '{fail,in_boxes,in_pad,touch}' real.json seeded.json; exit $rc
