crashbackups stop
gds read pll_ring.gds
load pt_pll_ring
select top cell
extract all
ext2spice lvs
ext2spice -o pt_pll_ring.lvs.spice
ext2spice default
ext2spice cthresh 0
ext2spice -o pt_pll_ring.ext.spice
quit -noprompt
