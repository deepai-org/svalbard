crashbackups stop
gds read in.gds
load attached_tx_interlock
select top cell
extract do local
extract all
ext2spice lvs
ext2spice -o rb.lvs.spice
quit -noprompt
