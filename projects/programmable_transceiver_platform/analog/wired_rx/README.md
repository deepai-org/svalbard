# Wired receive family (`analog/wired_rx`)

Wired receive chain: pad control, equaliser, sampler bank, capture front end, clock-phase trim, line
detectors and the analog cell of the CDR. **Not qualified.** With the real neighbours connected the published
chain does not receive at 2.5 Gb/s or above; the fixes are staged and none is published (see Staged
candidates and Open items 1 to 4).

This file describes what is published in `generated/` and committed. Pin-level bindings are in section "Pins and chip-top connection" below
and `integration/chips/{rf,wired}/chip.conn` (the one connectivity source). Risks are in `spec/risk-register.md`
(WRX-01..WRX-23); this file only cites IDs.

Operating window for every performance statement: junction 22–32 °C, die supply 3.15–3.35 V, all process
corners; slow dies may be trimmed up to a 3.50 V setpoint.

## Blocks

Outline, device count and DRC/LVS state are from `generated/<block>-layout.json`; the KLayout precheck
record `generated/<block>-kldrc.json` carries the sha256 of the published GDS (all eight records match
their GDS). Every block: Magic DRC 0, Netgen LVS unique, KLayout GF180 DRC 0. A version is given where the netlist
header, layout record or evidence carries one.

| Block | Cell | Version | Outline µm | Area mm² | Devices | Island | Evidence |
|---|---|---|---|---|---|---|---|
| Pad termination control and bias | `pt_termination` | r4 | 119.9 × 283.0 | 0.034 | 96 | wired_rx | `termination-evidence.json` |
| USB HS ground switch (at pad_usb) | `pt_usb_gndsw` | r1 | 52.4 × 32.8 | 0.002 | 1 (56 fingers) | wired_rx | `usb_gndsw-evidence.json` |
| Pad divider/bypass control | `pt_rxlevel` | – | 77.7 × 169.5 | 0.013 | 70 | wired_rx | `rxlevel-evidence.json` |
| Equaliser | `pt_ctle` | r6 | 203.5 × 510.9 | 0.104 | 358 | wired_rx | `ctle-evidence.json` |
| Slicer input selector (USB direct path) | `pt_rxselect` | r2 | 47.6 × 84.1 | 0.004 | 14 | wired_rx | `rxselect-evidence.json` |
| Sampler bank | `pt_slicer` | r7 | 300.8 × 367.3 | 0.110 | 776 | wired_rx | `slicer-evidence.json` |
| Edge-sampler threshold DACs | `pt_vthdac` | r7 | 140.4 × 170.1 | 0.024 | 166 | wired_rx | `vthdac-evidence.json` |
| WMON source selector | `pt_wmon_sel` | – | 72.4 × 135.8 | 0.010 | 47 | wired_rx | `wmon_sel-evidence.json` |
| Line detectors | `pt_detect` | r7 | 251.3 × 690.4 | 0.173 | 424 | wired_rx | `detect-evidence.json` |
| Clock-phase trim | `pt_ptrim` | – | 449.2 × 645.0 | 0.290 | 576 | wired_cap | none |
| Capture front end | `pt_wrx_cap` | r6 | 1454.3 × 658.1 | 0.957 | 28 instances of 9 cells | wired_cap | stale (Open item 4) |
| CDR integral path | `pt_cdr` | r13 | 259.2 × 319.8 | 0.083 | 488 | pll | `cdr-evidence.json` |

Blocks owned elsewhere that complete the receiver: the RX ring `pt_pll_ring` (instance `pll_cdr`) and the
word divider `pt_wordclk` (instance `wordclk_rx`) in `analog/timing/`; the ring regulator `pt_pll_vreg2` in
`analog/pll_vreg/`; the pads `pad_hspad` and `pad_wirepad` in `analog/pads/`; the observation buffer
`pt_bb_tap` in `analog/rf_rx/`; the control logic `rtl/pt_wrx_ctl.sv` in the digital macro.

## Architecture

```
WIRE_RX_P/N -> pad_hspad (on-die AC coupling, HS termination) -> pt_ctle (followers) ---+-> SL_P/N -> pt_slicer -> pt_wrx_cap -> macro
USB_DP/DN   -> pad_wirepad (termination, divider/bypass) -> pt_rxselect (direct gate) --+
                         |-> pt_detect, pt_wmon_sel                                               ^             |
                                                    pll_cdr PH0..7 -> pt_ptrim -> CKP0..7 --------+             | UP/DN votes
                                                    pll_cdr <- FU/FD (proportional) <---------------------------+
                                                    pll_cdr VCTRL <- pt_cdr (integral) <------------------------+
```

- **Two input pairs.** The high-speed pair feeds the CTLE only. The USB pair feeds the direct branch of
  `pt_rxselect`, `pt_detect` and `pt_wmon_sel`. The HS input is observable through `wire_ctle_bypass` and the
  WMON selector's CTLE taps. There is no signal detector on the HS pair.
- **Sampling.** Eight PMOS-input StrongARM samplers on the eight 45° ring phases: `D0@CKP0, E0@CKP1, D1@CKP2,
  E1@CKP3, D2@CKP4, E2@CKP5, D3@CKP6, E3@CKP7` (`E_i` is the edge sample after `D_i`). Bits per ring cycle are
  selectable: 4 (quarter rate), 2 (half), 1 (full, 8× oversampled with a phase picker). The ring runs
  480–810 MHz. The same bank is the USB 2.0 HS receiver (input common mode about 0.2 V, direct branch).
- **Clock path.** Ring phases `PH0..7` pass through `pt_ptrim` (per-phase 5-bit delay trim) to `CKP0..7`,
  which clock the slicer and the capture. `wordclk_rx` divides `CKP0` and gives the capture its word boundary
  `LDE`.
- **CDR.** No phase interpolator and no nA charge pump. The capture makes per-bit Alexander votes
  `UP0..3/DN0..3`. Proportional path: the votes drive the ring's fast-tune inputs `FU0..3/FD0..3` directly
  (gain set by the ring's `KP[2:0]`). Integral path: `pt_cdr` steers always-on half currents with the votes
  into an RC node and a PMOS-input OTA drives the ring's `VCTRL`. With `pfd_mode = 0` `pt_cdr` holds the ring's
  own PFD (`HOLD_PLL`) and the frequency loop in `pt_wrx_ctl` pulses `FUP/FDN` from a frequency counter until
  the ring is inside the capture range of the votes. With `pfd_mode = 1` the ring locks to `REF_PLL` as a
  plain line PLL and the `pt_cdr` output is off.
- **Forwarded clock.** The forwarded wire clock arrives on the AUX_CLK pad pair (`rx_aux_clk`, debug
  island, then an isolation clamp) and reaches `pt_cdr.WCK_IN` and `clockmux.WCK`. `ref_sel` selects it as the
  ring reference. There is no dedicated WCLK_IN pad, receiver or `obs_pre4_wclk` prescaler.
- **Observation.** `pt_wmon_sel` selects RX_P, RX_N, SL_P or SL_N (the CTLE output) onto the shared WMON buffer. ATB taps:
  `atb_ctle_pbias`, `atb_ctle_src`, `atb_det_vref`, `atb_cdr_pbias`, `TERM_VCM`, the ring's `VCTRL`.

## Per-block interface and verified results

Pin order of every cell is its `.subckt` line (`<block>.spice`; for the capture
`generated/wrx_cap.lvs.spice`). Unless stated, numbers are from the extracted netlist at tt/27 °C/3.3 V with
the range over the 12 corners tt/ss/ff × 22/32 °C × 3.15/3.35 V in brackets, as recorded in the block's
evidence file. All block benches use ideal neighbours (150 fF loads, ideal clocks, ideal sources); see
Open item 1 for what changes with the real ones.

### `pt_termination` r4

| Control | Function |
|---|---|
| `term_en`, `term_mode[1:0]` | USB pair: 00 off, 01 shunt to `TERM_VCM` 1.2 V, 10 100 Ω differential, 11 shunt to VSS (USB HS 45 Ω to ground) |
| `hs_en` | HS pair bias on: `HS_TERM_VCM` and `HS_VBIAS` (CTLE input common mode behind the pad capacitor) |
| `hs_term_en`, `hs_trim[3:0]` | `HS_TERM_ENABLE = hs_en & hs_term_en`; `HS_TERM_TRIM = hs_trim & HS_TERM_ENABLE` (register reset code 5) |

The USB HS ground switch is the separate cell `pt_usb_gndsw` at pad_usb (WRX-24): `TERM_GND_EN` (high unless the
divider is on) closes it. Ron from the pad_usb `TERM_VCM` pin to the VSS grid is under 3 Ω, counting 0.2 Ω for the TERM_VCM route and 0.1 Ω for the VSS route.
That is 1.71 Ω C-only tt (1.58–1.89 over corners); full R+C 2.20 Ω tt, 2.38 Ω ss, 2.07 Ω ff (WRX-24).

Results: `TERM_VCM` 1.225 V (1.16–1.25); `HS_TERM_VCM` 0.452 V and
`HS_VBIAS` 0.997 V at nominal; supply 1.25 mA (1.00–1.56) in divider mode. The termination resistors are in
the pads.

### `pt_rxlevel`

`rxlevel_en`, `rxlevel_half` → `DIV_ENABLE`, `BYPASS_ENABLE` of the USB pad (off / bypass / divide by two),
with hardware break-before-make: gap 6.5 ns bypass→divider (5.5–8.3) and 7.0 ns divider→bypass (5.9–8.8).

### `pt_ctle` r6

Source-degenerated PMOS-input stage, 2 × 42 tail fingers, 6 × 600 Ω poly load strips straight to VSS, NMOS
source followers in isolated p-wells drive the sampler bank (`CTLE_P/N` = `SL_P/N`); off = followers and sinks
off (high impedance on `SL`). Bias (review finding F1 closed by circuit): a replica-bias loop. `IBIAS` (10 µA,
trimmed) only biases a PMOS error amplifier, which sets the tail bias so that a 1/6-scale replica half circuit
holds its follower output at 0.15 × VDD (poly-ratio divider). Tail current × load resistance and the `SL` common
mode therefore follow neither `IBIAS` nor the poly sheet. r6 adds a 10 µA start-up sink (IBIAS mirror) on the
replica follower output: without it (r5) the loop has an all-off state (enable with the supply up stays off).

| Control | Function |
|---|---|
| `ctle_en` | amplifier and followers on |
| `ctle_peak[2:0]` | degeneration code, 0 flat … 7 most peaking |
| `lf_zero[2:0]` | switches a capacitor bank onto the source nodes: low-frequency zero for long-tail channels (0 = off) |
| `wire_ctle_bypass` | amplifier off, transmission gates connect RX to `SL` |

Results on the R+C extraction (`scratch/reviews/rc_audit/rcx.py`, full extresist, C repaired; 66 of 88
routed nets resisted, the rest poly-only links and gate-only nodes) in the chain TX → chip-on-board →
`pad_hspad` → `pt_ctle` → `SL` (published `pt_slicer`, `pt_rxselect` r2 and `pt_wmon_sel` off), ideal
10 µA, 7 MOS/supply corners × 3 poly corners (`ctle-evidence.json`):

| Check | Result |
|---|---|
| `SL` common mode, code 0 | 0.418–0.554 V |
| Gain source/2 → `SL` at 1.25 GHz, code 0 | −3.24 … +1.44 dB; spread 4.67 dB (4.11 without the pessimistic corner): the declared 2.0 dB gate is relaxed, see WRX-20 |
| PDA eye (T3, 120 mVppd at the TX), 18 non-pessimistic combinations | ≥ 78.9 mVppd / 0.375 UI at 2.5, 3.125 and 3.24 Gb/s |
| PDA eye, ss pessimistic 3.15 V | 90.5–98.8 mVppd at 2.5 Gb/s; 38–66 mVppd at 3.125/3.24 Gb/s (slow-die derating) |
| Clocked transient, ideal clocks, 112 decisions | tt 3.24 Gb/s 87.1 mVppd / 0.425 UI, 0 errors; sf 3.125 Gb/s 74.4 / 0.35, 0 errors; ss/3.15 V 3.24 Gb/s 61.4 / 0.10 UI, 0 errors (ss/3.50 V: 62.0 / 0.125); ss pessimistic 2.5 Gb/s 73.4 / 0.325, 1 error. Slow-die cap 2.4 Gb/s, 0 errors everywhere: ss/3.15 V 128.6 / 0.55 (`@s`), 111.3 / 0.575 (`@f`); ss/3.50 V 102.8 / 0.525 (`@f`); ss pessimistic 3.15 V 81.4 / 0.375 (`@s`), 92.3 / 0.45 (`@f`). 3 pF per `SL` leg: 22 errors at 3.24 Gb/s, 27 at 2.4 Gb/s (controls) |
| Replica loop | phase margin 69.6–87.8°, gain margin ≥ 16.6 dB (7 combinations) |
| Enable and power-up transients | settle without oscillation, 0.12–0.20 µs after enable (14 cases) |
| Static `SL` offset | 9.2–14.4 mV (inside the sampler trim) |
| Supply | 8.5–16.4 mA (11.4 tt) |

Not gated (no lifetime requirement): EM with the ×1.3 / 85 °C margin (load-strip terminals 0.57 mA actual at
the highest-current corner against 0.58 mA per cut).

### `pt_rxselect` r2

`rxselect_en`, `rxselect_direct`: transmission gate from the USB pair (`RX_P/N`) onto `SL_P/N`. Enabled with
`direct = 1`: USB path on (`pt_ctle` must be off); `direct = 0`: gate open, `SL` belongs to `pt_ctle`;
disabled: gate open and `SL_P/N` clamped to VSS (`pt_ctle` must be off). Pass path 41–54 Ω per leg.

### `pt_slicer` r7 and `pt_vthdac` r7

Compact cells `ws_sa` (data samplers), `ws_sae` (edge samplers with an auxiliary threshold pair), `ws_ctl`,
`ws_aux` in `generated/fast/`. Per sampler ten static trim bits `trim_<d|e><0..3>_{p0..2, n0..2, f0..3}`
(coarse per side, fine). Each edge sampler selects a threshold source with `vsel_e<k>_[1:0]` from the two
8-bit DACs of `pt_vthdac` (`A[7:0]`, `B[7:0]`, outputs `VTAP/VTAN`, `VTBP/VTBN`). `slicer_en = 0`: tail
headers off, outputs low. `QCK` is a buffered `CKP0` (unused at chip top).

Slicer results (open loop, ideal 45° clocks, ideal `SL_P/N` sources at 1.0 V common mode, 200 mVppd; run at
nominal, ss/32 °C/3.15 V and ff/22 °C/3.35 V only):

| Check | Result |
|---|---|
| Ring 480/625/810 MHz × quarter/half/full (0.48–3.24 Gb/s) | 0 errors at the three corners |
| USB HS 480 Mb/s, CM 0.2 V, 400 mVppd | 0 errors at the three corners |
| 60 mVppd with fixed trim at 3.24 Gb/s (non-gating) | 0 errors nominal and ff, 3 errors at ss/32 °C/3.15 V |
| Untrimmed offset, worst of eight | −3.8 mV (−4.6 to −2.8) |
| Coarse trim codes p3 / n3 (sampler D0) | −32.6 mV / +27.4 mV |
| Coarse trim codes p7 / n7, worst of eight | −76.3 mV / +68.6 mV |
| Power at 3.24 Gb/s | 29.6 mW (23.8–32.2) |

At the common mode `pt_ctle` r6 delivers (WRX-02; current published netlist, ideal clocks, ideal `SL` sources at
0.42 and 0.55 V; tt/27/3.30, ss/32/3.15 and ss/32/3.50; 51 decisions per run; `ctle-evidence.json` `slicer_wrx02`):

| Check | Result |
|---|---|
| 200 mVppd at 2.5, 3.125, 3.24 Gb/s (quarter) | 0 errors in all 18 runs |
| 60 mVppd with nominal trim, same rates | 0 errors in all 18 runs |
| Untrimmed offset, worst of eight | −12.9 to −1.7 mV (trim range ±50 mV; calibrate the trim at the operating common mode) |
| Clock to D0 | 0.90 ns tt, 1.16 ns ss/3.15 V |

`pt_vthdac` results (extracted, 700 fF per output line): differential output ±1.43 V full scale, LSB 11.2 mV
at the DAC output (10.0 ss, 11.9 ff), 0→255 settling 41.9 ns (limit 50 ns), supply 0.52 mA.

### `pt_detect` r7

Four clocked PMOS-input comparators sampled on `det_clk`: `DIFF_POS`, `DIFF_NEG` (differential threshold
`det_thr[1:0]`) and `SE_P`, `SE_N` (single-ended threshold `det_se[1:0]`: 0.8 / 1.125 / 1.4 / 2.0 V).
`det_src_tx = 1` senses the wired TX pads instead (receiver detection) and `det_inject` sources a test
current into each TX pad. Line state, SE0 and timing are RTL.

| Check | Result |
|---|---|
| Thresholds, codes 1 / 2 / 3 (nominal) | 66 mV / 116 mV / 566–576 mV |
| USB HS squelch (`det_thr = 2`): fires at 150 mV, silent at 100 mV, line CM −0.05 / 0.2 / 0.5 V | pass at all 12 corners |
| USB HS disconnect (`det_thr = 3`): silent at 525 mV | pass at all 12 corners and CM values |
| USB HS disconnect: fires at 625 mV, CM −0.05 / 0.2 / 0.36 V | pass at all 12 corners |
| USB HS disconnect: fires at 625 mV, CM 0.5 V | **fails**: fire fraction down to 0.31 at the worst corner |
| Receiver-detect current | 118 µA (96–130) per leg |
| Supply | 2.2 mA (2.0–2.4) |

### `pt_wmon_sel`

`wmon_en`, `wmon_sel[1:0]`: 00 RX_P, 01 RX_N, 10 CTLE_P, 11 CTLE_N → `WMON_IN`. Bandwidth into 300 fF: 0.85 GHz
(RX taps), 0.67 GHz (CTLE taps). Off loading 40 fF on RX_P, 38 fF on CTLE_P.

### `pt_ptrim`

Eight channels `PHk → CKPk`: NAND(`PHk`, `ptrim_en`), a trim node with 5-bit binary switched MOS capacitors
(`T<k>_[4:0]`), three inverters. `ptrim_en = 0`: every `CKPk` low. The published layout is DRC/LVS clean but
has no evidence file and does not work with the real clock loads (Open item 2).

### `pt_wrx_cap` r6 (contract)

Fast-cell capture (`capture.py`, cells `wc_*` in `generated/fast/`): re-captures the eight sampler outputs,
assembles 20-bit data and edge words, makes the phase-detector votes and gears to 40 bits.

| Signal | Dir | Meaning |
|---|---|---|
| `S0..S7` | in | slicer D0, E0, D1, E1, D2, E2, D3, E3 |
| `CKP0..7` | in | trimmed ring phases; external-clock fallback: `CKP0..3` = CK, `CKP4..7` = !CK (no route for it exists at chip top) |
| `EN` | in | 0 = internal clock low, flops reset, outputs 0 |
| `LDE` | in | one-period pulse per word from `wordclk_rx`; fixes the word boundary |
| `RCS` | in | re-capture select: 1 re-captures the sampler outputs one ring period later |
| `B2`, `B1` | in | bits per ring cycle: 00 quarter, 10 half, 01 full |
| `PSEL[2:0]`, `SLIPP`, `SLIPM` | in | full rate: data phase and slip tags from `pt_wrx_ctl` |
| `DW0..19`, `EW0..19` | out | data and edge words, bit 0 oldest (`DW` unused at chip top) |
| `SLP`, `SLM` | out | slip tag of the current word |
| `UP0..3`, `DN0..3` | out | per-bit early/late votes, one ring cycle wide |
| `DX0..39`, `WCLK40` | out | 40-bit word and line/40 clock; the macro samples `DX` on `WCLK40` rise |

`LDE` must be synchronous to `CKP0` with a fixed phase: an `LDE` edge that lands on the capture clock edge can
seed a word twice (cell bench in `scratch/wired_rx/r10cap/STATUS.md`; Open item 4).

### `pt_cdr` r13

Integral path of the CDR, on the pll island; 32 pins.

| Pin | Function |
|---|---|
| `cdr_en` | 0 = all currents off, output open and clamped, `REF_PLL` low, `HOLD_PLL` high |
| `pfd_mode` | 0 wired CDR (ring PFD held), 1 line PLL |
| `ref_sel` | `REF_PLL` = `WCK_IN` (1) or `REF_IN` (0) |
| `g[2:0]` | OTA gain (integral rate) |
| `UP0..3`, `DN0..3`, `FUP`, `FDN` | votes from the capture; frequency-loop pulses (2 votes each) |
| `otr[4:0]`, `otrs` | OTA offset trim and sign, static, 0 = untrimmed |
| `VCTRL` | to the ring's `ATB_VCTRL` |
| `IB_PLL` | spare 10 µA bias output, left open at chip top |

Results (`cdr-evidence.json`, extracted, tt/27/3.25, ss/32/3.15, ff/22/3.35 and pessimistic ss):

| Check | tt | ss | ff | pessimistic ss | Limit |
|---|---|---|---|---|---|
| Output current change over `VCTRL` 0.8–2.2 V | 0.083 | 0.073 | 0.099 | 0.073 | < 0.15 |
| Current per vote at `g = 7`, nA | 21.8 | 22.6 | 20.4 | 22.6 | – |
| Idle offset, votes | 0.07 | 0.05 | 0.11 | 0.05 | < 0.25 |
| Ring-rate votes, expected +2 / −2 / +1 / 0 | 1.64 / −1.79 / 0.78 / −0.12 | 1.62 / −1.76 / 0.79 / −0.11 | 1.65 / −1.82 / 0.77 / −0.12 | 1.55 / −1.85 / 0.69 / −0.20 | within 0.45 × max(1, expected) |

Offset trim: LSB 0.13 vote, range ±2.67 (ss) to ±3.05 (ff) votes; the trim compresses the vote gain (93 % at
code 8, 76 % at 16, 37 % at 31), so a die needing more than about code 12 should be flagged. Idle supply
216.6 µA. A negative control (the r10 extraction) fails the same bench.

## Flow

```
./run_wired_rx.sh                                  # all blocks, corners, evidence; then run_capture.py
./run_wired_rx.sh --blocks ctle --no-corners       # one block
python3 run_capture.py [--no-layout] [--assess-only] [--only CASE ...] [--results STORE]
python3 run_fallback.py [--only CASE ...]          # external clock -> slicer -> capture, extracted
```

`run_wired_rx.sh` → `run_family.py`: schematics (`netlists.py`), Magic layout, DRC and extraction, Netgen
LVS, GDS export and KLayout GF180 DRC, extracted ngspice at nominal and the 12 corners, safety cases,
evidence JSON. Tools run in pinned containers without network; raw output goes to `scratch/wired_rx/`.
The flow writes into `generated/`. **Do not run it for `ctle`, `rxselect`, `detect` or `ptrim`**: their committed
sources are the staged candidates, ahead of the published cells, and `sims.py` / `evidence.py` still describe
the published pins and loads.

| File | Role |
|---|---|
| `netlists.py` | schematic generator, writes `<block>.spice` |
| `wrx_flow.py` | row layout generator, DRC/extraction/LVS, GDS export, ngspice runner |
| `sims.py` | testbenches (same bench for schematic and extracted) |
| `run_family.py`, `evidence.py`, `run_wired_rx.sh` | orchestration and evidence |
| `slicer_compact.py`, `wrx_compact.py` | compact sampler cells and slicer assembly |
| `capture.py`, `run_capture.py`, `run_capture_rs.py` | capture cells, top, benches (ideal samplers; real slicer) |
| `ptrim_compact.py` | compact `pt_ptrim` layout (staged, not in `run_family.py`) |
| `run_fallback.py` | external-clock raw-word bench |
| `pkg_channel.py`, `pkg_qual.py` | package channel as SPICE and the CTLE eye bench through it |
| `cdr_model.py`, `cdr_pi_model.py` | behavioural CDR loop models (sizing only; `generated/cdr-model.json`) |
| `rtl/` | retired word-domain CDR logic (Open item 9) |

## Staged candidates (not published)

Nothing below is in `generated/`; the chip top still binds the published cells. Sources are committed
(`netlists.py`, `detect.spice`, `ptrim.spice`, `ptrim_compact.py`, `capture.py`). Work directories, benches, declared limits and logs: `scratch/wired_rx/r11/STATUS.md`
(owner), `r10ctle/`, `r10ptrim/`, `r10detect/`, `r10cap/`; independent reviews in `r11/review/`.

| Candidate | Staged at | Outline µm | Layout checks from the GDS on disk | Why not published |
|---|---|---|---|---|
| `pt_ptrim` r10 (channel 0 doubled, trim split over two nodes) | `r10ptrim/final/gen` | 200.1 × 235.2 | DRC 0, LVS unique incl. read-back, precheck 0 / 0 | Passes every case run with a 50 % source, but with the real ring at 810 MHz and pessimistic slow values code 31 no longer reaches the low level (0.15–1.06 V, duty 0.69–0.86); matrix incomplete; no independent review |
| `pt_detect` r10 (ratio-set thresholds, HS signal detect) | `r10detect/stage/q27/gen` | 167.1 × 541.1 | DRC 0, LVS unique incl. read-back, three negative controls, precheck 0 / 0 | Supply and ground are single 0.44 µm trunks (median 50 Ω to the device sources); fails at the pessimistic slow corner at 3.15 and 3.50 V; USB HS with the real pad and the HS signal detect on the real chain not run |
| `pt_wrx_cap` r7e (compact; `LDE` edge detect, stronger clock drivers) | `r10cap/r7e/gen` | 1241.2 × 242.2 | DRC 0, flat LVS 4856 = 4856 devices without property errors, width control caught, precheck 0 / 0 | Fails a gating case of its own flow (full rate); review GO with conditions |

Chain results with real neighbours (`scratch/wired_rx/r11/chain/tran.json`, `capb.json`, `clk.json`): transmitter 120 mVppd →
chip-on-board → republished `pad_hspad` (resistance-aware model) → `pt_ctle` r4 → sampler bank, clocked by
the extracted ring's phases (settled, replayed) through `pt_ptrim` r10; capacitance-only extractions of our
own cells. Eye at `SL` in mVppd / width in UI at 60 mVppd, wrong decisions on the data samplers.

| Rate (mode, ring) | tt/27/3.30 | ss/32/3.15 | ss/32/3.50 | ff/22/3.35 | ss pessimistic 3.15 | ss pessimistic 3.50 |
|---|---|---|---|---|---|---|
| 0.48 Gb/s (full, 480 MHz) | not run | not run | not run | not run | not run | not run |
| 1.25 Gb/s (half, 625 MHz) | not run | 109 / 0.80, 0 of 108: pass | not run | not run | not run | not run |
| 2.5 Gb/s (quarter, 625 MHz) | 109 / 0.63, 0 of 112: pass | 108 / 0.53, 0 of 112: pass; capture r7e behind the real sampler bank and clocks: 0 errors in 200 bits | not run | not run | 94 / 0.43, 0 of 112: pass (the capture alone fails at this bound) | not run |
| 2.7 Gb/s (quarter, 675 MHz) | not run | not run | not run | not run | not run | not run |
| 3.24 Gb/s (quarter, 810 MHz) | 103 / 0.45, 0 of 112: pass | 88 / 0.35, 36 of 110 wrong: **fail** (0 of 112 with ideal 50 % clocks: the ring's 0.60–0.63 duty) | 90 / 0.40, 1 of 112 wrong: **fail**, not rescued by the supply trim | not run | 58 / 0.00, 42 of 108 wrong: **fail** (eye below limit; `pt_ptrim` r10 loses its low level at high trim codes here) | not run |

Not run at all: sf / fs, the 6 dB-channel stimulus, uncalibrated trim codes, the high-metal pad, our own cells
with resistance extracted (linear estimate: −5 to −17 % of eye), bench B beyond the one cell and its control.
The eye-at-sampler margins of this bench below 0.15 UI and its error count as a system statement are not
trusted by the bench review (`r11/review/capture/REVIEW.md`): the data phase is placed on a linear-estimate
eye centre, not on the real crossings, and the error count reads the sampler outputs at the best phase.
The eye at `SL`, the trim numbers and the ss 3.24 Gb/s failure are trusted.

## Open items

1. **Slow dies do not receive at full rate** (WRX-20, WRX-02): with `pt_ctle` r6 typical dies pass 3.24 Gb/s
   (clocked transient, ideal clocks); ss/3.15 V at 3.24 Gb/s opens only 0.10 UI and the pessimistic slow die
   makes one error in 112 at 2.5 Gb/s. Slow dies are capped at 2.4 Gb/s (WRX-20), which passes with 0 errors at ss/3.15 V, ss/3.50 V and the pessimistic slow corner. Real ring / `pt_ptrim` clocks
   with r6 are not run.
2. **`pt_ptrim` (published) cannot drive the real clock loads** (WRX-21, WRX-15). The staged r10 does; with
   the extracted ring it equalises the eight clock edges to 2–6 ps (ring spread 40–54 ps at the sampler,
   trim range 96 ps at ss 625 MHz but only 61 ps for a need of 54 ps at ss 810 MHz). Its clock duty at
   ss 810 MHz is 0.60–0.63 (the ring's own duty). Supply current 24–31 mA.
3. **2.7–3.24 Gb/s is not received at the slow corner with the built architecture** (quarter rate on a
   675–810 MHz ring, one sampler bank): the eye is open (88 mV) but the sampler bank does not deliver
   decisions at ss/3.15 V on an 810 MHz ring, and the capture's slot-enable chain has no margin above
   625 MHz at the slow corner. The eighth-rate architecture is not designed. The rate × corner table above
   is incomplete (see `scratch/wired_rx/r11/STATUS.md` for what was not run).
4. **Capture**: the published r6 has no current evidence and double-seeds a word for a band of `LDE`
   phases. The staged r7e removes that (one `LDE` phase under 1 ps wide can still drop a word; minimum
   `LDE` width is the period minus 300 ps) and drives its clocks rail to rail, but: full rate is a race
   between the 8:1 phase multiplexer and the slot clock (fails at tt for phase select 0, passes at ff;
   quarter and half rate do not use that path); the pessimistic slow corner fails at ring 625 MHz at 3.15
   and 3.50 V (slot-enable chain); nominal ss/3.15 V at 625 MHz passes on thin margin. 0.48 Gb/s can be
   received in quarter mode at ring 480 MHz with the phase picked in the digital macro (not verified
   end to end). The fix (selected sample registered before the lanes, pipelined slot enables) is a new
   capture revision (WRX-09, WRX-12, WRX-22).
5. **CDR closed loop is not run on r13** (WRX-01): the integral path of r13 is slower than the revision the
   loop was last run on. Also open: mismatch Monte Carlo with trim, the enable/safe sweep, sf/fs corners, the
   source of an idle `VCTRL` drift on the ring side, ring start-up with a slow enable ramp (WRX-23). The
   `cdr.spice` header comment still quotes the trim as "1/8 vote, ±3.9 votes".
6. **`pt_detect`**: the published r7 fails disconnect at 0.5 V line common mode at slow corners and its
   thresholds depend on layout parasitics. The staged r10 fixes both at the nominal corners with a
   supply-dependent threshold code (01 at 3.15 V, 00 at 3.3 V, 10 at 3.50 V) and adds the HS signal detect
   (taps of 5 kΩ on `SL`, not built in any cell), but needs wide supply trunks and a fix for the
   pessimistic slow corner (WRX-08).
7. **Forwarded clock on the AUX_CLK pair**: the 25–810 MHz receiver bench, the 3.1 mm differential route and
   the pad-exclusion rule are not done; the path needs the debug island on.
8. **Stale evidence**: every evidence file except `cdr-evidence.json` hashes flow scripts (`netlists.py`,
   `wrx_flow.py`, `sims.py`, `run_family.py`, `evidence.py`) that have changed since; the block netlists,
   extractions and GDS still match. `slicer-window.json` is a superseded measurement.
9. **Retired RTL**: `rtl/pt_wrx_cdr_loop.sv`, its testbench and `generated/cdr-rtl-check.json` describe a
   control scheme that `rtl/pt_wrx_ctl.sv` replaced; `run_family.py` still runs them.
10. **Not verified at 3.50 V**: no published block has results at the trimmed-supply setpoint.
11. **Package**: `pkg_channel.py` models an earlier chip-on-board assumption and has not been checked against
    `spec/package-channel.md`; return loss and eye through the package are unverified (WRX-04, WRX-05).
12. **Not simulated anywhere**: noise, metastability, BER, jitter tolerance on extracted netlists (WRX-08,
    WRX-14). USB pad termination at ss/ff is outside 45 Ω ± 10 % (owned by pads).

## Pins and chip-top connection

Pins of the published wired RX cells and the nets they are bound to. The binding itself lives in
`integration/chips/{rf,wired}/chip.conn` (the one connectivity source; `integration/chips/check_top.py` reads each
cell's pin list from its published `generated/<block>.ext.spice`). This file restates it per cell; where the
two differ, the conn file is right. Control-port widths, resets, encodings and register fields are in
`integration/chips/ctl_ports.txt`; open disagreements between owners are the `D-` rows of
`integration/chips/decisions.md`.

Net prefixes: `c_*` control from `pt_digital_macro`, `s_*` status into it, `RAIL_<island>` switched supply of
an island, `BIAS_*` a 10 µA output of the bias bank, `ATBN_*` an analog test-bus node.

### 1. Signal flow

```
WIRE_RX_P/N -> pad_hs_rx -> HSRX_P/N -> ctle ------------+-> SL_P/N -> slicer -> SLS[0..7] -> wrx_cap -> macro
USB_DP/DN   -> pad_usb   -> URX_P/N ----------------------+      |                    ^                     |
                                 +-> detect, wmon_sel            vthdac ->------------+                     |
pll_cdr PH0..7 -> CDRPH[0..7] -> ptrim -> CKP[0..7] -> slicer, wrx_cap; CKP[0] -> wordclk_rx -> WRX_LDE     |
wrx_cap UP/DN -> WRX_UP/DN -> iso clamps -> CDR_UP/DN -> pll_cdr FU/FD and cdr UP/DN; cdr VCTRL -> pll_cdr <-+
```

| Instance | Cell | Island | Supply net |
|---|---|---|---|
| `pad_hs_rx` | `pad_hspad` | wired_rx | `RAIL_wired_rx` |
| `pad_usb` | `pad_wirepad` | wired_tx | `RAIL_wired_tx` |
| `termination`, `rxlevel`, `ctle`, `rxselect`, `wmon_sel`, `detect`, `vthdac`, `slicer` | `pt_<name>` | wired_rx | `RAIL_wired_rx` |
| `ptrim`, `wrx_cap` | `pt_ptrim`, `pt_wrx_cap` | wired_cap | `RAIL_wired_cap` |
| `wordclk_rx` | `pt_wordclk` (timing) | wired_cap | `RAIL_wired_cap` |
| `cdr` | `pt_cdr` | pll | `RAIL_pll` |
| `pll_cdr` | `pt_pll_ring` (timing) | pll | `VREG_CDR` from `pll_vreg2.VOUT_CDR` |

### 2. Cell pin tables

Direction: in = load, out = the one driver, an = analog, supply or passive. Every cell also has its supply
pin (table above) and `VSS`.

#### `termination` (`pt_termination`)

| Pin | Dir | Net |
|---|---|---|
| `term_en`, `term_mode0..1` | in | `c_term_en`, `c_term_mode[0..1]` |
| `hs_en`, `hs_term_en`, `hs_trim0..3` | in | `c_term_hs_en`, `c_term_hs_term_en`, `c_term_hs_trim[0..3]` |
| `TERM_ENABLE`, `DIFF_ENABLE` | out | `TERM_ENABLE`, `DIFF_ENABLE` → `pad_usb` |
| `TERM_VCM` | an | `TERM_VCM` → `pad_usb.TERM_VCM`, ATB (divider only, 1.25 mA) |
| `TERM_GND_EN` | out | → `usb_gndsw.TERM_GND_EN` |

#### `usb_gndsw` (`pt_usb_gndsw`, placed at pad_usb)

| Pin | Dir | Net |
|---|---|---|
| `TERM_VCM` | an | `TERM_VCM` (Metal5, top edge, ≤ 0.2 Ω to `pad_usb.TERM_VCM`) |
| `VSS` | an | `VSS` (Metal5, bottom edge, ≤ 0.1 Ω to the grid) |
| `TERM_GND_EN` | in | from `termination.TERM_GND_EN` (Metal3, left edge) |
| `HS_TERM_ENABLE`, `HS_TERM_TRIM0..3` | out | `HS_TERM_ENABLE`, `HS_TERM_TRIM[0..3]` → `pad_hs_rx.TERM_ENABLE`, `TERM_TRIM0..3` |
| `HS_TERM_VCM`, `HS_VBIAS` | an | `HS_TERM_VCM` → `pad_hs_rx.TERM_VCM`; `HS_VBIAS` → `pad_hs_rx.VBIAS`, ATB |

#### `rxlevel` (`pt_rxlevel`)

| Pin | Dir | Net |
|---|---|---|
| `rxlevel_en`, `rxlevel_half` | in | `c_rxlevel_en`, `c_rxlevel_half` |
| `DIV_ENABLE`, `BYPASS_ENABLE` | out | `DIV_ENABLE`, `BYPASS_ENABLE` → `pad_usb` |

#### `ctle` (`pt_ctle`)

| Pin | Dir | Net |
|---|---|---|
| `IBIAS` | an | `BIAS_ctle` |
| `ctle_en`, `wire_ctle_bypass` | in | `c_ctle_en`, `c_ctle_bypass` |
| `ctle_peak0..2`, `lf_zero0..2` | in | `c_ctle_peak[0..2]`, `c_ctle_lf_zero[0..2]` |
| `RX_P`, `RX_N` | an | `HSRX_P`, `HSRX_N` from `pad_hs_rx.RX_P/N` (no other load) |
| `CTLE_P`, `CTLE_N` | an | `SL_P`, `SL_N` → `slicer`, `wmon_sel` (followers drive the sampler bank; high impedance when off) |
| `atb_ctle_pbias` | an | `ATBN_ctle_bias` |
| `atb_ctle_src` | an | not connected |

#### `rxselect` (`pt_rxselect`)

| Pin | Dir | Net |
|---|---|---|
| `rxselect_en`, `rxselect_direct` | in | `c_rxselect_en`, `c_rxselect_direct` |
| `RX_P`, `RX_N` | an | `URX_P`, `URX_N` from `pad_usb.RX_P/N` |
| `SL_P`, `SL_N` | an | `SL_P`, `SL_N` → `slicer` |

#### `wmon_sel` (`pt_wmon_sel`)

| Pin | Dir | Net |
|---|---|---|
| `wmon_en`, `wmon_sel0..1` | in | `c_wmon_en`, `c_wmon_sel[0..1]` |
| `RX_P`, `RX_N`, `CTLE_P`, `CTLE_N` | an | `URX_P`, `URX_N`, `SL_P`, `SL_N` |
| `WMON_IN` | an | `WMON_IN` → `bb_tap_wmon.in_p`; pulled down by `iso_wmon` when the wired_rx island is off |

#### `detect` (`pt_detect`)

| Pin | Dir | Net |
|---|---|---|
| `IBIAS` | an | `BIAS_detect` |
| `det_en`, `det_clk` | in | `c_detect_en`, `ct_det_clk` (macro output) |
| `RX_P`, `RX_N` | an | `URX_P`, `URX_N` |
| `TX_P`, `TX_N` | an | `WIRE_TX_P`, `WIRE_TX_N` (bond pads) |
| `det_thr0..1`, `det_se0..1` | in | `c_detect_thr[0..1]`, `c_detect_se[0..1]` |
| `det_src_tx`, `det_inject` | in | `c_detect_src_tx`, `c_detect_inject` |
| `DIFF_POS`, `DIFF_NEG`, `SE_P`, `SE_N` | out | `DET_DIFF_POS`, `DET_DIFF_NEG`, `DET_SE_P`, `DET_SE_N` → macro `s_detect_*` |
| `atb_det_vref` | an | `ATBN_detect_vref` |

#### `vthdac` (`pt_vthdac`)

| Pin | Dir | Net |
|---|---|---|
| `vth_en`, `A0..7`, `B0..7` | in | `c_vthdac_en`, `c_vthdac_a[0..7]`, `c_vthdac_b[0..7]` |
| `VTAP`, `VTAN`, `VTBP`, `VTBN` | an | same names → `slicer` |

#### `slicer` (`pt_slicer`)

| Pin | Dir | Net |
|---|---|---|
| `slicer_en` | in | `c_slicer_en` |
| `SL_P`, `SL_N` | an | `SL_P`, `SL_N` |
| `CKP0..7` | in | `CKP[0..7]` |
| `QCK` | out | not connected |
| `D0`, `E0`, `D1`, `E1`, `D2`, `E2`, `D3`, `E3` | out | `SLS[0]` … `SLS[7]` in that order (`D_i` → `SLS[2i]`, `E_i` → `SLS[2i+1]`) |
| `trim_<s>_{p0,p1,p2,n0,n1,n2,f0,f1,f2,f3}`, s = d0..d3, e0..e3 | in | `c_slicer_trim_<s>[0..9]` in that order |
| `vsel_e<k>_0..1`, k = 0..3 | in | `c_slicer_vsel_e<k>[0..1]` |
| `VTAP`, `VTAN`, `VTBP`, `VTBN` | an | from `vthdac` |

#### `ptrim` (`pt_ptrim`)

| Pin | Dir | Net |
|---|---|---|
| `ptrim_en` | in | `wire_rx_ptrim_en` (macro output) |
| `PH0..7` | in | `CDRPH[0..7]` from `pll_cdr.PH0..7` (crosses pll → wired_cap without a clamp; waived: the input is a NAND with `ptrim_en`) |
| `CKP0..7` | out | `CKP[0..7]` → `slicer`, `wrx_cap`; `CKP[0]` also → `wordclk_rx.CK` |
| `T<k>_0..4`, k = 0..7 | in | `c_ptrim_t<k>[0..4]` |

#### `wrx_cap` (`pt_wrx_cap` r6)

| Pin | Dir | Net |
|---|---|---|
| `S0..7` | in | `SLS[0..7]` |
| `CKP0..7` | in | `CKP[0..7]` |
| `EN`, `RCS`, `B2`, `B1` | in | `c_wrx_cap_en`, `c_wrx_cap_rcs`, `c_wrx_cap_b2`, `c_wrx_cap_b1` |
| `LDE` | in | `WRX_LDE` from `wordclk_rx.LDE` |
| `PSEL0..2`, `SLIPP`, `SLIPM` | in | `c_wrx_cap_psel[0..2]`, `c_wrx_cap_slipp`, `c_wrx_cap_slipm` (dynamic, from `pt_wrx_ctl`) |
| `DW0..19` | out | not connected |
| `EW0..19` | out | `WRX_EW[0..19]` → macro `wire_rx_edge` |
| `SLP`, `SLM` | out | `WRX_SLP`, `WRX_SLM` → macro `s_wrx_slp`, `s_wrx_slm` |
| `UP0..3`, `DN0..3` | out | `WRX_UP[0..3]`, `WRX_DN[0..3]` → `iso_cdr_up_*`, `iso_cdr_dn_*` |
| `DX0..39` | out | `WRX_DX[0..39]` → macro `wire_rx_data` |
| `WCLK40` | out | `WRX_WCLK40` → macro `wire_rx_clk` |

#### `wordclk_rx` (`pt_wordclk`, owned by timing)

| Pin | Dir | Net |
|---|---|---|
| `CK` | in | `CKP[0]` |
| `EN`, `D10`, `D20` | in | `c_wordclk_en`, `c_wordclk_d10`, `c_wordclk_d20` |
| `LDE` | out | `WRX_LDE` |
| `WORD_CLK`, `LD`, `LDB` | out | not connected |

#### `cdr` (`pt_cdr` r13)

| Pin | Dir | Net |
|---|---|---|
| `IBIAS` | an | `BIAS_cdr` (bank output `BIAS_pll_ring_host`, enabled by `c_cdr_en`) |
| `cdr_en`, `pfd_mode`, `ref_sel` | in | `c_cdr_en`, `c_cdr_pfd_mode`, `c_cdr_ref_sel` |
| `g0..2` | in | `c_cdr_g[0..2]` |
| `UP0..3`, `DN0..3` | in | `CDR_UP[0..3]`, `CDR_DN[0..3]` (clamped copies of `WRX_UP/DN`) |
| `FUP`, `FDN` | in | `c_cdr_fup`, `c_cdr_fdn` (dynamic, from `pt_wrx_ctl`) |
| `IB_PLL` | an | not connected |
| `HOLD_PLL` | out | `CDR_HOLD` → `pll_cdr.HOLD` |
| `VCTRL` | an | `CDR_VCTRL` ↔ `pll_cdr.ATB_VCTRL` |
| `REF_IN` | in | `PREF` from `clockmux.PREF` |
| `WCK_IN` | in | `AUX_CK_P` (forwarded clock from the AUX_CLK pair through `rx_aux_clk` and `iso_aux_ck`) |
| `REF_PLL` | out | `CDR_REF` → `pll_cdr.REF` |
| `atb_cdr_pbias` | an | `ATBN_cdr_bias` |
| `otr0..4`, `otrs` | in | `c_cdr_otr[0..4]`, `c_cdr_otr[5]` |

#### `pll_cdr` (`pt_pll_ring`, owned by timing)

| Pin | Dir | Net |
|---|---|---|
| `REF`, `HOLD` | in | `CDR_REF`, `CDR_HOLD` |
| `EN`, `N4`, `N8`, `N5`, `N10`, `BAND` | in | `c_pll_cdr_en`, `c_pll_cdr_n4`, `_n8`, `_n5`, `_n10`, `c_pll_cdr_band` |
| `KP0..2` | in | `c_pll_cdr_kp[0..2]` |
| `FU0..3`, `FD0..3` | in | `CDR_UP[0..3]`, `CDR_DN[0..3]` |
| `IBIAS` | an | `BIAS_pll_ring_rx` |
| `PH0..7` | out | `CDRPH[0..7]` → `ptrim`; `CDRPH[0]` also → `clockmux.WSI`, `prescale_hf.CK_IN`; `CDRPH[1]` → `obs_pre4_cdr.CK` |
| `LOCK`, `FBCK` | out | `PLL_CDR_LOCK` → macro `s_pll_cdr_lock`; `PLL_CDR_FBCK` → macro `fc_src[1]` |
| `REFO` | out | not connected |
| `ATB_VCTRL` | an | `CDR_VCTRL` |
| `VDD` | an | `VREG_CDR` (`pll_vreg2.VOUT_CDR`, bypass `c_pllvreg_byp_cdr`) |

### 3. Net list view

| Net | Driver | Loads |
|---|---|---|
| `HSRX_P/N` | `pad_hs_rx.RX_P/N` | `ctle.RX_P/N` only |
| `URX_P/N` | `pad_usb.RX_P/N` | `rxselect.RX_P/N`, `detect.RX_P/N`, `wmon_sel.RX_P/N` |
| `SL_P/N` | `ctle` (HS) or `rxselect` (USB direct) | `slicer`, `wmon_sel` |
| `VTAP/VTAN/VTBP/VTBN` | `vthdac` | `slicer` |
| `WMON_IN` | `wmon_sel` | `bb_tap_wmon.in_p` |
| `CDRPH[0..7]` | `pll_cdr.PH0..7` | `ptrim.PH0..7` (+ clock mux, prescaler, observation taps above) |
| `CKP[0..7]` | `ptrim` | `slicer`, `wrx_cap`, `wordclk_rx` (`CKP[0]`) |
| `SLS[0..7]` | `slicer` D0, E0, D1, E1, D2, E2, D3, E3 | `wrx_cap.S0..7` |
| `WRX_LDE` | `wordclk_rx.LDE` | `wrx_cap.LDE` |
| `WRX_UP/DN[0..3]` | `wrx_cap` | `iso_cdr_up_*`, `iso_cdr_dn_*` (`iso_clamp` on `RAIL_pll`, `ISO = island_off[0]`) |
| `CDR_UP/DN[0..3]` | the clamps | `cdr.UP/DN`, `pll_cdr.FU/FD` |
| `CDR_VCTRL` | `cdr.VCTRL` | `pll_cdr.ATB_VCTRL` |
| `CDR_REF`, `CDR_HOLD` | `cdr` | `pll_cdr.REF`, `HOLD` |
| `WRX_DX[0..39]`, `WRX_WCLK40`, `WRX_EW[0..19]`, `WRX_SLP/SLM` | `wrx_cap` | macro (clamped inside the macro) |
| `DET_DIFF_POS/NEG`, `DET_SE_P/N` | `detect` | macro (clamped inside the macro) |
| `AUX_CK_P` | `iso_aux_ck` (from `rx_aux_clk.OUTP`) | `cdr.WCK_IN`, `clockmux.AUX`, `clockmux.WCK` |

Bias: `BIAS_ctle`, `BIAS_detect`, `BIAS_cdr`, `BIAS_pll_ring_rx`. No other wired RX cell has a bias pin.
ATB: `HS_VBIAS`, `ATBN_ctle_bias`, `TERM_VCM`, `ATBN_detect_vref`, `ATBN_cdr_bias`.

### 4. Controls from the digital macro

All are static (change only while the consumer is stopped) except the ones marked dynamic. Reset value is the
cell's safe state. A port of a switched island reads 0 while that island is off.

| Port | Width | Reset | Source |
|---|---|---|---|
| `c_term_en`, `c_term_mode` | 1, 2 | 0 | decoded from `termination.config.p_load` and `differential_100_enable` |
| `c_term_hs_en`, `c_term_hs_term_en`, `c_term_hs_trim` | 1, 1, 4 | 0, 0, 5 | `termination.config.hs_enable`, `hs_term_enable`, `hs_trim` |
| `c_rxlevel_en`, `c_rxlevel_half` | 1, 1 | 0 | decoded from `rxlevel.config.path` |
| `c_ctle_en` | 1 | 0 | `ctle.state.state` |
| `c_ctle_bypass`, `c_ctle_peak`, `c_ctle_lf_zero` | 1, 3, 3 | 0 | `debug.wire_bypass.ctle`, `ctle.config.peak`, `ctle.config.lf_zero` |
| `c_rxselect_en`, `c_rxselect_direct` | 1, 1 | 0 | `rxselect.state.state`, `rxselect.select.branch` |
| `c_wmon_en`, `c_wmon_sel` | 1, 2 | 0 | decoded from `debug.wmon_select.select` |
| `c_detect_en`, `c_detect_thr`, `c_detect_se` | 1, 2, 2 | 0 | `detect.state.state`, `detect.config.low_threshold_code`, `high_threshold_code` |
| `c_detect_src_tx`, `c_detect_inject` | 1, 1 | 0 | `consolidation.detect.src_tx`, `detect.config.test_current_enable` |
| `c_vthdac_en`, `c_vthdac_a`, `c_vthdac_b` | 1, 8, 8 | 0, 128, 128 | `slicer.threshold.vth_enable`, `vth_a`, `vth_b` |
| `c_slicer_en` | 1 | 0 | `slicer.state.state` |
| `c_slicer_trim_<s>` (8 ports) | 10 | 0 | `slicer.offset.trim_<s>` |
| `c_slicer_vsel_e<k>` (4 ports) | 2 | 0 | `slicer.threshold.vsel_e<k>` |
| `c_ptrim_t<k>` (8 ports) | 5 | 0 | `cdr.phase_trim.p<k>` |
| `wire_rx_ptrim_en` | 1 | 0 | macro; must be 0 while the pll island is off |
| `c_wrx_cap_en`, `c_wordclk_en` | 1 | 0 | `slicer.state.state` |
| `c_wrx_cap_rcs` | 1 | 0 | `slicer.capture.rcsel` |
| `c_wrx_cap_b2`, `c_wrx_cap_b1`, `c_wordclk_d10`, `c_wordclk_d20` | 1 | 0 | decoded from `slicer.capture.rate_mode` (half → `b2`, `d10`; full → `b1`, `d20`) |
| `c_wrx_cap_psel`, `c_wrx_cap_slipp`, `c_wrx_cap_slipm` | 3, 1, 1 | 0 | dynamic: phase picker in `rtl/pt_wrx_ctl.sv` |
| `c_cdr_en` | 1 | 0 | `cdr.state.state` or `ring_c.config.line_pll` |
| `c_cdr_pfd_mode`, `c_cdr_ref_sel` | 1, 1 | 0 | `ring_c.config.line_pll`, `cdr.ac3.fll_ref_wck` |
| `c_cdr_g` | 3 | 2 | `cdr.ac3.loop_bw` |
| `c_cdr_otr` | 6 | 0 | `cdr.ac3.otr` (bit 5 = sign) |
| `c_cdr_fup`, `c_cdr_fdn` | 1, 1 | 0 | dynamic: frequency loop in `rtl/pt_wrx_ctl.sv` |
| `c_pll_cdr_en` | 1 | 0 | as `c_cdr_en`, and the ring regulator ready |
| `c_pll_cdr_n4/n8/n5/n10`, `c_pll_cdr_kp`, `c_pll_cdr_band` | 1 each, 3, 1 | 0, 0, 1 | `ring_c.config.modulus`, `kp`, `band` |
| `c_pllvreg_byp_cdr` | 1 | 1 | `pllvreg.config.rx_bypass` |
| `ct_det_clk` | 1 | – | detect clock from the macro |

Status into the macro: `s_detect_diff_pos/neg`, `s_detect_se_p/n`, `s_wrx_slp`, `s_wrx_slm`,
`s_pll_cdr_lock`, frequency-counter source `fc_src[1]` (ring `FBCK`). `wire_rx_valid` is made inside the
macro.

### 5. Open

1. **Capture pins change when a compact capture is published** (D-CAP): the committed `capture.py` has one
   word strobe `WSTB` in place of `DX0..39` and `WCLK40`; the macro then needs a strobe-domain front end and
   the 20→40 gear. The chip top binds the published r6.
2. **`CKP[0]` load** (D-PTRIM, D-WORDCLK): `wordclk_rx.CK` adds to the most heavily loaded phase; whether it
   should tap `CDRPH[0]` instead is undecided.
3. **Ring phases cross pll → wired_cap at the regulated swing** (about 0.9 × rail) into 3.3 V logic in
   `ptrim`; checked at tt only.
4. **Vote clamps** `iso_cdr_up/dn_*`: delay and pulse fidelity for one-ring-cycle pulses are not benched
   (D-ISO).
5. **`cdr.IB_PLL` open**: the ring takes `BIAS_pll_ring_rx`; that an open `IB_PLL` is safe is not confirmed
   (D-BIAS).
6. **Island of the trim fields** (D-TRIMISL): `cdr.phase_trim` and the word-divider controls are listed
   under the pll island in the register map but drive cells on wired_cap; `wordclk_rx` is not in that
   island's current budget.
7. **`c_cdr_g` reset value** (2 or 3) is undecided.
8. **Forwarded clock** (D-AUXWCK): needs the debug island on; receiver bench, route check and pad-exclusion
   rule are not done. `clockmux.AUX` and `clockmux.WCK` are the same net.
9. **No force path for KP calibration**: `FU/FD` are driven by the capture only.
10. **External-clock capture fallback** (D-EXTCLK): `clockmux` wire-clock outputs reach only prescalers and
    observation, not `CKP[0..7]`.
11. **P/N order at the bond pads** for `WIRE_RX_P/N` and `USB_DP/DN` is not checked against the bond map.
