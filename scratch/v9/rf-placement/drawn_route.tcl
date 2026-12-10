# Preserve custom rules declared on drawn nets as the normal route script
# assigns classes to the remaining nets after global routing.
rename create_ndr create_ndr_original
proc create_ndr {args} {
    set idx [lsearch -exact $args -name]
    set name [lindex $args [expr {$idx+1}]]
    if {$idx>=0 && [[ord::get_db_block] findNonDefaultRule $name] ne "NULL"} {return}
    return [uplevel 1 [list create_ndr_original {*}$args]]
}
rename assign_ndr assign_ndr_original
proc assign_ndr {args} {
    set idx [lsearch -exact $args -net]
    if {$idx>=0} {
        set name [lindex $args [expr {$idx+1}]]
        set n [[ord::get_db_block] findNet $name]
        if {$n ne "NULL"} {
            set rule [$n getNonDefaultRule]
            if {$rule ne "NULL" && [$rule getName] eq "LO_DRAWN"} {
                puts "Retaining fixed LO_DRAWN rule on $name"
                return
            }
        }
    }
    return [uplevel 1 [list assign_ndr_original {*}$args]]
}
source /asm/route.tcl
