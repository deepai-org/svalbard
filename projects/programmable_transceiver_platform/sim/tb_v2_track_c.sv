`timescale 1ns/1ps
`default_nettype none
// Track C regression & v1-must-fail bench (spec/v2-plan.md).
// Tests every Track C RTL bugfix directly on pt_digital_macro (PT_CHIP=1 rf, PT_CHIP=2 wired),
// pt_startup_guard, pt_digital (halfband tx_interp=1), pt_monitor, and pt_wrx_ctl.
// Prints TRACK_C_PASS on 0 errors, or TRACK_C_FAIL <n> with per-item FAIL lines.
module tb_v2_track_c;
 integer errors = 0;
 task check(input cond, input [8*64-1:0] name);
  begin
   if (cond !== 1'b1) begin
    errors = errors + 1;
    $display("FAIL %0s", name);
   end else begin
    $display("PASS %0s", name);
   end
  end
 endtask

 // ==========================================================================
 // 1. pt_wired macro instance (PT_CHIP=2): USB-04, DIG-11, BRD-03, CDC-03(host_clk), DBG-04(32,37)
 // ==========================================================================
 reg w_rst_n=1, w_por_n=1, w_sclk=0, w_cs_n=0, w_mosi=0;
 reg w_ref_clk=0, w_hword_clk=0, w_wtx_clk=0, w_wrx_wstb=0;
 reg w_pg_pll=1, w_pg_wired=1, w_pg_debug=1;
 wire w_miso, w_miso_oe;
 wire [5:0] w_island_en, w_island_on, w_island_off;
 wire [59:0] w_atb1_sw;
 wire w_c_rxlevel_en, w_c_rxlevel_half, w_c_ctle_en, w_c_rxselect_en, w_c_rxselect_direct;
 wire w_c_wiredtx_ser_en, w_c_wiredtx_bias_en, w_c_usb_hs_en;
 wire [39:0] w_wire_tx_data;

 always #10 w_ref_clk = ~w_ref_clk;         // 50 MHz REF_CLK
 always #4  w_hword_clk = ~w_hword_clk;     // 125 MHz host word clk
 always #10 if (w_c_wiredtx_ser_en) w_wtx_clk = ~w_wtx_clk; // 50 MHz WORD_CLK40 gated by SER_EN

 pt_digital_macro #(.PT_CHIP(2)) dut_w(
  .reset_n_pad(w_rst_n), .por_n(w_por_n), .por_bypass(1'b0), .fault(1'b0),
  .spi_sclk(w_sclk), .spi_cs_n(w_cs_n), .spi_mosi(w_mosi), .spi_miso(w_miso), .spi_miso_oe(w_miso_oe),
  .ref_clk(w_ref_clk), .host_word_clk(w_hword_clk), .ct_wclk(w_hword_clk),
  .h2d_clk(1'b0), .h2d_pin(10'd0),
  .wire_rx_wstb(w_wrx_wstb), .wire_tx_clk(w_wtx_clk), .rf_rx_clk(1'b0), .rf_tx_clk(1'b0),
  .wire_rx_word(20'd0), .wire_rx_edge(20'd0), .wire_tx_data(w_wire_tx_data),
  .rf_rx_sample(24'd0), .rf_rx_sample_b(24'd0), .rf_rx_ph_i(1'b0), .rf_rx_ph_q(1'b0),
  .fc_src(6'd0),
  .s_pg_rf_rx(1'b0), .s_pg_rf_tx(1'b0), .s_pg_rf_tx_b(1'b0), .s_pg_lod(1'b0), .s_pg_lo(1'b0),
  .s_pg_wired_rx(w_pg_wired), .s_pg_wired_cap(w_pg_wired), .s_pg_wired_tx(w_pg_wired), .s_pg_wired_tx_b(w_pg_wired),
  .s_pg_pll(w_pg_pll), .s_pg_conv(1'b0), .s_pg_debug(w_pg_debug), .wired_on_ext(1'b0),
  .s_pll_tx_lock(1'b1), .s_pll_cdr_lock(1'b1), .s_ref_present(1'b1), .s_aux_present(1'b0), .s_wtx_ext_present(1'b0),
  .s_adc_i_ovl(1'b0), .s_adc_i_b_ovl(1'b0), .s_adc_q_ovl(1'b0), .s_adc_q_b_ovl(1'b0),
  .s_adc_i_done(1'b0), .s_adc_i_b_done(1'b0), .s_adc_q_done(1'b0), .s_adc_q_b_done(1'b0), .s_refbuf_ready(1'b0),
  .s_detect_diff_pos(1'b0), .s_detect_diff_neg(1'b0), .s_detect_se_p(1'b0), .s_detect_se_n(1'b0),
  .s_wrx_slp(1'b0), .s_wrx_slm(1'b0), .s_wtx_ext_data(1'b0), .s_wtx_run(1'b0), .s_lo_vtdet(1'b0),
  .island_en(w_island_en), .island_on(w_island_on), .island_off(w_island_off),
  .atb1_sw(w_atb1_sw),
  .c_rxlevel_en(w_c_rxlevel_en), .c_rxlevel_half(w_c_rxlevel_half),
  .c_ctle_en(w_c_ctle_en), .c_rxselect_en(w_c_rxselect_en), .c_rxselect_direct(w_c_rxselect_direct),
  .c_wiredtx_ser_en(w_c_wiredtx_ser_en), .c_wiredtx_bias_en(w_c_wiredtx_bias_en),
  .c_usb_hs_en(w_c_usb_hs_en)
 );

 task automatic w_spi(input [7:0] cmd, input [7:0] addr, input [15:0] data, output [15:0] q);
  integer bi; reg [31:0] fr;
  begin
   fr = {cmd, addr, data}; q = 0; w_cs_n = 0; #50;
   for (bi = 31; bi >= 0; bi = bi - 1) begin
    w_mosi = fr[bi]; #50; w_sclk = 1; if (bi < 16) q[bi] = w_miso; #50; w_sclk = 0;
   end
   #50; w_cs_n = 1; w_mosi = 0; #100;
  end
 endtask
 task automatic w_wr(input [7:0] a, input [15:0] d); reg [15:0] tmp; begin w_spi(8'h80, a, d, tmp); end endtask
 task automatic w_rd(input [7:0] a, output [15:0] q); begin w_spi(8'h00, a, 16'h0, q); end endtask
 task automatic w_commit(output [15:0] err); begin w_wr(8'h05, 16'hFFFF); w_wr(8'h06, 16'h0001); w_rd(8'h05, err); end endtask

 // ==========================================================================
 // 2. pt_rf macro instance (PT_CHIP=1): ISL-05, RFT-08, DBG-04(10,32)
 // ==========================================================================
 reg r_rst_n=1, r_por_n=1, r_sclk=0, r_cs_n=0, r_mosi=0;
 reg r_ref_clk=0, r_rftx_clk=0, r_lo_vtdet_in=1;
 wire r_miso, r_miso_oe;
 wire [59:0] r_atb1_sw;
 wire r_c_rfdriver_en, r_c_rfdriver_mute, r_c_lo_vreg_en;

 always #10 r_ref_clk = ~r_ref_clk;

 pt_digital_macro #(.PT_CHIP(1)) dut_r(
  .reset_n_pad(r_rst_n), .por_n(r_por_n), .por_bypass(1'b0), .fault(1'b0),
  .spi_sclk(r_sclk), .spi_cs_n(r_cs_n), .spi_mosi(r_mosi), .spi_miso(r_miso), .spi_miso_oe(r_miso_oe),
  .ref_clk(r_ref_clk), .host_word_clk(1'b0), .ct_wclk(1'b0),
  .h2d_clk(1'b0), .h2d_pin(10'd0),
  .wire_rx_wstb(1'b0), .wire_tx_clk(1'b0), .rf_rx_clk(1'b0), .rf_tx_clk(r_rftx_clk),
  .wire_rx_word(20'd0), .wire_rx_edge(20'd0),
  .rf_rx_sample(24'd0), .rf_rx_sample_b(24'd0), .rf_rx_ph_i(1'b0), .rf_rx_ph_q(1'b0),
  .fc_src(6'd0),
  .s_pg_rf_rx(1'b1), .s_pg_rf_tx(1'b1), .s_pg_rf_tx_b(1'b1), .s_pg_lod(1'b1), .s_pg_lo(1'b1),
  .s_pg_wired_rx(1'b0), .s_pg_wired_cap(1'b0), .s_pg_wired_tx(1'b0), .s_pg_wired_tx_b(1'b0),
  .s_pg_pll(1'b1), .s_pg_conv(1'b1), .s_pg_debug(1'b1), .wired_on_ext(1'b0),
  .s_pll_tx_lock(1'b1), .s_pll_cdr_lock(1'b1), .s_ref_present(1'b1), .s_aux_present(1'b0), .s_wtx_ext_present(1'b0),
  .s_adc_i_ovl(1'b0), .s_adc_i_b_ovl(1'b0), .s_adc_q_ovl(1'b0), .s_adc_q_b_ovl(1'b0),
  .s_adc_i_done(1'b0), .s_adc_i_b_done(1'b0), .s_adc_q_done(1'b0), .s_adc_q_b_done(1'b0), .s_refbuf_ready(1'b1),
  .s_detect_diff_pos(1'b0), .s_detect_diff_neg(1'b0), .s_detect_se_p(1'b0), .s_detect_se_n(1'b0),
  .s_wrx_slp(1'b0), .s_wrx_slm(1'b0), .s_wtx_ext_data(1'b0), .s_wtx_run(1'b0), .s_lo_vtdet(r_lo_vtdet_in),
  .atb1_sw(r_atb1_sw),
  .c_rfdriver_en(r_c_rfdriver_en), .c_rfdriver_mute(r_c_rfdriver_mute), .c_lo_vreg_en(r_c_lo_vreg_en)
 );

 task automatic r_spi(input [7:0] cmd, input [7:0] addr, input [15:0] data, output [15:0] q);
  integer bi; reg [31:0] fr;
  begin
   fr = {cmd, addr, data}; q = 0; r_cs_n = 0; #50;
   for (bi = 31; bi >= 0; bi = bi - 1) begin
    r_mosi = fr[bi]; #50; r_sclk = 1; if (bi < 16) q[bi] = r_miso; #50; r_sclk = 0;
   end
   #50; r_cs_n = 1; r_mosi = 0; #100;
  end
 endtask
 task automatic r_wr(input [7:0] a, input [15:0] d); reg [15:0] tmp; begin r_spi(8'h80, a, d, tmp); end endtask
 task automatic r_rd(input [7:0] a, output [15:0] q); begin r_spi(8'h00, a, 16'h0, q); end endtask
 task automatic r_commit(output [15:0] err); begin r_wr(8'h05, 16'hFFFF); r_wr(8'h06, 16'h0001); r_rd(8'h05, err); end endtask

 // ==========================================================================
 // 3. Standalone pt_startup_guard (RFT-08), pt_monitor (CDC-03), pt_digital (DIG-12), pt_wrx_ctl (CDC-03)
 // ==========================================================================
 reg sg_clk=0, sg_rst_n=1, sg_en=0; wire sg_hold;
 always #5 sg_clk = ~sg_clk;
 pt_startup_guard #(.LOG2N(4)) dut_sg(.clk(sg_clk), .rst_n(sg_rst_n), .en(sg_en), .hold(sg_hold));

 reg mon_rst_n=1, mon_req_ref=1; wire mon_fault, mon_ready;
 pt_monitor dut_mon(
  .rst_n(mon_rst_n), .mon_clk(1'b0), .ref_clk(1'b0), .in_clk(1'b0),
  .rf_lock(1'b0), .wire_lock(1'b0), .island_pgood(6'd0), .supply_win_ok(6'd0),
  .cfg_require_reference(mon_req_ref), .cfg_require_input_clock(1'b0),
  .cfg_require_rf_lock(1'b0), .cfg_require_wire_lock(1'b0),
  .cfg_required_supply_mask(6'd0), .cfg_loss_timeout_ticks(12'd4),
  .cfg_qualification_ticks(16'd1), .clear_fault(1'b0),
  .fault(mon_fault), .ready(mon_ready), .cause(), .cause_mon_clk(),
  .qualified(), .ref_alive(), .in_alive(), .mon_dead()
 );

 // DIG-12: pt_digital halfband TX burst via playback memory (tx_interp=1, payload_iq=1)
 reg dig_rst_n=1, dig_sclk=0, dig_cs_n=0, dig_mosi=0, dig_rf_clk=0;
 wire dig_miso, dig_miso_oe, dig_rf_valid, dig_rf_mute;
 wire [23:0] dig_rf_sample;
 always #6.25 dig_rf_clk = ~dig_rf_clk; // 80 MHz DAC clock
 pt_digital #(.PT_CHIP(1)) dut_dig(
  .rst_n(dig_rst_n), .ref_clk(1'b0), .host_sclk(dig_sclk), .host_cs_n(dig_cs_n), .host_mosi(dig_mosi),
  .host_miso(dig_miso), .host_miso_oe(dig_miso_oe), .host_tx_clk(1'b0), .host_rx_clk(1'b0),
  .core_rst_n(dig_rst_n), .core_rel_n(dig_rst_n),
  .wire_rx_clk(1'b0), .wire_tx_clk(1'b0), .rf_rx_clk(1'b0), .rf_tx_clk(dig_rf_clk),
  .h2d_quad(40'd0), .wire_rx_data(40'd0), .wire_rx_valid(1'b0), .wire_tx_request(1'b0),
  .rf_rx_sample(24'd0), .rf_rx_valid(1'b0), .rf_tx_sample(dig_rf_sample), .rf_tx_valid(dig_rf_valid),
  .rf_mute(dig_rf_mute), .rf_tx_request(1'b1), .calibration_above_target(1'b0),
  .por_n(1'b1), .por_path(3'b0), .fault(1'b0), .island_pgood(6'h3F),
  .fc_src(7'd0), .analog_status(12'd0), .wire_analog_status(13'd0), .obs_extra(3'd0),
  .linecode(1'b0),
  .mon_cause(10'd0), .mon_qualified(10'd0), .mon_cause_clk(1'b0), .mon_ready(1'b0), .mon_dead(1'b0),
  .mon_ref_alive(1'b0), .mon_in_alive(1'b0), .mon_fault(1'b0),
  .wtx_state(3'd0), .wrx_state(3'd0), .wtx_seq_fault(1'b0), .wtx_ring_ready(1'b0),
  .wrx_flags(8'd0), .wrx_fll_win(8'd0), .wrx_pick_acc(8'd0), .wrx_slip_cnt(8'd0), .wrx_fll_err(14'd0), .wrx_viol(5'd0),
  .usb_line(2'd0), .usb_flags(7'd0), .usb_stream(5'd0), .usb_ta(2'd0),
  .hs_repeat(1'b0), .ta_mode(1'b0), .ta_go(1'b0),
  .sw_pg(10'd0), .h2d_ovf(1'b0), .h2d_unf(1'b0), .wtx_run(1'b0),
  .lo_vt_high(1'b0), .lo_vt_runaway(1'b0)
 );
 task automatic d_spi(input [7:0] cmd, input [7:0] addr, input [15:0] data, output [15:0] q);
  integer bi; reg [31:0] fr;
  begin
   fr = {cmd, addr, data}; q = 0; dig_cs_n = 0; #50;
   for (bi = 31; bi >= 0; bi = bi - 1) begin
    dig_mosi = fr[bi]; #50; dig_sclk = 1; if (bi < 16) q[bi] = dig_miso; #50; dig_sclk = 0;
   end
   #50; dig_cs_n = 1; dig_mosi = 0; #100;
  end
 endtask
 task automatic d_wr(input [7:0] a, input [15:0] d); reg [15:0] tmp; begin d_spi(8'h80, a, d, tmp); end endtask

 // CDC-03: pt_wrx_ctl ms1==ms2 vs ms2==ms3 check
 reg wrx_clk=0, wrx_rst_n=1; reg [2:0] wrx_man_psel=3'd0;
 wire [2:0] wrx_psel;
 always #5 wrx_clk = ~wrx_clk;
 pt_wrx_ctl dut_wrx(
  .ref_clk(w_ref_clk), .wire_rx_clk(wrx_clk), .rst_n(wrx_rst_n), .cfg_en(1'b1), .cfg_restart(1'b0),
  .cfg_freq_src(2'd0), .cfg_fll_auto(1'b0), .cfg_fll_inv(1'b0), .cfg_fll_shift(3'd0), .cfg_fll_tol(8'd0), .cfg_fll_loss(12'd0),
  .cfg_fll_man_trig(1'b0), .cfg_fll_man_dir(1'b0), .cfg_fll_man_len(8'd0),
  .cfg_pick_auto(1'b0), .cfg_pick_inv(1'b0), .cfg_pick_thr(6'd1), .cfg_pick_hold(4'd1),
  .cfg_man_psel(wrx_man_psel), .cfg_man_slipp_trig(1'b0), .cfg_man_slipm_trig(1'b0),
  .cfg_ew_half(1'b0), .cfg_viol_thr(5'd0), .cfg_idle_words(4'd0), .cfg_lock_exp(4'd0), .cfg_loss_exp(2'd0), .cfg_valid_mode(2'd0),
  .fc_upd(1'b0), .fc_diff(14'd0), .fc_locked(1'b0), .s_pll_cdr_lock(1'b0), .s_wrx_slp(1'b0), .s_wrx_slm(1'b0),
  .wire_rx_data(40'd0), .wire_rx_edge(20'd0),
  .c_wrx_cap_psel(wrx_psel)
 );

 reg [15:0] err;
 integer k, mismatch_mute, seen_valid;

 initial begin
  #50; w_rst_n=0; w_por_n=0; w_cs_n=1; r_rst_n=0; r_por_n=0; r_cs_n=1; sg_rst_n=0; mon_rst_n=0; mon_req_ref=0; dig_rst_n=0; dig_cs_n=1; wrx_rst_n=0;
  #200; w_por_n=1; w_rst_n=1; r_por_n=1; r_rst_n=1; sg_rst_n=1; mon_rst_n=1; dig_rst_n=1; wrx_rst_n=1;
  #200;

  // ---- TEST 7c (DBG-04): ATB1 code 32 (REF_VCM) must work with pll OFF on both chips
  r_wr(8'h4A, 16'd32 << 6); r_commit(err);
  check(err == 16'd0 && r_atb1_sw[31] === 1'b1, "DBG-04_code32_rf_pll_off");
  w_wr(8'h4A, 16'd32 << 6); w_commit(err);
  check(err == 16'd0 && w_atb1_sw[31] === 1'b1, "DBG-04_code32_wired_pll_off");
  w_wr(8'h4A, 16'd0); w_commit(err);
  r_wr(8'h4A, 16'd0); r_commit(err);

  // ---- TEST 7c (DBG-04): ATB1 code 10 rejected on pt_rf (even with pll ON)
  r_wr(8'h40, 16'h0004); r_commit(err); // pll=1
  r_wr(8'h4A, 16'd10 << 6); r_rd(8'h05, err);
  check(err != 16'd0 && r_atb1_sw[9] === 1'b0, "DBG-04_code10_rf_rejected");
  r_wr(8'h05, 16'hFFFF); r_wr(8'h4A, 16'd0); r_commit(err);

  // ---- TEST 7c (DBG-04): ATB1 code 37 on pt_wired with pll ON must NOT close atb1_sw[36]
  w_wr(8'h40, 16'h0004); w_commit(err); // pll=1
  w_wr(8'h4A, 16'd37 << 6); w_commit(err);
  check(w_atb1_sw[36] === 1'b0, "DBG-04_code37_wired_blocked");
  w_wr(8'h4A, 16'd0); w_commit(err);

  // ---- TEST 7b (CDC-03): unwired host_clk=2 (ref_in) and 6 (h2d_direct) rejected
  w_wr(8'h05, 16'hFFFF); w_wr(8'h42, 16'd2 << 9); w_rd(8'h05, err);
  check(err != 16'd0, "CDC-03_host_clk_2_rejected");
  w_wr(8'h05, 16'hFFFF); w_wr(8'h42, 16'd6 << 9); w_rd(8'h05, err);
  check(err != 16'd0, "CDC-03_host_clk_6_rejected");
  w_wr(8'h05, 16'hFFFF); w_wr(8'h42, 16'd0); w_commit(err);

  // ---- TEST 1 (USB-04): full pt_digital_macro USB 2.0 HS RX+TX+turnaround path
  w_wr(8'h40, 16'h0005); w_commit(err); // pll=1, wired=1
  w_wr(8'h86, 16'h0001); // rxlevel.config.path = bypass (1)
  w_wr(8'h99, 16'h0001); // usbdrive.select.branch = hs (1)
  w_wr(8'h9A, 16'h0002); // usbdrive.state.state = active (2)
  w_wr(8'h9D, 16'h0100); // usbhs.config.tx_enable = 1
  w_wr(8'hA0, 16'h0000); // wiredtx.idle.idle = 0
  w_wr(8'hA1, 16'h0002); // wiredtx.state.state = active (2)
  w_wr(8'h78, 16'h0010); // digital.transport_config.hs_repeat = 1
  w_wr(8'hB1, 16'h1000); // usb.config.hs_turnaround = 1
  w_wr(8'hAA, 16'h3009); // ring_l.config: enable=1, band=1, ready_select=3
  w_commit(err);
  check(err == 16'd0 && w_c_rxlevel_en === 1'b1 && w_c_rxlevel_half === 1'b0 && w_c_usb_hs_en === 1'b1, "USB-04a_rxlevel_bypass_allowed");
  check(w_c_wiredtx_bias_en === 1'b1, "USB-04c_wiredtx_bias_en_on");
  #70000;
  check(dut_w.wtx_state == 3'd3 && dut_w.wire_tx_request_q === 1'b1, "USB-04b_wtx_ctl_reaches_S_RUN_and_req");

  // Clean up USB-04 state before BRD-03 / DIG-11
  w_wr(8'h9D, 16'h0000); w_wr(8'h99, 16'h0000); w_wr(8'h9A, 16'h0000);
  w_wr(8'hA0, 16'h0001); w_wr(8'hA1, 16'h0000); w_wr(8'h86, 16'h0000);
  w_wr(8'h78, 16'h0000); w_wr(8'hB1, 16'h0000); w_wr(8'hAA, 16'h0FF8); w_commit(err);

  // ---- TEST 5 (BRD-03 RTL interlock): ctle active with rxselect off must drive c_rxselect_en=1, direct=0
  w_wr(8'h6B, 16'h0002); // ctle.state.state = active (2)
  w_wr(8'h8A, 16'h0000); // rxselect.state.state = off (0)
  w_commit(err);
  check(err == 16'd0 && w_c_ctle_en === 1'b1 && w_c_rxselect_en === 1'b1 && w_c_rxselect_direct === 1'b0, "BRD-03_ctle_interlocks_rxselect_en");
  w_wr(8'h6B, 16'h0000); w_commit(err);

  // ---- TEST 4 (DIG-11): PP-05 wired -> pll commit rule + island_on[0] drops when s_pg_pll drops
  w_wr(8'h41, 16'h0001); w_commit(err); // debug.pgood_override.wired = 1
  w_wr(8'h40, 16'h0001); w_commit(err); // try pll=0 while wired=1 -> MUST be rejected!
  check(err != 16'd0, "DIG-11a_pll0_while_wired1_rejected");
  w_wr(8'h06, 16'h0002); w_wr(8'h05, 16'hFFFF);
  w_pg_pll = 0; #200;
  check(w_island_en[0] === 1'b0 && w_island_on[0] === 1'b0, "DIG-11b_island_on0_drops_with_pll_pgood");
  w_pg_pll = 1; #100;

  // ---- TEST 2 (ISL-05): pt_rf external-LO mode (lo_mode=1 -> c_lo_vreg_en=0) must clamp lo_vtdet=0
  r_wr(8'h40, 16'h0022); // rf=1 (bit1), debug=1 (bit5), pll=0, conv=0
  r_wr(8'h84, 16'h0001); // rfpll.config.lo_mode = 1 (external passive)
  r_wr(8'h85, 16'h0002); // rfpll.state.state = active (2)
  r_commit(err);
  r_lo_vtdet_in = 1'b1; #100;
  check(err == 16'd0 && r_c_lo_vreg_en === 1'b0 && dut_r.lo_vtdet === 1'b0, "ISL-05_lo_vtdet_clamped_ext_lo");

  // ---- TEST 3a (RFT-08): bb_tap TX injection with rf_tx_clk stopped must allow c_rfdriver_mute=0
  r_wr(8'h50, 16'h0002); // consolidation.bbfilter.direction = tx (2)
  r_wr(8'h43, 16'h0006); // debug.bb_tap.mode = inject_tx_filter (6)
  r_wr(8'h83, 16'h0002); // rfdriver.state.state = active (2)
  r_wr(8'h82, 16'h0000); // rfdriver.mute.mute = 0
  r_commit(err); #200;
  check(err == 16'd0 && r_c_rfdriver_en === 1'b1 && r_c_rfdriver_mute === 1'b0, "RFT-08a_bb_tap_tx_inj_unmuted");

  // ---- TEST 3b (RFT-08): pt_startup_guard has 2-FF release sync (cnt stays 0 on first 2 rising edges after en rises)
  @(negedge sg_clk); sg_en = 1;
  @(posedge sg_clk); #1;
  check(dut_sg.cnt === 5'd0, "RFT-08b_startup_guard_2ff_rel_edge1");
  @(posedge sg_clk); #1;
  check(dut_sg.cnt === 5'd0, "RFT-08b_startup_guard_2ff_rel_edge2");

  // ---- TEST 7a (CDC-03): pt_monitor armed with mon_clk=0 and ref_clk=0 must assert fault=1 immediately
  mon_req_ref = 1'b1; #100;
  check(mon_fault === 1'b1 && mon_ready === 1'b0, "CDC-03_monitor_fault_when_mon_clk_stopped");

  // ---- TEST 7d (CDC-03): pt_wrx_ctl ms_eq compares ms2==ms3 (not raw ms1==ms2)
  repeat (10) @(posedge wrx_clk);
  @(negedge wrx_clk); wrx_man_psel = 3'd5;
  @(posedge wrx_clk); // edge 1: ms1<=5, ms2<=0, ms3<=0
  @(posedge wrx_clk); // edge 2: ms1<=5, ms2<=5, ms3<=0
  @(posedge wrx_clk); #1; // edge 3: ms1<=5, ms2<=5, ms3<=5; v1 computes ms_eq<=1 (5==5), v2 computes ms_eq<=0 (5==0)!
  check(dut_wrx.ms_eq === 1'b0, "CDC-03_wrx_ctl_ms_eq_uses_ms2_ms3");

  // ---- TEST 6 (DIG-12): pt_digital halfband TX (tx_interp=1) rf_mute alignment across playback burst
  d_wr(8'h40, 16'h0016); // rf=1, pll=1, conv=1
  d_wr(8'h78, 16'h0005); // payload_iq=1, tx_interp=1
  d_wr(8'h06, 16'h0001); // commit
  d_wr(8'h23, (16'd23 << 8) | 16'd1); // playback=1 (bit0), last=23 (bits 12:8) -> 24 quads = 40 samples (>= RF_START+2)
  for (k = 0; k < 24; k = k + 1) begin
   d_wr(8'h20, k[15:0]);
   d_wr(8'h21, 16'h0100 + k[15:0]);
   d_wr(8'h22, 16'h0040);
  end
  d_wr(8'h01, 16'h0001); // ENABLE = 1
  mismatch_mute = 0; seen_valid = 0;
  for (k = 0; k < 200; k = k + 1) begin
   @(posedge dig_rf_clk); #1;
   if (dig_rf_valid === 1'b1) seen_valid = seen_valid + 1;
   if (dig_rf_valid === 1'b1 && dig_rf_mute !== 1'b0) mismatch_mute = mismatch_mute + 1;
   if (dig_rf_valid === 1'b0 && dig_rf_mute !== 1'b1) mismatch_mute = mismatch_mute + 1;
  end
  $display("INFO DIG-12 seen_valid=%0d mismatch_mute=%0d play=%b en=%b hb=%b iq=%b ecnt=%0d run=%b",
   seen_valid, mismatch_mute, dut_dig.playback_enable, dut_dig.enable, dut_dig.tx_halfband,
   dut_dig.core.payload_iq, dut_dig.core.egress_count, dut_dig.core.rf_running);
  check(seen_valid >= 60 && mismatch_mute == 0, "DIG-12_halfband_rf_mute_aligned");

  if (errors == 0) $display("TRACK_C_PASS");
  else $display("TRACK_C_FAIL %0d", errors);
  $finish;
 end
endmodule
`default_nettype wire
