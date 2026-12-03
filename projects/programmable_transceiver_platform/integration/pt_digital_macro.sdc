# Timing constraints for the hardened core digital macro pt_digital_macro
# (rtl/pt_digital_macro.sv; flow verification/run_digital_hardening.sh).
#
# Clock targets (ns). Override any period by setting the Tcl variable before sourcing
# (verification/digital_hardening/sta_signoff.tcl re-sources this file at other rates).
#   sclk      SPI SCLK. Requirement: <= 5 MHz (spec/tapeout-plan.md, block-diagram.md, fpga-connection-plan.md;
#             bring-up <= 1 MHz). Constrained at 5 MHz = 200 ns. Mode 0 makes the register-file write (data
#             validation on the last data bit) and the read response a HALF-period path (100 ns at 5 MHz;
#             the write validation needs ~36 ns post-route at ss_032C_3v15). The address/command decode is
#             multicycle (pt_spi cmd_r/rd_addr) and reads use registered candidates. The former 10 MHz
#             constraint (a margin choice with no spec basis) was missed by 0.54 ns post-CTS at 71 %
#             utilisation; 10 MHz is not a requirement and is reported as fmax only. The simulation benches
#             clock SCLK at 10 MHz. PT_SCLK_PERIOD=<ns> (run_digital_hardening.sh passes it on) overrides.
#             Bounds of quasi-static crossings into SCLK stay at 100 ns (SCLK_XING below).
#   ref       reference into the calibrator (REF_IN after the clocktree; the calibrator is a
#             slow SAR, any slower reference is fine). 100 MHz.
#   hword     host DDR clock from the clocktree (transport rework 2026-11-10): line/16, or the fixed
#             156.25 MHz host option (IX-2); one 10-bit word per pin per EDGE (312.5 Mword/s). No
#             macro logic runs at the 312.5 MHz word rate (in-window ss Liberty: a reset flop alone
#             needs ~3 ns). hddr = hword after the reduced-rate select (pad-edge DDR launch and
#             gearboxes), hcore = hddr/2 (78.125 MHz: the whole 40-bit transport core).
#   h2d       forwarded H2D_CLK pin clock: DDR = hddr rate (one word per edge), SDR = 2 x hddr
#             (reduced rates only). Constrained as DDR.
#   wtx       wired TX 40-bit quad clock (AC-1 S3): pt_wiredtx WORD_CLK40, line/40: 62.5 MHz at
#             2.5 Gb/s, constrained at 12.3 ns = 3.24 Gb/s (IX-1 continuous range top; IX-2 3.0/3.125
#             Gb/s with the 8b/10b offload).
#   wstb/wrx  wired RX (W7-GEAR): wstb = pt_wrx_cap r7 WSTB at the port wire_rx_wstb, one rising edge per
#             20-bit word (20 UI), WSTB_PERIOD 6.0 ns (ring 834 MHz quarter rate; 8.0 ns at the WT21
#             625 MHz cap). wrx = WSTB / 2 generated at the kept gear toggle flop wgear.t_ff (the 40-bit
#             word domain: pt_wrx_ctl, pt_wrx_lane, pt_usb RX, pattern checker, ingress FIFO), 12.0 ns.
#   rftx/rfrx RF sample clocks: 50 MHz (covers the 40 MS/s stretch profile).
#   ctw       pt_clocktree_slow word-divider clock (pt_prescale CK_OUT, <=156.25 MHz).
#   ctref     word reference into pt_clocktree_slow = ctw/10 (modulus 10).
#   ctdet     detector divider input clock (prescaled), 156.25 MHz.
#   fc0..fc5  frequency-counter sources (pt_freq_count, P3-7): ring FBCKs (VCO/16 <= ~69 MHz), ring_osc,
#             vco_replica, aosc (~35-56 MHz), LC prescale; constrained at 156.25 MHz (FC_PERIOD) except
#             OBS-2: fc2 (ring_osc, 165-260 MHz) at FC_FAST_PERIOD 3.6 ns (278 MHz). It reaches the counters
#             only through one kept toggle flop (fc_half2, generated clock fc2h = /2), whose only source-rate path is
#             its own clk -> Q -> inverter -> D loop; every counter flop runs at <= 139 MHz (inside FC_PERIOD). STA
#             argument: the toggle loop is ~3.0 ns at in-window ss (dffrnq_4 clk->Q ~2.4 ns + inverter + setup;
#             +0.54 ns slack at 3.6 ns on the yosys netlist) and the ring is slowest at ss (165 MHz, 6 ns); it reaches
#             255-260 MHz only at ff, where the flop is ~2x faster. fc3 (vco_replica OUT = VCO/16, <= ~69 MHz) stays
#             at FC_PERIOD, undivided.
#   dring     OBS-14 standard-cell ring (pt_dig_ring, clock defined at the enable NAND output, loop arc A2 -> ZN
#             disabled): DRING_PERIOD 5.0 ns (200 MHz; estimate ~54 MHz ss, ~120 MHz ff), generated dringh = /2
#             at dring_half (frequency-counter source 7).
#             All sources reach the counters through a stopped-only select mux: logically exclusive.
# Chip configuration (split, SPL-7): PT_CHIP in the environment (rf | wired; unset = both halves, module benches).
# Only the checks that require a block of one chip depend on it; constraints on absent logic match nothing.
# Every tool that reads this SDC on a chip netlist must set PT_CHIP (run_digital_hardening.sh passes it to its
# containers); with it unset an rf netlist stops at the wrx synchronizer check.
set PT_CHIP_NAME both
if {[info exists ::env(PT_CHIP)]} { set PT_CHIP_NAME $::env(PT_CHIP) }
if {[lsearch -exact {rf wired both} $PT_CHIP_NAME] < 0} {error "PT_CHIP must be rf, wired or unset"}
# Experiment hook: PT_SCLK_PERIOD in the environment overrides the SCLK constraint (area/closure studies).
if {[info exists ::env(PT_SCLK_PERIOD)]} { set SCLK_PERIOD $::env(PT_SCLK_PERIOD) }
# W7-GEAR: a caller that sets only WRX_PERIOD (sta_signoff fmax sweep) sets the WSTB period to half of it.
if {[info exists WRX_PERIOD] && ![info exists WSTB_PERIOD]} { set WSTB_PERIOD [expr {$WRX_PERIOD / 2.0}] }
# HL-06 / OBS-2 (macro batch 2026-11-28): fc2 (ring_osc) period per timing corner. The ring and the toggle flop are on the
# same die at the same corner: at ss the ring is at most ~200 MHz up to the 3.50 V trim (165 MHz at ss nominal,
# analog/timing/README.md), so the ss checks use 5.0 ns; 3.6 ns (278 MHz, the ff ring + margin) stays for ff and tt.
set pt_fc_corner ss_window
if {[info exists PT_TIMING_CORNER]} { set pt_fc_corner $PT_TIMING_CORNER } elseif {[info exists ::env(PT_TIMING_CORNER)]} { set pt_fc_corner $::env(PT_TIMING_CORNER) }
if {![info exists FC_FAST_PERIOD] && [string match ss* $pt_fc_corner]} { set FC_FAST_PERIOD 5.4 }   ;# ss ring 183.1 MHz at 3.50 V (bring-up table)
# tt: the ring is at most ~220 MHz at tt up to 3.50 V (analog/timing README ring_osc 211 MHz tt, bring-up table 220.3 at 3.50 V)
if {![info exists FC_FAST_PERIOD] && $pt_fc_corner eq "tt"} { set FC_FAST_PERIOD 4.4 }
foreach {v d} {SCLK_PERIOD 200.0 REF_PERIOD 10.0 HWORD_PERIOD 6.4 WTX_PERIOD 12.3 WSTB_PERIOD 6.0
               RFTX_PERIOD 20.0 RFRX_PERIOD 20.0 CTW_PERIOD 6.4 CTDET_PERIOD 6.4 FC_PERIOD 6.4
               FC_FAST_PERIOD 3.6 DRING_PERIOD 5.0} {
    if {![info exists $v]} { set $v $d }
}
# HOST_RATE_DIV: reduced-rate fallback mode (see hddr below); the forwarded H2D clock follows it.
if {![info exists HOST_RATE_DIV]} {
    set HOST_RATE_DIV 1
    if {[info exists ::env(PT_HOST_RATE_DIV)]} { set HOST_RATE_DIV $::env(PT_HOST_RATE_DIV) }
}
if {[lsearch -exact {1 2 4} $HOST_RATE_DIV] < 0} {error "HOST_RATE_DIV must be 1, 2 or 4"}
set WRX_PERIOD [expr {2.0 * $WSTB_PERIOD}]
set SCLK_XING [expr {$SCLK_PERIOD < 100.0 ? $SCLK_PERIOD : 100.0}]
set HDDR_PERIOD [expr {$HOST_RATE_DIV * $HWORD_PERIOD}]
set HCORE_PERIOD [expr {2.0 * $HDDR_PERIOD}]
# HLINK_PERIOD: the word time (half a DDR period); kept as a variable for the reports only.
set HLINK_PERIOD [expr {$HDDR_PERIOD / 2.0}]
if {![info exists H2D_PERIOD]}   { set H2D_PERIOD $HDDR_PERIOD }
if {![info exists CTREF_PERIOD]} { set CTREF_PERIOD [expr {10.0 * $CTW_PERIOD}] }

# This custom SDC replaces the flow's base.sdc. Apply electrical limits here
# as well as in the flow configuration so repair sees the intended load/slew
# limits. Standalone STA uses the same defaults; flow overrides remain explicit.
# Limits are AT ss_032C_3v15 (the flow's repair corner since 2026-11-11). Measured on the AC-1 netlist
# (repair_design after global placement, 1716x1455): 1.0 ns -> +151 % cell area (120 % utilization,
# illegal), 1.8 ns -> +57 % (75 %), 2.0 ns -> +48 % (71 %), 2.5 ns / 0.2 pF -> +36 % (65 %). The
# electrical limit only bounds non-critical nets; critical paths are sized by repair_timing at ss.
# Run TC1 at 2.5 ns / 0.2 pF ended at ~71 % utilization and detailed routing stalled (31.7k DRCs after
# 8 iterations; AC1_R4 at 62 % reached 0 by iteration 6), so the limit is 3.0 ns / 0.25 pF (about the
# former tt 2.0 ns limit expressed at ss).
foreach {constraint_variable constraint_command constraint_default} {
    MAX_TRANSITION_CONSTRAINT set_max_transition 3.0
    MAX_CAPACITANCE_CONSTRAINT set_max_capacitance 0.25
    MAX_FANOUT_CONSTRAINT set_max_fanout 12
} {
    set constraint_value $constraint_default
    if {[info exists ::env($constraint_variable)]} {
        set constraint_value $::env($constraint_variable)
    }
    $constraint_command $constraint_value [current_design]
}

create_clock -name sclk  -period $SCLK_PERIOD  [get_ports spi_sclk]
create_clock -name ref   -period $REF_PERIOD   [get_ports ref_clk]
create_clock -name hword -period $HWORD_PERIOD [get_ports host_word_clk]
# H2D pin clock (TC13 pad-edge capture block, rtl/pt_host_link.sv pt_h2d_gearbox): the port clock
# h2d_pin is the reference of the pin input delays; it reaches the 30 pin-capture flops through the
# kept, hand-placed cap_root buffer (generated clock h2d_cap) and the rest of the domain through
# core_root behind it (generated clock h2d, the CTS tree). Both are divide-by-1 copies with
# propagated latency from the port, so the capture window and every h2d_cap -> h2d transfer are timed
# with the real insertion delays (no relaxation).
create_clock -name h2d_pin -period $H2D_PERIOD [get_ports h2d_clk]
set h2d_cap_root [get_pins -quiet -hierarchical *host.h2d.cap_root.cell/Z]
set h2d_core_root [get_pins -quiet -hierarchical *host.h2d.core_root.cell/Z]
if {[llength $h2d_cap_root] != 1 || [llength $h2d_core_root] != 1} {error "Expected the H2D cap_root and core_root buffers"}
create_generated_clock -name h2d_cap -source [get_ports h2d_clk] -divide_by 1 $h2d_cap_root
create_generated_clock -name h2d -master_clock h2d_cap -source $h2d_cap_root -divide_by 1 $h2d_core_root
create_clock -name wtx   -period $WTX_PERIOD   [get_ports wire_tx_clk]
# W7-GEAR: WSTB at the port; wrx = WSTB / 2 at the gear's kept toggle flop (rtl/pt_boundary.sv pt_wrx_gear). The 40-bit
# registers wgear.dx_s / wgear.ewx_s are loaded only at the WSTB rises where wrx falls (gear enable te = 1) and are captured
# at the next rise of wrx one WSTB period later: setup is a single WSTB period (OpenSTA's worst launch edge already),
# hold is checked one wrx period earlier (multicycle hold 1 below), not against the same WSTB edge.
create_clock -name wstb  -period $WSTB_PERIOD  [get_ports wire_rx_wstb]
set wrx_q [get_pins -quiet -hierarchical *wgear.t_ff.cell/Q]
if {[llength $wrx_q] != 1} {error "Expected one wired RX gear toggle flop wgear.t_ff (W7-GEAR)"}
create_generated_clock -name wrx -master_clock wstb -source [get_ports wire_rx_wstb] -divide_by 2 $wrx_q
# SP-03 TX interpolator mode (rtl/pt_interp2x.sv, digital.transport_config.tx_interp, stopped-only):
# PT_TX_INTERP 0 (bypass, reset): rf_tx_clk at RFTX_PERIOD clocks the core's RF TX side directly.
# PT_TX_INTERP 1 (halfband): rf_tx_clk is the 80 MHz DAC clock and the core RF TX side, playback
# memory and interpolator FIR run on rfhalf = rf_tx_clk / 2. Each setting is a separate STA mode.
if {![info exists PT_TX_INTERP]} {
    set PT_TX_INTERP 0
    if {[info exists ::env(PT_TX_INTERP)]} { set PT_TX_INTERP $::env(PT_TX_INTERP) }
}
if {$PT_TX_INTERP} { set RFTX_PERIOD 12.5 }
create_clock -name rftx  -period $RFTX_PERIOD  [get_ports rf_tx_clk]
set RF_CORE_MASTER rftx
set RF_CORE_SOURCE [get_ports rf_tx_clk]
set interp_mux [get_pins -quiet -hierarchical *interp.core_clock_mux.cell/S]
if {[llength $interp_mux]} {
    set_case_analysis [expr {$PT_TX_INTERP ? 1 : 0}] $interp_mux
    if {!$PT_TX_INTERP} {
        # bypass: the FIR registers are unused (samples pass combinationally); no timing on them
        set_false_path -to [get_cells -quiet -hierarchical {*interp.x* *interp.mid_q* *interp.lane* *interp.v* *interp.y* *interp.yv*}]
        # ... and nothing they launch is used: out_sample/out_valid = in_sample/in_valid (halfband = 0)
        set_false_path -from [get_cells -quiet -hierarchical {*interp.x* *interp.mid_q* *interp.lane* *interp.v* *interp.y* *interp.yv*}]
    }
    if {$PT_TX_INTERP} {
        set hb [get_pins -hierarchical *interp.half_clock_buf.cell/Z]
        create_generated_clock -name rfhalf -source [get_ports rf_tx_clk] -divide_by 2 $hb
        set RF_CORE_MASTER rfhalf
        set RF_CORE_SOURCE $hb
    }
}
create_clock -name rfrx  -period $RFRX_PERIOD  [get_ports rf_rx_clk]
create_clock -name ctw   -period $CTW_PERIOD   [get_ports ct_wclk]
# r6 (mode-walk rework): pt_clocktree_slow left the macro; ct_ref_clk / ct_det_clk_in no longer exist. The detector
# divider (pt_det_clk) runs on ct_wclk (clock ctw).
proc pt_cells_early {pattern} { return [get_cells -quiet $pattern] }
# Reduced-rate fallback (debug.host_link.rate, rtl/pt_host_link.sv pt_host_rate_clock). The host
# link and the whole transport core run from hddr = hword / HOST_RATE_DIV, selected by two kept
# mux2 cells. Each setting is a separate STA mode: HOST_RATE_DIV 1 (reset, full rate), 2 or 4.
# The mux selects are case-analysed so exactly one source reaches hddr per mode.
set rate_mux [get_pins -quiet -hierarchical *host_rate.rate_clock_mux/Z]
if {[llength $rate_mux] != 1} {error "Expected one host rate clock mux"}
set_case_analysis [expr {$HOST_RATE_DIV == 1 ? 0 : 1}] [get_pins -hierarchical *host_rate.rate_clock_mux/S]
set_case_analysis [expr {$HOST_RATE_DIV == 4 ? 1 : 0}] [get_pins -hierarchical *host_rate.rate_slow_mux/S]
create_generated_clock -name hddr -source [get_ports host_word_clk] -divide_by $HOST_RATE_DIV $rate_mux
# SDR forwarded-clock word clock (2 x hddr; equals hword at full and div2 rate, hword/2 at div4).
set word_mux [get_pins -quiet -hierarchical *host_rate.word_clock_mux/Z]
if {[llength $word_mux] == 1} {
    set_case_analysis [expr {$HOST_RATE_DIV == 4 ? 1 : 0}] [get_pins -hierarchical *host_rate.word_clock_mux/S]
    create_generated_clock -name hsdr -source [get_ports host_word_clk] -divide_by [expr {$HOST_RATE_DIV == 4 ? 2 : 1}] $word_mux
}
# HOST_RATE_FSM (DIG-08a, macro batch 2026-11-28): the rate-switch FSM of pt_host_rate_clock updates only on its 1-in-4
# clock enable (ce, a registered decode of the div counter), so every path between its flops has 4 hword cycles.
# div, ce and the rate synchronizer stay single-cycle. Synthesis names the FSM flops after the kept select inputs they drive (host_rate.ce_sel.a[*]). hold_n keeps its own cut to the other clocks (1c below).
set hr_fsm {}
foreach pat {*host_rate.rate_q* *host_rate.want* *host_rate.ne* *host_rate.gap* *host_rate.cur* *host_rate.hold_n* *host_rate.ce_sel.a*} {
    set hr_fsm [concat $hr_fsm [pt_cells_early $pat]]
}
if {[llength $hr_fsm] < 9} {
    puts "pt_digital_macro.sdc: ERROR: host_rate FSM flops found: [llength $hr_fsm] (expected >= 9)"
    if {![info exists ::env(PT_SDC_LENIENT)]} { error "host_rate FSM flops not found" }
}
if {[llength $hr_fsm]} {
    set_multicycle_path -setup 4 -from $hr_fsm -to $hr_fsm
    set_multicycle_path -hold 3 -from $hr_fsm -to $hr_fsm
}
# AC-1 core clock (rtl/pt_host_link.sv pt_host_divider): one hddr toggle flop behind a kept root
# buffer; every hcore edge coincides with a rising hddr edge, as the generated-clock waveform states.
set core_root [get_pins -quiet -hierarchical *host.divider.core_root.cell/Z]
if {[llength $core_root] != 1} {error "Expected one hcore divider root"}
create_generated_clock -name hcore -source $rate_mux -divide_by 2 $core_root
set host_clks {hddr hcore}
if {[llength [get_clocks -quiet hsdr]]} { lappend host_clks hsdr }
# D2H 4:1 gearbox and ping-pong hand-over (DG8-6): the hold register x (hddr) loads one of the two
# hcore ping-pong entries (host.pingpong.pp0 / pp1) only on the hddr edges that coincide with hcore
# rising edges, and only the entry written two hcore edges earlier, which that same edge overwrites:
# setup four hddr periods (25.6 ns at the full rate), hold against the overwrite at the read edge
# (proof: verification/formal/pt_d2h_gearbox_fv.sv, `make transceiver-pair-word-formal`).
set gearbox_regs [get_cells -of_objects [get_pins -hierarchical *host.gearbox.x*/Q]]
if {[llength $gearbox_regs] != 40} {error "Expected 40 D2H gearbox hold registers ([llength $gearbox_regs])"}
set_multicycle_path 4 -setup -end -from [get_clocks hcore] -to $gearbox_regs
set_multicycle_path 3 -hold -end -from [get_clocks hcore] -to $gearbox_regs
# ODDR launch (TC13 r4): the falling launch flop lf takes the per-lane register hr directly (no x / f3
# path into lf any more: the former 1.5-period multicycle is gone). hr (rising, on the hio_s clock net)
# loads from the ping-pong entry on exactly the edges where x does (same load[] / rsel[] condition), so
# it takes the same four-period crossing; its other terms (x, f3, lp, rsel) are full-period hddr paths.
set hr_regs [get_cells -of_objects [get_pins -hierarchical *host.gearbox.lq*.hr*/Q]]
if {[llength $hr_regs] != 10} {error "Expected 10 D2H ODDR hr registers ([llength $hr_regs])"}
set_multicycle_path 4 -setup -end -from [get_clocks hcore] -to $hr_regs
set_multicycle_path 3 -hold -end -from [get_clocks hcore] -to $hr_regs
# Ping-pong read select (pt_ddr_phase rsel): it changes only on load edges and is used only on the next load
# edge, two hddr periods later (proof: the rsel assertion in pt_d2h_gearbox, `ifdef FORMAL).
set rsel_regs {}
foreach c [get_cells -hierarchical -quiet -filter "ref_name =~ *__dff*" *rsel*] {
    if {[string match {*host.gearbox.phases*phase/rsel*} [get_full_name $c]]} { lappend rsel_regs $c }
}
if {[llength $rsel_regs] != 10} {error "Expected 10 D2H ping-pong read-select flops ([llength $rsel_regs])"}
set_multicycle_path 2 -setup -from $rsel_regs -to [concat $gearbox_regs $hr_regs]
set_multicycle_path 1 -hold -from $rsel_regs -to [concat $gearbox_regs $hr_regs]
# H2D: the falling-word hold register fh is written into the quad FIFO memory on the rising edge
# 1.5 periods after it was written (proof: verification/formal/pt_h2d_gearbox_fv.sv).
set fh_regs [get_cells -of_objects [get_pins -hierarchical *host.h2d.fh*/Q]]
set h2d_mem [get_cells -of_objects [get_pins -hierarchical *host.h2d.mem*/Q]]
if {[llength $fh_regs] != 20} {error "Expected 20 H2D falling hold registers ([llength $fh_regs])"}
if {[llength $h2d_mem] != 320} {error "Expected 320 H2D quad FIFO bits ([llength $h2d_mem])"}
set_multicycle_path 2 -setup -end -from $fh_regs -to $h2d_mem
set_multicycle_path 1 -hold -end -from $fh_regs -to $h2d_mem
# Reset release into the host link's falling-edge flops (q_f, c_f, f, fh and the phase copies
# nsel) is a half-period recovery path that may resolve on either of two falling edges; the design
# is insensitive to which (all those flops and their sources are zero then; the D2H proof covers a
# one-edge-late release). Not timed.
set nrn {}
foreach c [get_cells -hierarchical -quiet -filter "ref_name =~ *__dffnrnq*"] {
    if {[string match *host.* [get_full_name $c]]} { lappend nrn [get_pins -of_objects $c -filter "lib_pin_name == RN"] }
}
if {[llength $nrn]} { set_false_path -to $nrn }
# Shared ingress bank (exclusive owners, like egress below): its write clock is the selected
# owner's input clock after one physical mux.
set ingress_clks {}
set ingress_mux [get_pins -quiet -hierarchical *ingress_clock_mux.cell/Z]
if {[llength $ingress_mux]} {
    if {[llength $ingress_mux] != 1} {error "Expected one shared ingress clock mux"}
    create_generated_clock -name ingress_wrx -master_clock wrx -source $wrx_q -combinational $ingress_mux
    create_generated_clock -name ingress_rfrx -master_clock rfrx -source [get_ports rf_rx_clk] -combinational -add $ingress_mux
    set ingress_clks {ingress_wrx ingress_rfrx}
    set_clock_groups -logically_exclusive -group ingress_wrx -group ingress_rfrx
    set_false_path -from [get_clocks rfrx] -to [get_clocks ingress_wrx]
    set_false_path -from [get_ports {wire_rx_word* wire_rx_edge*}] -to [get_clocks ingress_rfrx]
} elseif {$PT_CHIP_NAME eq "wired"} {
    # pt_wired: no ingress clock mux (pt_core INGRESS_MUX = 0); the bank's write side is in the wrx domain
    set ingress_clks {wrx}
}
# The egress bank is shared by stopped-only exclusive owners. Define clocks
# after its physical mux so only these local alternatives are exclusive;
# both primary wired/RF clocks may continue running elsewhere in the macro.
set egress_clks {}
set egress_mux [get_pins -quiet -hierarchical *core.egress_clock_mux.cell/Z]
if {[llength $egress_mux]} {
    if {[llength $egress_mux] != 1} {error "Expected one shared egress clock mux"}
    create_generated_clock -name egress_wtx -master_clock wtx -source [get_ports wire_tx_clk] -combinational $egress_mux
    create_generated_clock -name egress_rftx -master_clock $RF_CORE_MASTER -source $RF_CORE_SOURCE -combinational -add $egress_mux
    set egress_clks {egress_wtx egress_rftx}
    set_clock_groups -logically_exclusive -group egress_wtx -group egress_rftx
    # Inactive outputs and count/empty paths are gated by the same stopped
    # owner that selects the clock. Never cut primary wtx/rftx globally.
    set_false_path -from [get_clocks egress_wtx] -to [get_clocks rftx]
    set_false_path -from [get_clocks egress_rftx] -to [get_clocks wtx]
    set_false_path -from [get_clocks egress_wtx] -to [get_ports rf_tx_sample*]
    set_false_path -from [get_clocks egress_rftx] -to [get_ports wire_tx_data*]
}
set fc_clks {}
for {set i 0} {$i < 6} {incr i} {
    # fc_src[4] is the always-on oscillator (40-60 MHz, analog/timing/README.md): it also clocks the supply / clock
    # monitor (rtl/pt_monitor.sv), so it gets its own period, 16.0 ns = 62.5 MHz (the fastest oscillator + 4 %).
    # OBS-2: fc_src[2] (ring_osc) at FC_FAST_PERIOD; it clocks only its /2 flop.
    create_clock -name fc$i -period [expr {$i == 4 ? 16.0 : $i == 2 ? $FC_FAST_PERIOD : $FC_PERIOD}] [get_ports "fc_src\[$i\]"]
    lappend fc_clks fc$i
}
# OBS-2 /2 toggle flop (pt_clock_dff fc_half2) and OBS-14 ring (pt_dig_ring dring + dring_half).
# fc_master(i): the clock that reaches the counters' select mux for source code i+1.
array set fc_master {0 fc0 1 fc1 3 fc3 4 fc4 5 fc5}
foreach {i h} {2 fc2h} {
    set q [get_pins -quiet -hierarchical "*fc_half$i.cell/Q"]
    if {[llength $q] != 1} {error "Expected one frequency-counter /2 flop fc_half$i (OBS-2)"}
    create_generated_clock -name $h -master_clock fc$i -source [get_ports "fc_src\[$i\]"] -divide_by 2 $q
    lappend fc_clks $h
    set fc_master($i) $h
}
set dring_z [get_pins -quiet -hierarchical "*dring.en_nand/ZN"]
set dring_q [get_pins -quiet -hierarchical "*dring_half.cell/Q"]
if {[llength $dring_z] != 1 || [llength $dring_q] != 1} {error "Expected one ring-oscillator NAND (dring.en_nand) and /2 flop (dring_half) (OBS-14)"}
# The combinational loop is broken at the NAND feedback input; the clock starts at the NAND output. The enable input
# (A1) is an SCLK-static register level (debug.replica.dig_ring_enable, update stopped).
set_disable_timing -from A2 -to ZN [get_cells -quiet -hierarchical "*dring.en_nand"]
create_clock -name dring -period $DRING_PERIOD $dring_z
create_generated_clock -name dringh -master_clock dring -source $dring_z -divide_by 2 $dring_q
lappend fc_clks dring dringh
set fc_master(6) dringh
# pt_freq_count block clocks (2026-11-10 timing rework): the Johnson counter MSB, through the kept
# buffer blk_clock_buf, is the source divided by 8 (50 % duty); it clocks the two Gray block counters
# (ha on its fall, hb on its rise). One generated clock per instance and per selectable source.
set fc_groups {}
for {set i 0} {$i < 7} {incr i} {
    set grp [list $fc_master($i)]
    if {$i == 2} { lappend grp fc$i }
    if {$i == 6} { lappend grp dring }
    set msrc [expr {[string match fc? $fc_master($i)] ? [get_ports "fc_src\[$i\]"] :
                    $i == 2 ? [get_pins -hierarchical "*fc_half2.cell/Q"] : $dring_q}]
    foreach inst {fca fcb} {
        set b [get_pins -quiet -hierarchical "*${inst}.blk_clock_buf.cell/Z"]
        if {[llength $b] == 1} {
            create_generated_clock -name ${inst}_blk$i -master_clock $fc_master($i) -source $msrc \
                -divide_by 8 -add $b
            lappend grp ${inst}_blk$i
            lappend fc_clks ${inst}_blk$i
        }
    }
    lappend fc_groups -group $grp
}
set_clock_groups -logically_exclusive {*}$fc_groups
# ---------------- Monitor time base (monitor.config.timebase, rtl/pt_digital_macro.sv mon_div / mon_mux) ----------------
# The supply / clock monitor's clock is one kept mux: I0 = fc_src[4] (clock fc4, always-on oscillator), I1 = the
# transport core clock divided by 2 by the kept toggle flop mon_div (pt_clock_dff): generated clock mon_host =
# hcore / 2 (25.6 ns at the full host rate), defined at the flop's Q and sourced at the hcore root pin. No clock is
# defined at the mux output: fc4 and mon_host both propagate through mon_mux (cell -> drv) to the monitor flops.
# Logically exclusive: ONE static mux select (the register field is update = stopped and may change only while no
# monitor requirement is armed; fault is then 0 by the SPI-static arm_any), so no monitor flop is ever clocked by
# both. mon_host has no data path to or from the hcore flops: the monitor's inputs are synchronizer first stages
# (*.meta*), SPI-static levels (sclk false path through all_clk_names) and its outputs end in synchronizer first
# stages (regs.st1_*, monitor.r_hb.meta) or pass the asynchronous gate monitor.fault_gate.ag.
set mon_clks {}
set mon_div_q [get_pins -quiet -hierarchical *mon_div.cell/Q]
set mon_mux_z [get_pins -quiet -hierarchical *mon_mux.cell/Z]
if {[llength $mon_div_q] != 1} {error "Expected one monitor time-base divider flop (mon_div.cell/Q)"}
if {[llength $mon_mux_z] != 1} {error "Expected one monitor time-base clock mux (mon_mux.cell/Z)"}
create_generated_clock -name mon_host -master_clock hcore -source $core_root -divide_by 2 $mon_div_q
set_clock_groups -logically_exclusive -group fc4 -group mon_host
set mon_clks {mon_host}
# MEMORY v3 (AC-1 sharing S1): the egress bank array is also the SPI playback memory. Its write
# clock is one stopped-only mux (core.egress.spi_port.memory_clock_mux): hcore while streaming,
# inverted SCLK (writes on the SCLK fall, like the register file) while playback is selected, which
# changes only with ENABLE=0 (both writers idle). Two generated clocks, physically exclusive; the
# SCLK alternative stays timed from the register file (it is NOT in the sclk false-path list).
set mem_clks {}
set mem_on 0
set mem_mux [get_pins -quiet -hierarchical *memory_clock_mux.cell/Z]
if {[llength $mem_mux]} {
    if {[llength $mem_mux] != 1} {error "Expected one egress memory clock mux"}
    # TC13 r4c: no generated clock for the hcore alternative: hcore propagates through the mux itself.
    # A generated clock sourced at the internal core_root pin got a cross-corner pessimistic source
    # latency in multi-corner analysis (resizer hold repair: ss delays on the capture side at the ff
    # corners, false -5.1 ns hold on every memory write, 436 useless hold buffers in pC4).
    create_generated_clock -name egress_mem_sclk -master_clock sclk -source [get_ports spi_sclk] -divide_by 1 -invert -add $mem_mux
    set_clock_groups -physically_exclusive -group hcore -group egress_mem_sclk
    set mem_on 1
}
set all_clk_names [concat {sclk ref hword h2d h2d_cap h2d_pin wtx wstb wrx rftx rfrx ctw} $fc_clks $host_clks $ingress_clks $egress_clks $mem_clks $mon_clks]

set_clock_uncertainty 0.25 [all_clocks]

# Operating envelope (scratch/reviews/MANDATE.md, spec/tapeout-plan.md): 22-32 C junction,
# 3.15-3.35 V. The PDK ships only tt_025C_3v30 inside that window; its ss/ff libraries are at
# -40/125 C and 3.0/3.6 V. In-window process corners are emulated on the tt library with a
# uniform derate (cell and wire, clock and data, early and late = one global corner, not OCV):
#   ss_window 1.54: ss_n40C_3v00/tt = 1.37, ss_125C_3v00/tt = 1.87 (inv/nand/aoi/xor/mux/dff
#                   cell_rise at mid-table), linear in T to 32 C = 1.59 at 3.0 V, then
#                   alpha-power (Vt 0.7 V, alpha 1.3) 3.0 -> 3.15 V = /1.035.
#   ff_window 0.71: ff_n40C_3v60/tt = 0.59, ff_125C_3v60/tt = 0.82, to 22 C = 0.68 at 3.6 V,
#                   3.6 -> 3.35 V = x1.05.
#   tt: no derate.
# PnR uses ss_window (setup limited); signoff STA runs all three (sta_signoff.py). Reset and
# lockup safety are logic properties (formal proofs), independent of this timing window.
if {![info exists PT_TIMING_CORNER]} {
    set PT_TIMING_CORNER ss_window
    if {[info exists ::env(PT_TIMING_CORNER)]} { set PT_TIMING_CORNER $::env(PT_TIMING_CORNER) }
}
set pt_envelope_derate [dict get {ss_window 1.54 tt 1.0 ff_window 0.71} $PT_TIMING_CORNER]
# Inside the LibreLane PnR flow (STEP_ID set) the corner libraries ARE the characterized in-window
# ones (verification/digital_hardening/config.json LIB/RSZ_CORNERS: setup on ss_032C_3v15, hold on
# ff_022C/ff_032C_3v35), so the flow optimizes against the signoff library itself, no derate.
# (Former flow: tt x 1.75 with repair_design at tt x 1.0 -- it left 2-5 ns slews at ss and never converged.)
if {[info exists ::env(STEP_ID)]} { set PT_LIB_CHARACTERIZED 1 }
# Characterized in-window libraries (verification/digital_hardening/libchar.py; ss/ff at 22/32 C and
# 3.15/3.35 V): the corner is in the Liberty itself, so no envelope derate is applied.
if {![info exists PT_LIB_CHARACTERIZED]} {
    set PT_LIB_CHARACTERIZED 0
    if {[info exists ::env(PT_LIB_CHARACTERIZED)]} { set PT_LIB_CHARACTERIZED $::env(PT_LIB_CHARACTERIZED) }
}
if {$PT_LIB_CHARACTERIZED} { set pt_envelope_derate 1.0 }
# Electrical (slew/cap/fanout) repair must see undrated library values: derated slews make
# repair_design chain repeaters without bound (801k buffers in run dh-x-v3).
if {[info exists ::env(STEP_ID)] && [string match *RepairDesign* $::env(STEP_ID)]} {
    set pt_envelope_derate 1.0
}
if {$pt_envelope_derate != 1.0} {
    set_timing_derate -early $pt_envelope_derate
    set_timing_derate -late $pt_envelope_derate
}
set_clock_transition 0.15 [all_clocks]

# ---------------------------------------------------------------------------------------
# Boundary. Analog-side synchronous data: 20 % of the period for the macro-external part on
# each side (LibreLane IO_DELAY_CONSTRAINT convention; to be replaced by the analog owners'
# numbers). Loads: 20 fF analog inputs, 0.07291 pF (LibreLane default) elsewhere.
proc pt_io {clk period ins outs} {
    if {[llength $ins]}  { set_input_delay  [expr {0.2 * $period}] -clock $clk [get_ports $ins] }
    if {[llength $outs]} { set_output_delay [expr {0.2 * $period}] -clock $clk [get_ports $outs] }
}
# r6: wire_rx_valid / wire_tx_request are made in the macro (pt_wrx_ctl / pt_wtx_ctl). The capture's phase picker
# pins change between words (wrx registers).
pt_io wrx  $WRX_PERIOD  {} {c_wrx_cap_psel* c_wrx_cap_slipp c_wrx_cap_slipm}
# W7-GEAR word inputs, registered on the WSTB rise (rows W7-GEAR, W7-GEAR-T, WRX10-DG67): DW / EW change after the WSTB
# rise at the capture pins 0.596 ns at the earliest (ff/22/3.35, extracted C x 0.9, W7-GEAR-T) and 1.672 ns at the
# latest (ss/32/3.15, W7-GEAR-T; r7e: tt 0.75-0.86, ss 0.97-1.11). The WSTB and DW / EW routes to the macro are taken
# as equal (assembly: route them as one bundle). Hold: the macro's WSTB insertion to the front flops must stay below
# 0.596 ns + data path (the resizer pads the data path otherwise); setup: 1.672 ns + path within one WSTB period.
set_input_delay -clock wstb -min 0.596 [get_ports {wire_rx_word* wire_rx_edge*}]
set_input_delay -clock wstb -max 1.672 [get_ports {wire_rx_word* wire_rx_edge*}]
# The only wstb -> wrx data paths are the gear's 40-bit registers wgear.dx_s / wgear.ewx_s (into wgear.dx / ewx) (enabled by te, see the clock
# definitions); synthesis names them after the macro nets they drive (or their consumers), so the exception is set by
# clock: any new wstb -> wrx path must be an enabled register of the same kind.
set_multicycle_path 1 -hold -from [get_clocks wstb] -to [get_clocks wrx]
# wire_tx_data (pt_wiredtx D0..D39, AC-1 S3): the serializer loads D0..D19 at the WORD_CLK
# falling edge after WORD_CLK40 rises (0.4 x T20 = 0.2 x T40 after it, conservative by T20/5) and
# D20..D39 one 20-bit word later (0.7 x T40), setup 0.5 ns / hold 0.3 ns (integration/pt_wired_tx.sdc).
# The macro launches D0..D19 from WORD_CLK40-falling flops and D20..D39 from rising flops.
set wtx_lo {}
set wtx_hi {}
for {set i 0} {$i < 40} {incr i} {
    if {$i < 20} {lappend wtx_lo "wire_tx_data\[$i\]"} else {lappend wtx_hi "wire_tx_data\[$i\]"}
}
set_output_delay -clock wtx -max [expr {0.5 - 0.2 * $WTX_PERIOD}] [get_ports $wtx_lo]
set_output_delay -clock wtx -min [expr {-(0.2 * $WTX_PERIOD + 0.3)}] [get_ports $wtx_lo]
set_output_delay -clock wtx -max [expr {0.3 * $WTX_PERIOD + 0.5}] [get_ports $wtx_hi]
set_output_delay -clock wtx -min [expr {0.3 * $WTX_PERIOD - 0.3}] [get_ports $wtx_hi]
pt_io rfrx $RFRX_PERIOD {rf_rx_sample* rf_rx_ph_i rf_rx_ph_q} {}
# RF TX outputs (coordinator decision 2026-11-11; interface row RF/assembly): the DAC captures on the
# OPPOSITE rf_tx_clk edge of the same clock the macro uses, and the budget is defined at the macro's
# rf_tx_clk pin. The outputs leave from rising-edge flops (pt_digital rf_o_*) and must be valid
# RFTX_DAC_MARGIN before the next falling edge at the pin: required = T/2 - margin from the rising
# edge, the macro's own clock insertion counted against it. RFTX_DAC_MARGIN (design-assumptions.md):
# DAC capture-flop setup at ss (0.6 ns) + macro-pin -> DAC route (1.2 ns) + rf_tx_clk arrival
# difference macro pin vs DAC clock pin (1.2 ns) = 3.0 ns, until RF/assembly give their number.
# Hold: the DAC's falling-edge capture half a period after the launch; data must not change before
# it + 0.5 ns hold (checked against the falling edge before the launch, trivially met).
# DT-6 (coordinator 2026-11-11, supersedes the RFTX_DAC_MARGIN budget above): the RF TX outputs are
# SOURCE-SYNCHRONOUS with rf_tx_clk_out (pt_digital rfc_r ^ rfc_f, same rf_tx_clk tree as rf_o_*);
# the DAC captures on the FALLING edge of rf_tx_clk_out. The macro-side requirement is the data-to-
# forwarded-clock skew at the pins: data launched at a rise must be valid RFTX_SKEW before the
# forwarded fall half a period later and held RFTX_SKEW after the forwarded fall before it.
# RFTX_SKEW = DAC capture setup/hold 0.6 ns + macro->DAC route mismatch 0.4 ns (design-assumptions.md).
if {![info exists RFTX_SKEW]} { set RFTX_SKEW 1.0 }
create_generated_clock -name rftx_fwd -master_clock rftx -source [get_ports rf_tx_clk] -divide_by 1 -add [get_ports rf_tx_clk_out]
set_output_delay -max $RFTX_SKEW -clock rftx_fwd -clock_fall [get_ports {rf_tx_sample*}]
set_output_delay -min [expr {-$RFTX_SKEW}] -clock rftx_fwd -clock_fall [get_ports {rf_tx_sample*}]
# r6 / DIG-13: reference-domain outputs to the analog top: CDR frequency-loop pulses (pt_wired only; on pt_rf these pins carry SCLK-domain CM-1 hs_ext and are constrained in pt_ctl_static below).
if {$PT_CHIP_NAME ne "rf"} {
    pt_io ref  $REF_PERIOD  {} {c_cdr_fup c_cdr_fdn}
}
# ct_det_clk is the detector's divided CLOCK (det_clk = gated clk / a / a&b of pt_ct_detect_div), not
# data: no register captures it against ctdet, so it is a generated clock at the port (its duty /
# pulse width come from the divider registers) instead of a data output delay (AC1_R4: -4.2 ns on
# a 0.2 x period budget that has no receiver).
create_generated_clock -name ctdet_out -master_clock ctw -source [get_ports ct_wclk] -divide_by 1 -add [get_ports ct_det_clk]

# SPI (Mode 0). Host launches MOSI/CS_N on the falling edge; allow 10 ns host + board + pad.
# MISO launches on our falling edge; host samples on the next rising edge with 10 ns budget.
set_input_delay 10.0 -clock sclk -clock_fall [get_ports {spi_mosi spi_cs_n}]
set_output_delay 10.0 -clock sclk [get_ports {spi_miso spi_miso_oe}]
# Top-level SPI routes (G6, verification/digital_hardening/spi_signoff.py): the macro sits ~2.6 mm from the
# south SPI pads. MISO / MISO_OE drive up to 1.0 pF of wire plus the pad A pin: without a load here the flow
# left a buf_2 on them (13.4 ns, 22.7 ns slew at the slow bound). The pad Y outputs are weak (bi_24t: 4.4 ns
# slew into 1.05 pF at ss_125C_2v97), so SCLK / MOSI / CS_N arrive with up to 4.7 ns edges.
set_load 1.05 [get_ports {spi_miso spi_miso_oe}]
set_input_transition -max 4.7 [get_ports {spi_sclk spi_mosi spi_cs_n}]
set_input_transition -min 0.25 [get_ports {spi_sclk spi_mosi spi_cs_n}]
# CS_N only gates the MISO pad enable/level combinationally; the host asserts CS_N at least half an
# SCLK period before the first edge (SPI mode 0 tCSS), so CS_N -> MISO is not an SCLK-cycle path.
set_false_path -from [get_ports spi_cs_n] -to [get_ports {spi_miso spi_miso_oe}]
# For the same reason CS_N is static at every SCLK edge of a transaction (it frames the 32 clocks):
# its paths to register data pins are not single-cycle; its reset (recovery) paths stay timed.
# Limit this collection to reachable data endpoints. all_registers -data_pins
# also includes tied-constant D pins, which OpenSTA rejects as endpoints.
set cs_data_ends {}
foreach pin [get_fanout -from [get_ports spi_cs_n] -flat -endpoints_only] {
    if {[string match */D [get_full_name $pin]]} { lappend cs_data_ends $pin }
}
if {[llength $cs_data_ends]} {
    set_false_path -from [get_ports spi_cs_n] -to $cs_data_ends
}

# Register-file outputs to analog and pad controls are quasi-static configuration launched by
# SCLK: they must settle within one SCLK period of the committing edge (output budget 20 %).
# The register file commits on the SCLK falling edge (rtl/pt_spi.sv, pt_mgmt sclk_regs), so the
# budget is referenced to that edge: launch at the fall, settle 0.8 period later.
# r6: analog_cfg / debug_cfg / en_eff are internal; the decoded control ports c_* (rtl/pt_ctl_decode.sv and the control
# blocks) are quasi-static levels launched by the register file on the SCLK fall (same budget as before). The ports
# with a second, asynchronous source (fast gain on the LNA / PGA pins, transport mute, in-band thresholds, the
# ref_clk-sequenced wired TX enables, USB pre-driver levels on wire_tx_clk) are constrained from SCLK only:
# their other launch clocks are false paths to these ports (static-level contract of integration/chips/ctl_ports.txt).
set pt_ctl_ports [get_ports {c_* island_en* island_on* island_off* atb0_* atb1_* rx_en_* clk_obs_oe wire_rx_ptrim_en
    dbg_obs0* dbg_obs1* d2h_oe d2h_pdrv* d2h_sl}]
set pt_ctl_static {}
foreach p $pt_ctl_ports {
    set pn [get_full_name $p]
    if {[regexp {^(c_wrx_cap_psel|c_wrx_cap_slip)} $pn]} { continue }
    if {$PT_CHIP_NAME ne "rf" && [regexp {^(c_cdr_fup|c_cdr_fdn)$} $pn]} { continue }
    lappend pt_ctl_static $p
}
set_output_delay [expr {0.2 * $SCLK_PERIOD}] -clock sclk -clock_fall $pt_ctl_static
foreach c {ref wtx wrx rftx rfrx hcore ctw} {
    if {[llength [get_clocks -quiet $c]]} { set_false_path -from [get_clocks $c] -to $pt_ctl_static }
}
# en_eff[10]/[11] also carry the REF-domain regulator hold (rtl/pt_vreg_seq.sv): an asynchronous level
# into the analog enables (a >= 50 us hold window), not an SCLK-cycle path.
# PD8: WIRED_ON from the analog bring-up controller, an asynchronous level ORed into island_on[0].
set_false_path -from [get_ports wired_on_ext]
# DIG-13: host.en_sdr now passes through pt_sync_bit en_sdr_sync (first stage *.meta* cut in sync_first below); no blanket false path.

# ---------------------------------------------------------------------------------------
# Host link pins. H2D: FPGA forwards a centre-aligned clock (data changes UI/2 from each clock
# edge, UI = H2D_PERIOD/2) with +/-0.4 ns FPGA + board skew. Pad receivers are identical cells
# on data and clock, so only the macro-internal skew is checked here; pad DCD is in evidence.
set h2d_ui [expr {$H2D_PERIOD / 2.0}]
set h2d_skew 0.4
set_input_delay -max [expr {$h2d_ui/2.0 + $h2d_skew}] -clock h2d_pin [get_ports h2d_pin*]
set_input_delay -min [expr {$h2d_ui/2.0 - $h2d_skew}] -clock h2d_pin [get_ports h2d_pin*]
set_input_delay -max [expr {$h2d_ui/2.0 + $h2d_skew}] -clock h2d_pin -clock_fall -add_delay [get_ports h2d_pin*]
set_input_delay -min [expr {$h2d_ui/2.0 - $h2d_skew}] -clock h2d_pin -clock_fall -add_delay [get_ports h2d_pin*]
# D2H: each pin is q_r ^ q_f, toggled by a hddr rising-edge or falling-edge flop (one word per
# hddr edge); the DDR forwarded clock d2h_clk_pin = c_r ^ c_f is built the same way (edge-aligned).
# Checked in sta_signoff as a skew window (arrival min/max of data vs clock pin); here only a
# launch-side budget so the resizer keeps the data and clock paths equally short.
# D2H is SOURCE-SYNCHRONOUS (timing closure 2026-11-11). At full rate (DDR, HOST_RATE_DIV 1) the
# forwarded D2H_CLK pin (c_r ^ c_f, edge-aligned like DQS; the FPGA centres it) is a generated clock
# and each data pin must change within +-D2H_SKEW of the clock pin edge it belongs to: the
# requirement is the data-to-clock skew at the macro pins, not the absolute insertion delay of
# hddr (the former hddr-referenced output delay failed by -7.7 ns on 3.6-7 ns of tree latency
# that the forwarded clock carries equally). Launch hddr rise/fall -> the next d2h_fwd edge one UI
# later (setup: data <= clock + S), hold against the same edge (data >= clock - S).
# Reduced rates (SDR forwarded clock = gated ~word_clk) keep the hddr-referenced budget (>= 12.8 ns periods).
if {![info exists D2H_SKEW]} { set D2H_SKEW [expr {0.2 * $HLINK_PERIOD}] }
set sdr_sel_q [get_pins -quiet -hierarchical *host.clk_out.hio_m/S]
if {$HOST_RATE_DIV == 1 && [llength $sdr_sel_q] == 1} {
    set_case_analysis 0 $sdr_sel_q
    # ODDR launch (TC13 r4): pin = sel ? q_f : q_r through each lane's hio_x mux; the pin edge is the
    # select (hddr through host.gearbox.hio_sel) edge, the flops settle while unselected. The flop ->
    # mux data arcs are therefore not pin timing: disabled, and replaced by a glitch check of each
    # flop against the select edge that hands its value to the pin (data_check, below). Every pin
    # (clock lane and data lanes) is then reached by hddr only through identical cells.
    # Flow vs sign-off (TC13 r4): the D2H pin windows are clock-as-data paths through hand-placed cells
    # the resizer cannot improve, and OpenSTA asserted (RequiredVisitor) during LibreLane's multi-corner
    # repair_timing with them present (pC). Inside LibreLane steps (STEP_DIR set) the windows and glitch
    # checks are left out; sta_signoff.py and the probes (no STEP_DIR) apply them. Override: PT_ODDR_CHECKS.
    if {![info exists PT_ODDR_CHECKS]} { set PT_ODDR_CHECKS [expr {![info exists ::env(STEP_DIR)]}] }
    set hio_x [get_cells -quiet -hierarchical -filter "ref_name == gf180mcu_fd_sc_mcu7t5v0__mux2_2" *gearbox.l*.hio_x]
    foreach c $hio_x {
        set_disable_timing -from I0 -to Z $c
        set_disable_timing -from I1 -to Z $c
        set n [get_full_name $c]
        # flow mode: no clock through the select either (pC4: CTS traced d2h_osel through S -> Z and put two
        # clkbuf_16 into every lane net, with per-lane rise/fall differences); sign-off keeps the arc.
        if {!$PT_ODDR_CHECKS} { set_disable_timing -from S -to Z $c; continue }
        if {[string match *gearbox.lc.* $n]} { continue }   ;# clock lane: constant pattern (case analysis below)
        # q_r (rising launch) must be stable before the select falls (it is shown while sel is low) and
        # must not change before the select has risen away from it; q_f the same against the opposite edges.
        set_data_check -fall_from [get_pins $n/S] -to [get_pins $n/I0] -setup 0
        set_data_check -rise_from [get_pins $n/S] -to [get_pins $n/I0] -hold 0
        set_data_check -rise_from [get_pins $n/S] -to [get_pins $n/I1] -setup 0
        set_data_check -fall_from [get_pins $n/S] -to [get_pins $n/I1] -hold 0
        # the data check takes the previous select edge by default: hand-over is the NEXT one
        set_multicycle_path 1 -setup -to [get_pins "$n/I0 $n/I1"]
        set_multicycle_path -1 -hold -to [get_pins "$n/I0 $n/I1"]
    }
    # clock lane: enabled pattern q_r = 0 / q_f = 1 makes its mux a positive-unate buffer of the select
    # (pin rises with hddr rise), so the generated clock below has its real polarity.
    set lc_x [get_cells -quiet -hierarchical *gearbox.lc.hio_x]
    if {[llength $lc_x]} { set_case_analysis 0 [get_pins [get_full_name $lc_x]/I0]; set_case_analysis 1 [get_pins [get_full_name $lc_x]/I1] }
    # The ODDR net hio_s (launch flops, hr and the 11 selects) is its own generated clock: CTS balances
    # latency per clock, and as part of hddr it delayed the select subtree by 13 delay buffers (6.6 ns)
    # against the flops on the same net (pC2 glitch hold -5.4). d2h_fwd derives from it.
    # The two ODDR clocks matter to CTS (per-clock balancing) and to the sign-off windows only. In the other
    # LibreLane steps hddr propagates through the two buffers itself: OpenSTA's multi-corner analysis gives
    # generated clocks with an internal source a cross-corner pessimistic source latency (resizer view
    # -1.4 ns removal drs_gcopy -> launch flops at ff; +0.96 in single-corner ff, like egress_mem_hcore).
    set pt_oddr_clks [expr {$PT_ODDR_CHECKS || ([info exists ::env(STEP_ID)] && $::env(STEP_ID) eq "OpenROAD.CTS")}]
    set hio_sel [get_cells -quiet -hierarchical *host.gearbox.hio_sel]
    if {[llength $hio_sel] != 1} {error "Expected the D2H ODDR select buffer host.gearbox.hio_sel"}
    set hio_sel_n [get_full_name $hio_sel]
    if {$pt_oddr_clks} {create_generated_clock -name d2h_oddr -master_clock hddr -source [get_pins $hio_sel_n/I] -divide_by 1 [get_pins $hio_sel_n/Z] }
    set hio_msel [get_cells -quiet -hierarchical *host.gearbox.hio_msel]
    if {[llength $hio_msel] != 1} {error "Expected the D2H ODDR mux-select buffer host.gearbox.hio_msel"}
    set hio_msel_n [get_full_name $hio_msel]
    # selects: a second generated clock (CTS balanced the select subnet against the flops of one clock)
    if {$pt_oddr_clks} {create_generated_clock -name d2h_osel -master_clock hddr -source [get_pins $hio_msel_n/I] -divide_by 1 [get_pins $hio_msel_n/Z] }
    if {$PT_ODDR_CHECKS} { create_generated_clock -name d2h_fwd -master_clock d2h_osel -source [get_pins $hio_msel_n/Z] -divide_by 1 -add [get_ports d2h_clk_pin] }
    # Same-edge window: the data pin edge made by an hddr edge lies within +-D2H_SKEW of the clock pin
    # edge made by that same hddr edge (rise <-> rise, fall <-> fall); clock-as-data through the select.
    set d2h_d [get_ports d2h_pin*]
    if {$PT_ODDR_CHECKS} {
    set_output_delay [expr {-$D2H_SKEW}] -max -clock d2h_fwd $d2h_d
    set_output_delay [expr {-$D2H_SKEW}] -max -clock d2h_fwd -clock_fall -add_delay $d2h_d
    set_output_delay $D2H_SKEW -min -clock d2h_fwd $d2h_d
    set_output_delay $D2H_SKEW -min -clock d2h_fwd -clock_fall -add_delay $d2h_d
    set_multicycle_path 0 -setup -from [get_clocks d2h_osel] -to $d2h_d
    set_multicycle_path -1 -hold -from [get_clocks d2h_osel] -to $d2h_d
    set_false_path -rise_from [get_clocks d2h_osel] -fall_to [get_clocks d2h_fwd]
    set_false_path -fall_from [get_clocks d2h_osel] -rise_to [get_clocks d2h_fwd]
    }
    if {[llength [get_clocks -quiet hsdr]]} { set_false_path -from [get_clocks hsdr] -to [get_ports d2h_clk_pin] }
} else {
    set_output_delay [expr {0.2 * $HLINK_PERIOD}] -clock hddr [get_ports {d2h_pin* d2h_clk_pin}]
    set_output_delay [expr {0.2 * $HLINK_PERIOD}] -clock hddr -clock_fall -add_delay [get_ports {d2h_pin* d2h_clk_pin}]
}
# HB-1 two-group launch stagger (rtl/pt_cells.sv pt_stagger, pt_host_link): every D2H lane passes one
# kept mux; odd lanes can select a kept two-buf_1 delay (~0.4-0.8 ns, a deliberate fixed offset the
# FPGA IDELAY absorbs). Launch budgets and the signoff skew window are checked with the stagger off;
# the staggered-group offset is a report item (sta_signoff), not a window violation.
set stg_sel [get_pins -quiet -hierarchical *stagger*lane.hio_m/S]
if {[llength $stg_sel]} { set_case_analysis 0 $stg_sel }

# Static/asynchronous inputs: island_pgood, fault, analog_status, wire_analog_status,
# ct_pll_lock, reset_n_pad, por_n, por_bypass (static strap) and the ct_cfg_* straps have no clock. Each is synchronized
# before any sequential use (pg1/f1, observation muxes are raw by design, lock_s, reset
# synchronizers in every FIFO and clocktree domain) and is left unconstrained here.

# ---------------------------------------------------------------------------------------
# Clock-domain crossings. Only crossings that end in a documented synchronizer are cut;
# everything else between unrelated clocks stays timed (and is reported) until classified.
proc pt_cells {pattern} { return [get_cells -quiet $pattern] }
# Bounded crossing (OpenSTA has no -datapath_only): max delay with clock latency ignored, and no
# hold relation between the asynchronous clocks.
proc pt_bound_xing {limit dir objs {todir ""} {toobjs ""}} {
    if {$todir eq ""} {
        set_max_delay $limit -ignore_clock_latency $dir $objs
        set_false_path -hold $dir $objs
    } else {
        set_max_delay $limit -ignore_clock_latency $dir $objs $todir $toobjs
        set_false_path -hold $dir $objs $todir $toobjs
    }
}
# 1. Two-flop synchronizers: first stage of pt_sync_bit / pt_sync_vec ("meta"),
#    pt_regfile status/capture/power-good/fault/island/pattern synchronizers,
#    pt_clocktree_slow ref_s/pend_s/lock_s/arm_s/qual_s/den_s first stages.
set sync_first [concat \
    [pt_cells {*.meta*}] \
    [pt_cells {*regs.s1*}] [pt_cells {*regs.c1*}] [pt_cells {*regs.pg1*}] [pt_cells {*regs.on1*}] \
    [pt_cells {*regs.f1*}] [pt_cells {*regs.st1_*}] \
    [pt_cells {*det.den_s\[0\]*}] [pt_cells {*det.den_f\[0\]*}]]   ;# bit 0 only: den_s / den_f are two-stage chains (r7 review F4, DIG-13)
# pt_wrx_ctl synchronizer chains al_sy / lk_sy (word -> ref) and fk_sy (ref -> word): ONLY bit 0 is a first stage
# (independent review of 9211b44, F2: the former patterns *wrx.al_sy* ... also cut the stage-to-stage paths, which
# then got no hold fixing; a hold failure on al_sy[1] -> al_sy[2] keeps the word domain in reset).
set wrx_first {}
foreach n [expr {$PT_CHIP_NAME eq "rf" ? {} : {al_sy lk_sy fk_sy}}] {   ;# pt_wrx_ctl is pt_wired only
    set c {}
    foreach x [pt_cells "*wrx.${n}*"] { if {[string match "*wrx.${n}\\\[0\\\]*" [get_full_name $x]]} { lappend c $x } }
    if {[llength $c] != 1} {
        puts "pt_digital_macro.sdc: ERROR: expected one first-stage flop wrx.${n}\[0\], found [llength $c]"
        if {![info exists ::env(PT_SDC_LENIENT)]} { error "wrx synchronizer first stage not found" }
    }
    set wrx_first [concat $wrx_first $c]
}
set sync_first [concat $sync_first $wrx_first]
if {[llength $sync_first]} { set_false_path -to $sync_first }
# 1b. Reset synchronizers (pt_async_fifo wr_reset/rd_reset, pt_enable_release release_state,
#     pt_host_link drs/crs, pt_h2d_gearbox hrs; pt_d2h_pingpong wt, whose reset is the hddr-domain divider
#     release drs_c: the divider is held by the same net, so hcore has no edge until one hddr period after
#     the release). Their asynchronous reset is
#     driven from other domains (ENABLE release, rate-switch hold, rst_n); assertion is
#     asynchronous by design and release is re-timed by the two-flop chain itself. Only the
#     async RN/SN pins of these flops are cut; their D paths stay timed in their own domain.
set rst_sync_pins {}
foreach pat {*.wr_reset* *.rd_reset* *.wr_active* *.rd_active* *.release_state* *.e?.active* *host.h2d.hrs* *host.drs* *host.crs* *host.pingpong.wt* *.rd_rel_rep* *wgear.grs*} {
    foreach c [pt_cells $pat] {
        foreach pin [get_pins -quiet -of_objects $c -filter "direction == input"] {
            if {[lsearch -exact {RN SETN SN} [get_property $pin lib_pin_name]] >= 0} { lappend rst_sync_pins $pin }
        }
    }
}
if {[llength $rst_sync_pins]} { set_false_path -to $rst_sync_pins }
# DIG-08b (macro batch 2026-11-28): pt_wtx_ctl ring / serializer reset synchronizers. Their asynchronous clears
# (ring_arst_n, ser_arst_n: rst_n, c_pll_tx_en with vreg_seq.rdy_tx, island, fault, wtx_ext) release flops whose D
# is 0 at the release (the second stages ron_s / ok_s, and ser_q / de_q, whose D is state_n = S_OFF while ok_s = 0),
# so only the two first stages (s_ron.meta, s_ok.meta, already cut above) can resolve late. The RN recovery of the
# second stages and of ser_q / de_q is cut; their D paths stay timed in ref.
set wtx_rst_pins {}
foreach pat {*wtx.ron_s* *wtx.ok_s* *wtx.s_ron.q* *wtx.s_ok.q* *wtx.ser_q* *wtx.de_q*} {
    foreach c [pt_cells $pat] {
        foreach pin [get_pins -quiet -of_objects $c -filter "direction == input"] {
            if {[get_property $pin lib_pin_name] eq "RN"} { lappend wtx_rst_pins $pin }
        }
    }
}
if {$PT_CHIP_NAME ne "rf" && [llength $wtx_rst_pins] < 4} {
    puts "pt_digital_macro.sdc: ERROR: wtx reset synchronizer RN pins found: [llength $wtx_rst_pins] (expected >= 4)"
    if {![info exists ::env(PT_SDC_LENIENT)]} { error "wtx reset synchronizer pins not found" }
}
if {[llength $wtx_rst_pins]} { set_false_path -to $wtx_rst_pins }
# RFT-07 / RFT-08 rfdriver start-up guard: cleared asynchronously through rfdrv_guard.rst_gate.ag/Z and released via 2-FF rel[1:0];
# cnt D is 0 while rel[1] == 0, so the asynchronous reset release RN recovery is cut on rel and cnt.
set rg_pins {}
foreach c [concat [pt_cells *rfdrv_guard.cnt*] [pt_cells *rfdrv_guard.rel*]] { foreach pin [get_pins -quiet -of_objects $c -filter "direction == input"] { if {[get_property $pin lib_pin_name] eq "RN"} { lappend rg_pins $pin } } }
if {[llength $rg_pins]} { set_false_path -to $rg_pins }
set rg_ag [get_pins -quiet {rfdrv_guard.rst_gate.ag/Z}]
if {[llength $rg_ag]} { set_false_path -through $rg_ag }
# W7-GEAR: the gear release synchronizer wgear.grs is cleared asynchronously by run (SCLK-domain decode AND rst_n); the
# assertion through its RN -> Q arc is asynchronous by design (WSTB is stopped then); its release is timed in wstb.
set grs_rn {}
foreach c [pt_cells *wgear.grs*] { foreach pin [get_pins -quiet -of_objects $c -filter "direction == input"] { if {[get_property $pin lib_pin_name] eq "RN"} { lappend grs_rn $pin } } }
if {[llength $grs_rn]} { set_false_path -through $grs_rn }
# 1c. Rate-switch hold (pt_host_rate_clock hold_n, hword domain) asynchronously resets the host
#     link and transport core. Its release reaches every other domain only through a reset
#     synchronizer (host.drs for hddr, host.crs for hcore, host.h2d.hrs, the FIFO and ENABLE
#     synchronizers); only its own hword domain is timed. Likewise the hcore-released core reset
#     (host.crs, core_rst_n) is asynchronous to the wired/RF domains of the core, whose flops are
#     additionally held by their synchronized ENABLE (pt_sync_bit / pt_enable_release e2..e5).
set hold_src [pt_cells *host_rate.hold_n*]
# (macro batch: synthesis names the FSM flops after the kept select inputs; hold_n is bit 0, host_rate.ce_sel.a[0])
foreach x [pt_cells *host_rate.ce_sel.a*] { if {[string match {*ce_sel.a\[0\]*} [get_full_name $x]]} { lappend hold_src $x } }
if {[llength $hold_src]} {
    foreach c [all_clocks] {
        if {[get_name $c] ne "hword"} { set_false_path -from $hold_src -to $c }
    }
}
# (synthesis names a flop after the net it drives: host.crs[1] may appear as core_rst_n_*)
set crs_src [concat [pt_cells *host.crs*] [pt_cells core_rst_n_*] [pt_cells *.core_rst_n_*] [pt_cells core_rel_n_*] [pt_cells *.core_rel_n_*]]
if {[llength $crs_src]} {
    foreach c [all_clocks] {
        if {[lsearch -exact {hcore} [get_name $c]] < 0} { set_false_path -from $crs_src -to $c }
    }
}
# 2. Gray-coded async FIFO pointers (pt_async_fifo rg1 / wg1): bounded to the faster of the two
#    clock periods, so the pointer bits arrive within one sampling period.
#    Only data paths launched by the other side's clock are bounded (the reset-release recovery
#    paths into the same flops stay single-cycle in their own domain).
set clock_periods [dict create hword $HWORD_PERIOD hddr $HDDR_PERIOD hcore $HCORE_PERIOD \
                              h2d $H2D_PERIOD wtx $WTX_PERIOD wrx $WRX_PERIOD rftx $RFTX_PERIOD rfrx $RFRX_PERIOD \
                              ingress_wrx $WRX_PERIOD ingress_rfrx $RFRX_PERIOD egress_wtx $WTX_PERIOD egress_rftx $RFTX_PERIOD]
# H2D quad FIFO (pin clock -> hcore): pointers, then storage read by hcore.
# Macro batch 2026-11-28: the PRBS loopback FIFO (debug.pattern.loopback, wire_tx_clk -> wire_rx_clk), same bounds.
foreach {f wr rd} [list *digital.lb_fifo wtx wrx] {
    set lim [expr {min([dict get $clock_periods $wr], [dict get $clock_periods $rd])}]
    set r1 [pt_cells "${f}.rg1*"]
    if {[llength $r1]} { pt_bound_xing $lim -from [get_clocks $rd] -to $r1 }
    set w1 [pt_cells "${f}.wg1*"]
    if {[llength $w1]} { pt_bound_xing $lim -from [get_clocks $wr] -to $w1 }
    set m [pt_cells "${f}.mem*"]
    if {[llength $m]} { pt_bound_xing [dict get $clock_periods $rd] -from $m -to [get_clocks $rd] }
}
# Checked-word counter (status.pattern.words): wc_lo / wc_hi change at most once per 4096 checked words. Their enable is wc_pc,
# a flop that equals &wc_pre (registered prescaler carry, macro round 8), so the wc_pre -> wc_lo path is a single flop, not a
# 12-bit AND into the increment; the increment and Gray paths out of wc_lo / wc_hi have two wrx cycles (multicycle below).
# DIG-13: scope the 2-cycle multicycle strictly to binary counter/saturation targets (NOT wc_lo_g/wc_hi_g Gray registers, which sample single-cycle).
set wc_regs {}
foreach c [concat [pt_cells *digital.wc_lo*] [pt_cells *digital.wc_hi*]] {
    if {![string match *_g* [get_full_name $c]]} { lappend wc_regs $c }
}
set wc_dst [concat $wc_regs [pt_cells *digital.wc_sat*]]
if {[llength $wc_regs] && [llength $wc_dst]} {
    set_multicycle_path -setup 2 -from $wc_regs -to $wc_dst
    set_multicycle_path -hold 1 -from $wc_regs -to $wc_dst
}
# DIG-03 turnaround: first stages of the end-of-packet toggle (wrx -> wtx) and mode (sclk -> wtx) synchronizers.
set ta_first {}
foreach x [concat [pt_cells *ta_es*] [pt_cells *ta_ms*]] {
    if {[string match {*ta_es\[0\]*} [get_full_name $x]] || [string match {*ta_ms\[0\]*} [get_full_name $x]]} { lappend ta_first $x }
}
if {$PT_CHIP_NAME ne "rf" && [llength $ta_first] < 2} {
    puts "pt_digital_macro.sdc: ERROR: DIG-03 synchronizer first stages found: [llength $ta_first] (expected >= 2)"
    if {![info exists ::env(PT_SDC_LENIENT)]} { error "DIG-03 synchronizer first stages not found" }
}
if {[llength $ta_first]} { set_false_path -to $ta_first }
foreach {f wr rd} [list *host.h2d h2d hcore] {
    set lim [expr {min([dict get $clock_periods $wr], [dict get $clock_periods $rd])}]
    set r1 [pt_cells "${f}.rg1*"]
    if {[llength $r1]} { pt_bound_xing $lim -from [get_clocks $rd] -to $r1 }
    set w1 [pt_cells "${f}.wg1*"]
    if {[llength $w1]} { pt_bound_xing $lim -from [get_clocks $wr] -to $w1 }
    set m [pt_cells "${f}.mem*"]
    if {[llength $m]} { pt_bound_xing [dict get $clock_periods $rd] -from $m -to [get_clocks $rd] }
}
# 3. Shared ingress (selected input clock -> hcore) and egress (hcore -> selected output clock):
#    every Gray crossing and storage read, for each selected mode. A word is written at least
#    two reader-domain cycles before its Gray pointer can be seen; storage reads are bounded to
#    one reader period, pointers to the faster period.
foreach {f wrs rds} [list *core.ingress $ingress_clks hcore *core.egress hcore $egress_clks] {
    foreach wr $wrs {
        foreach rd $rds {
            set lim [expr {min([dict get $clock_periods $wr], [dict get $clock_periods $rd])}]
            set r1 [pt_cells "${f}.rg1*"]
            if {[llength $r1]} { pt_bound_xing $lim -from [get_clocks $rd] -to $r1 }
            set w1 [pt_cells "${f}.wg1*"]
            if {[llength $w1]} { pt_bound_xing $lim -from [get_clocks $wr] -to $w1 }
            set m [pt_cells "${f}.mem*"]
            if {[llength $m]} { pt_bound_xing [dict get $clock_periods $rd] -from $m -to [get_clocks $rd] }
        }
    }
}
# 4. MEMORY v3 banks (sharing S1): ingress capture entries are read over SPI (peek port) only after
#    the synchronized capture_done (regfile c1/c2) with the bank stopped (no further writes);
#    playback entries are written on the SCLK fall with ENABLE=0 and read by the owner clock only
#    after ENABLE=1 releases the reader (synchronized). Protocol-protected; bounded to the reader.
set cb [pt_cells {*core.ingress.mem*}]
if {[llength $cb]} { pt_bound_xing $SCLK_XING -from $cb -to [get_clocks sclk] }
# capture_done is a pt_core output register; synthesis names it after the pt_digital net
# (digital.capture_done_<cell>), so match it anywhere (AC1 run0: the bound silently missed it).
set cd [pt_cells {*capture_done*}]
if {[llength $cd]} { pt_bound_xing $SCLK_XING -from $cd -to [get_clocks sclk] }
if {$mem_on} {
    foreach c [concat $egress_clks hcore] { set_false_path -from [get_clocks egress_mem_sclk] -to [get_clocks $c] }
}
# 4b. pt_freq_count (fca, fcb): Gray-coded source count into the reference domain (bounded like FIFO
#     pointers); handshake-held {count, lost, locked, diff} into SCLK (held stable while req != ack).
foreach inst {fca fcb} {
    set g [pt_cells "*${inst}.s1*"]
    if {[llength $g]} { pt_bound_xing $REF_PERIOD -from [get_clocks $fc_clks] -to $g }
    set h [pt_cells "*${inst}.hold*"]
    if {[llength $h]} { pt_bound_xing $SCLK_XING -from $h -to [get_clocks sclk] }
    # Window evaluation: snapshot, fb_prev and the captured configuration are loaded at least 5
    # reference cycles before the result registers that use them (window end -> ev_cnt countdown;
    # a configuration capture inside that interval suppresses the metric update). Checked by
    # sim/tb_pt_freq_count.sv eval_window.
    # cfg_src_r (source) is not in the list: a source change must clear the state through `run` in one
    # cycle. Synthesis names r_diff/r_count after the `cur` bus and r_locked after locked_ref.
    set evf [concat [pt_cells "*${inst}.snap_*"] [pt_cells "*${inst}.fb_prev*"] [pt_cells "*${inst}.cfg_r*"]]
    # good / r_locked change only at ev_go (or are held clear while !run), so their own update
    # (good != need, good + 1 >= need) is the same window-evaluation multicycle.
    set evf [concat $evf [pt_cells "*${inst}.good*"] [pt_cells "*${inst}.r_locked*"]]
    if {$inst eq "fcb"} { set evf [concat $evf [pt_cells "cdr_freq_locked*"]] }
    set evt {}
    foreach pat {r_diff* r_count* cur* good* r_locked* locked_ref* r_lost* fb_prev*} {
        set evt [concat $evt [pt_cells "*${inst}.$pat"]]
    }
    # instance b's r_locked drives the cdr_freq_locked port and synthesis names the flop after the
    # port (cdr_freq_locked_<cell>_Q): include it, or the 5-cycle window rule silently misses it
    # (AC1_R4: ref -26.5 ns on fcb.snap_h -> cdr_freq_locked, a 32-level single-cycle path).
    if {$inst eq "fcb"} { set evt [concat $evt [pt_cells "cdr_freq_locked*"]] }
    if {[llength $evf] && [llength $evt]} {
        set_multicycle_path 5 -setup -from $evf -to $evt
        set_multicycle_path 4 -hold -from $evf -to $evt
    }
}
# 4c. DBG_OBS0/1 and WDBG_OBS are raw, unsynchronized observation muxes of status from every
#     domain (spec/register-map.md, debug-controls obs_status). Only the SCLK-launched select is timed.
foreach c [lrange $all_clk_names 1 end] {
    set_false_path -from [get_clocks $c] -to [get_ports {dbg_obs0 dbg_obs1}]
}
# 4d. Pattern cores: since P3-6 the 20-bit generator/checker run directly on the 20-bit double-word
#     clocks (no clock gate): single-cycle paths, no multicycle exception.
# 5. Quasi-static SCLK configuration into the datapath clocks. Formal property P5 of the
#    register file (evidence/regfile-verification.json): non-live fields never change while
#    ENABLE=1, and every datapath is held in reset by its synchronized enable while ENABLE=0.
#    Live fields (pattern inject / check_clear, enable itself, host link mode, d2h_enable,
#    calibration start) enter other domains only through the pt_sync_* first stages above.
foreach c [lrange $all_clk_names 1 end] {
    set_false_path -from [get_clocks sclk] -to [get_clocks $c]
}
# r7: the same for the output-pin clocks. rf_tx_sample = launch flops AND island_on[4] (D-DATAOFF), ct_det_clk = divider
# AND island_on[0]: the island levels are SPI-domain statics that change only by a commit with the payload stopped.
# (r7a: post-CTS hold repair was adding buffers for an 11.5 ns "hold violation" sclk -> rf_tx_sample vs rftx_fwd.)
foreach c {rftx_fwd ctdet_out d2h_fwd rfhalf} {
    if {[llength [get_clocks -quiet $c]]} { set_false_path -from [get_clocks sclk] -to [get_clocks $c] }
}

# OpenROAD CTS cannot build two trees for clocks on the same physical mux
# output. Build that shared tree once, using its faster (8 ns wired) mode.
# LibreLane re-reads PNR_SDC_FILE for each subsequent step, restoring BOTH
# alternatives for repair and STA; standalone/signoff STA also keeps both.
# ---------------- SPI write decode (timing closure 2026-11-11). pt_spi captures the command byte (cmd_r,
# 8th rising edge) and the address (rd_addr = wr_addr, 16th rising edge) into registers held until CS_N
# rises; the write lands on the falling edge after the 32nd rising edge, >= 16 SCLK periods later.
# Only the data word (shift[15:0]) and count==32 are half-period paths into the register file.
# The read path rd_addr -> rd_data -> spi.read_value/miso_bit is NOT relaxed (excluded below).
# (synthesis names the address flops after the register-file port they drive: regs.wr_addr / regs.rd_addr)
set spi_held [concat [pt_cells *control.spi.rd_addr*] [pt_cells *control.regs.rd_addr*] [pt_cells *control.regs.wr_addr*] \
                     [pt_cells *control.rd_addr*] [pt_cells *control.wr_addr*] [pt_cells *control.spi.cmd_r*]]
set spi_wdst [pt_cells *control.regs.*]
if {[llength $spi_held] && [llength $spi_wdst]} {
    set_multicycle_path 4 -setup -end -from $spi_held -to $spi_wdst
    set_multicycle_path 3 -hold -end -from $spi_held -to $spi_wdst
    if {$mem_on} {
        set_multicycle_path 4 -setup -end -from $spi_held -to [get_clocks egress_mem_sclk]
        set_multicycle_path 3 -hold -end -from $spi_held -to [get_clocks egress_mem_sclk]
    }
}

# SPI read candidates (pt_spi cand0/cand1, 16th rising edge): register-file CONFIGURATION registers
# (falling-edge flops) change only at write edges of earlier transactions (>= 16 SCLK before the read
# capture), so they are multicycle sources; only rd_hi (the shift register, one full period) and the
# synchronized STATUS stages (st*/s*/c*/pg*/on*/f*, which can change on any SCLK fall) stay single-cycle.
set rd_cand [concat [pt_cells *control.spi.cand0*] [pt_cells *control.spi.cand1*]]
set rd_cfg {}
foreach c [pt_cells *control.regs.*] {
    set n [get_full_name $c]
    if {![regexp {regs\.(st[12]_|s[12]\[|s[12]_|c[12]_|pg[12]|on[12]|f[12]|wr_|rd_)} $n]} { lappend rd_cfg $c }
}
if {[llength $rd_cand] && [llength $rd_cfg]} {
    set_multicycle_path 8 -setup -end -from $rd_cfg -to $rd_cand
    set_multicycle_path 7 -hold -end -from $rd_cfg -to $rd_cand
}

# ---------------- Pattern generator/checker configuration (debug.pattern mode/invert/user word):
# synchronized copies of fields that change only by COMMIT while ENABLE=0, when the generator is held
# in reset (prbs_rst_n = rst_n && synchronized ENABLE) and the checker is disabled; ENABLE needs a
# later SPI transaction (>= 32 SCLK), so they are settled long before either runs. Static, not timed.
set pat_cfg [concat [pt_cells *pat_tx_cfg*] [pt_cells *pat_rx_cfg*] [pt_cells *ptxc.q*] [pt_cells *prxc.q*]]
if {[llength $pat_cfg]} { set_false_path -from $pat_cfg }

# ---------------- Host-link mode (debug.host_link.mode) synchronized copies: stopped-only (the regfile
# accepts it only while ENABLE=0; the H2D/D2H paths are idle), so they are static for timing.
set hl_mode [concat [pt_cells *h2d.mode_h*] [pt_cells *h2d.smh.q*] [pt_cells *host.mode_d*]]
if {[llength $hl_mode]} { set_false_path -from $hl_mode }

# ---------------- Exclusive-owner and handshake crossings (timing closure 2026-11-11). Each one was
# timed as a synchronous path with an arbitrary common-period alignment in AC1_R4.
# (a) Shared banks: the egress/ingress bank clocks are a stopped-only mux of the wired and the RF
#     owner clock (payload_iq changes only while ENABLE=0 holds both FIFO sides in reset). The
#     inactive owner's logic never launches into, or captures from, the selected bank clock.
foreach {a b} {rftx egress_wtx rfhalf egress_wtx wtx egress_rftx wrx ingress_rfrx ingress_wrx rfrx ingress_wrx rftx} {
    if {[llength [get_clocks -quiet $a]] && [llength [get_clocks -quiet $b]]} { set_false_path -from [get_clocks $a] -to [get_clocks $b] }
}
# (b) Playback memory: SPI writes (egress_mem_sclk) only with play=1, transport writes (hcore) only
#     with play=0; play is stopped-only (ENABLE=0). sclk -> * is already false (static registers).
if {$mem_on} {
    set_false_path -from [get_clocks hcore] -to [get_clocks egress_mem_sclk]
    # SPI playback writes: the array captures on the SCLK fall after the 32nd rising edge of a 0x22
    # write (memory_write). Every SCLK-domain input of that write (index, staged play_i/play_h,
    # playback_enable, ENABLE: falling-edge registers that change only at OTHER transactions' write
    # edges, where memory_write = 0; shift data/count stop at the 32nd edge) is stable from >= 1 SCLK
    # before to >= 1 SCLK after it, so the same-edge hold check against the ~10 ns later array clock
    # (mux + tree) is not a real race.
    set_false_path -hold -from [get_clocks sclk] -to [get_clocks egress_mem_sclk]
}
# (c) Fast gain (opcode4) toggle handshake. hcore -> rfrx: gain_arg is held from the toggle flip
#     until the gain-status frame; the toggle crosses through gain_rx.t1/t2 (two flops), so gain_arg
#     is sampled >= 2 rf_rx_clk periods after it settled: bounded to one rfrx period, no hold.
#     rfrx -> hcore: mark_ptr/gap are written one clock before mark_toggle flips and are stable
#     until the next gain command; mark_toggle crosses through core.gm (pt_sync_bit).
set g_t1 [pt_cells *gain_rx.t1*]
if {[llength $g_t1]} { set_false_path -to $g_t1 }
set g_arg [pt_cells *gain_arg*]
if {[llength $g_arg]} { pt_bound_xing $RFRX_PERIOD -from $g_arg -to [get_clocks rfrx] }
# Clock-level bounds: the only rfrx -> hcore data are mark_ptr / gap (synthesis names those flops after
# their consumer, e.g. frame_tx.engine.gap, so cell patterns are fragile) plus mark_toggle into the
# core.gm synchronizer; the only hcore -> rfrx data are gain_arg and gain_toggle (into gain_rx.t1).
# mark_ptr/gap settle >= 1 rf_rx_clk before mark_toggle flips; the toggle then needs the two core.gm
# synchronizer flops before mk_seen can use them, so two hcore periods bound the data.
pt_bound_xing [expr {2.0 * $HCORE_PERIOD}] -from [get_clocks rfrx] -to [get_clocks hcore]
pt_bound_xing $RFRX_PERIOD -from [get_clocks hcore] -to [get_clocks rfrx]
# (d) The applied fast gain (rf_rx_clk levels rx_gain/rx_gain_active) overrides the LNA/PGA bits of
#     the static analog_cfg/debug_cfg outputs. Analog controls with no capturing clock: the gain
#     command discards the next GAIN_SETTLE (20) samples, so one RF sample period from the rfrx
#     register to the pin is the budget (the sclk output delay is not a requirement for these).
# r6: the fast-gain override now ends at the LNA attenuator / PGA pins (false path from rfrx above: static-level contract;
# the gain change is followed by GAIN_SETTLE discarded samples in the transport).

if {[info exists ::env(STEP_ID)] && $::env(STEP_ID) eq "OpenROAD.CTS"} {
    # keep, for CTS, the bank clock that runs on this chip (pt_rf: the RF owner; wired / both: the wire owner)
    set eg_del [expr {$PT_CHIP_NAME eq "rf" ? "egress_wtx" : "egress_rftx"}]
    set in_del [expr {$PT_CHIP_NAME eq "rf" ? "ingress_wrx" : "ingress_rfrx"}]
    if {[llength $egress_clks]} { delete_clock [get_clocks $eg_del] }
    if {[llength [get_clocks -quiet $in_del]]} { delete_clock [get_clocks $in_del] }
    if {$mem_on} { delete_clock [get_clocks egress_mem_sclk] }
    # pt_freq_count block clocks: the six source alternatives share one buffer output per instance
    foreach inst {fca fcb} { for {set i 1} {$i < 7} {incr i} {
        if {[llength [get_clocks -quiet ${inst}_blk$i]]} { delete_clock [get_clocks ${inst}_blk$i] } } }
    # monitor time base: fc4 and mon_host share the mon_mux output. The one physical tree behind the mux is built
    # for fc4 (16 ns, the faster alternative); mon_div's clock pin stays an ordinary hcore sink.
    if {[llength [get_clocks -quiet mon_host]]} { delete_clock [get_clocks mon_host] }
    puts "PT_CTS_SHARED_BANKS: building one physical tree per shared bank; dual-mode STA resumes after CTS"
}

# H2D capture clock kept out of CTS (TC13 r4c): inside LibreLane's CTS step only, wrap
# clock_tree_synthesis so the hand-built capture distribution is restored after CTS (pt_cts_h2d.tcl,
# copied next to this SDC by the run scripts).
if {[info exists ::env(STEP_ID)] && $::env(STEP_ID) eq "OpenROAD.CTS"} {
    set pt_cts_h2d ""
    foreach d [list [file dirname [info script]] [expr {[info exists ::env(DESIGN_DIR)] ? $::env(DESIGN_DIR) : "."}]] {
        if {[file exists [file join $d pt_cts_h2d.tcl]]} { set pt_cts_h2d [file join $d pt_cts_h2d.tcl]; break }
    }
    if {$pt_cts_h2d eq ""} { error "pt_digital_macro.sdc: pt_cts_h2d.tcl not found next to the SDC or in DESIGN_DIR" }
    source $pt_cts_h2d
}

# On-chip variation (pre-mortem item 5, 2026-11-13): early/late derate of the CLOCK network in every step
# (CTS, hold/setup repair, sign-off), so hold is repaired against skew that a single-corner analysis does
# not see. PT_OCV = 0.08: RSS of ~5 % local mismatch of a clock-buffer delay (180 nm, large devices) and
# ~5-6 % from a supply difference of up to the 117 mV drop budget between two clock branches
# (delay ~ 1.5 x dV/V), rounded up (linear sum ~11 %; the SPI sign-off must stay >= 0 up to 14 %).
# Common clock path pessimism is removed (CRPR). The SPI sign-off (spi_signoff.py) additionally derates
# the data paths and uses the foundry ff_n40C_3v60 library as the fast bound; sta_signoff.py does NOT
# do either yet (open item). Hold slacks also contain the 0.25 ns clock uncertainty set above.
if {![info exists PT_OCV]} { set PT_OCV 0.08 }
if {[info exists ::env(PT_OCV)]} { set PT_OCV $::env(PT_OCV) }
if {$PT_OCV > 0} {
    # (multiplies the legacy envelope derate, which is 1.0 with the characterized / corner libraries)
    set_timing_derate -early [expr {$pt_envelope_derate * (1.0 - $PT_OCV)}] -clock
    set_timing_derate -late  [expr {$pt_envelope_derate * (1.0 + $PT_OCV)}] -clock
}

# ---------------------------------------------------------------------------------------
# r6: reset path rtl/pt_por_path.sv (kept hierarchy, instance por_path). The override key flops are clocked by SCLK and
# the `ovr` flop by the RESET_N pad; both reach every flop's reset pin through por_path/rst_n. Reset assertion and
# release are asynchronous to every domain by design (as reset_n_pad / por_n always were): everything through the
# module's reset output is a false path. NOT a blanket "-from sclk -to */RN": the SPI bit counter's CS_N
# recovery / removal checks stay timed. The key shift register's own flop-to-flop paths stay timed (hold).
# (OpenROAD flattens the kept hierarchy when it links, so the module's output pin does not exist there: the 16 key
# flops are found by name and their paths into asynchronous reset / set pins are cut.)
set pt_por_keys [get_cells -quiet -filter {ref_name =~ *dffrnq*} {por_path*key*}]
if {[llength $pt_por_keys] == 0} {
    # standalone OpenSTA (LibreLane STA steps, sta_signoff.py) keeps the hierarchy: cells are por_path/key[n]_...
    foreach c [get_cells -quiet -hierarchical -filter {ref_name =~ *dffrnq*} {key*}] {
        if {[string match por_path* [get_full_name $c]]} { lappend pt_por_keys $c }
    }
}
if {[llength $pt_por_keys] != 16} {
    puts "pt_digital_macro.sdc: ERROR: expected 16 por_path key flops, found [llength $pt_por_keys]"
    if {![info exists ::env(PT_SDC_LENIENT)]} { error "por_path key flops not found" }
} else {
    set_false_path -from $pt_por_keys -through [get_pins -quiet -hierarchical {*/RN}]
    set pt_setn [get_pins -quiet -hierarchical {*/SETN}]
    if {[llength $pt_setn]} { set_false_path -from $pt_por_keys -through $pt_setn }
}

# r6 / r7 control blocks (rtl/pt_monitor.sv, pt_wtx_ctl.sv, pt_wrx_ctl.sv). Asynchronous levels are cut THROUGH a kept
# gate (rtl/pt_cells.sv pt_async_gate, instance *.ag), not by flop name:
#  - monitor.fault_gate: the monitor's fault level (aosc-domain fault_m, ref-domain mon_lost, SPI-static arm_any).
#    Asynchronous by contract, exactly like the `fault` pin it is ORed with (unconstrained input). Consumers:
#    pt_wtx_ctl (v_in[3] through pt_sync_bit + 3-sample filter; asynchronous clear of the s_ok reset synchronizer and of
#    ser_q/de_q, whose D is 0 for >= 2 REF cycles after release because the launch state machine was forced to S_OFF
#    through the synchronized abort; gate_w = purely combinational pad-request forcing), pt_usb (kill_n = asynchronous
#    clear of the 5-flop release chain trs, which re-times the release for every USB driver flop), pt_regfile (f1/f2
#    synchronizer, combinational forcing of SPI-static fields). No consumer samples the level with an untimed flop.
#  - wtx.w_rst_gate: reset of the WORD_CLK40 flops of pt_wtx_ctl = rst_n AND SER_EN (ref-domain ser_q). The word clock
#    is stopped while SER_EN is low. Release is re-timed in the word domain: w_rel is a two-flop release chain, s_de a
#    pt_sync_bit whose D (de_q) is 0 at release (de_q rises >= 8 word clocks after ser_q), and w_cnt / w_req / w_up
#    have D = their reset value until w_rel[1] is 1. So recovery / removal of these flops cannot change state.
#  - pt_wrx_ctl resets its word domain from the reference-domain flop wrun (asynchronous assert, synchronized release);
#  - wrx.mag is stable three reference cycles before out_loss_q uses it (13-bit compare, pinned by a mutant's text).
set pt_ag [get_pins -quiet {monitor.fault_gate.ag/Z wtx.w_rst_gate.ag/Z}]
if {[llength $pt_ag] != 2} {
    puts "pt_digital_macro.sdc: ERROR: expected 2 asynchronous-level gates, found [llength $pt_ag]"
    if {![info exists ::env(PT_SDC_LENIENT)]} { error "pt_async_gate cells not found" }
}
foreach pin $pt_ag { set_false_path -through $pin }
foreach pat {{*wrx.wrun*}} {
    set c [pt_cells $pat]
    if {[llength $c]} { set_false_path -from $c } else { puts "pt_digital_macro.sdc: WARNING: no cell matches $pat" }
}
# Reset-seen key (rtl/pt_ctl_decode.sv pt_reset_seen): eight flops with D = Q that only the asynchronous reset
# writes; their clock pin (SCLK) never changes them. `seen` gates every register-file output and analog enable
# (about 800 loads): static after reset, so it is not a timing start point (r7a post-CTS: sclk -> dbg_obs1 -3.5 ns
# through the `seen` fan-out tree). (This also drops the flops' own D = Q loop check, which cannot change state.)
set pt_rseen [pt_cells {rseen.k*key_ff}]
if {[llength $pt_rseen] != 8} {
    puts "pt_digital_macro.sdc: ERROR: expected 8 reset-seen key flops, found [llength $pt_rseen]"
    if {![info exists ::env(PT_SDC_LENIENT)]} { error "reset-seen key flops not found" }
} else {
    set_false_path -from $pt_rseen
}
# Wired RX picker outputs PSEL / SLIPP / SLIPM (pt_wrx_ctl, word-clock domain). They are used only in the full-rate
# capture mode, where a word is 20 ring periods = 25-42 ns (WRX10-DG67 (2)); pt_wrx_cap samples all five bits on the
# last slot of the word and asks for them to be settled 2 ring periods before the next strobe, i.e. <= 22.5 ns after
# the launching edge. The wrx clock is constrained at 12.3 ns (quarter rate, 3.24 Gb/s), so that budget is a two-cycle
# path with the 0.2 T output delay: 2 x 12.3 - 2.46 = 22.1 ns at the pin, clock insertion included, for ALL five bits
# (PSEL and the one-word SLIPP / SLIPM commands are launched on the same edge and land in the same word: r7 review
# F2). A one-period budget at 12.3 ns failed by 5.5 ns on insertion delay alone (r7a) and is not a real requirement.
# With the r7 capture (WSTB strobe) this becomes a plain single-cycle constraint on the strobe clock.
set pt_wrx_ctl_out [get_ports -quiet {c_wrx_cap_psel* c_wrx_cap_slipp c_wrx_cap_slipm}]
if {[llength $pt_wrx_ctl_out]} {
    set_multicycle_path 2 -setup -to $pt_wrx_ctl_out
    set_multicycle_path 1 -hold -to $pt_wrx_ctl_out
}
set pt_mag [pt_cells {*wrx.mag*}]; set pt_loss [pt_cells {*wrx.out_loss_q*}]
if {[llength $pt_mag] && [llength $pt_loss]} {
    set_multicycle_path 3 -setup -from $pt_mag -to $pt_loss
    set_multicycle_path 2 -hold -from $pt_mag -to $pt_loss
} else { puts "pt_digital_macro.sdc: WARNING: wrx.mag / out_loss_q not found" }
# Clocks whose port is tied off at this chip's top (rf/chip.conn: wire_rx_clk = wire_tx_clk = VSS; wired/chip.conn:
# rf_rx_clk = rf_tx_clk = VSS): their logic never clocks on the die, so its paths are not timed (r9: the pt_rf
# worst routed path was egress_wtx, the egress bank on the tied wire_tx_clk).
set pt_absent_clks [dict get {rf {wtx wstb wrx egress_wtx ingress_wrx} wired {rftx rfrx rfhalf rftx_fwd egress_rftx ingress_rfrx} both {}} $PT_CHIP_NAME]
foreach c $pt_absent_clks {
    if {[llength [get_clocks -quiet $c]]} { set_false_path -from [get_clocks $c]; set_false_path -to [get_clocks $c] }
}
# Kept self-toggle dividers (pt_clock_dff, D = ~Q of the same flop through one inverter): the D pin is reached only from
# that flop's own Q, so hold is the cell's clk->Q + inverter against its own clock edge and cannot fail. STA reports
# -10 ... -12 ns there (the generated clock at Q is the launch, the master at CLK the capture); repair_timing -hold
# cannot buffer these dont-touch nets and stalled on them, leaving real hold endpoints unrepaired (pt_wired
# lc_rx -> ingress -0.43 ns, 2026-11-25). Hold on these D pins only; setup stays timed.
foreach pt_tg {wgear.t_ff cdiv fc_half2 dring_half mon_div} {
    set pt_tgd [get_pins -quiet -hierarchical *${pt_tg}.cell/D]
    if {[llength $pt_tgd]} { set_false_path -hold -to $pt_tgd }
}
