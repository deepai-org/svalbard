read_liberty /clib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib
read_verilog /mrun/pnl/pt_digital_macro.pnl.v
link_design pt_digital_macro
read_spef /mrun/spef/nom/pt_digital_macro.nom.spef
set PT_TIMING_CORNER tt
set PT_LIB_CHARACTERIZED 1
set HOST_RATE_DIV $::env(RATE)
source /sdc/pt_digital_macro.sdc
set_propagated_clock [all_clocks]
set f [open /o/ck_$::env(PT_CHIP)_r$::env(RATE).csv w]
foreach p [all_registers -clock_pins] {
  set cl [get_property $p clocks]; set names {}
  foreach c $cl { lappend names [get_name $c] }
  set a [get_property $p arrival_max_rise]
  set cell [get_property [get_cells -of_objects $p] ref_name]
  puts $f "[join $names +],$a,$cell"
}
close $f
puts DONE
