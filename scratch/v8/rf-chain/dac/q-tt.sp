* converter bench corner=typical temp=27.0 vdd=3.3
.include /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/design.ngspice
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice mimcap_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice res_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice diode_typical
.include pt_dac_q.rc.spice
.temp 27.0
.param vdd=3.3
.option method=gear reltol=1e-3
.option klu
.model dclamp d is=1e-14
VDD VDD 0 {vdd}
IB VDD IBIAS 10u
D1 IBIAS VDD dclamp
VCLK CLK 0 PULSE(0 {vdd} 1.2500e-08 3e-10 3e-10 1.2200e-08 2.5000e-08)
VEN EN 0 PWL(0 0 30n 0 30.2n {vdd})
VHZ HOLD_ZERO 0 0
VC0 CODE0 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 0 9.62500e-07 0 9.62700e-07 0 1.01250e-06 0 1.01270e-06 0 1.06250e-06 0 1.06270e-06 0 1.11250e-06 0 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 3.3 1.26250e-06 3.3 1.26270e-06 3.3 1.31250e-06 3.3 1.31270e-06 3.3 1.36250e-06 3.3 1.36270e-06 3.3 1.41250e-06 3.3 1.41270e-06 3.3)
VC1 CODE1 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 0 9.62500e-07 0 9.62700e-07 0 1.01250e-06 0 1.01270e-06 0 1.06250e-06 0 1.06270e-06 0 1.11250e-06 0 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 0 1.26250e-06 0 1.26270e-06 3.3 1.31250e-06 3.3 1.31270e-06 3.3 1.36250e-06 3.3 1.36270e-06 3.3 1.41250e-06 3.3 1.41270e-06 3.3)
VC2 CODE2 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 0 9.62500e-07 0 9.62700e-07 0 1.01250e-06 0 1.01270e-06 0 1.06250e-06 0 1.06270e-06 0 1.11250e-06 0 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 0 1.26250e-06 0 1.26270e-06 3.3 1.31250e-06 3.3 1.31270e-06 3.3 1.36250e-06 3.3 1.36270e-06 3.3 1.41250e-06 3.3 1.41270e-06 3.3)
VC3 CODE3 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 0 9.62500e-07 0 9.62700e-07 0 1.01250e-06 0 1.01270e-06 0 1.06250e-06 0 1.06270e-06 0 1.11250e-06 0 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 0 1.26250e-06 0 1.26270e-06 3.3 1.31250e-06 3.3 1.31270e-06 3.3 1.36250e-06 3.3 1.36270e-06 3.3 1.41250e-06 3.3 1.41270e-06 3.3)
VC4 CODE4 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 0 9.62500e-07 0 9.62700e-07 0 1.01250e-06 0 1.01270e-06 0 1.06250e-06 0 1.06270e-06 0 1.11250e-06 0 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 0 1.26250e-06 0 1.26270e-06 3.3 1.31250e-06 3.3 1.31270e-06 3.3 1.36250e-06 3.3 1.36270e-06 3.3 1.41250e-06 3.3 1.41270e-06 3.3)
VC5 CODE5 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 0 9.62500e-07 0 9.62700e-07 0 1.01250e-06 0 1.01270e-06 0 1.06250e-06 0 1.06270e-06 0 1.11250e-06 0 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 0 1.26250e-06 0 1.26270e-06 3.3 1.31250e-06 3.3 1.31270e-06 3.3 1.36250e-06 3.3 1.36270e-06 3.3 1.41250e-06 3.3 1.41270e-06 3.3)
VC6 CODE6 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 0 9.62500e-07 0 9.62700e-07 0 1.01250e-06 0 1.01270e-06 0 1.06250e-06 0 1.06270e-06 0 1.11250e-06 0 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 0 1.26250e-06 0 1.26270e-06 3.3 1.31250e-06 3.3 1.31270e-06 3.3 1.36250e-06 3.3 1.36270e-06 3.3 1.41250e-06 3.3 1.41270e-06 3.3)
VC7 CODE7 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 0 9.62500e-07 0 9.62700e-07 3.3 1.01250e-06 3.3 1.01270e-06 0 1.06250e-06 0 1.06270e-06 3.3 1.11250e-06 3.3 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 0 1.26250e-06 0 1.26270e-06 0 1.31250e-06 0 1.31270e-06 3.3 1.36250e-06 3.3 1.36270e-06 0 1.41250e-06 0 1.41270e-06 3.3)
VC8 CODE8 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 0 9.62500e-07 0 9.62700e-07 0 1.01250e-06 0 1.01270e-06 3.3 1.06250e-06 3.3 1.06270e-06 3.3 1.11250e-06 3.3 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 0 1.26250e-06 0 1.26270e-06 0 1.31250e-06 0 1.31270e-06 0 1.36250e-06 0 1.36270e-06 3.3 1.41250e-06 3.3 1.41270e-06 3.3)
VC9 CODE9 0 PWL(0.00000e+00 0 9.12500e-07 0 9.12700e-07 3.3 9.62500e-07 3.3 9.62700e-07 3.3 1.01250e-06 3.3 1.01270e-06 3.3 1.06250e-06 3.3 1.06270e-06 3.3 1.11250e-06 3.3 1.11270e-06 3.3 1.16250e-06 3.3 1.16270e-06 0 1.21250e-06 0 1.21270e-06 0 1.26250e-06 0 1.26270e-06 0 1.31250e-06 0 1.31270e-06 0 1.36250e-06 0 1.36270e-06 0 1.41250e-06 0 1.41270e-06 0)
CLP OUTP 0 100f
CLN OUTN 0 100f
X1 VDD 0 OUTP OUTN IBIAS CLK EN HOLD_ZERO CODE0 CODE1 CODE2 CODE3 CODE4 CODE5 CODE6 CODE7 CODE8 CODE9 ATB_BIAS pt_dac_q
.control
set wr_singlescale
set wr_vecnames
save v(OUTP) v(OUTN) vdd#branch
tran 50p 1.5000e-06
meas tran vcm0 find v(OUTP) at=9.9750e-07
meas tran vn0 find v(OUTN) at=9.9750e-07
meas tran vcm1 find v(OUTP) at=1.0475e-06
meas tran vn1 find v(OUTN) at=1.0475e-06
meas tran vcm2 find v(OUTP) at=1.0975e-06
meas tran vn2 find v(OUTN) at=1.0975e-06
meas tran vcm3 find v(OUTP) at=1.1475e-06
meas tran vn3 find v(OUTN) at=1.1475e-06
meas tran vcm4 find v(OUTP) at=1.1975e-06
meas tran vn4 find v(OUTN) at=1.1975e-06
meas tran vcm5 find v(OUTP) at=1.2475e-06
meas tran vn5 find v(OUTN) at=1.2475e-06
meas tran vcm6 find v(OUTP) at=1.2975e-06
meas tran vn6 find v(OUTN) at=1.2975e-06
meas tran vcm7 find v(OUTP) at=1.3475e-06
meas tran vn7 find v(OUTN) at=1.3475e-06
meas tran vcm8 find v(OUTP) at=1.3975e-06
meas tran vn8 find v(OUTN) at=1.3975e-06
meas tran vcm9 find v(OUTP) at=1.4475e-06
meas tran vn9 find v(OUTN) at=1.4475e-06
meas tran vcm10 find v(OUTP) at=1.4975e-06
meas tran vn10 find v(OUTN) at=1.4975e-06
meas tran idd avg i(VDD) from=9.0000e-07 to=1.5000e-06
meas tran ioff avg i(VDD) from=5n to=25n
wrdata dac.dat v(OUTP) v(OUTN)
quit
.endc
.end
