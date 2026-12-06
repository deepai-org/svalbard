# v5 Item 7b: USB 2.0 HS turnaround bench (DIG-03), simulation only

Owner: A-usb (coordinator-A). Scope: no layout change. Outputs: register and board settings, bring-up notes, erratum.
Machine-readable result: `result.json` (made by `analyze.py` from the logs in `logs/`; verdicts come from the
simulator output text, not from exit codes).

## Verdict

- **Timing: PASS with the settings in section 4.** Worst EOP-to-SOP is **324.0 ns at tt, 327.0 ns at ss,
  327.4 ns at ss pessimistic**, against the 400 ns limit (192 bit times, USB 2.0 7.1.18.2; WR-USB-TURN /
  HL-LATENCY). That leaves **76 / 73 / 72.6 ns** of margin. The minimum is 232 ns, well above the 16.7 ns
  (8 bit times) inter-packet minimum.
- **Timing: FAIL with the documented path and reset values.** That path is HS capture at 480 Mb/s
  (`streaming-transport-v2.md`), a detector clock taken from the TX ring, `debounce_diff = 1` and `ta_delay = 2`.
  Worst case is 688 ns digital and **710 ns total, missing the limit by 310 ns**. In the same setup the squelch also
  gives about 86 false mid-packet EOPs per ms of host traffic.
- **Protocol: erratum (section 5).** The gate can only release a response that was staged in advance. The
  host-link round trip is at least 549 ns at the full host rate, before any FPGA logic. So a response that depends
  on the token or on the packet CRC cannot be produced in time. Full USB 2.0 HS device compliance still needs the
  board USB PHY fallback (B8).

## 1. Bench

`tb_usb_ta.sv` drives the real `pt_digital_macro` ports. It runs on the RTL (35 sources, all equal to the hashes in
the v4 `gls-report.json`) and on the **v4 shipped post-route netlist** `integration/macro/wired/pt_digital_macro.pnl.v`
(sha256 `7ea9b75c...`, GDS `77f10d5f`). The netlist uses functional gf180mcuD cells; see `gl_inputs.sha256`.

The signal path through the bench:

1. Host line model: random NRZI at 2.0833 ns per UI plus a ppm offset, ±400 mV, 628 ps edges (10-90 %). Worst-signal
   runs use ±250 mV, 800 ps edges and 500 ppm.
2. `pt_detect` squelch comparators. Behavioural model: `|vd| > 145 mV`, sampled on the macro's own `ct_det_clk`
   port, latched after 0.8 ns.
3. `s_detect_diff_pos/neg` into the macro: `pt_usb` EOP toggle (`wire_rx_clk`), then `ta_es` sync, `ta_delay`,
   `ta_go` (`wire_tx_clk`), then the `pt_core` gate, `rep4`, and the output stage.
4. Measured at the `c_usb_hs_drv` port.

Staging uses MEMORY playback (0x20-0x23), which fills the same egress bank and pop gate that the host link fills.

Clocks: `WORD_CLK40` is 48 MHz, gated by `SER_EN`. WSTB and `ct_wclk` are swept as in `configs.txt`.

| Check | Result |
|---|---|
| GL vs RTL, same plusargs, every trial (5 cases, 42 trials) | identical to the ps (`logs/gl/*`) |
| Known answer: `ta_delay` 7 vs 0, same schedule | +145.838 ns on all 24 trials (7 x 20.833 = 145.833) |
| Negative control: gate off (`hs_turnaround = 0`) | 24/24 RTL and 4/4 GL responses go out about 3.4 us before EOP; flagged `pre` |
| Negative control: added delay (`ta_delay = 7`) | 439 ns digital, so it fails, and the failure is detected |
| Negative control: documented 480 Mb/s capture path | fails by 310 ns (above) |
| Negative control: detector clock commensurate with the line | 16-580 false EOPs per ms with `debounce_diff` 0-3, detected (section 3) |

## 2. Latency table

Digital = worst bench value (EOP at the pad to `c_usb_hs_drv`). Total = digital + analog/board adders. The adders
are tt 18.9 ns, ss 21.8 ns, ss pessimistic 22.2 ns; each source is in `result.json` under `adders`:

| Adder | Value and source |
|---|---|
| TX SOP | max(HS_DRV to line 2.14 / 2.46 / 3.09 ns extracted, `usbdrv-evidence.json`; data 0.25 T load + 17 line bits, extracted `wiredtx-realring.json` (legacy core, pessimistic) + CMD to line 1.50 / 1.56 / 1.92 ns extracted) = 15.6 / 15.6 / 16.0 ns |
| Macro clock and port | 2 / 4 ns. Bound only: no SDF is stored for v4; the root clamp is 2.4 ns at ss |
| Comparator latch | 0.8 ns in the bench, +0.7 ns at ss. Assumption |
| Board in and out | 0.5 / 0.6 ns each. Assumption: B46-class OVP switch plus up to 40 mm of trace |

Clock and digital timing do not change with corner (the clocks are fixed frequencies), so tt and ss differ only by
the adders.

| Setting | Digital min..max | Total tt / ss / ss pessimistic | Margin (ss pessimistic) | False EOP per ms |
|---|---|---|---|---|
| **Recommended**: R48I, `debounce_diff` 2, `ta_delay` 0 (300 ns packets and 133 ns tokens) | 261.7..305.2 | **324.0 / 327.0 / 327.4** | **+72.6** | **0 in 4 ms** |
| R48I, `debounce_diff` 1, `ta_delay` 0 (GL tokens 294.0) | 232.5..294.0 | 312.9 / 315.8 / 316.2 | +83.8 | 0 in 4 ms |
| R48I, `debounce_diff` 2, `ta_delay` 2 (GL) | 295.2..352.4 | 371.3 / 374.3 / 374.6 | +25.4 | 0 |
| R24I, `debounce_diff` 0, `ta_delay` 0 (GL) | 282.7..366.3 | 385.1 / 388.1 / 388.5 | +11.5 | 0 |
| R48C (detector clock from the TX ring), `debounce_diff` 1 | 243.7..272.2 | 291.0 / 294.0 / 294.4 | +105.7 | **252-254 (unusable)** |
| R12C, reset `debounce_diff` 1 / `ta_delay` 2 (GL), as documented | ..687.7 | 706.6 / 709.6 / 709.9 | **-309.9** | 86 |

Configuration names: R12 / R24 / R48 = `wire_rx_clk` 12 / 24 / 48 MHz (capture full / half / quarter). C = detector
clock from the TX ring (commensurate with the line). I = detector clock from an independent AUX oscillator. The full
matrix, 48 settings, is in `result.json` `matrix`.

## 3. Finding: the squelch EOP needs a detector clock that is not locked to the line

`pt_detect` is a clocked comparator. A sample that lands inside a data crossing (`|vd|` below the threshold) reads
as "no signal".

If `det_clk` is taken from the TX ring (through `WIRE_CK`, then `prescale`, then `PRE_CK`, then `ct_det_clk`), its
period is a whole number of UIs, to within the host ppm. The sampling phase then stays inside the crossing window for
hundreds of ns. During that time `debounce_diff` sees runs of "idle" samples and fires a false EOP in mid-packet,
which sends the staged response into the host's packet.

| Detector clock | `debounce_diff` | False EOPs per ms (at 20 / 200 ppm) |
|---|---|---|
| Commensurate (C), all three RX rates | 0..3 | 16 to 580 |
| Commensurate (C), all three RX rates | 5 / 7 | 2-24 / 0-10 |
| Independent (I), 48 MHz `wire_rx_clk` (`det_clk` 25.6 ns, slower than `wire_rx_clk`) | 0 | about 600 (one missed sample is read twice) |
| Independent (I), 48 MHz `wire_rx_clk` | 1 / 2 | 0 over 4 ms each, including ±250 mV, 800 ps edges and 500 ppm |
| Independent (I), 24 MHz `wire_rx_clk` | 0..7 | 0 |
| Independent (I), 12 MHz `wire_rx_clk` | 0 / 1 / 2+ | 174-200 / 4-14 / 0 |

Raising `debounce_diff` until the commensurate case is clean costs about 20.8 ns per count at 48 MHz, and needs
more than 7 counts. At 48 MHz the R48C latency with `debounce_diff` 3 already has only +19.6 ns of margin (with
`ta_delay` 2), so more than 7 counts breaks the latency budget. The fix needs no silicon change: clock the detector from the
board AUX oscillator.

## 4. Register and board settings (bring-up)

1. **HS capture at quarter rate**: `slicer.capture.rate_mode = quarter` (reset value) and the CDR at 1.92 Gb/s
   (`cdr.config.nominal_rate_khz = 1920000`). This gives `wire_rx_clk = 48 MHz`. Do not use 480 Mb/s full-rate
   capture with the on-chip turnaround: it fails by 310 ns.
   - HS data recovery from the 4x oversampled capture is FPGA-side and was not verified here.
2. **Detector clock from an independent AUX oscillator**:
   - Test board supplies `AUX_CLK = 312.5 MHz` from its own oscillator, not derived from REF or H2D.
   - Registers: `debug.clk_select.wire_line = 3` (aux_clk), `clockmux.config.host_prescale = 1` (divide by 2), debug island on
     (commit rule 43). `det_clk` is then 39.06 MHz (N = 4 from the 1.92 Gb/s rate rule), and `HOST_INT` is
     156.25 MHz (host link at full rate).
   - Any other AUX frequency must be re-run on `run_extra.sh`; the result depends on the ratio.
3. `usb.config.hs_turnaround = 1`, **`ta_delay = 0`** (reset 2), **`debounce_diff = 2`** (reset 1).
   `debounce_diff = 1` is also clean and gives +11 ns more margin. `detect.config.low_threshold_code = 2` (squelch).
4. **Order (found by the bench)**:
   - Run `WORD_CLK40` first: `wiredtx.state = active`, `usbdrive.select = hs`, `usbhs.tx_enable = 1`, but
     `usbdrive.state` not active.
   - Commit `usbdrive.state = active` last.
   - `pt_usb` arms only after it has seen no drive request while its clock runs. Otherwise `HS_DRV` stays blocked,
     which shows as `status.usb.stream` `tx_blocked`, bit 12 of 0xFD.
5. **FPGA rules**:
   - Responses must already be in the egress bank when `ta_go` fires. `ta_go` fires about 200 ns after EOP at the
     earliest.
   - The H2D staging latency, from the source word to egress non-empty, is 300-495 ns at full host rate and
     526-934 ns at div2 (`tb_fpga_lat.sv`). So stage at least 300 ns (full) / 735 ns (div2) before the host EOP.
   - The gate fires on every received EOP (tokens, SOF, host DATA, host handshakes). Stage only in the window after
     the last EOP that must not be answered.
   - `status.usb.turnaround` (armed / sent toggle) confirms each response.

## 5. Erratum statement (DIG-03)

> On-chip HS turnaround (`pt_wired` v4 macro) meets the 192-bit-time response limit for **pre-staged** responses.
> Worst case is 327 ns at ss pessimistic (73 ns margin). This requires quarter-rate HS capture, a detector clock from
> an independent board AUX oscillator, `debounce_diff` 2 and `ta_delay` 0 (section 4).
>
> With the documented 480 Mb/s capture and the reset values it misses by 310 ns. With a ring-derived detector clock
> the squelch EOP triggers falsely in mid-packet.
>
> The chip cannot generate a response that depends on the received token or CRC within the limit. The D2H plus H2D
> link latency alone is at least 549 ns at full host rate (D2H 249-445 ns plus H2D 300-495 ns, plus about 104 ns of
> capture front end), before any FPGA processing.
>
> As a result, an ACK can be given only speculatively, before the DATA CRC is known, and IN responses must be chosen
> before the token is decoded. Full USB 2.0 HS device compliance uses the board USB PHY fallback (B8); the on-chip
> path is for experiments with a known host schedule.

## 6. Limits of this evidence

- Gate level is zero-delay; the corner timing is covered by the adders, not by SDF.
- The detector is behavioural (threshold and latch). It has no extracted response time and no noise.
- The serializer number comes from the legacy `pt_wiredtx` core; `pt_wiredtx8` has no extracted latency.
- Board numbers are assumptions.
- False-EOP rates are from about 30 ms of simulated traffic in total. Zero in 4 ms per setting is not proof of a low enough
  rate for production; at bring-up, count `sent` toggles against host packets.
- The FPGA link latencies are RTL with ideal pins.

Reproduce: `SC=<gf180mcuD .../verilog> ./build.sh`, then `run_storm.sh`, `run_lat.sh`, `run_extra.sh`,
`run_gl.sh`, the two `fpga.vvp` runs, and `python3 analyze.py`.
