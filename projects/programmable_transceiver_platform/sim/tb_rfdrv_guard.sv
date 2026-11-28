`timescale 1ns/1ps
// RFT-07 (macro batch 2026-11-28): rfdriver start-up guard (pt_startup_guard in rtl/pt_digital_macro.sv, LOG2N 8).
// With the clock at 100 MHz (faster than the fastest rf_tx_clk, 80 MHz), hold (-> c_rfdriver_mute) stays 1 for >= 2 us after en rises, then 0;
// a short en drop restarts the full hold; with the clock stopped hold stays 1 (negative cases). Prints RFDRV_GUARD_PASS.
module tb_rfdrv_guard;
 reg clk=0, rst_n=0, en=0, run=1; integer errors=0; real t0, t1;
 always #5 if (run) clk = ~clk;
 wire hold;
 pt_startup_guard #(.LOG2N(8)) dut(.clk(clk), .rst_n(rst_n), .en(en), .hold(hold));
 task measure(input [8*40-1:0] what); begin
  @(negedge clk); en = 1; t0 = $realtime; #1;
  if (hold !== 1'b1) begin errors = errors + 1; $display("FAIL %0s: no hold at enable", what); end
  wait (hold == 1'b0); t1 = $realtime;
  if (t1 - t0 < 2000.0) begin errors = errors + 1; $display("FAIL %0s: hold %0.1f ns < 2 us", what, t1 - t0); end
  else $display("ok   %0s: hold %0.1f ns", what, t1 - t0);
 end endtask
 initial begin
  #20 rst_n = 1;
  measure("first enable");
  #3000; if (hold !== 1'b0) begin errors = errors + 1; $display("FAIL hold returned while enabled"); end
  en = 0; #30; measure("re-enable after a 30 ns drop");
  en = 0; #100; run = 0; #50; en = 1; #10000;
  if (hold !== 1'b1) begin errors = errors + 1; $display("FAIL REF stopped: hold released"); end else $display("ok   REF stopped: hold stays 1");
  if (errors == 0) $display("RFDRV_GUARD_PASS"); else $display("RFDRV_GUARD_FAIL %0d", errors);
  $finish;
 end
endmodule
