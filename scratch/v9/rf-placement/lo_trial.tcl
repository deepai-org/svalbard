read_lef /pdk/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/techlef/gf180mcu_fd_sc_mcu7t5v0__nom.tlef
read_lef /asm/hookmc_vias.lef
foreach f [lsort [glob /run/lef/*.lef]] {read_lef $f}
read_def /run/design.def
make_tracks
set_routing_layers -signal Metal2-Metal5 -clock Metal2-Metal5
set names {LOI_IP LOI_IN LOI_QP LOI_QN LO_IP LO_IN LO_QP LO_QN}
set guide /run/lo-trial.guide
if {[info exists ::env(XT01_KEEPOUT)] && $::env(XT01_KEEPOUT)} {
    set names {LO_IP LO_IN LO_QP LO_QN}
    source /run/lo-keepouts.tcl
    set guide /run/lo-xt01.guide
}
foreach n $names {
    set net [[ord::get_db_block] findNet $n]
    if {$net == "NULL"} {error "Missing $n"}
    puts "LO_TERMINALS $n [llength [$net getITerms]]"
}
set_nets_to_route $names
global_route -guide_file $guide -congestion_iterations 30 -verbose
report_wire_length -global_route -net $names
