// v5 Item 7b / DIG-03 FPGA-side budget: one-way latencies of the real host link + pt_digital / pt_core (RTL),
// derived from sim/tb_digital_wire40.sv (same FPGA models pt_dense_link_tx / pt_dense_link_rx, same pad-edge link).
//   H2D: FPGA source holds 4 new words (one quad) at t0 (on hclk) -> pt_core egress bank non-empty (wire_tx_clk) at t1.
//        This is the "staging" latency: a response must enter the H2D link this long before ta_go.
//   D2H: a wired RX quad valid at a wire_rx_clk edge t0 -> first of its words decoded by the FPGA receiver at t1.
// Host word clock: +HCLK_HALF (1.6 = 312.5 Mword/s full rate, 3.2 = div2). Wire clocks 48 MHz, not phase-locked to hclk.
// Prints "H <ns>" / "D <ns>" per trial and LAT_DONE.
`timescale 1ns/1ps
`include "pt_regmap_defs.svh"
module tb_fpga_lat;
 reg rst_n=1,por_n=1,hclk=0,wclk=0,wrclk=0,sclk=0;
 real hh=1.6;
 initial begin if($value$plusargs("HCLK_HALF=%f",hh)); end
 always #(hh) hclk=~hclk;
 initial begin #0.77; forever #10.41667 wclk=~wclk; end
 initial begin #3.31; forever #10.41700 wrclk=~wrclk; end
 reg ftx_rst=1,frx_rst=1;
 reg[9:0]src=0;reg[6:0]src_count=0;wire src_pop,iq_pop;wire[9:0]h2d;
 pt_dense_link_tx fpga_tx(hclk,ftx_rst,1'b0,src,10'h000,src_count,6'd0,4'd0,8'd0,src_pop,iq_pop,h2d);
 reg add4=0;
 always @(posedge hclk) begin
  if(add4) begin src_count<=src_count+4-(src_pop?1:0); end
  else if(src_pop) src_count<=src_count-1'b1;
  if(src_pop) src<=src+1'b1;
 end
 reg[9:0]d2h;wire[9:0]fdata;wire fwv,fqv,fcv,ffault,flocked;wire[3:0]fop;wire[7:0]farg;
 pt_dense_link_rx fpga_rx(hclk,frx_rst,1'b0,d2h,1'b1,1'b1,fdata,fwv,fqv,fcv,ffault,flocked,fop,farg);
 reg[39:0]wire_rx_data=0;reg wire_rx_valid=0;reg wire_tx_request=1;
 wire[39:0]wire_tx_data;wire wire_tx_valid,wire_idle,rf_tx_valid,rf_mute,enable,mode8,host_miso,host_miso_oe;
 wire[23:0]rf_tx_sample;wire[15:0]rf_trim,wire_trim,clock_trim,status;wire[11:0]calibration_trial;
 wire[`PT_ANALOG_CFG_W-1:0]analog_cfg;wire[`PT_DEBUG_CFG_W-1:0]debug_cfg;wire[`PT_ISLAND_W-1:0]island_en,island_on;
 wire[`PT_ATB_W-1:0]atb0_sw,atb1_sw;
 wire rx_en_aux,rx_en_wclk,rx_en_wtx_ext,clk_obs_oe,dbg_obs0,dbg_obs0_oe,dbg_obs1,dbg_obs1_oe,commit_toggle;
 reg h2d_clk=0;always @(negedge hclk)h2d_clk<=!h2d_clk;
 wire core_clk,core_rst_n,core_rel_n;wire[39:0]h2d_quad,d2h_quad;wire[9:0]d2h_pin;
 reg hddr=0;always @(posedge hclk)hddr<=!hddr;
 pt_host_link link(.rst_n(rst_n),.mode(2'd0),.d2h_enable(1'b1),.h2d_clk(h2d_clk),.h2d_pin(h2d),.link_clk(hddr),.word_clk(hclk),
  .core_clk(core_clk),.core_rst_n(core_rst_n),.core_rel_n(core_rel_n),.h2d_quad(h2d_quad),.d2h_quad(d2h_quad),.d2h_pin(d2h_pin),.d2h_clk_pin(),.d2h_stagger(1'b0),.d2h_oe(),
  .h2d_overflow(),.h2d_underflow());
 always @(negedge hclk)d2h<=d2h_pin;
 pt_digital dut(.rst_n(rst_n),.core_rst_n(core_rst_n),.core_rel_n(core_rel_n),.ref_clk(1'b0),.host_sclk(sclk),.host_cs_n(1'b1),.host_mosi(1'b0),.host_miso(host_miso),
  .host_miso_oe(host_miso_oe),.host_tx_clk(core_clk),.host_rx_clk(core_clk),.wire_rx_clk(wrclk),.wire_tx_clk(wclk),
  .rf_rx_clk(1'b0),.rf_tx_clk(1'b0),.h2d_quad(h2d_quad),.d2h_quad(d2h_quad),.wire_rx_data(wire_rx_data),.wire_rx_valid(wire_rx_valid),
  .wire_tx_data(wire_tx_data),.wire_tx_valid(wire_tx_valid),.wire_idle(wire_idle),.wire_tx_request(wire_tx_request),
  .rf_rx_sample(24'd0),.rf_rx_valid(1'b0),.rf_tx_sample(rf_tx_sample),.rf_tx_valid(rf_tx_valid),.rf_mute(rf_mute),
  .rf_tx_request(1'b0),.enable(enable),.mode8(mode8),.rf_trim(rf_trim),.wire_trim(wire_trim),.clock_trim(clock_trim),
  .calibration_above_target(1'b0),.calibration_trial(calibration_trial),.status(status),.por_n(por_n),.por_path(3'b0),.fault(1'b0),
  .island_pgood(6'd0),.fc_src(6'd0),.cdr_freq_locked(),.analog_status(12'd0),.wire_analog_status(13'd0),.analog_cfg(analog_cfg),
  .debug_cfg(debug_cfg),.island_en(island_en),.island_on(island_on),.atb0_sw(atb0_sw),.atb1_sw(atb1_sw),.rx_en_aux(rx_en_aux),
  .rx_en_wclk(rx_en_wclk),.rx_en_wtx_ext(rx_en_wtx_ext),.clk_obs_oe(clk_obs_oe),
  .dbg_obs0(dbg_obs0),.dbg_obs0_oe(dbg_obs0_oe),.dbg_obs1(dbg_obs1),.dbg_obs1_oe(dbg_obs1_oe),
  .commit_toggle(commit_toggle),
  .linecode(1'b0),.rx_gain(),.rx_gain_active(),.hs_repeat(1'b0),.ta_mode(1'b0),.ta_go(1'b0),.ta_running());
 reg en=0;initial force dut.enable=en;
 // measurement
 realtime t0h=0,t0d=0; reg wh=0,wd=0; reg[9:0]dmark=0;
 always @(posedge dut.core.egress_ne) if(wh)begin $display("H %0.3f",$realtime-t0h); wh=0; end
 always @(posedge hclk) if(wd&&fwv&&fdata===dmark)begin $display("D %0.3f",$realtime-t0d); wd=0; end
 integer k; reg[9:0]m;
 initial begin
  #1 rst_n=0;por_n=0;ftx_rst=1;frx_rst=1;#1 ftx_rst=0;frx_rst=0;#100 rst_n=1;por_n=1;#100;
  frx_rst=1;
  @(negedge hclk) en=1;#500;
  @(negedge hclk) ftx_rst=1;
  #3000;
  for(k=0;k<40;k=k+1)begin
   // H2D: four words at once (one quad), random phase
   #(97.3+k*7.13);
   @(posedge hclk); #0.1 t0h=$realtime; wh=1; add4=1; @(posedge hclk); #0.1 add4=0;
   #1500;
   // D2H: one quad with a unique first word
   @(posedge wrclk); #0.1 m=10'h200+k*4; dmark=m; wire_rx_data={m+10'd3,m+10'd2,m+10'd1,m}; wire_rx_valid=1; t0d=$realtime-0.1; wd=1;
   @(posedge wrclk); #0.1 wire_rx_valid=0;
   #1500;
  end
  $display("LAT_DONE fpga_locked=%b fault=%b",flocked,ffault);
  $finish;
 end
endmodule
