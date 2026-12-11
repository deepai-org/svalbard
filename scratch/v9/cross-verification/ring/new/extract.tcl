crashbackups stop
drc off
gds read ring.gds
load pt_pll_ring
select top cell
extract all
ext2spice lvs
ext2spice hierarchy off
ext2spice cthresh 0
ext2spice subcircuit top on
ext2spice -o ring.spice
quit -noprompt
