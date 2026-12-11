# Preserve custom rules declared on drawn nets as the normal route script
# assigns classes to the remaining nets after global routing.
rename create_ndr create_ndr_original
proc create_ndr {args} {
    set idx [lsearch -exact $args -name]
    set name [lindex $args [expr {$idx+1}]]
    if {$idx>=0 && [[ord::get_db_block] findNonDefaultRule $name] ne "NULL"} {return}
    return [uplevel 1 [list create_ndr_original {*}$args]]
}
if {[file exists /run/fixed_ndrs.txt]} {
    set chan [open /run/fixed_ndrs.txt r]
    while {[gets $chan line] >= 0} {
        lassign $line netname rulename
        set ::fixed_ndrs($netname) $rulename
    }
    close $chan
}
rename assign_ndr assign_ndr_original
proc assign_ndr {args} {
    set idx [lsearch -exact $args -net]
    if {$idx>=0} {
        set name [lindex $args [expr {$idx+1}]]
        set n [[ord::get_db_block] findNet $name]
        if {$n ne "NULL"} {
            set rule [$n getNonDefaultRule]
            if {[info exists ::fixed_ndrs($name)]} {
                if {$rule eq "NULL" || [$rule getName] ne $::fixed_ndrs($name)} {
                    error "Frozen NDR differs on $name; expected $::fixed_ndrs($name)"
                }
                return
            }
            if {$rule ne "NULL" && [$rule getName] eq "LO_DRAWN"} {
                puts "Retaining fixed LO_DRAWN rule on $name"
                return
            }
        }
    }
    return [uplevel 1 [list assign_ndr_original {*}$args]]
}
# Save intermediate markers even if DRT exits before writing the final DEF.
if {[info exists ::env(DRT_REPORT_STEP)]} {
    rename detailed_route detailed_route_original
    proc detailed_route {args} {
        return [uplevel 1 [list detailed_route_original {*}$args -drc_report_iter_step $::env(DRT_REPORT_STEP)]]
    }
}
source /asm/route.tcl
