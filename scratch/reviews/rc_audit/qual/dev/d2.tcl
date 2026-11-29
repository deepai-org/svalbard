crashbackups stop
drc off
cellname create devtop
load devtop
units internal
set c [magic::gencell_makecell gf180mcu::nfet_03v3 w 10 l 0.28 nf 2 guard 1 topc 0 botc 1 full_metal 1 gate_to_polycont 0.6 gate_extension 0.8 diff_gate_space 0.3]
load devtop
box 0 0 0 0
getcell $c
select top cell
flatten dev2
load dev2
select top cell
extract do capacitance
extract no resistance
extract all
ext2spice lvs
ext2spice cthresh 0
ext2spice -o dev2_conly.spice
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
ext2spice cthresh 0
ext2spice rthresh 0
ext2spice extresist on
ext2spice -o dev2_rc.spice
quit -noprompt
