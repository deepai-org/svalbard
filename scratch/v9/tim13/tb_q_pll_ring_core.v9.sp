* ring cal
.include /foss/pdks/gf180mcuD/libs.tech/ngspice/design.ngspice
.lib /foss/pdks/gf180mcuD/libs.tech/ngspice/sm141064.ngspice typical
.lib /foss/pdks/gf180mcuD/libs.tech/ngspice/sm141064.ngspice diode_typical
.lib /foss/pdks/gf180mcuD/libs.tech/ngspice/sm141064.ngspice res_typical
.temp 27
.option savecurrents=0

.include q_pll_ring_core.v9.rc.spice
VRGS RG_VDD 0 2.95
VRGC RG_VC0 0 1.0551
RRGC RG_VC0 RG_VC 100
IRGB RG_VDD RG_IB 10u
VRGE RG_EN 0 PWL(0 0 0.5n 0 0.6n 2.95)
XRG 0 RG_EN 0 0 0 RG_IB RPH0 RPH1 RPH2 RPH3 RPH4 RPH5 RPH6 RPH7 RG_LOCK RG_FBCK RG_REFO RG_VC 0 RG_VDD 0 pt_pll_ring_core
CL0 RPH0 0 6e-14
CL1 RPH1 0 6e-14
CL2 RPH2 0 6e-14
CL3 RPH3 0 6e-14
CL4 RPH4 0 6e-14
CL5 RPH5 0 6e-14
CL6 RPH6 0 6e-14
CL7 RPH7 0 6e-14
.options reltol=1e-3 method=gear interp
.save v(RPH0) v(RPH1) v(RPH2) v(RPH3) v(RPH4) v(RPH5) v(RPH6) v(RPH7)
.tran 5p 45n 0 5p
.control
set wr_singlescale
run
wrdata wave_q_pll_ring_core.v9.txt v(RPH0) v(RPH1) v(RPH2) v(RPH3) v(RPH4) v(RPH5) v(RPH6) v(RPH7)
.endc
.end
