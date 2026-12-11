rename global_route trial_gr
proc global_route {args} {
    foreach name {LO_IP LO_IN RAIL_rf_tx} {
        set n [[ord::get_db_block] findNet $name]
        if {[$n getWire] eq "NULL"} {error "no input wire on $name"}
        $n setSpecial
    }
    return [uplevel 1 [list trial_gr {*}$args]]
}
rename write_def trial_write
proc write_def {args} {
    foreach name {LO_IP LO_IN RAIL_rf_tx} {[[ord::get_db_block] findNet $name] clearSpecial}
    set result [uplevel 1 [list trial_write {*}$args]]
    foreach name {LO_IP LO_IN RAIL_rf_tx} {[[ord::get_db_block] findNet $name] setSpecial}
    return $result
}
source /src/scratch/v9/rf-placement/drawn_route.tcl
