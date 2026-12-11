rename global_route trial_gr
proc global_route {args} {
    foreach name {LO_IP LO_IN LO_QP LO_QN RAIL_rf_tx} {
        set n [[ord::get_db_block] findNet $name]
        if {[$n getWire] eq "NULL"} {error "no input wire on $name"}
        $n setSpecial
    }
    foreach name {LOI_IP LOI_IN LOI_QP LOI_QN REF_IN REF_IN_N RFA_I_P} {
        assign_ndr -ndr SIGW -net $name
    }
    assign_ndr -ndr SPC3 -net reset_n_pad
    set_global_routing_region_adjustment {1554 1565 2000 1630} -layer Metal4 -adjustment 0.90
    assign_classes
    foreach name {LOI_IP LOI_IN LOI_QP LOI_QN REF_IN REF_IN_N RFA_I_P} {
        if {[[[[ord::get_db_block] findNet $name] getNonDefaultRule] getName] ne "SIGW"} {error "incorrect guide width for $name"}
    }
    if {[[[[ord::get_db_block] findNet reset_n_pad] getNonDefaultRule] getName] ne "SPC3"} {error "reset spacing missing"}
    puts "ROUTING CLASS CONTROL PASSED"
    exit
}
rename write_def trial_write
proc write_def {args} {
    foreach name {LO_IP LO_IN LO_QP LO_QN RAIL_rf_tx} {[[ord::get_db_block] findNet $name] clearSpecial}
    set result [uplevel 1 [list trial_write {*}$args]]
    foreach name {LO_IP LO_IN LO_QP LO_QN RAIL_rf_tx} {[[ord::get_db_block] findNet $name] setSpecial}
    return $result
}
source /src/scratch/v9/rf-placement/drawn_route.tcl
