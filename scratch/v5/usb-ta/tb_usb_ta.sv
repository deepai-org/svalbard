// v5 Item 7b / DIG-03: USB 2.0 HS bus-turnaround bench on pt_digital_macro (wired), RTL or the v4 shipped
// post-route netlist (integration/macro/wired/pt_digital_macro.pnl.v, -DUSE_POWER_PINS, functional cells).
// Path: USB line (host packet, then EOP / idle) -> pt_detect squelch comparators (clocked on the macro's own
// ct_det_clk, sampled on |vd| > THR of a random NRZI line with finite edges) -> s_detect_diff_pos/neg -> pt_usb EOP toggle (wire_rx_clk)
// -> ta_es sync / ta_delay / ta_go (wire_tx_clk) -> pt_core ta gate -> rep4 -> wire_tx_data + c_usb_hs_drv (ports).
// The response is pre-staged in the egress bank through MEMORY playback (0x20-0x23), the same bank and pop gate the
// host link fills; ta_mode holds it until ta_go. Every trial: ENABLE=0, stage 2 quads, ENABLE=1, host packet, EOP at a
// random phase, record port times. Analog / board adders are applied by analyze.py (cited there).
// Plusargs: +WSTB_HALF=<ns> (wire_rx_clk = WSTB/2), +DETCLK_HALF=<ns> (ct_wclk), +DEB=<debounce_diff> +TAD=<ta_delay>
// +TA=<hs_turnaround 0/1> +N=<trials> +SEED=<n>.  Prints "T <i> eop=<ps> hsdrv=<ps> data=<ps> pre=<0/1>".
`timescale 1ns/1ps
`include "pt_regmap_defs.svh"
module tb_usb_ta;
 reg reset_n_pad=1,por_n=1,sclk=0,cs_n=1,mosi=0;
 reg ref_clk=0,wstb=0,wtx=0,ctw=0;
 reg dpos=0,dneg=0;
 supply1 vdd; supply0 vss;
`include "tb_gl_ports.svh"
 real wstb_half=10.4167, det_half=4.1667, wtx_half=10.41667;
 integer DEB=1,TAD=2,TA=1,N=8,SEED=1; real PKT=1000.0, PPM=0.0, STORM=0.0; integer RATE_KHZ=480000;
 always #10 ref_clk=~ref_clk;
 always #(wstb_half) wstb=~wstb;
 always #(det_half) ctw=~ctw;
 always #(wtx_half) if(o_c_wiredtx_ser_en) wtx=~wtx; else wtx=0;   // WORD_CLK40 runs with SER_EN only
`ifdef USE_POWER_PINS
 pt_digital_macro dut(.VDD(vdd),.VSS(vss),
`else
 pt_digital_macro #(.PT_CHIP(2)) dut(
`endif
  .reset_n_pad(reset_n_pad),.por_n(por_n),.spi_sclk(sclk),.spi_cs_n(cs_n),.spi_mosi(mosi),
  .ref_clk(ref_clk),.wire_rx_wstb(wstb),.wire_tx_clk(wtx),.ct_wclk(ctw),
  .s_pg_wired_rx(1'b1),.s_pg_wired_cap(1'b1),.s_pg_wired_tx(1'b1),.s_pg_wired_tx_b(1'b1),.s_pg_pll(1'b1),.s_pg_debug(1'b1),
  .s_pll_tx_lock(1'b1),.s_pll_cdr_lock(1'b1),.s_ref_present(1'b1),
  .s_detect_diff_pos(dpos),.s_detect_diff_neg(dneg),
  `PT_GL_IN_TIE, `PT_GL_OUT_CONN);
`ifdef USE_POWER_PINS
 reg gl_ring=1'b1; initial force dut.\dring.n[0] = gl_ring;   // as tb_digital_gl: zero-delay ring loop broken (never enabled here)
`endif
 // ---- SPI (as tb_digital_gl)
 integer i; reg[31:0]frame;
 task spi(input[7:0]cmd,input[7:0]addr,input[15:0]data,output[15:0]q);
  begin frame={cmd,addr,data};q=0;cs_n=0;#50;
   for(i=31;i>=0;i=i-1)begin mosi=frame[i];#50;sclk=1;if(i<16)q[i]=o_spi_miso;#50;sclk=0;end
   #50;cs_n=1;mosi=0;#100; end
 endtask
 reg[15:0]rd;
 task wr(input[7:0]a,input[15:0]d);begin spi(8'h80,a,d,rd);end endtask
 task rdr(input[7:0]a,output[15:0]q);begin spi(8'h00,a,16'h0,q);end endtask
 integer errs=0;
 task commit(input[8*24-1:0]tag);reg[15:0]e,inf;begin
  wr(8'h05,16'hFFFF);wr(8'h06,16'h0001);rdr(8'h05,e);rdr(8'h0C,inf);
  $display("COMMIT %0s err=%h info=%h",tag,e,inf);rdr(8'h06,inf);$display("  COMMITSTAT %h",inf);rdr(8'h08,inf);$display("  ABI %h",inf);
  if(e!==0)begin errs=errs+1;$display("CFGERR %0s err=%h info=%h",tag,e,inf);end end endtask
 // ---- line + squelch comparator model. The host packet is random NRZI line levels (+-AMP mV, 2.0833 ns UI, linear
 // edges of TR ps 10-90 %, transition probability 0.5 per UI); after EOP the line is idle (0 V). pt_detect r7 is a
 // clocked comparator sampled on det_clk (= the macro's ct_det_clk port): DIFF_POS = vd > THR, DIFF_NEG = vd < -THR at
 // the sample instant, latched ~0.8 ns after the det_clk rise until the next one. A sample inside a data crossing
 // (|vd| < THR) reads "no signal": that is what makes debounce_diff necessary (false mid-packet EOP).
 reg line_on=0; integer seedv; real AMP=400.0, TR=628.0, THR=145.0; real t_pk0; reg lv[0:262143];
 function real vd_at(input real t);   // mV, t in ns
  integer n; real x,a,b,f,w;
  begin
   if(!line_on) vd_at=0.0;
   else begin
    x=(t-t_pk0)/(2.08333*(1.0+PPM*1e-6)); n=$rtoi(x); if(n>262142)n=262142;
    a=lv[n]?AMP:-AMP; b=lv[n+1]?AMP:-AMP;   // level of UI n, next UI n+1
    w=(TR/0.8)/(2083.33*(1.0+PPM*1e-6));                     // full 0-100 % edge width in UI
    f=x-n;                                  // position inside UI n; the edge to n+1 is centred on f=1
    if(f>1.0-w/2) vd_at=a+(b-a)*(f-(1.0-w/2))/w; else if(n>0 && f<w/2) begin
     b=a; a=lv[n-1]?AMP:-AMP; vd_at=a+(b-a)*(f+w/2)/w; end
    else vd_at=a;
   end
  end
 endfunction
 integer nmiss=0,nsamp=0,neop=0; realtime tdl=0,tdp=0;
 always @(posedge o_ct_det_clk) begin if(tdl>0) tdp=$realtime-tdl; tdl=$realtime; end
`ifndef USE_POWER_PINS
 always @(dut.usb_eop_t) if(line_on) neop=neop+1;   // RTL only: EOP toggles while the host is still signalling
`endif
 always @(posedge o_ct_det_clk) begin : cmp
  real v; v=vd_at($realtime);
  if(line_on)begin nsamp=nsamp+1; if(v<THR&&v>-THR)nmiss=nmiss+1; end
  #0.8; dpos<=v>THR; dneg<=v<-THR;
 end
 // ---- port observers
 realtime t_hsdrv=0,t_data=0,t_eop=0; reg armed=0; reg[19:0]hi_prev=0; reg seen_pre=0;
 always @(posedge o_c_usb_hs_drv) if(armed&&t_hsdrv==0)begin t_hsdrv=$realtime; if(t_eop==0) seen_pre=1; end
 always @(o_wire_tx_data[39:20]) if(armed&&t_data==0&&o_wire_tx_data[39:20]!==20'd0)t_data=$realtime;
 // staged response: 2 quads = 80 USB bits (SYNC 32 + PID 8 + EOP 8 + pad), line levels, x4 by rep4. First quad
 // KJKJ.. (nonzero upper half so the first-word launch is visible on wire_tx_data[39:20]).
 task stage;begin
  wr(8'h01,16'h0000);
  wr(8'h20,0);wr(8'h21,16'h5555);wr(8'h24,16'h5555);wr(8'h22,16'h0055);
  wr(8'h20,1);wr(8'h21,16'h5555);wr(8'h24,16'hD555);wr(8'h22,16'h00FF);
  wr(8'h23,16'h0101);            // playback quads 0..1, once
  wr(8'h01,16'h0001);
 end endtask
 integer k,dly; real tmo;
 initial begin
  if($value$plusargs("WSTB_HALF=%f",wstb_half));
  if($value$plusargs("DETCLK_HALF=%f",det_half));
  if($value$plusargs("DEB=%d",DEB));if($value$plusargs("TAD=%d",TAD));if($value$plusargs("TA=%d",TA));
  if($value$plusargs("N=%d",N));if($value$plusargs("PKT=%f",PKT));if($value$plusargs("PPM=%f",PPM));if($value$plusargs("STORM=%f",STORM));if($value$plusargs("RATE_KHZ=%d",RATE_KHZ));
  if($value$plusargs("AMP=%f",AMP));if($value$plusargs("TR=%f",TR));if($value$plusargs("THR=%f",THR));if($value$plusargs("SEED=%d",SEED));
  seedv=SEED;
  $display("CFG2 AMP=%0.1f TR=%0.1f THR=%0.1f PKT=%0.1f PPM=%0.1f STORM=%0.1f RATE_KHZ=%0d",AMP,TR,THR,PKT,PPM,STORM,RATE_KHZ);
  $display("CFG wstb_half=%0.4f det_half=%0.4f wtx_half=%0.5f DEB=%0d TAD=%0d TA=%0d N=%0d SEED=%0d",wstb_half,det_half,wtx_half,DEB,TAD,TA,N,SEED);
  #5;reset_n_pad=0;por_n=0;#200;por_n=1;reset_n_pad=1;#300;
  rdr(8'h00,rd);$display("ID=%h",rd);
  wr(8'h40,16'h0005);commit("islands");                       // pll + wired islands
  wr(8'h66,RATE_KHZ[15:0]);wr(8'h67,RATE_KHZ[21:16]);        // cdr.config.nominal_rate_khz (det_clk = ct_wclk / ceil(rate/500 MHz))
  wr(8'h70,16'h0008);                                         // detect.config.low_threshold_code = 2 (squelch)
  wr(8'h71,16'h0002);                                         // detect.state = active
  wr(8'h93,16'h0002);                                         // slicer.state = active (capture gear -> wire_rx_clk)
  wr(8'h86,16'h0001);                                         // rxlevel.config.path = bypass
  wr(8'h89,16'h0001);wr(8'h8A,16'h0002);                      // rxselect usb_hs, active (direct)
  wr(8'h99,16'h0001);wr(8'h9D,16'h0100);                      // usbdrive hs; usbhs tx_enable (state set after the clock runs)
  wr(8'hA0,16'h0000);wr(8'hA1,16'h0002);                      // wiredtx idle=0, active
  wr(8'h78,16'h0010);                                         // digital.transport_config.hs_repeat
  wr(8'hB1,(TAD<<13)|(TA<<12)|(DEB<<8)|9);                    // usb.config: ta_delay, hs_turnaround, debounce_diff, debounce_se=9
  wr(8'hAA,16'h3009);                                         // ring_l enable, band 1, ready override
  commit("usb_hs");
  #80000;   // WORD_CLK40 must run with no USB drive request first: pt_usb arms only then (bring-up order)
  wr(8'h9A,16'h0002);commit("usbdrive_active");               // usbdrive.state = active
  #5000;
  if(o_c_usb_hs_en!==1'b1||o_c_wiredtx_ser_en!==1'b1)begin errs=errs+1;$display("SETUP_FAIL hs_en=%b ser_en=%b",o_c_usb_hs_en,o_c_wiredtx_ser_en);end
  $display("SETUP hs_en=%b ser_en=%b det_clk_period_ns=%0.3f", o_c_usb_hs_en, o_c_wiredtx_ser_en, tdp);
  if(STORM>0)begin   // false-EOP storm: continuous host signalling for STORM us, nothing staged; count EOP toggles
   lv[0]=$random(seedv); for(i=1;i<262144;i=i+1) lv[i]=($random(seedv)&1)?~lv[i-1]:lv[i-1];
   t_pk0=$realtime; line_on=1; armed=1; #(STORM*1000.0); line_on=0; armed=0;
   $display("STORM us=%0.1f false_eop=%0d hsdrv_rise=%0d",STORM,neop,(t_hsdrv!=0));
   $display("MISS %0d of %0d det samples in-packet",nmiss,nsamp);
   $display("DONE errs=%0d",errs); $finish;
  end
  for(k=0;k<N;k=k+1)begin
   t_hsdrv=0;t_data=0;t_eop=0;seen_pre=0;armed=1;
   stage;
   #3000;
   // host packet: 1.0 us of HS signalling (480 bits), then EOP at a random sub-ns phase
   lv[0]=$random(seedv); for(i=1;i<262144;i=i+1) lv[i]=($random(seedv)&1)?~lv[i-1]:lv[i-1];
   t_pk0=$realtime; line_on=1; dly=$random(seedv)&32'hFFFF; #(PKT+dly*0.0019);   // up to +125 ns spread, 1.9 ps resolution
   line_on=0; t_eop=$realtime;
   #3000;   // fixed schedule: the next trial does not depend on this response time (known-answer runs compare per trial)
   #400;
   $display("T %0d eop=%0d hsdrv=%0d data=%0d pre=%0d",k,$rtoi(t_eop*1000),$rtoi(t_hsdrv*1000),$rtoi(t_data*1000),seen_pre);
   armed=0;
   #2000;
  end
  $display("MISS %0d of %0d det samples in-packet",nmiss,nsamp);
  $display("DONE errs=%0d",errs);
  $finish;
 end
endmodule
