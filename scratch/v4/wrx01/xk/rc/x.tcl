crashbackups stop
drc off
gds read in.gds
load pt_cdr
flatten pt_cdr_flat
load pt_cdr_flat
select top cell
extract do capacitance
extract do coupling
extract do resistance
extract all
ext2sim labels on
ext2sim
extresist tolerance 0.001
extresist ignore VSS
extresist ignore VDD_PLL_SW
extresist ignore VSUBS
extresist simplify off
extresist all

ext2spice lvs
ext2spice hierarchy off
ext2spice format ngspice
ext2spice cthresh 0
ext2spice rthresh 0
ext2spice extresist on
ext2spice subcircuit top on
ext2spice -o full.rc.spice
quit -noprompt
