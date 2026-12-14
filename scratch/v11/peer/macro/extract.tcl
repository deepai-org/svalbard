crashbackups disable
gds readonly true
gds read /w/in.gds
load pt_pll_ring
select top cell
flatten pt_flat
load pt_flat
extract do local
extract all
ext2spice hierarchy off
ext2spice format ngspice
ext2spice -o /w/flat.spice
quit -noprompt
