crashbackups stop
drc off
gds read in.gds
load pt_cdr
flatten pt_cdr_flat
load pt_cdr_flat
select top cell
extract do capacitance
extract do coupling

extract all
ext2sim labels on
ext2sim

ext2spice lvs
ext2spice hierarchy off
ext2spice format ngspice
ext2spice cthresh 0
ext2spice rthresh 0

ext2spice subcircuit top on
ext2spice -o conlyflat.spice
quit -noprompt
