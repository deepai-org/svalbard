#!/bin/bash
# v6 Item 6 gate runs: R+C candidate fixture, ratio 0.5 (shipped pt_txpad_bias), 2 at a time
cd "$(dirname "$0")"
run(){ prlimit --as=8589934592 python3 tbdc.py $1 $2 $3 $4 $5 ${6:-0.5} > $2.log 2>&1; }
run fx_cand_rc.spice g_ss315 ss 32 3.15 & run fx_cand_rc.spice g_tt typical 27 3.3 & wait
run fx_cand_rc.spice g_ff35 ff 22 3.5 & run fx_cand_rc.spice g_ss350 ss 32 3.5 & wait
echo done
