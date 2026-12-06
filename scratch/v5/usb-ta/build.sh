#!/bin/sh
# Build the benches (iverilog). GL needs the gf180mcuD standard-cell verilog: SC=<.../gf180mcu_fd_sc_mcu7t5v0/verilog>.
set -e
cd "$(dirname "$0")"
P=../../../projects/programmable_transceiver_platform
python3 $P/verification/digital_hardening/gls_ports.py --out . --driven reset_n_pad,por_n,spi_sclk,spi_cs_n,spi_mosi,ref_clk,wire_rx_wstb,wire_tx_clk,ct_wclk,s_pg_wired_rx,s_pg_wired_cap,s_pg_wired_tx,s_pg_wired_tx_b,s_pg_pll,s_pg_debug,s_pll_tx_lock,s_pll_cdr_lock,s_ref_present,s_detect_diff_pos,s_detect_diff_neg
RTL=$(python3 -c "import json;print(' '.join(f.replace('dir::','$P/') for f in json.load(open('$P/verification/digital_hardening/config.json'))['VERILOG_FILES']))")
iverilog -g2012 -I $P/rtl -I . -s tb_usb_ta -o rtl.vvp tb_usb_ta.sv $RTL
iverilog -g2012 -I $P/rtl -I . -s tb_fpga_lat -o fpga.vvp tb_fpga_lat.sv $P/sim/reference/pt_dense_transport.sv $P/rtl/*.sv
if [ -n "${SC:-}" ]; then
 NL=$P/integration/macro/wired/pt_digital_macro.pnl.v
 sha256sum $NL $SC/primitives.v $SC/gf180mcu_fd_sc_mcu7t5v0.v > gl_inputs.sha256
 iverilog -g2012 -DFUNCTIONAL -DUSE_POWER_PINS -I $P/rtl -I . -s tb_usb_ta -o gl.vvp $SC/primitives.v $SC/gf180mcu_fd_sc_mcu7t5v0.v $NL tb_usb_ta.sv
fi
# then: ./run_storm.sh ./run_lat.sh ./run_extra.sh ./run_gl.sh ; vvp -n fpga.vvp +HCLK_HALF=1.6|3.2 > logs/fpga/{full,div2}.log ; python3 analyze.py
