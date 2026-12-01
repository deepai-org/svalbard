# v1ctle: pt_ctle r6 / pt_rxselect r2 publish (v1 item 3, WRX-20 / WRX-02)

Published into `projects/programmable_transceiver_platform/analog/wired_rx/generated/`; the numbers are in
`ctle-evidence.json`, the README `pt_ctle` section, and risk rows WRX-20 and WRX-02.

How it was run (one heavy job at a time; host ngspice with KLU, one non-KLU rerun when an operating point or a
transient fails under KLU):
- `lay6.py ctle`: layout from `ctle.spice` (r5 currents table, wrx_flow, guarded image) -> stage/ctle/gen.
- `python3 scratch/reviews/rc_audit/rcx.py <gds> pt_ctle <out> --ref <staged ctle.ext.spice>`: qualified R+C; the
  result is used as `v/<var>/ctle.ext.spice` by `r5lib.py` (with `rxselect.ext.spice`, `well.json`, `tcode.json`).
- `r5lib.py ac|pick <var> <mos@poly>`: chain AC and PDA eye; `loopx` (loop gain, `n=1 fp=<f_unity>` = lag known
  answer); `pup <var> <ck> pu|en [neg=3]` (power-up / enable transient, lagged-loop negative control);
  `tran <var> <ck> <rate> T3 [neg=sl3p]` (clocked transient, ideal clocks).
- `sl/wrx02.py offs|plan <tt|ss315|ss350> <cm> [trimmed]`: published slicer at the r6 SL common mode.
- `publish.py <blk> <staged gds> <old> <new>`: copy, publish_checked, read-back DRC + LVS (no property errors),
  parameter negative control; `evid.py` writes `ctle-evidence.json`; `pins.py` lists the pin stripes from a .mag.

`r5lib.py` refuses a transient that ngspice aborted part-way (its partial data used to be folded into a false eye)
and `tran` reruns it once without KLU.

Open (not run): the chain with real ring / `pt_ptrim` clocks on r6; `pt_rxselect` r2 direct path with R+C and sf/fs.
