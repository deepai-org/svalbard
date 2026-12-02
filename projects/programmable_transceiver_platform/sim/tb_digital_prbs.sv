`timescale 1ns/1ps
`include "pt_regmap_defs.svh"
// pt_digital-level test of the P2-6 integration (AC-1: 40-bit wired boundary, h2d/d2h quads idle). wire_tx_data is looped to wire_rx_data
// (taken words only, random request stalls). ENABLE, wire_trim and debug_cfg (the
// debug.pattern fields) are forced directly; the checker status is read at the pt_mgmt
// ports (pattern_locked, pattern_lost_lock, pattern_errors_gray).
//  1 legacy: fields 0, wire_trim[15]=1 -> PRBS31, one line error counted
//  2 tx_mode PRBS7 + check_enable, check_mode 0 (= TX mode): lock, three inject 0->1
//    transitions (live level) count 3, check_clear 0->1 clears
//  3 tx_invert with check_invert locks; without check_invert never locks
//  4 user mode sends user_word; the checker (following a non-PRBS mode) stays unlocked
//  5 PRBS15 sent, check_mode PRBS15 explicitly; check_enable 0 and wire_trim 0: checker off
//  6 checked-word counter (macro batch 2026-11-28): equals (words taken while locked) / 4096 exactly; stays 0 while
//    unlocked (negative); check_clear zeroes it; saturates at 2^28 - 1 without wrapping (Gray halves stay all-ones)
//  6b 4096 boundary (round 8 registered carry): wc_lo steps only on a wc_pre wrap, +1; walk across a wc_lo wrap into wc_hi.
//     -DEQUIV: lock-step against sim/reference/pt_digital_ref.sv (pre-change RTL), all outputs every edge; -DEQUIV -DNEG must fail.
//  7 internal loopback (debug.pattern.loopback) with the line cut: locks, 0 errors, one inject counted; with the
//    line cut and loopback off the checker never locks (negative)
module tb_digital_prbs;
 reg rst_n=0,ref_clk=0,host_sclk=0,host_cs_n=1,host_mosi=0,host_tx_clk=0,host_rx_clk=0,wire_rx_clk=0,wire_tx_clk=0,rf_rx_clk=0,rf_tx_clk=0;
 wire core_rst_n=rst_n,core_rel_n=rst_n;
 reg wtx_run=0, lo_vt_high=0, lo_vt_runaway=0; wire lo_vt_runaway_clr;   // WT50 / LO-DIG-1 status ports, idle in this bench
 reg [39:0] h2d_quad=0; wire [39:0] d2h_quad; reg [39:0] wire_rx_data=0; reg wire_rx_valid=0; wire [39:0] wire_tx_data;
 wire wire_tx_valid,wire_idle; reg wire_tx_request=0; reg [23:0] rf_rx_sample=0; reg rf_rx_valid=0; wire [23:0] rf_tx_sample;
 wire rf_tx_valid,rf_mute,rf_tx_clk_out; reg rf_tx_request=0; wire enable,mode8; wire [15:0] rf_trim,wire_trim,clock_trim; reg calibration_above_target=0;
 wire [11:0] calibration_trial; wire [15:0] status; reg por_n=0,fault=0; reg [2:0] por_path=0; reg [`PT_ISLAND_W-1:0] island_pgood=0; reg [11:0] analog_status=0; reg [12:0] wire_analog_status=0; reg [6:0] fc_src=0; wire cdr_freq_locked;
 wire [`PT_ANALOG_CFG_W-1:0] analog_cfg; wire [`PT_DEBUG_CFG_W-1:0] debug_cfg; wire [`PT_ISLAND_W-1:0] island_en,island_on; wire [`PT_ATB0_GRP_W-1:0] atb0_grp; wire [`PT_ATB1_GRP_W-1:0] atb1_grp; wire atb0_en,atb1_en; wire [`PT_ATB_W-1:0] atb0_sw,atb1_sw;
 wire rx_en_aux,rx_en_wclk,rx_en_wtx_ext,clk_obs_oe,dbg_obs0,dbg_obs0_oe,dbg_obs1,dbg_obs1_oe,commit_toggle,host_miso,host_miso_oe;
 reg linecode=0; wire [6:0] rx_gain; wire rx_gain_active; reg hs_repeat=0, ta_mode=0, ta_go=0; wire ta_running;
 // ports added by the mode-walk rework (status of the macro's control blocks, IX-11, counter results): unused here
 wire fca_locked_ref,fcb_upd_ref; wire [13:0] fcb_diff_ref; wire [1:0] vth_fast; wire [7:0] vth_a,vth_b; reg [2:0] obs_extra=0;
 reg [9:0] mon_cause=0,mon_qualified=0; reg mon_cause_clk=0,mon_ready=0,mon_dead=0,mon_ref_alive=0,mon_in_alive=0,mon_fault=0;
 reg [2:0] wtx_state=0,wrx_state=0; reg wtx_seq_fault=0,wtx_ring_ready=0; reg [7:0] wrx_flags=0,wrx_fll_win=0,wrx_pick_acc=0,wrx_slip_cnt=0;
 reg [13:0] wrx_fll_err=0; reg [4:0] wrx_viol=0; reg [1:0] usb_line=0; reg [6:0] usb_flags=0; reg [4:0] usb_stream=0; reg [1:0] usb_ta=0; reg [9:0] sw_pg=0; reg h2d_ovf=0, h2d_unf=0;
 pt_digital dut(.*);
`ifdef EQUIV
 // DIG-wc lock-step (macro round 8): the pre-change RTL (sim/reference/pt_digital_ref.sv, wc_lo enable = &wc_pre) runs beside the DUT
 // (registered carry wc_pc) on the same inputs and forces; every output port and the counter state must match on every
 // wire_rx_clk edge for the whole bench. -DNEG flips the reference's wc_pre once mid-run (the comparison must catch it).
 wire  r_host_miso; wire  r_host_miso_oe; wire [39:0] r_d2h_quad; wire [39:0] r_wire_tx_data; wire  r_wire_tx_valid; wire  r_wire_idle; wire [23:0] r_rf_tx_sample; wire  r_rf_tx_valid; wire  r_rf_mute; wire  r_rf_tx_clk_out; wire  r_enable; wire  r_mode8; wire [15:0] r_rf_trim; wire [15:0] r_wire_trim; wire [15:0] r_clock_trim; wire [11:0] r_calibration_trial; wire [15:0] r_status; wire  r_cdr_freq_locked; wire  r_fca_locked_ref; wire [13:0] r_fcb_diff_ref; wire  r_fcb_upd_ref; wire [`PT_ANALOG_CFG_W-1:0] r_analog_cfg; wire [`PT_DEBUG_CFG_W-1:0] r_debug_cfg; wire [`PT_ISLAND_W-1:0] r_island_en; wire [`PT_ISLAND_W-1:0] r_island_on; wire [`PT_ATB_W-1:0] r_atb0_sw; wire [`PT_ATB_W-1:0] r_atb1_sw; wire [`PT_ATB0_GRP_W-1:0] r_atb0_grp; wire [`PT_ATB1_GRP_W-1:0] r_atb1_grp; wire  r_atb0_en; wire  r_atb1_en; wire  r_rx_en_aux; wire  r_rx_en_wclk; wire  r_rx_en_wtx_ext; wire  r_clk_obs_oe; wire  r_dbg_obs0; wire  r_dbg_obs0_oe; wire  r_dbg_obs1; wire  r_dbg_obs1_oe; wire  r_commit_toggle; wire [6:0] r_rx_gain; wire  r_rx_gain_active; wire  r_ta_running; wire [1:0] r_vth_fast; wire [7:0] r_vth_a; wire [7:0] r_vth_b; wire  r_lo_vt_runaway_clr;
 pt_digital_ref rdig(.*,.host_miso(r_host_miso),.host_miso_oe(r_host_miso_oe),.d2h_quad(r_d2h_quad),.wire_tx_data(r_wire_tx_data),.wire_tx_valid(r_wire_tx_valid),.wire_idle(r_wire_idle),.rf_tx_sample(r_rf_tx_sample),.rf_tx_valid(r_rf_tx_valid),.rf_mute(r_rf_mute),.rf_tx_clk_out(r_rf_tx_clk_out),.enable(r_enable),.mode8(r_mode8),.rf_trim(r_rf_trim),.wire_trim(r_wire_trim),.clock_trim(r_clock_trim),.calibration_trial(r_calibration_trial),.status(r_status),.cdr_freq_locked(r_cdr_freq_locked),.fca_locked_ref(r_fca_locked_ref),.fcb_diff_ref(r_fcb_diff_ref),.fcb_upd_ref(r_fcb_upd_ref),.analog_cfg(r_analog_cfg),.debug_cfg(r_debug_cfg),.island_en(r_island_en),.island_on(r_island_on),.atb0_sw(r_atb0_sw),.atb1_sw(r_atb1_sw),.atb0_grp(r_atb0_grp),.atb1_grp(r_atb1_grp),.atb0_en(r_atb0_en),.atb1_en(r_atb1_en),.rx_en_aux(r_rx_en_aux),.rx_en_wclk(r_rx_en_wclk),.rx_en_wtx_ext(r_rx_en_wtx_ext),.clk_obs_oe(r_clk_obs_oe),.dbg_obs0(r_dbg_obs0),.dbg_obs0_oe(r_dbg_obs0_oe),.dbg_obs1(r_dbg_obs1),.dbg_obs1_oe(r_dbg_obs1_oe),.commit_toggle(r_commit_toggle),.rx_gain(r_rx_gain),.rx_gain_active(r_rx_gain_active),.ta_running(r_ta_running),.vth_fast(r_vth_fast),.vth_a(r_vth_a),.vth_b(r_vth_b),.lo_vt_runaway_clr(r_lo_vt_runaway_clr));
 initial begin force rdig.enable = en; force rdig.wire_trim = trim; force rdig.debug_cfg = dbg; end
 integer eq_err=0, eq_n=0;
 always @(posedge wire_rx_clk) if (rst_n) begin
  eq_n = eq_n + 1;
  if (r_host_miso!==host_miso ||
   r_host_miso_oe!==host_miso_oe ||
   r_d2h_quad!==d2h_quad ||
   r_wire_tx_data!==wire_tx_data ||
   r_wire_tx_valid!==wire_tx_valid ||
   r_wire_idle!==wire_idle ||
   r_rf_tx_sample!==rf_tx_sample ||
   r_rf_tx_valid!==rf_tx_valid ||
   r_rf_mute!==rf_mute ||
   r_rf_tx_clk_out!==rf_tx_clk_out ||
   r_enable!==enable ||
   r_mode8!==mode8 ||
   r_rf_trim!==rf_trim ||
   r_wire_trim!==wire_trim ||
   r_clock_trim!==clock_trim ||
   r_calibration_trial!==calibration_trial ||
   r_status!==status ||
   r_cdr_freq_locked!==cdr_freq_locked ||
   r_fca_locked_ref!==fca_locked_ref ||
   r_fcb_diff_ref!==fcb_diff_ref ||
   r_fcb_upd_ref!==fcb_upd_ref ||
   r_analog_cfg!==analog_cfg ||
   r_debug_cfg!==debug_cfg ||
   r_island_en!==island_en ||
   r_island_on!==island_on ||
   r_atb0_sw!==atb0_sw ||
   r_atb1_sw!==atb1_sw ||
   r_atb0_grp!==atb0_grp ||
   r_atb1_grp!==atb1_grp ||
   r_atb0_en!==atb0_en ||
   r_atb1_en!==atb1_en ||
   r_rx_en_aux!==rx_en_aux ||
   r_rx_en_wclk!==rx_en_wclk ||
   r_rx_en_wtx_ext!==rx_en_wtx_ext ||
   r_clk_obs_oe!==clk_obs_oe ||
   r_dbg_obs0!==dbg_obs0 ||
   r_dbg_obs0_oe!==dbg_obs0_oe ||
   r_dbg_obs1!==dbg_obs1 ||
   r_dbg_obs1_oe!==dbg_obs1_oe ||
   r_commit_toggle!==commit_toggle ||
   r_rx_gain!==rx_gain ||
   r_rx_gain_active!==rx_gain_active ||
   r_ta_running!==ta_running ||
   r_vth_fast!==vth_fast ||
   r_vth_a!==vth_a ||
   r_vth_b!==vth_b ||
   r_lo_vt_runaway_clr!==lo_vt_runaway_clr ||
   rdig.pattern_words_lo_gray!==dut.pattern_words_lo_gray || rdig.pattern_words_hi_gray!==dut.pattern_words_hi_gray ||
   rdig.wc_pre!==dut.wc_pre || rdig.wc_lo!==dut.wc_lo || rdig.wc_hi!==dut.wc_hi || rdig.wc_sat!==dut.wc_sat || dut.wc_pc!==(&dut.wc_pre)) begin
   eq_err = eq_err + 1; if (eq_err < 6) $display("EQ MISMATCH t=%0t pre %h/%h lo %h/%h hi %h/%h pc %b", $time, rdig.wc_pre, dut.wc_pre, rdig.wc_lo, dut.wc_lo, rdig.wc_hi, dut.wc_hi, dut.wc_pc);
  end
 end
`ifdef NEG
 initial begin #300000; @(negedge wire_rx_clk); rdig.wc_pre = rdig.wc_pre ^ 12'h001; end
`endif
`endif

 // 4096 boundary (macro round 8, registered carry): wc_lo changes only on the edge where wc_pre wraps FFF -> 000, and then by
 // exactly +1 (wc_hi likewise only when wc_lo also wraps); wc_pc always equals &wc_pre. Checked on every edge of the bench.
 reg [11:0] b_pre; reg [13:0] b_lo, b_hi; integer bnd_err=0, bnd_n=0; reg poking=0;
 always @(posedge wire_rx_clk) begin #1;
  if (rst_n && !dut.chk_clear && !poking && !(dut.wc_pre==0 && dut.wc_lo==0 && dut.wc_hi==0)) begin   // all-zero = check_clear
   if (dut.wc_lo !== b_lo) begin
    if (!(b_pre==12'hFFF && dut.wc_pre==12'h000 && dut.wc_lo==b_lo+14'd1)) begin bnd_err=bnd_err+1; if (bnd_err<6) $display("FAIL 4096 boundary: lo %h->%h with pre %h->%h", b_lo, dut.wc_lo, b_pre, dut.wc_pre); end
    else bnd_n = bnd_n + 1;
   end else if (b_pre==12'hFFF && dut.wc_pre==12'h000) begin bnd_err=bnd_err+1; $display("FAIL 4096 boundary: pre wrapped, lo stayed %h", b_lo); end
   if (dut.wc_hi !== b_hi && !(b_lo==14'h3FFF && dut.wc_lo==14'h0 && dut.wc_hi==b_hi+14'd1)) begin bnd_err=bnd_err+1; $display("FAIL hi step %h->%h", b_hi, dut.wc_hi); end
   if (dut.wc_pc !== (&dut.wc_pre)) begin bnd_err=bnd_err+1; if (bnd_err<6) $display("FAIL wc_pc %b with wc_pre %h", dut.wc_pc, dut.wc_pre); end
  end
  b_pre = dut.wc_pre; b_lo = dut.wc_lo; b_hi = dut.wc_hi;
 end
 always #4 begin wire_tx_clk=~wire_tx_clk; wire_rx_clk=~wire_rx_clk; end
 always #10 host_sclk=~host_sclk;

 reg en=0; reg [15:0] trim=0; reg [`PT_DEBUG_CFG_W-1:0] dbg=0; reg line_err=0;
 initial begin force dut.enable = en; force dut.wire_trim = trim; force dut.debug_cfg = dbg; end
 task field(input integer lsb, input integer w, input integer v); integer j; begin
  for (j=0;j<w;j=j+1) dbg[lsb+j] = (v>>j)&1; end endtask

 integer taken=0, errors=0, lockat;
 // Serializer model (as tb_digital_wire40): the word taken at a rising edge is D0..D19 sampled at that
 // edge (falling-edge launch half a period before) and D20..D39 sampled half a period later (rising-edge
 // launch at that edge). The pattern word shares the core's wire lane registers (timing closure 2026-11-11).
 reg [19:0] ser_lo; reg ser_v, ser_err; reg line_cut=0;
 always @(negedge wire_tx_clk) begin
  wire_rx_valid <= ser_v && !line_cut; wire_rx_data <= line_cut ? {$random,$random} : {wire_tx_data[39:20], ser_lo} ^ (ser_err ? 40'h10 : 40'h0);
 end
 // reference for the checked-word counter: words the checker takes while locked
 integer wref=0;
 always @(posedge wire_rx_clk) if (dut.chk_clear) wref <= 0; else if (dut.chk_v && dut.pattern_locked) wref <= wref + 1;
 function [13:0] g2b(input [13:0] g); integer q; begin g2b[13]=g[13]; for (q=12;q>=0;q=q-1) g2b[q]=g2b[q+1]^g[q]; end endfunction
 task chk_words(input [8*48-1:0] what, input integer exp_n); integer got; begin
  got = g2b(dut.pattern_words_hi_gray)*16384 + g2b(dut.pattern_words_lo_gray);
  if (got !== exp_n) begin errors=errors+1; $display("FAIL %0s: words counter %0d, exp_ned %0d (ref words %0d)", what, got, exp_n, wref); end
  else $display("ok   %0s: words counter %0d (ref words %0d)", what, got, wref);
 end endtask
 always @(posedge wire_tx_clk) begin
  ser_lo <= wire_tx_data[19:0]; ser_v <= wire_tx_valid && wire_tx_request; ser_err <= line_err;
  if (wire_tx_valid && wire_tx_request) taken <= taken + 1;
  if (wire_tx_valid && wire_tx_request && line_err) line_err <= 0;
 end
 task run(input integer cycles); integer k; begin
  lockat=-1;
  for (k=0;k<cycles;k=k+1) begin @(negedge wire_tx_clk); wire_tx_request = ($random % 4) != 0; if (lockat<0 && dut.pattern_locked) lockat=k; end
  @(negedge wire_tx_clk); wire_tx_request=0; repeat (300) @(negedge wire_tx_clk);
 end endtask
 task stop; begin en=0; repeat (20) @(negedge wire_tx_clk); end endtask          // quasi-static fields change only here
 task start; begin en=1; repeat (10) @(negedge wire_tx_clk); end endtask
 task chk_status(input [8*48-1:0] what, input l, input lost, input [15:0] gray); begin
  if (dut.pattern_locked!==l || dut.pattern_lost_lock!==lost || dut.pattern_errors_gray!==gray) begin errors=errors+1;
   $display("FAIL %0s: locked %b lost %b gray %h (expected %b %b %h)", what, dut.pattern_locked, dut.pattern_lost_lock, dut.pattern_errors_gray, l, lost, gray); end
  else $display("ok   %0s: locked %b lost %b gray %h, lock after %0d clocks", what, l, lost, gray, lockat);
 end endtask
 task pulse_field(input integer lsb); begin
  field(lsb,1,1); repeat (30) @(negedge wire_tx_clk); field(lsb,1,0); repeat (30) @(negedge wire_tx_clk); end endtask

 integer k; reg seen_user, other;
 initial begin
  #20 rst_n=1; por_n=1;
  // 1 legacy
  trim=16'h8000; start; run(3000); line_err=1; run(3000);
  chk_status("legacy wire_trim[15] PRBS31, 1 line error", 1, 0, 16'h0001);
  // 2 fields: PRBS7, checker follows the TX mode, inject and clear
  stop; trim=0; dbg=0; field(`PT_D_DEBUG_PATTERN__TX_MODE_LSB,3,1); field(`PT_D_DEBUG_PATTERN__CHECK_ENABLE_LSB,1,1); start;
  run(2000); chk_status("tx_mode PRBS7, check_mode follow", 1, 0, 16'h0000);
  wire_tx_request=1; pulse_field(`PT_D_DEBUG_PATTERN__INJECT_LSB); pulse_field(`PT_D_DEBUG_PATTERN__INJECT_LSB);
  pulse_field(`PT_D_DEBUG_PATTERN__INJECT_LSB); run(500);
  chk_status("3 inject transitions", 1, 0, 16'h0002);   // Gray of 3
  pulse_field(`PT_D_DEBUG_PATTERN__CHECK_CLEAR_LSB); run(200);
  chk_status("check_clear transition", 1, 0, 16'h0000);
  // 3 polarity
  stop; field(`PT_D_DEBUG_PATTERN__TX_INVERT_LSB,1,1); start; run(2000);
  chk_status("tx_invert without check_invert", 0, 0, 16'h0000);
  stop; field(`PT_D_DEBUG_PATTERN__CHECK_INVERT_LSB,1,1); start; run(2000);
  chk_status("tx_invert with check_invert", 1, 0, 16'h0000);
  // 4 user word
  stop; dbg=0; field(`PT_D_DEBUG_PATTERN__TX_MODE_LSB,3,6); field(`PT_D_DEBUG_PATTERN__USER_WORD_LSB,10,10'h2A5);
  field(`PT_D_DEBUG_PATTERN__CHECK_ENABLE_LSB,1,1); start; seen_user=0; other=0;
  for (k=0;k<400;k=k+1) begin @(negedge wire_tx_clk); wire_tx_request=1;
   if (wire_tx_valid) begin if (wire_tx_data=={4{10'h2A5}}) seen_user=1; else other=1; end end
  run(200);
  if (!seen_user || other) begin errors=errors+1; $display("FAIL user mode word: seen %b other %b", seen_user, other); end
  else $display("ok   user mode: wire_tx_data = {4{2A5}} on every valid quad");
  chk_status("checker following user mode", 0, 0, 16'h0000);
  // 5 explicit check_mode; then everything off
  stop; dbg=0; field(`PT_D_DEBUG_PATTERN__TX_MODE_LSB,3,2); field(`PT_D_DEBUG_PATTERN__CHECK_ENABLE_LSB,1,1);
  field(`PT_D_DEBUG_PATTERN__CHECK_MODE_LSB,3,2); start; run(2000);
  chk_status("tx PRBS15, check_mode PRBS15", 1, 0, 16'h0000);
  stop; field(`PT_D_DEBUG_PATTERN__CHECK_MODE_LSB,3,1); start; run(2000);
  chk_status("tx PRBS15, check_mode PRBS7", 0, 0, 16'h0000);
  stop; field(`PT_D_DEBUG_PATTERN__CHECK_ENABLE_LSB,1,0); field(`PT_D_DEBUG_PATTERN__CHECK_MODE_LSB,3,0); start; run(1000);
  chk_status("check_enable 0, wire_trim 0", 0, 0, 16'h0000);
  // 6 checked-word counter
  stop; dbg=0; field(`PT_D_DEBUG_PATTERN__TX_MODE_LSB,3,1); field(`PT_D_DEBUG_PATTERN__CHECK_ENABLE_LSB,1,1); start;
  run(30000); chk_status("counter run PRBS7", 1, 0, 16'h0000);
  chk_words("counter = locked words / 4096", wref/4096);
  if (wref < 3*4096) begin errors=errors+1; $display("FAIL counter run too short (%0d words)", wref); end
  pulse_field(`PT_D_DEBUG_PATTERN__CHECK_CLEAR_LSB); chk_words("counter after check_clear", 0);
  stop; field(`PT_D_DEBUG_PATTERN__TX_INVERT_LSB,1,1); start; run(12000);
  chk_status("counter, unlocked (inverted)", 0, 0, 16'h0000); chk_words("counter while never locked (negative)", 0);
  stop; field(`PT_D_DEBUG_PATTERN__TX_INVERT_LSB,1,0); start; run(500);
  // 4096-boundary walk: start just below a prescaler wrap and below a wc_lo wrap; the always-on boundary check must see steps
  poking=1; @(negedge wire_rx_clk); dut.wc_hi = 14'h0005; dut.wc_lo = 14'h3FFE; dut.wc_pre = 12'hFF0; dut.wc_pc = 1'b0;
`ifdef EQUIV
  rdig.wc_hi = 14'h0005; rdig.wc_lo = 14'h3FFE; rdig.wc_pre = 12'hFF0;
`endif
  @(negedge wire_rx_clk); poking=0; k = bnd_n; run(9000);
  if (bnd_n - k < 2 || dut.wc_hi !== 14'h0006) begin errors=errors+1; $display("FAIL 4096-boundary walk: %0d wc_lo steps, wc_hi %h (expected >=2, 0006)", bnd_n-k, dut.wc_hi); end
  else $display("ok   4096-boundary walk: %0d wc_lo steps across the wrap, wc_hi carried to %h", bnd_n-k, dut.wc_hi);
  poking=1; @(negedge wire_rx_clk); dut.wc_hi = 14'h3FFF; dut.wc_lo = 14'h3FFF; dut.wc_pre = 12'hF00; dut.wc_pc = 1'b0;
`ifdef EQUIV
  rdig.wc_hi = 14'h3FFF; rdig.wc_lo = 14'h3FFF; rdig.wc_pre = 12'hF00;
`endif
  @(negedge wire_rx_clk); poking=0; run(2000);
  chk_words("counter saturates at 2^28 - 1", 28'hFFFFFFF);
  run(2000); chk_words("counter stays saturated", 28'hFFFFFFF);
  // 7 internal loopback, line cut
  stop; dbg=0; line_cut=1; field(`PT_D_DEBUG_PATTERN__TX_MODE_LSB,3,3); field(`PT_D_DEBUG_PATTERN__CHECK_ENABLE_LSB,1,1); start;
  run(3000); chk_status("line cut, loopback off (negative)", 0, 0, 16'h0000);
  stop; field(`PT_D_DEBUG_PATTERN__LOOPBACK_LSB,1,1); start; run(3000);
  chk_status("line cut, loopback on: PRBS31 locks", 1, 0, 16'h0000);
  pulse_field(`PT_D_DEBUG_PATTERN__INJECT_LSB); run(500);
  chk_status("loopback, one inject counted", 1, 0, 16'h0001);
  stop; dbg=0; line_cut=0;
  if (bnd_err) begin errors=errors+bnd_err; $display("FAIL 4096-boundary checks: %0d", bnd_err); end else $display("ok   4096 boundary: %0d wc_lo steps, all on a prescaler wrap, wc_pc == &wc_pre throughout", bnd_n);
`ifdef EQUIV
  if (eq_err) begin errors=errors+1; $display("EQ FAIL %0d mismatching edges of %0d", eq_err, eq_n); end else $display("EQ PASS %0d edges: 47 outputs + counter state identical to the pre-change RTL", eq_n);
`endif
  if (errors==0) $display("DIGITAL_PRBS_PASS"); else $display("DIGITAL_PRBS_FAIL %0d", errors);
  $finish;
 end
 initial begin #20000000; $display("DIGITAL_PRBS_FAIL timeout"); $finish; end
endmodule
