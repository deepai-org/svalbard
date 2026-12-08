crashbackups stop
gds read in.gds
load iso_clamp_x4
select top cell
extract do local
extract all
ext2spice lvs
ext2spice -o rb.lvs.spice
quit -noprompt
