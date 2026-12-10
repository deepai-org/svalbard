# Stage `route` (tool image, OpenROAD):  tool.sh <chip> -c 4 openroad -exit /asm/route.tcl
# Top-level routing test: blocks, pads and the power grid as fixed hard macros (LEF abstracts from their GDS), every
# top-level net of the chip conn (nets.json) routed by FastRoute (global) and TritonRoute (detailed) on Metal2-Metal5.
# Net classes (place stage): supply (island rails, regulator outputs) 3 um wide, hook (block supply pin -> grid) 1.2 um;
# clock / hs / rf twice the minimum spacing (no shields: none of the specs asks for a drawn shield on a top-level net).
set tlef /pdk/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/techlef/gf180mcu_fd_sc_mcu7t5v0__nom.tlef
set thr [expr {[info exists ::env(THREADS)] ? $::env(THREADS) : 1}]
set_thread_count $thr
read_lef $tlef
read_lef /asm/hookmc_vias.lef      ;# HOOKMC vias with full enclosure (V3.3b)
foreach f [lsort [glob /run/lef/*.lef]] { read_lef $f }
read_def /run/design.def
make_tracks
# SIG_M1=1 (run.sh default since v4): top-level signal routing also on Metal1 (KH-2 reroute: about 280 more macro nets)
set LAYERS [expr {[info exists ::env(SIG_M1)] && $::env(SIG_M1) ? "Metal1-Metal5" : "Metal2-Metal5"}]
# v6 INT-39 / R1 preemption (rf), v7 Item 2 (wired): keep wide SIGW / SIGW_LNA nets off Metal1
if {[info exists ::env(CHIP)] && ($::env(CHIP) eq "rf" || $::env(CHIP) eq "wired")} {
  set_routing_layers -signal $LAYERS -clock Metal2-Metal5
  foreach fn_ {/run/sigw.txt /run/sigw_lna.txt} {
    if {[file exists $fn_]} {
      set fp_ [open $fn_ r]
      foreach n_ [split [read $fp_] "\n"] {
        if {$n_ != "" && [get_nets -quiet $n_] != ""} { [[ord::get_db_block] findNet $n_] setSigType CLOCK }
      }
      close $fp_
    }
  }
} else {
  set_routing_layers -signal $LAYERS
}
# pins the router cannot reach (found by earlier pin-access passes, run.sh): taken off their nets and reported
set nun 0
if {[file exists /run/route/unreachable.txt]} {
  set fp [open /run/route/unreachable.txt r]
  foreach l [split [read $fp] "\n"] {
    if {$l == ""} { continue }
    set it [[ord::get_db_block] findITerm $l]
    if {$it != "NULL" && $it != ""} { $it disconnect; incr nun }
  }
  close $fp
}
puts "UNREACHABLE pins disconnected: $nun"
# NDRs are given to the detailed router (and its pin access) only: FastRoute stops with GRT-0228 (edge usage over its
# limit at the macro corner) when the wide classes are in the global route
proc assign_classes {} {
  global txt
  set nwide 0; set nspc 0
  set use_ndr [expr {[info exists ::env(NDR)] ? $::env(NDR) : 1}]
  foreach line [split $txt "\n"] {
    if {[regexp {^"([^"]+)": \{$} $line -> name]} { set cur $name }
    if {[regexp {"cls": "([a-z]+)"} $line -> cls]} {
      set net [get_nets -quiet $cur]
      if {$net == ""} { continue }
      if {$use_ndr && $cls == "supply"} { assign_ndr -ndr WIDE -net $cur; incr nwide }
      if {$use_ndr && $cls == "hook" && [info exists ::MCN($cur)]} { assign_ndr -ndr HOOKMC_N -net $cur; incr nwide; continue }
      if {$use_ndr && $cls == "hook" && [info exists ::MC($cur)]} { assign_ndr -ndr HOOKMC -net $cur; [[ord::get_db_block] findNet $cur] setAutoTaper 0; incr nwide; continue }
      if {$use_ndr && $cls == "hook"} {
        assign_ndr -ndr HOOK -net $cur; incr nwide
        # no taper to the 0.28 um default width at pin access: the hook keeps HOOK_W up to the pin (2213 tapered segments,
        # hooks at 0.28 um on fpw-14, 2026-11-28); HOOK_TAPER=1 restores the router default
        if {[info exists ::env(HOOK_TAPER)] && $::env(HOOK_TAPER) == "0"} { [[ord::get_db_block] findNet $cur] setAutoTaper 0 }
      }
      if {$use_ndr && $cls == "lo"} { assign_ndr -ndr LOSH -net $cur; incr nspc }
      if {$use_ndr && [info exists ::env(SPC2)] && ($cls == "clock" || $cls == "hs" || $cls == "rf")} { assign_ndr -ndr SPC2 -net $cur; incr nspc }   ;# off by default: double spacing could not enter the pin windows (TXPH, WIRE_TX)
    }
  }
  # common.SPC2_NETS / SPC3_NETS / SPC4_NETS (kl_place writes /run/spc2.txt, /run/spc3.txt, /run/spc4.txt)
  if {$use_ndr && [file exists /run/spc2.txt]} { set fp_ [open /run/spc2.txt r]; foreach n_ [split [read $fp_] "\n"] { if {$n_ != "" && [get_nets -quiet $n_] != ""} { assign_ndr -ndr SPC2 -net $n_; incr nspc } }; close $fp_ }
  if {$use_ndr && [file exists /run/spc3.txt]} { set fp_ [open /run/spc3.txt r]; foreach n_ [split [read $fp_] "\n"] { if {$n_ != "" && [get_nets -quiet $n_] != ""} { assign_ndr -ndr SPC3 -net $n_; incr nspc } }; close $fp_ }
  if {$use_ndr && [file exists /run/spc4.txt]} { set fp_ [open /run/spc4.txt r]; foreach n_ [split [read $fp_] "\n"] { if {$n_ != "" && [get_nets -quiet $n_] != ""} { assign_ndr -ndr SPC4 -net $n_; incr nspc } }; close $fp_ }
  # common.SIGW_NETS / SIGW_LNA_NETS (kl_place writes /run/sigw.txt, /run/sigw_lna.txt): INT-39 / v6 LNA DC+RF widening
  if {$use_ndr && [file exists /run/sigw.txt]} { set fp_ [open /run/sigw.txt r]; foreach n_ [split [read $fp_] "\n"] { if {$n_ != "" && [get_nets -quiet $n_] != ""} { assign_ndr -ndr SIGW -net $n_; incr nspc } }; close $fp_ }
  if {$use_ndr && [file exists /run/sigw_lna.txt]} { set fp_ [open /run/sigw_lna.txt r]; foreach n_ [split [read $fp_] "\n"] { if {$n_ != "" && [get_nets -quiet $n_] != ""} { assign_ndr -ndr SIGW_LNA -net $n_; incr nspc } }; close $fp_ }
  puts "NDR WIDE/HOOK $nwide nets, SPC/SIGW $nspc nets"
}
# net classes
if {[file exists /run/hookmc.txt]} { set fp_ [open /run/hookmc.txt r]; foreach n_ [split [read $fp_] "\n"] { if {$n_ != ""} { set ::MC($n_) 1 } }; close $fp_ }
if {[file exists /run/hookmc_n.txt]} { set fp_ [open /run/hookmc_n.txt r]; foreach n_ [split [read $fp_] "\n"] { if {$n_ != ""} { set ::MCN($n_) 1 } }; close $fp_ }
set fp [open /run/nets.json r]; set txt [read $fp]; close $fp
create_ndr -name WIDE -width {Metal2 1.0 Metal3 1.0 Metal4 1.0 Metal5 1.0} -spacing {Metal2 0.6 Metal3 0.6 Metal4 0.6 Metal5 0.9}   ;# 3 um could not enter the switch VISL pins
set hw [expr {[info exists ::env(HOOK_W)] ? $::env(HOOK_W) : 1.2}]
create_ndr -name HOOK -width "Metal2 $hw Metal3 $hw Metal4 $hw Metal5 $hw" -spacing {Metal2 0.3 Metal3 0.3 Metal4 0.3 Metal5 0.6}
# multi-cut supply hooks (hookup.py third path): 1.2 um wire on every layer, 2 x 2 cut vias (4.5 / 4 ohm, 22 mA per transition at MANDATE 2)
set mcw [expr {[info exists ::env(HOOKMC_W)] ? $::env(HOOKMC_W) : 1.2}]
set mcv {}
set mcv {HMC_Via1_2X2 HMC_Via2_2X2 HMC_Via3_2X2 HMC_Via4_2X2}   ;# hookmc_vias.lef: 0.06 um enclosure all round (techlef ViaN_2X2_* have 0 on one axis: V3.3b)
create_ndr -name HOOKMC -width "Metal2 $mcw Metal3 $mcw Metal4 $mcw Metal5 $mcw" -spacing {Metal2 0.3 Metal3 0.3 Metal4 0.3 Metal5 0.6} -via $mcv
# narrow-pin multi-cut hook (v5 item 6a, wired detect.VSS): 0.44 um Metal5 matches pin pitch beside URX_N, 2 x 2 vias at grid joint
create_ndr -name HOOKMC_N -width {Metal2 0.56 Metal3 0.56 Metal4 0.56 Metal5 0.44} -spacing {Metal2 0.3 Metal3 0.3 Metal4 0.3 Metal5 0.6} -via $mcv
create_ndr -name LOSH -width {Metal1 0.56 Metal2 0.56 Metal3 0.56 Metal4 0.56 Metal5 0.9} -spacing {Metal1 1.2 Metal2 1.2 Metal3 1.2 Metal4 1.2 Metal5 1.2}
create_ndr -name SPC2 -spacing {Metal1 0.56 Metal2 0.56 Metal3 0.56 Metal4 0.56 Metal5 0.92} -width {Metal1 0.23 Metal2 0.28 Metal3 0.28 Metal4 0.28 Metal5 0.44}
create_ndr -name SPC3 -spacing {Metal1 1.12 Metal2 1.12 Metal3 1.68 Metal4 1.68 Metal5 1.84} -width {Metal1 0.23 Metal2 0.28 Metal3 0.28 Metal4 0.28 Metal5 0.44}
create_ndr -name SPC4 -spacing {Metal1 1.40 Metal2 1.40 Metal3 1.96 Metal4 1.96 Metal5 2.00} -width {Metal1 0.23 Metal2 0.28 Metal3 0.28 Metal4 0.28 Metal5 0.44}
set sigw_m1w_ [expr {[info exists ::env(SIGW_M1W)] ? $::env(SIGW_M1W) : 0.84}]
create_ndr -name SIGW -width [list Metal1 $sigw_m1w_ Metal2 0.84 Metal3 1.12 Metal4 1.12 Metal5 1.32] -spacing {Metal1 0.56 Metal2 0.56 Metal3 0.56 Metal4 0.56 Metal5 0.92} -via $mcv
create_ndr -name SIGW_LNA -width {Metal1 1.12 Metal2 1.12 Metal3 2.24 Metal4 2.24 Metal5 2.64} -spacing {Metal1 0.56 Metal2 0.56 Metal3 0.56 Metal4 0.56 Metal5 0.92} -via $mcv
set PA {-via_in_pin_bottom_layer Metal2 -via_in_pin_top_layer Metal5}
if {[info exists ::env(PA_ONLY)]} { assign_classes; pin_access {*}$PA -verbose 0; puts "PA CLEAN"; exit }
set_global_routing_layer_adjustment $LAYERS [expr {[info exists ::env(GR_ADJ)] ? $::env(GR_ADJ) : 0.15}]   ;# GR_ADJ: capacity held back from the global route (default 0.15)
# v7 Item 2: wired SIGW rules go on before global_route so the guides are sized for the wide wire (assign_classes,
# after the guides, re-assigns the same rule; rf keeps its v6 order)
if {[info exists ::env(CHIP)] && $::env(CHIP) eq "wired" && [file exists /run/sigw.txt]} {
  set fp_ [open /run/sigw.txt r]
  foreach n_ [split [read $fp_] "\n"] { if {$n_ != "" && [get_nets -quiet $n_] != ""} { assign_ndr -ndr SIGW -net $n_; puts "SIGW pre-GR $n_" } }
  close $fp_
}
global_route -congestion_iterations 30 -congestion_report_file /run/route/congestion.rpt -allow_congestion -verbose
write_guides /run/route/route.guide
write_def /run/route/groute.def
if {[info exists ::env(GR_ONLY)]} { puts "GR ONLY"; exit }
# v8 Item 2: DRT detours SIGW nets onto Metal1 outside their M2-M5 guides (the -clock layer range binds only the
# global route). SIGW_M1OBS=1 puts a Metal1 obstruction on every SIGW guide box that lies outside all instance
# outlines (the top-level channels), so no net can use Metal1 where the wide nets run. SIGW_M1OBS=2: every guide box except
# over por (the only macro with a Metal1-only signal pin); macro-internal Metal1 is already blocked by the LEF OBS.
if {[info exists ::env(SIGW_M1OBS)] && $::env(SIGW_M1OBS) && [file exists /run/sigw.txt]} {
  set blk_ [ord::get_db_block]
  set m1_ [[ord::get_db_tech] findLayer Metal1]
  set sig_ {}
  set fp_ [open /run/sigw.txt r]; foreach n_ [split [read $fp_] "\n"] { if {$n_ != ""} { dict set sig_ $n_ 1 } }; close $fp_
  set boxes_ {}
  foreach inst_ [$blk_ getInsts] { set mn_ [[$inst_ getMaster] getName]; if {$mn_ eq "pt_pdn" || ($::env(SIGW_M1OBS) == 2 && $mn_ ne "por")} { continue }; set b_ [$inst_ getBBox]; lappend boxes_ [list [$b_ xMin] [$b_ yMin] [$b_ xMax] [$b_ yMax]] }
  set fp_ [open /run/route/route.guide r]; set cur_ ""; set nobs_ 0
  while {[gets $fp_ l_] >= 0} {
    set l_ [string trim $l_]
    if {$l_ eq "(" || $l_ eq ""} { continue }
    if {$l_ eq ")"} { set cur_ ""; continue }
    set f_ [split $l_]
    if {[llength $f_] == 1} { set cur_ $l_; continue }
    if {$cur_ eq "" || ![dict exists $sig_ $cur_]} { continue }
    lassign $f_ x1 y1 x2 y2
    if {[info exists ::env(SIGW_M1HALO)]} { set h_ [expr {int($::env(SIGW_M1HALO) * [$blk_ getDbUnitsPerMicron])}]; set x1 [expr {$x1-$h_}]; set y1 [expr {$y1-$h_}]; set x2 [expr {$x2+$h_}]; set y2 [expr {$y2+$h_}] }
    set hit_ 0
    foreach b_ $boxes_ { lassign $b_ a b c d; if {$x1 < $c && $x2 > $a && $y1 < $d && $y2 > $b} { set hit_ 1; break } }
    if {!$hit_} { odb::dbObstruction_create $blk_ $m1_ $x1 $y1 $x2 $y2; incr nobs_ }
  }
  close $fp_
  puts "SIGW M1 obstructions: $nobs_"
}

# v8 Item 2: DRT_BOTTOM=Metal2 keeps every detailed route off Metal1 (the only M1-only signal pin is por; DRT reaches it with a via)
if {[info exists ::env(DRT_BOTTOM)]} { set_routing_layers -signal $::env(DRT_BOTTOM)-Metal5 -clock $::env(DRT_BOTTOM)-Metal5; puts "DRT layers: $::env(DRT_BOTTOM)-Metal5" }
# antenna margin (v0 precheck 2026-11-29: the KLayout deck flagged ANT.16_ii_ANT.3 on wrx_cap -> wire_rx_edge[8] / wire_rx_word[8] that OpenROAD passed at margin 0)
set ANT_MARGIN [expr {[info exists ::env(ANT_MARGIN)] ? $::env(ANT_MARGIN) : 100}]
# pt_rf v0 was routed with the earlier repair (no margin, 3 iterations); pt_wired v0 with margin 100, 10 iterations
if {[info exists ::env(CHIP)] && $::env(CHIP) eq "rf" && ![info exists ::env(ANT_MARGIN)]} { set ANT_OPTS {-iterations 3} } else { set ANT_OPTS [list -ratio_margin $ANT_MARGIN -iterations 10] }
# antenna: layer jumpers on the global routes of long top-level nets (no diode cells: the top has no rows)
if {[catch {repair_antennas -jumper_only {*}$ANT_OPTS} err]} { puts "ANTENNA REPAIR skipped: $err" }
assign_classes
set iters [expr {[info exists ::env(DRT_ITERS)] ? $::env(DRT_ITERS) : 64}]
detailed_route {*}$PA -output_drc /run/route/drt.rpt -output_maze /run/route/maze.log -droute_end_iter $iters -verbose 1 \
  -save_guide_updates
# antenna: a second jumper pass on the detailed routes (the global-route pass misses nets whose layer use changes in DRT)
write_def /run/route/routed.def
if {![info exists ::env(NO_ANT2)]} {
  # the second pass is optional: a failure (e.g. DRT-1231 pin without access point) keeps the first result written above
  # a pin whose access was recomputed after the jumpers can lose its only access point (DRT-1231, pdn/HK170 under two
  # crossing signal nets, 2026-11-25): retry once on the pin access of the first pass (-no_pin_access)
  set ok 0
  if {[catch {repair_antennas -jumper_only {*}$ANT_OPTS} err]} { puts "ANTENNA PASS 2 repair failed: $err" } else {
    if {![catch {detailed_route {*}$PA -output_drc /run/route/drt2.rpt -droute_end_iter 16 -verbose 1} err]} { set ok 1 } else {
      puts "ANTENNA PASS 2 retry without pin access: $err"
      if {![catch {detailed_route {*}$PA -no_pin_access -output_drc /run/route/drt2.rpt -droute_end_iter 16 -verbose 1} err]} { set ok 1 }
    }
  }
  if {$ok} { file rename -force /run/route/drt2.rpt /run/route/drt.rpt; write_def /run/route/routed.def; puts "ANTENNA PASS 2 done" } else {
    puts "ANTENNA PASS 2 failed, first routing kept: $err"
  }
}
catch {check_antennas -report_file /run/route/antenna.rpt}
puts "ROUTE DONE"
