read_lef /pdk/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/techlef/gf180mcu_fd_sc_mcu7t5v0__nom.tlef
if {[file exists /asm/hookmc_vias.lef]} { read_lef /asm/hookmc_vias.lef }
foreach f [lsort [glob /run/lef/*.lef]] { read_lef $f }
set def_file [expr {[info exists ::env(RCX_DEF)] ? $::env(RCX_DEF) : "/run/route/routed.def"}]
read_def $def_file
foreach c {max min} {
  define_process_corner -ext_model_index 0 X
  extract_parasitics -ext_model_file /pdk/gf180mcuD/libs.tech/librelane/rules.openrcx.gf180mcuD.$c
  write_spef /o/top_$c.spef
}
