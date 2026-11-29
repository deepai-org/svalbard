crashbackups stop
drc off
gds read qual.gds
load CELL
flatten CELL_f
load CELL_f
select top cell
port makeall
extract do resistance
extract all
ext2sim labels on
ext2sim
extresist threshold 0
extresist mindelay 0
extresist minresist 0
extresist simplify off
extresist ignore VSUBS
extresist all
ext2spice lvs
ext2spice hierarchy off
ext2spice format ngspice
ext2spice cthresh 0
ext2spice rthresh 0
ext2spice subcircuit top on
ext2spice extresist on
ext2spice -o CELL.rc.spice
quit -noprompt
