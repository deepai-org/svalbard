# pt_cts_h2d.tcl -- H2D capture clock kept out of CTS (TC13 r4c, coordinator decision "option a").
#
# The 30 H2D pin-capture flops are clocked by a hand-built, hand-placed distribution matched to the data
# path: h2d_clk -> host.h2d.cap_root (clkbuf_8) -> one fixed clkbuf_8 per capture row (hio_cbr: rising
# r flops, hio_cbf: falling f flops, hio_cbh: falling fh flops) -> flops. OpenROAD CTS has no per-clock
# exclusion and refuses dont_touch clock nets, and on h2d_cap it built a 3-level clkbuf_16 tree (~2.5 ns
# insertion against ~1 ns of data path: hold -0.99 ns). This file wraps clock_tree_synthesis: CTS runs
# as configured, then every buffer CTS inserted below cap_root is removed and the fixed connections are
# restored, and the hand-built nets are marked dont_touch for the later resizer steps.
#
# Sourced from integration/pt_digital_macro.sdc only inside LibreLane's CTS step.

proc pt_h2d_inst {name} {
    set i [[ord::get_db_block] findInst $name]
    if {$i eq "NULL" || $i eq ""} { error "pt_cts_h2d: instance $name not found" }
    return $i
}

proc pt_h2d_out_net {inst} {
    foreach it [$inst getITerms] {
        if {[$it isOutputSignal]} { return [$it getNet] }
    }
    return "NULL"
}

proc pt_h2d_clock_iterm {inst} {
    foreach p {CLK CLKN} {
        set it [$inst findITerm $p]
        if {$it ne "NULL" && $it ne ""} { return $it }
    }
    error "pt_h2d: no clock pin on [$inst getName]"
}

proc pt_h2d_reconnect {it net} {
    set cur [$it getNet]
    if {$cur ne "NULL" && $cur ne "" && [$cur getName] eq [$net getName]} { return 0 }
    $it disconnect
    $it connect $net
    return 1
}

proc pt_h2d_restore {} {
    set block [ord::get_db_block]
    set root [pt_h2d_inst host.h2d.cap_root.cell]
    set root_net [pt_h2d_out_net $root]
    # buffers CTS added under cap_root: walk the clock fan-out from cap_root through any buffer that is
    # not one of the fixed cells
    set fixed {host.h2d.hio_cbr.cell host.h2d.hio_cbf.cell host.h2d.hio_cbh.cell host.h2d.core_root.cell}
    set cts_bufs {}
    set todo [list $root_net]
    while {[llength $todo]} {
        set n [lindex $todo 0]; set todo [lrange $todo 1 end]
        foreach it [$n getITerms] {
            if {![$it isInputSignal]} { continue }
            set i [$it getInst]; set nm [$i getName]
            if {[lsearch -exact $fixed $nm] >= 0} { continue }
            set m [[$i getMaster] getName]
            if {[string match *__clkbuf_* $m] || [string match *__buf_* $m] || [string match *__clkinv_* $m]} {
                lappend cts_bufs $i
                set o [pt_h2d_out_net $i]
                if {$o ne "NULL"} { lappend todo $o }
            }
        }
    }
    # also walk below each fixed row buffer (CTS may have built a subtree there)
    # cbh also clocks the fhh pair-enable phase copies (hnc[g].c.lp / .ln, r10)
    # values are lists of glob patterns (each braced, so list parsing keeps the \[ \] escapes)
    set rowmap [dict create cbr [list {host.h2d.cap\[*\].cr.p.lr}] cbf [list {host.h2d.cap\[*\].cf.n.lf}] \
        cbh [list {host.h2d.fhh\[*\].c.n.lf} {host.h2d.hnc\[*\].c.lp} {host.h2d.hnc\[*\].c.ln}]]
    dict for {cb pat} $rowmap {
        set cbi [pt_h2d_inst host.h2d.hio_$cb.cell]
        set todo [list [pt_h2d_out_net $cbi]]
        while {[llength $todo]} {
            set n [lindex $todo 0]; set todo [lrange $todo 1 end]
            foreach it [$n getITerms] {
                if {![$it isInputSignal]} { continue }
                set i [$it getInst]; set m [[$i getMaster] getName]
                if {[string match *__clkbuf_* $m] || [string match *__buf_* $m] || [string match *__clkinv_* $m]} {
                    lappend cts_bufs $i
                    set o [pt_h2d_out_net $i]
                    if {$o ne "NULL"} { lappend todo $o }
                }
            }
        }
    }
    # restore the fixed connections
    set moved 0
    foreach nm $fixed { incr moved [pt_h2d_reconnect [[pt_h2d_inst $nm] findITerm I] $root_net] }
    set nflops 0
    dict for {cb pats} $rowmap {
        set cb_net [pt_h2d_out_net [pt_h2d_inst host.h2d.hio_$cb.cell]]
        foreach i [$block getInsts] {
            # ODB names escape the brackets (cap\[3\]): compare without the backslashes
            set nm [string map {\\ {}} [$i getName]]
            foreach pat $pats {
                if {[string match $pat $nm]} {
                    incr moved [pt_h2d_reconnect [pt_h2d_clock_iterm $i] $cb_net]
                    incr nflops
                    break
                }
            }
        }
    }
    if {$nflops != 40} { error "pt_cts_h2d: expected 30 capture flops and 10 fhh enable phase flops, found $nflops" }
    # remove the now unloaded CTS buffers (and their output nets); chains unwind from the leaf end, so
    # repeat until nothing more can be removed
    set removed 0
    set left [lsort -unique $cts_bufs]
    set progress 1
    while {$progress && [llength $left]} {
        set progress 0
        set keep {}
        foreach i $left {
            set o [pt_h2d_out_net $i]
            set loads 0
            if {$o ne "NULL"} { foreach it [$o getITerms] { if {[$it isInputSignal]} { incr loads } } }
            if {$loads == 0} {
                odb::dbInst_destroy $i
                if {$o ne "NULL"} { odb::dbNet_destroy $o }
                incr removed; set progress 1
            } else { lappend keep $i }
        }
        set left $keep
    }
    foreach i $left { puts "\[WARNING PT-H2D\] CTS buffer [$i getName] still has loads under cap_root" }
    $root_net setDoNotTouch 1
    foreach cb {cbr cbf cbh} { [pt_h2d_out_net [pt_h2d_inst host.h2d.hio_$cb.cell]] setDoNotTouch 1 }
    puts "\[INFO PT-H2D\] H2D capture clock restored: $nflops flops, $moved pins reconnected, $removed CTS buffers removed"
}

# v5 HL-06 (fc_half2 fix): kept self-toggle dividers (pt_clock_dff, D = ~Q through one inverter). CTS treats the
# inverter as a sink of the generated clock at Q and feeds it from the END of the tree it builds there (v4 pt_rf
# fc_half2: Q -> 3 clkbuf_16 -> inverter -> D, 1.8 ns, fc2 -0.12 ns at ss 3.15 V). After CTS the inverter input is
# put back on the flop's own Q net (one extra load on the root net), so the source-rate loop is clk -> Q -> inv -> D.
proc pt_toggle_restore {} {
    set n 0
    foreach tg {fc_half2 dring_half wgear.t_ff cdiv mon_div} {
        set f [[ord::get_db_block] findInst $tg.cell]
        if {$f eq "NULL" || $f eq ""} {
            foreach i [[ord::get_db_block] getInsts] {
                if {[string match "*$tg.cell" [string map {\\ {}} [$i getName]]]} { set f $i; break }
            }
        }
        if {$f eq "NULL" || $f eq ""} { continue }
        set qn [[$f findITerm Q] getNet]
        set dn [[$f findITerm D] getNet]
        if {$qn eq "NULL" || $dn eq "NULL"} { continue }
        set inv ""
        foreach it [$dn getITerms] {
            if {[$it isOutputSignal]} { set inv [$it getInst] }
        }
        if {$inv eq "" || ![string match *__*inv_* [[$inv getMaster] getName]]} {
            puts "\[WARNING PT-TOG\] $tg: D is not driven by an inverter, left as built"; continue
        }
        set a [$inv findITerm I]
        if {[pt_h2d_reconnect $a $qn]} { incr n; puts "\[INFO PT-TOG\] $tg: inverter [$inv getName] input moved to Q net [$qn getName]" }
    }
    puts "\[INFO PT-TOG\] $n toggle inverters reconnected to their flop Q"
}

if {[info commands clock_tree_synthesis] ne "" && [info commands pt_orig_clock_tree_synthesis] eq ""} {
    rename clock_tree_synthesis pt_orig_clock_tree_synthesis
    proc clock_tree_synthesis {args} {
        pt_orig_clock_tree_synthesis {*}$args
        pt_h2d_restore
        pt_toggle_restore
    }
}
