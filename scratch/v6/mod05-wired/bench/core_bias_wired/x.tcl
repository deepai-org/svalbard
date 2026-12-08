crashbackups stop
gds read in.gds
load pt_core_bias_wired
select top cell
extract do local
extract all
ext2spice lvs
ext2spice -o cbw.spice
quit -noprompt
