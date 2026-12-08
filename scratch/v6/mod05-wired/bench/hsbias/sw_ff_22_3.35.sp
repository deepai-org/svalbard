* hsbias
.include /foss/pdks/gf180mcuD/libs.tech/ngspice/design.ngspice
.lib /foss/pdks/gf180mcuD/libs.tech/ngspice/sm141064.ngspice ff
.lib /foss/pdks/gf180mcuD/libs.tech/ngspice/sm141064.ngspice diode_ff
.lib /foss/pdks/gf180mcuD/libs.tech/ngspice/sm141064.ngspice res_ff
.temp 22
.option savecurrents=0

.include hsbias.ext.spice
VDD VDD 0 3.35
VSS VSS 0 0
BREF 0 IBIAS I=10u*(1-exp(-max(3.3-v(IBIAS),0)/0.1))
VEN EN 0 3.35
XLD HSD HS_PBIAS VDD VDD pfet_03v3 w=20u l=1u m=28
VHSD HSD 0 0
CRT HS_PBIAS 0 0.3p
VC0 C0 0 0
VC1 C1 0 0
VC2 C2 0 0
VC3 C3 0 0
VC4 C4 0 0
VC5 C5 0 0
VC6 C6 0 0
VC7 C7 0 0
X0 IBIAS EN C0 C1 C2 C3 C4 C5 C6 C7 HS_PBIAS VDD VSS pt_wtx_hsbias
.control
alter VC0 dc = 0.0
alter VC1 dc = 0.0
alter VC2 dc = 0.0
alter VC3 dc = 0.0
alter VC4 dc = 0.0
alter VC5 dc = 0.0
alter VC6 dc = 0.0
alter VC7 dc = 0.0
op
echo CODE 0 $&v(HS_PBIAS) $&i(VDD) $&i(VHSD)
alter VC0 dc = 3.35
alter VC1 dc = 0.0
alter VC2 dc = 0.0
alter VC3 dc = 0.0
alter VC4 dc = 0.0
alter VC5 dc = 0.0
alter VC6 dc = 0.0
alter VC7 dc = 0.0
op
echo CODE 1 $&v(HS_PBIAS) $&i(VDD) $&i(VHSD)
alter VC0 dc = 0.0
alter VC1 dc = 3.35
alter VC2 dc = 0.0
alter VC3 dc = 0.0
alter VC4 dc = 0.0
alter VC5 dc = 0.0
alter VC6 dc = 0.0
alter VC7 dc = 0.0
op
echo CODE 2 $&v(HS_PBIAS) $&i(VDD) $&i(VHSD)
alter VC0 dc = 0.0
alter VC1 dc = 0.0
alter VC2 dc = 0.0
alter VC3 dc = 0.0
alter VC4 dc = 3.35
alter VC5 dc = 0.0
alter VC6 dc = 0.0
alter VC7 dc = 0.0
op
echo CODE 16 $&v(HS_PBIAS) $&i(VDD) $&i(VHSD)
alter VC0 dc = 0.0
alter VC1 dc = 0.0
alter VC2 dc = 0.0
alter VC3 dc = 0.0
alter VC4 dc = 0.0
alter VC5 dc = 0.0
alter VC6 dc = 3.35
alter VC7 dc = 0.0
op
echo CODE 64 $&v(HS_PBIAS) $&i(VDD) $&i(VHSD)
alter VC0 dc = 0.0
alter VC1 dc = 0.0
alter VC2 dc = 0.0
alter VC3 dc = 0.0
alter VC4 dc = 0.0
alter VC5 dc = 0.0
alter VC6 dc = 0.0
alter VC7 dc = 3.35
op
echo CODE 128 $&v(HS_PBIAS) $&i(VDD) $&i(VHSD)
alter VC0 dc = 0.0
alter VC1 dc = 0.0
alter VC2 dc = 0.0
alter VC3 dc = 0.0
alter VC4 dc = 0.0
alter VC5 dc = 0.0
alter VC6 dc = 3.35
alter VC7 dc = 3.35
op
echo CODE 192 $&v(HS_PBIAS) $&i(VDD) $&i(VHSD)
alter VC0 dc = 3.35
alter VC1 dc = 3.35
alter VC2 dc = 3.35
alter VC3 dc = 3.35
alter VC4 dc = 3.35
alter VC5 dc = 3.35
alter VC6 dc = 3.35
alter VC7 dc = 3.35
op
echo CODE 255 $&v(HS_PBIAS) $&i(VDD) $&i(VHSD)
alter VEN dc = 0
op
echo OFF $&v(HS_PBIAS) $&i(VDD) $&i(VHSD)
.endc
.end
