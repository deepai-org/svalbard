rename global_route trial_gr
proc global_route {args} {
    foreach name {LO_IP LO_IN LO_QP LO_QN RAIL_rf_tx} {
        set n [[ord::get_db_block] findNet $name]
        if {[$n getWire] eq "NULL"} {error "no input wire on $name"}
        $n setSpecial
    }
    set remaining {}
    foreach net [[ord::get_db_block] getNets] {
        if {[$net getWire] eq "NULL" && ![$net isSpecial]} {lappend remaining [$net getName]}
    }
    set_nets_to_route $remaining
    puts "Selected [llength $remaining] unrouted nets"
    return [uplevel 1 [list trial_gr {*}$args]]
}
rename detailed_route saved_dr
proc detailed_route {args} {
    assign_ndr -ndr SPC3 -net reset_n_pad
    foreach name {LOI_IP LOI_IN LOI_QP LOI_QN REF_IN REF_IN_N RFA_I_P RFA_I_N RFA_Q_P RFA_Q_N} {assign_ndr -ndr SIGW -net $name}
    return [uplevel 1 [list saved_dr {*}$args]]
}
rename write_def trial_write
proc write_def {args} {
    foreach name {LO_IP LO_IN LO_QP LO_QN RAIL_rf_tx} {[[ord::get_db_block] findNet $name] clearSpecial}
    set result [uplevel 1 [list trial_write {*}$args]]
    foreach name {LO_IP LO_IN LO_QP LO_QN RAIL_rf_tx} {[[ord::get_db_block] findNet $name] setSpecial}
    return $result
}
source /src/scratch/v9/rf-placement/drawn_route.tcl
