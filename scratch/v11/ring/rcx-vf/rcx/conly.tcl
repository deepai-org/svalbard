crashbackups stop
drc off
gds read in.gds
load pt_pll_ring
flatten pt_pll_ring_flat
load pt_pll_ring_flat
select top cell
extract do capacitance
extract do coupling
extract no resistance
extract all
ext2spice lvs
ext2spice hierarchy off
ext2spice format ngspice
ext2spice cthresh 0
ext2spice subcircuit top on
ext2spice -o conly.spice
quit -noprompt
