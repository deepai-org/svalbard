#!/bin/bash
# final config: ECO2 term_buffer R+C + REF ratio 0.53 (pt_txpad_bias RR_T 17.6 um measures 0.5288-0.5294)
cd "$(dirname "$0")"
run(){ prlimit --as=8589934592 python3 tbdc.py $1 $2 $3 $4 $5 $6 > $2.log 2>&1; }
run fx_cand3_rc.spice g3_ss315 ss 32 3.15 0.53 & run fx_cand3_rc.spice g3_ff35 ff 22 3.5 0.53 & wait
run fx_cand3_rc.spice g3_tt typical 27 3.3 0.53 & run fx_cand3_rc.spice g3_ss350 ss 32 3.5 0.53 & wait
for s in $(seq 1 16); do MMSEED=$s NOSTEP=1 run fx_cand3_rc.spice g3mc_ff35_$s ff 22 3.5 0.53 & MMSEED=$s NOSTEP=1 run fx_cand3_rc.spice g3mc_ss315_$s ss 32 3.15 0.53 & wait; done
echo done
