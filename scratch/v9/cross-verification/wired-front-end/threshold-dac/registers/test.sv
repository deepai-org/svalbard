`timescale 1ns/1ps
module test;
  reg clk=0, rst=1, wr=0, good=1;
  reg [7:0] addr;
  reg [15:0] data;
  wire [15:0] readback;
  wire [630:0] config_a;
  wire [257:0] config_d;
  wire [5:0] on_islands;
  wire [79:0] trims;
  wire [7:0] selects, code_a, code_b;
  wire dac_en, toggle, err;
  pt_regfile #(.PT_CHIP(2)) regs(.sclk(clk),.rst_n(rst),.por_n(rst),.fault(1'b0),
    .island_pgood({5'b00010,good}),.wr_en(wr),.wr_addr(addr),.rd_addr(addr),
    .wr_data(data),.rd_data(readback),.analog_cfg(config_a),.debug_cfg(config_d),
    .island_on(on_islands),.commit_toggle(toggle),.config_error(err));
  pt_ctl_decode dec(.analog_cfg(config_a),.debug_cfg(config_d),.island_on(on_islands),
    .vth_fast(2'b00),.c_vthdac_en(dac_en),.c_vthdac_a(code_a),.c_vthdac_b(code_b),
    .c_slicer_trim_d0(trims[9:0]),.c_slicer_trim_d1(trims[19:10]),
    .c_slicer_trim_d2(trims[29:20]),.c_slicer_trim_d3(trims[39:30]),
    .c_slicer_trim_e0(trims[49:40]),.c_slicer_trim_e1(trims[59:50]),
    .c_slicer_trim_e2(trims[69:60]),.c_slicer_trim_e3(trims[79:70]),
    .c_slicer_vsel_e0(selects[1:0]),.c_slicer_vsel_e1(selects[3:2]),
    .c_slicer_vsel_e2(selects[5:4]),.c_slicer_vsel_e3(selects[7:6]));
  always #5 clk=~clk;
  task write(input [7:0] a, input [15:0] v);
    begin
      @(negedge clk);addr=a;data=v;wr=1;
      @(negedge clk);wr=0;
      repeat(3) @(negedge clk);
    end
  endtask
  integer i;
  reg [79:0] expected;
  initial begin
    #1 rst=0;
    repeat(3) @(negedge clk);rst=1;
    write(8'h40,1);
    write(8'h06,1);
    if (toggle!==0 || err!==1 || regs.err_code!==8'h0b || on_islands!==0) $fatal(1,"missing PLL control");
    rst=0;
    repeat(3) @(negedge clk);rst=1;
    write(8'h40,5);
    write(8'hac,16'h0081);
    write(8'had,16'ha5bf);
    write(8'h06,1);
    if ({toggle,err,on_islands[0],dac_en,code_a,code_b,selects}!=={4'b1011,8'd64,8'd191,8'ha5})
      $fatal(1,"decode %b %b %h %b %h %h %h",toggle,err,on_islands,dac_en,code_a,code_b,selects);
    for (i=0;i<80;i=i+1) begin
      expected=80'b1<<i;
      write(8'h8b+i/10,1<<(i%10));
      if (trims!==expected || readback!==(1<<(i%10))) $fatal(1,"trim %d: %h %h",i,trims,readback);
      write(8'h8b+i/10,0);
      if (trims!==0 || readback!==0) $fatal(1,"clear %d",i);
    end
    for (i=4;i<8;i=i+1) write(8'h8b+i,i%2 ? 56 : 40);
    if (trims!=={10'd56,10'd40,10'd56,10'd40,40'd0}) $fatal(1,"paired trim");
    good=0;#2;
    if ({trims,selects,dac_en,code_a,code_b}!==0) $fatal(1,"isolation");
    $display("PASS 80 one-hot writes and clears, readback, paired DAC selects, n5/n7, isolation");
    $finish;
  end
endmodule
