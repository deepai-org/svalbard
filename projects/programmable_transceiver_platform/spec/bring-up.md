# Bring-up sequence (pt_rf and pt_wired)

Current state, 2026-11-20. The one place for the silicon bring-up order and its software-visible rules; every step
cites the row or register that defines it. Owner: observation / debug / bring-up. Observation paths per block:
[observation.md](observation.md). Test-board assumptions: [test-board-models.md](test-board-models.md). Reference
software: `tools/bringup/` (runs sections 1-7 and one mode per chip against the RTL). Register names are `spec/register-map.md` fields;
the per-chip view (D4) means a field of the other chip reads 0 and is not stored.

Steps 0-7 are the "no dead chip" path (MANDATE 1): they need only supplies, `RESET_N`, SPI, `REF_IN` and the
observation pins, and they must work with every ambitious block dead.

## 0. Board state before power (both chips)

- Supply from the per-die regulator at **3.30 V** (B2), slew ≤ 0.3 V/µs, soft start, no hot-plug (B52).
- `RESET_N` low (B1 supervisor wire-ANDed with an FPGA GPIO, B49) from before the ramp until the supply has been in
  window ≥ 50 ms (B49, B53(2)), on every power-up, strap fitted or not: the on-chip POR releases 35.1-46.2 ms after
  the ramp (extracted, BRD-03), and no SPI transfer is valid before it (`tools/bringup/sequence.py` `POR_WAIT_US`).
- SPI idle levels by board resistors: `CS_N` high, `SCLK` low, `MOSI` low; no SCLK edge while `CS_N` is high (B50).
- No partner drives a custom signal pad above 1 V before the supply is valid: FPGA host pins tristated (B6 bus
  switch on all FPGA-connected pins), `RF_TX` choke load switch OFF (B4/B17), REF_IN oscillator, external LO, link
  partners, ATB force, BB/WTX_EXT injection all gated on power-good (B26, B53, B7). If the supply may have been
  back-fed, discharge below 0.5 V first (B53(3)).
- `POR_BYPASS` jumper not fitted (B51).

## 1. Power-up and reset

1. Ramp the supply (B52). Record the supply current with `RESET_N` low (tapeout-plan order).
2. Wait ≥ 50 ms after the ramp (POR 35.1-46.2 ms), then release `RESET_N` with `CS_N` high and SCLK low (register-map "Commit, reset and CDC").
3. Read `RESET_STATUS` 0x0D first: b0 = 1 (POR seen), b2 = strap level (0 expected), b4:2 = {POR masked, key
   override, strap} (B51). Write 0x0003 to clear b1:0, pulse `RESET_N`, read again: b1 alone = a RESET_N-only reset.
   b0 stuck at 1 with the strap = POR still asserted.
4. **POR does not release** (no SPI response, `RESET_STATUS` unreadable): rescue path 1 = fit the strap and obey B49;
   path 2 (no pad) = the SPI key sequence of `rtl/pt_por_path.sv` "RESCUE PROCEDURE" bit-banged at ≥ 1 µs per pin
   change (B51). Both need the host to pulse `RESET_N`.

## 2. SPI first contact and chip identity

SPI mode 0, 32 clocks per transaction, ≤ 1 MHz at bring-up, ≤ 5 MHz after (B50, DG8-4).

| Read | Expect | Meaning of a miss |
|---|---|---|
| 0x00 ID | 0x5356 | no SPI: check B50 levels, MISO bus switch, reset |
| 0x08 ABI_VERSION | 0x0003 | software/RTL mismatch |
| 0x09 MAP_HASH | `MAP_HASH` of the `rtl/gen/pt_regmap.py` the software was built from (DG8-7) | wrong register map |
| 0xFE `status.chip.id` | 1 = pt_rf, 2 = pt_wired | wrong die on this carrier: stop |
| 0x0A ISLAND_STATUS | 0x0000 | pgood with island off = back-drive signature (register-map 0x0A): find the driven pad |
| 0x05 CONFIG_ERROR, 0x0B FAULT_STATUS | 0 | |

## 3. Always-on observation (no island, no bias)

1. `core.aosc.enable` = 1 (0x5E, direct). `debug.dbg_obs.sel0` = 35 (aosc_div): DBG_OBS0 toggles. This is the
   first proof that the core rail, the macro and a clock work.
2. `refinput.state` = active (0x80; pt_rf: `rfpll.config.lo_mode` not 1/3, ctl_ports `c_rx_ref_en`) with the board
   REF_IN oscillator on (B23(3): 25 MHz class on pt_wired; pt_rf on-chip LO uses **even `N_reg` per LO-17 (`r6b` `pt_lo_mmd`)**: **`N_reg = 20` (`2N = 40`, `f_ref = 60.00–62.09 MHz`** across 2400–2483.5 MHz — typical/fast dies run 62.1 MHz at 3.15–3.30 V and slow dies are trimmed to 3.50 V per section 6 / DIG-09 where ≤ 75 MHz is allowed and `pt_lo_mmd` requires 3.50 V; `156.25 MHz` aliases at 23.75–30.01 MHz, spurs ≤ −84 dBc per LO-11; use **`N_reg = 22`** (`2N = 44`, `54.55–56.44 MHz`) only when the 156.25 MHz host clock is off; avoid odd `N_reg` due to the `r6b` cell-A swallow race and avoid `N_reg = 24` / `50.0–54.0 MHz` where `156.25 MHz` aliases in-band up to −4 dBc). DBG_OBS0 sel 11 (ref_present) = 1.
3. Frequency counter a: source 5 (aosc), window 1 (1024), commit; read 0xF4 twice ≥ 2 windows apart. Count =
   f_aosc / f_ref × 1024 (aosc 42.7-54.3 MHz over corners, table in section 6). This proves `ref_clk` and the counter.

## 4. Bias (bandgap, trims) — B54

1. `core.biasgen.ena` = 1 and `core.refchain.bgap_ena` = 1, commit.
2. Wait ≥ 100 µs **and** clock ≥ 256 SCLK of SPI traffic (nine 32-clock ID reads) before relying on any bias: the
   macro's bandgap interlock counts SCLK, which runs only in transfers (B54, CB8-9). Until then `ref_sel_vbg` and
   every `dist_en` read back as written but are held 0. DBG_OBS sel 12 (bandgap_ok) shows it.
3. `ref_sel_vbg` = 1, `ref_sel_coarse` = 1 (commit rule 28: fine needs coarse). **Never toggle `bgap_ena` `0 → 1`
   while `conv` / `refbuf` are active** (`c_refbuf_en` is not gated by `pt_bgap_interlock`; `MOD-17`).
4. Per-die trims (`analog/core_support/README.md` "Per-die trims"): ATB1 code 55 VBG → `bgap_trim` closest to
   1.200 V; IDAC1 on ATB1 code 57 into an SMU at ~1 V → `idac2_source` = round(100 µA / I_meas), **clamped to
   `≤ 16`** (`idac2_source = 31` scales all analog biases 3.1×; `PP-07`).
5. Walk ATB1 codes of this chip ([observation.md](observation.md) code table): 1, 2, 3, 5, 13, 57. Never select a
   code that has no leaf on this chip (bus floats; OBS-6). ATB0 force only on a powered chip, ≤ 1 mA source (B7),
   and only with the force preconditions (commit rules 29-35).

## 5. Islands — one at a time, record each current step

Enable groups (power-delivery.md section 2): `debug.island_power` bit 5 debug, 2 pll, then pt_rf: 1 rf (rf_rx, rf_tx,
lod, lo), 4 conv; pt_wired: 0 wired (wired_rx, wired_cap, wired_tx a+b). Order: **debug, pll, then the payload
groups**. For each: write the bit, commit, wait 20 µs, read 0x0A (effective-on b5:0 and pgood b13:8 must both set:
debug 0x2020, pll 0x0404, rf 0x0202, conv 0x1010, wired 0x0101, cumulative) **and every switch of the group in
`status.health.switch_pg` (0xFF: rf = b0-b3 rf_rx/rf_tx/lod/lo, wired = b4-b6, pll b7, conv b8, debug b9; OBS-IMPL-4: a dead
switch inside a group shows here although the group pgood is an AND)**, record the supply-current step, read
the island's rail on ATB1 (codes 7/8/9/10/11/12; rf_tx, lod, lo and wired_cap have no tap yet, OBS-3), then set that
island's `core.refchain.dist_en_*` and read its trunk (14 / 22 / 29 / 35 / 56). ATB codes with no leaf on the chip
are rejected at write (CONFIG_ERROR b0, OBS-IMPL-3); ATB0 trunk forces close only with their island on (OBS-IMPL-5).
Outputs to an island stay
isolated (0) until its switch reports pgood (register-map "Safety enforcement"); `pgood_override` only for a
diagnosed dead pgood.

## 6. Speed indicator and supply-trim choice (B2, MANDATE 2)

Readout: `pt_ring_osc` (21-stage 3.3 V-device ring, debug island, no bias). Two independent paths; use both:

- **CLK_OBS (primary, needs no REF_IN):** `debug.replica.ringosc_enable` = 1, `debug.clk_obs.source` = 10,
  `divider_log2` = 2; the FPGA counts CLK_OBS against its TCXO for 1 ms. f_ring = 4 × f_CLK_OBS.
- **Frequency counter (SPI):** `debug.freq_count_a.source` = 3, window 1024; read `status.freq_count_a.count` (0xF4).
  **Source 3 is counted through a /2 flop (OBS-IMPL-1, timed at 278 MHz): f_ring = 2 × count × f_ref / window.**
- **Digital-cell ring (OBS-IMPL-2):** `debug.replica.dig_ring_enable` = 1 (0x4E b5), counter source 7, also /2:
  f_dig = 2 × count × f_ref / window. `pt_dig_ring` = nand2 + 40 inv_1 of gf180mcu_fd_sc_mcu7t5v0 (the macro's cells),
  core supply. Switch it off after the reading.

Simulated (extracted `ring_osc`, `aosc`, 27 °C; decks and logs `scratch/obs-bringup/ring/`, table
`speed_table.json`; std-cell ring `scratch/obs-bringup/scring/`, schematic cells + 3 fF/node):

| Corner | ring_osc MHz 3.15 / 3.30 / 3.50 V | source 3 count (= edges/2), 1024 window, 25 MHz ref | same, 50 MHz ref | dig_ring MHz 3.15 / 3.30 / 3.50 (estimate) | source 7 count, 25 / 50 MHz ref, 3.30 V | aosc MHz 3.15/3.50 |
|---|---|---|---|---|---|---|
| ss | 166.4 / 173.8 / 183.1 | 3408 / 3560 / 3750 | 1704 / 1780 / 1875 | 68.6 / 72.8 / 78.0 | 1491 / 745 | 43.3 / 42.7 |
| tt | 202.6 / 210.5 / 220.3 | 4149 / 4311 / 4512 | 2075 / 2155 / 2256 | 96.6 / 101.5 / 107.8 | 2079 / 1039 | 48.0 / 47.3 |
| ff | 242.0 / 249.9 / 259.6 | 4956 / 5118 / 5317 | 2478 / 2559 / 2658 | 128.4 / 133.8 / 140.8 | 2740 / 1370 | 54.3 / 53.6 |
| sf / fs | 201.4-201.6 / 209.0-209.8 / 218.4-219.8 | ≈ tt | ≈ tt | not run | | |

dig_ring estimate = the 21-stage mcu7t5v0 schematic ring of `scratch/obs-bringup/scring/` (3 fF per node) scaled by
21/41 stages; the digital owner's Liberty estimate is 54 MHz ss / 120 MHz ff (no wire). Replace both by the routed,
extracted number after hardening (digital, OBS-IMPL-2). The RTL model of the cell runs at 76.9 MHz (HALF_NS 6.5),
so a simulated die reads as "slow digital".

Reading: corners are 17-19 % apart at a fixed supply, temperature 22-32 °C moves the ring ~1.7 %, the ring moves
+5 % from 3.30 to 3.50 V. The ring **cannot see sf/fs** (both read as tt). It tracks 3.3 V devices; the digital
macro is built from 5 V-device cells (gf180mcu_fd_sc_mcu7t5v0), whose corner spread is larger (ss/tt 0.72 vs 0.83 at
3.30 V) and whose supply gain is larger (+7.2 % vs +5.3 % for 3.30→3.50 V at ss). A cell ring in the macro (OBS-14)
would read the digital speed directly; until it exists the trim maps the ring through the PDK corner correlation.

**Trim procedure (both chips; thresholds accepted provisionally by the coordinator until the blocks publish their
minimum passing supplies):**
1. At 3.30 V, 22-32 °C, debug island on, measure f_ring (CLK_OBS path, counter cross-check) and f_dig (counter source
   7). S = f_ring / 210.5 MHz (3.3 V devices: analog, CML, rings); S_dig = f_dig / f_dig(tt, 3.30 V) (5 V-device cells:
   the digital macro).
2. **Slow** if S < 0.91 (ss reads 0.83) **or** S_dig < 0.86 (ss reads 0.72): set the regulator to **3.50 V** (B2:
   setpoint + 1 % + ripple + overshoot ≤ 3.63 V; [test-board-models.md](test-board-models.md) section 4: 3.563 V worst,
   leaving 67 mV margin for on-die switching overshoot — per `PDN-19`, verify on-die peak overshoot ≤ 67 mV at 3.50 V
   or use a verified LDO-class B2/B37/B52 supply).
   **Fast** only if S > 1.09 (ff 1.19) **and** S_dig > 1.16 (ff 1.32): set **3.20 V**. Otherwise stay at 3.30 V. The
   two rings disagreeing by more than one class (one slow, one fast) is a finding: record both and report it.
3. Re-measure at the new setpoint; expected ss 183 MHz (ring_osc) and ~78 MHz (dig_ring) at 3.50 V. Record S,
   S_dig, setpoint and the readings in the board
   EEPROM with `debug.calibration.tag`.
4. One setpoint serves all modes of the die (MANDATE 2). A block whose minimum passing supply at the die's corner is
   above the setpoint is a block miss, not a trim choice.

### 6a. Slow-die digital clock rules (DIG-09; coordinator and user ruling 2026-11-29)

The digital macro (`gf180mcu_fd_sc_mcu7t5v0`, macro batch `macro/reharden`) does not close every domain at the design
clocks on a **slow die** (step 6 class "Slow"), even at the 3.50 V setpoint with the macro supply-ripple factor (E12,
K 1.19). On a slow die, after the 3.50 V trim, the FPGA and software keep to these clocks (STA evidence:
`scratch/digital-macro-batch/sta/`). Typical and fast dies run every domain at the full design clocks (the gate;
tt / 27 °C / 3.30 V with the droop factor at full rate):

| Domain | Rule on a slow die | Effect |
|---|---|---|
| Bring-up | SPI first; `host_word_clk` <= 110 MHz until the trim is set, <= 125 MHz after it (DIG-08a; round-4 STA: hword -0.70 ns at 125 MHz, ss 3.15 V K 1.24, passes at 110 MHz; -0.82 ns at 156 MHz, ss 3.50 V K 1.19, passes at 125 MHz) | boot path closes at ss 3.15 V with the droop |
| Monitor (`fc4` on `aosc`) | **Do not arm `pt_monitor` on `aosc` before setting the 3.50 V trim** | `pt_wired` `fc4` closes at 43.8 MHz vs 43.3–43.6 MHz `aosc` at ss 3.15 V (< 0.5 MHz margin); 53.8 MHz after trim |
| REF_IN | <= 75 MHz | island sequencers, counters |
| Host link | `debug.host_link.rate` = div2 (hcore 31-39 MHz at the 125 MHz word-clock limit) plus FPGA phase training (HL-06) | half host throughput |
| Wired word clocks (wtx / wrx) | <= 60 MHz, i.e. line rate <= 2.4 Gb/s at quarter rate | 3.0-3.24 Gb/s modes need a typical or fast die |
| `ct_wclk` prescaled clock | <= 115 MHz | |
| RF converter clock | unchanged (40 MS/s, 80 MHz halfband DAC closes) | |

## 7. Host link (HL-*, HL-B*)

1. Clock (baseline host follow on the TX ring, D-HF; `integration/chips/sim/tb_top_modes.sv` section 2):
   `clockmux.config.ring_ref` = h2d (3), `ring_l.config.modulus` = 4 (code 2), `ring_l.config.enable` = 1,
   `clockmux.config.host_prescale` = /4 (code 2), `debug.clk_select.host_clk` = internal_pll (1). The ring runs at
   4 × f(H2D_CLK) and the word clock equals f(H2D_CLK); the FPGA keeps `H2D_CLK` free-running (monitor
   `require_input_clock`). Enable `core.refchain.dist_en_pll` before the TX ring and check the trunk on ATB1
   code 29. Use CLK_OBS source 13 for the host word clock and DBG_OBS 10 for TX ring lock.
   - **Initial host test in reset bypass.** With both `pllvreg.config.*_bypass` bits at 1 the H2D path can run
     without REF_IN. Keep this as a bench control (PDN-11). Establish regulated mode separately for payload.
   - **Regulated v9 startup on either chip.** Start with both rings off, the PLL island powered and the bias
     trunk enabled. Keep REF_IN running. Clear both bypass bits together, commit and check ERROR_INFO.
     The sequencer uses REF edges. After readback the 1 MHz SPI tests waited 5,500 cycles (110 µs at 50 MHz
     on RF, 220 µs at 25 MHz on wired). Enable the TX ring first. On RF, defer switching the shared reference
     pins to external LO until regulation is ready. Early switching left both ring enables low despite successful
     commits in the RTL test. Follow B3 and B19 for the change of source.
   - **Wired CDR ring start (WRX-23, open).** The plain enable in the wired C6 test produced no post-command
     clock edges. Follow the restart diagnostic above with both consumers idle. Keep the regulator ready throughout.
     Restoring `cdr.state.state` to 2 with `ring_c.config.line_pll` at 0 enables data mode and holds the ring PFD
     in reset. Check CLK_OBS 14 before attempting capture. Keep payload disabled if the clock is missing or wrong.
     - In the ideal 10 ns toggle tests, PH0 rose 10 times at TT, 4 at SS and 17 at FF from 20 to 45 ns. FF
       required relaxed solver tolerances. A separate 1 µs TT disable produced five rises after re-enable.
       With PFD mode low and no tracking data, the last TT PH0 rise was at 292.806 ns of a 300 ns simulation.
     - **Separate line PLL diagnostic.** Setting `ring_c.config.line_pll` to 1 releases the PFD. With a 37.5 MHz
       reference and /16 feedback, the last TT PH0 rise was at 299.458 ns. In the last 100 ns VCTRL ranged from
       1.162 to 1.292 V and PH0 averaged 679.5 MHz, 13.25% above the 600 MHz target. Neither lock nor a handoff
       to data mode was demonstrated.
     - Both 300 ns runs cover only 284 ns after the re-enable command. The [toggle tests](../../../scratch/v10/wired-enable/README.md#independent-review-of-as-toggle-experiments)
       use ideal sources. They leave regulated startup, the routed enable waveform, the 100.5 µs SPI interval,
       sustained operation for at least 300 ns, division and data-mode tracking unverified.
   - **CDR restart diagnostic with payload idle.** Stop traffic and deselect host_follow (code 5) on
     `debug.clk_select.host_clk` and, on RF, `debug.clk_select.conv_sample` before disabling the line PLL.
     Commit and check each change. Either consumer can cause rejection 0x35. Clear both `cdr.state.state`
     and `ring_c.config.line_pll` together and commit. Restore only the intended request in a separate commit
     (wired CDR state 2 or RF line PLL 1). The [RTL replay](../../../scratch/v10/rf-startup/README.md#restart-interlocks)
     measured 100.5 µs low at 1 MHz SPI. The minimum delay for recovery remains unknown.
     To change CLK_OBS sources, commit `debug.clk_obs.source` = 0 first, then commit the new
     source. Check ERROR_INFO after each commit. A direct 8 → 14 change returned 0x87 and left
     source 8 active on both chips in the [SPI replay](../../../scratch/v11/rf/README.md#observation-selection).
     Check CLK_OBS 14 with the FPGA reference before reconnecting consumers. At 40 MHz H2D with the RF ring
     at ×16, expect 640 MHz /4 at the observer input and another division by `2^divider_log2` at the pad.
     On RF start with `debug.clk_obs.divider_log2` = 2 for sources 8 and 14. Expect 40 MHz at
     the pad for 640 MHz at PH1. Multiply the count by 16. At code 0 the [10 pF TT test](../../../scratch/v11/rf/README.md#rf-observation-pad-loading-int-04)
     lost edges on both paths. At code 2 the five expected rises reached the pad in each control.
     For the alternate TX clock path also check TX lock and the converter rate.
     In the [TT startup capture](../../../scratch/v11/rf/README.md#extended-tx-clock-capture)
     each ADC pin averaged 37.24 MHz over 15 rises with LOCK low at 420–825 ns.
     A toggling TX clock alone is insufficient for sampling.
     With RF HF prescale /16 and converter source 5, verify 40 MHz before observation division on CLK_OBS 4
     (10 MHz at the pad if divider_log2 stays at 2).
     Leave payload disabled on a missing or wrong clock. Record the readings and follow §9a on reset or fault.
     The analog restart and frequency gates remain open.
   - **v6 RF and wired regulators.** Both v6 chips use the r3 regulator with independent TX and CDR feedback loops. TIM-40 is closed. The tested mixed-bypass state dropped the CDR rail by 23 mV on wired and 56–61 mV on RF. Wired bring-up may retain the earlier sequence as a precaution. [Regulator measurements](../../../scratch/v6/vreg2/REPORT.md)
   - **Earlier r1/r2 regulators (v3–v5).** These revisions share a single gate regulated from `VOUT_TX`. The following sequence is mandatory on those parts. [Earlier regulator measurements](../integration/killers/generated/tim40-v2.json)
     1. **`BYP_TX = 1, BYP_CDR = 0` is FORBIDDEN** (drives `VG` off and collapses `VOUT_CDR` by `−1.33..−1.49 V` down to `1.19–1.62 V`; `BYP_TX = 0, BYP_CDR = 1` is safe).
     2. **Never clear `BYP 1 → 0` while PLLs are loaded** (browns out both rails to `1.08–1.55 V`). To enter regulated mode, clear `BYP_TX = BYP_CDR = 0` **while both ring PLLs are disabled**, wait **`≥ 100 µs`** (`t_recover_50mv ≤ 37 µs`), and then enable the PLLs (`150–205 mV` load step, settles in `13–16 µs`).
     3. **RX-only mode (`pll_tx` off, `pll_cdr` active) with `BYP = 0` sags `VOUT_CDR` `−479..−751 mV`** (down to `2.00 V` on `pt_rf` / `2.20 V` on `pt_wired`): keep `pll_tx` enabled OR set `BYP_CDR = 1` (with `BYP_TX = 0`).
2. Rate: `debug.host_link.rate` = div4 (78.125 Mb/s/pin) first (HL-B6); reset value is full rate, so set it before
   `hostio.controls.d2h_enable` = 1. `slew` = 1 (slow, reset), `d2h_stagger` = 1, `drive` reset.
3. Training: set `hostio.controls.d2h_enable` = 1 first. A **link start is the payload `ENABLE` (0x01 b0) going
   0 → 1**: the transport core leaves reset and sends the 8-word prefix `3A5 05A 2D3 12C 369 096 21E 1E1` once
   (`rtl/pt_core.sv` crst, `pt_quad_link_tx`; fpga-connection-plan 1). Toggling `d2h_enable` or the rate does not
   resend it. The FPGA trains per-bit delay and per-lane bitslip (HL-B5, HL-TRAIN): per tap step write ENABLE 0, move
   the tap, write ENABLE 1, search the capture for the prefix (FPGA-1); centre of the passing taps.
   H2D health: `status.health.h2d_overflow` / `h2d_underflow` (0xFF b10 / b11, sticky until reset, OBS-IMPL-6) must
   read 0 after training and traffic at each rate; on pt_wired also the pattern checker (`status.pattern.errors` 0xF1).
4. Raise the rate: div2 (slow slew allowed), then full rate with fast slew (HL-RATE: slow slew leaves 1.65 ns of eye
   against 1.68 ns at ss). Ground bounce on the real bond sets (OBS-15, [test-board-models.md](test-board-models.md)
   section 6) is 139-215 mV fast-edge worst case, inside the 300 mV HL-SSO limit with or without stagger; keep
   `d2h_stagger` = 1 at full rate for margin.
5. **pt_rf RF modes (DG9-7, RQ-16):** `host_link.rate` = div4 + slow slew + stagger with MODE8 or ≤ 0.72 Gb/s; 12-bit
   I/Q at 40 MS/s needs div2 + slow slew + stagger with the FPGA host word clock chosen per RF channel in 109-156.25 MHz
   so that no harmonic of the word clock (and of the core clock = word/2) falls inside the wanted channel ± its
   bandwidth (FPGA table; HL-RATE). Above 156.25 MHz is not timed. Monitor and timeout fields counted in hcore ticks
   scale with the chosen clock.

## 8. Observation readout per block

Walk [observation.md](observation.md) for the chip: ATB codes, CLK_OBS sources, DBG_OBS selects and counter sources
per block, each with its island on. Ring PLL: counter a source 1 (TX ring FBCK) locks to target; CDR ring: counter b
source 2. pt_rf LO: counter source 6 (LO_FB = f_VCO/2N) per band, analog/timing/README.md "LO integration" LO.4.2.

## 9. Per-mode enable sequences

Each mode's register sequence is the block owner's; the generic rules are:
- Shadow writes then one commit; `CONFIG_ERROR` 0x05 and `ERROR_INFO` 0x0C after every commit.
- Break-before-make: a field never goes from one non-zero code to another in one commit (register-map rules).
- Islands first (section 5), then `dist_en`, then block states warm → active.
- pt_rf: on-chip LO = analog/timing/README.md "LO integration" LO.4.2 using **even `lo_n = 20` (`2N = 40`, `f_ref = 60.00–62.09 MHz`, LO-17 / LO-11 clean band; `lo_n = 22` only when 156.25 MHz host clock is off; slow dies trimmed to 3.50 V)**, band search on counter source 6, **`lo_icp` = 2 (75 µA nominal at `Kv ≈ 90 MHz/V`; step `lo_icp = 3 / 2 / 1 / 0` = `100 / 75 / 50 / 25 µA` using `Icp_target = 100 µA × min(1, 75 MHz/V / Kv)` for `PM ≥ 41.7°` across corners at `2N = 40`)**, **holding `lo_preset = 1` for `≥ 10 ms`** after enabling `rfpll.state = 2` (`pt_lo_vreg` is hard-tied `BYP = 0` and takes 3.73–5.33 ms extracted to settle before `VDD_LO` decap; recheck wait once final `VDD_LO` decap is verified); external LO = B3/B19/B31
  after power-up (B26); RX = LNA → mixers → bbfilter → ADC, calibration in register-map "Per-board calibration
  sequence" steps 2-7; TX = enable the `B17` test-board `RF_TX` choke load switch **only after `rf` island `s_pg_rf_tx = 1`** (`PP-01`), then DAC → bbfilter tx → txmix → txsum → rfdriver with `rfdriver.mute` until the board
  network (B17) is confirmed (disable the `B17` load switch before turning `rf` island off).
- pt_wired: rings (`ring_l`, `ring_c`; `ring_c.config.band`: at 2.4 Gb/s or slower try 0 first and keep it if the ring
  counter reaches the target with VCTRL well below VREG − 0.4 V, else 1 (slow dies, 3.0–3.24 Gb/s, pt_rf 640 MHz);
  [fab-run3.md](fab-run3.md)), then termination (`termination.config`), CTLE with `rxselect.state` = 2 in the
  same commit (`rxselect.select.branch` = 0; with `rxselect` off its clamp shorts `SL_P/N`, the CTLE outputs, to VSS:
  BRD-03, no hardware interlock in v1), slicer, capture
  (`status.wired.rx_*`); TX through the pad interlock (`txpad.config.branch`, `status.wired.tx_state`); USB per
  `analog/wired_tx/README.md` section 4 with B11 amplitude calibration; fallback first (tapeout-plan), e.g. the
  WTX_EXT → WIRE_TX route (`debug.wtx_ext.enable`, verification/check_chip_fallback.py).
- Fault monitor (`monitor.config.*`) armed only after the requirements it watches are running (and on slow dies only
  after setting the 3.50 V trim, section 6a); clear with `monitor.reset.clear_fault` 1 then 0.

### 9a. Fault, brownout, and `aosc` recovery (`BRU-01`, `PWR-02`, `AON-02`)

1. **Monitor fault recovery:** Read `FAULT_STATUS` (0x0B) and `status.monitor.cause` (0xF7) — note that a fault forces
   transmit/injection blocks off/muted while keeping islands powered so SPI diagnostics remain live. Fix the root cause
   (e.g. restore clock or trim), then toggle `monitor.reset.clear_fault` = 1, commit, `0`, commit, and confirm
   `FAULT_STATUS` == 0.
2. **Brownout / unexpected reset recovery:** The on-chip POR has no active discharge path on `vcap` (`PWR-02`) and
   ignores dips staying above ~1.0–1.5 V, so the board supervisor B1 is mandatory. Whenever `RESET_STATUS` (0x0D) shows
   unexpected `por_flag` (b0) or `rst_flag` (b1), or after any supply dip below the operating window:
   - Disable external RF/wired/ATB drivers and the `B17` `RF_TX` choke load switch;
   - Pulse `RESET_N` low for ≥ 1 ms with `CS_N` high and `SCLK` low (B49, B50);
   - Re-run sections 1–6 in full — in particular, **re-clock ≥ 256 SCLK after `bgap_ena = 1` (B54)** before re-enabling
     islands or bias trunks, and re-apply per-die trims and `DIG-09` slow-die limits.
3. **`aosc` stopped / lock-state recovery (`AON-02`):** If counter source 5 (T5) or `CLK_OBS` source 12 reads `0 Hz`
   with `core.aosc.enable = 1`, toggle `core.aosc.enable` `0 → 1` (two commits, ≥ 10 µs low) to discharge both
   relaxation-oscillator capacitors and force restart.

## 10. Bench test plan (first silicon, per chip)

Measure in this order; stop at the first STOP. Expected values are from the evidence named; a limit is the evidence
range widened only where the evidence has no corner data (marked ±30 %, a screening limit, not a spec). All at
3.30 V, 22-32 °C, sections 0-7 board state. `tools/bringup/` automates T2-T11 (ATB through an SMU back-end).

### Both chips

| # | Measure | Expected (basis) | Pass | On fail |
|---|---|---|---|---|
| T1 | Supply current, `RESET_N` low | 0.10–0.18 mA (tt/27 °C), 0.23–0.35 mA (ff/85 °C/3.63 V) with `core.aosc.enable = 0` (`BRU-01`: `core_bias` 91–132 µA + POR 2.7–4.3 µA + pads/macro leak; B17 choke switch OFF) | **0.05–1.5 mA** | > 3 mA: fault / back-feed / B17 choke leak (`PP-01`, B53); > 15 mA: STOP, power off (short / latch-up); < 20 µA: open supply bond or no die |
| T2 | 0x00 / 0x08 / 0x09 / 0xFE | 0x5356 / 0x0003 / map hash / 1 rf, 2 wired | exact | no answer: B50 levels, B51 rescue; wrong id: STOP (wrong die) |
| T3 | `RESET_STATUS` after power-up | b0 = 1, b2 = 0; after clearing 0x0003 + `RESET_N` pulse: b1 = 1, b0 = 0 | exact | b0 = 0: POR never fired; b0 stuck 1: POR stuck (B51) |
| T4 | `ISLAND_STATUS`, all off | 0x0000 | exact | pgood with island off = back-drive: find the driven pad (B53) |
| T5 | aosc on counter source 5 | 42.7-54.3 MHz extracted ss..ff, 3.15-3.50 V (section 6) | 40-60 MHz (design window) | 0 Hz: toggle `core.aosc.enable` `0 → 1` (`AON-02`, section 9a); else check REF_IN (DBG_OBS 11) or CLK_OBS 12 |
| T6 | Current step: bias enable | bandgap 87-161 µA + biasgen (core_support README) | 0.05-0.5 mA | |
| T7 | ATB1 55 VBG, untrimmed | 1.204-1.220 V (core_support evidence, tt/ss/ff) | 1.17-1.25 V | outside: bandgap / ATB path; ATB1 13 (VSS) and 5 (VDD) prove the bus |
| T8 | VBG after `bgap_trim` | 1.200 V | 1.190-1.210 V (SMU ≥ 1 GΩ) | trim range exhausted: record, continue untrimmed |
| T9 | ATB1 1 / 2 / 3 / 57 | ROOT_REF 0.92 V; VREF0 = 5/6 VBG; VCM = VDD/2; IDAC1 0.94 µA/LSB (code 10 = 9.4 µA into ~1 V) | 0.80-1.05 V; ±1.5 %; ±1 %; ±30 % | set `idac2_source` from IDAC1 (section 4) |
| T10 | Each island on, blocks off: ISLAND_STATUS, rail (ATB1 7-12), current step | pgood + effective-on bits; rail ≥ VDD − 20 mV (switch drop ≤ 19.9 mV at design current, power-budget `island_switch`) | bits exact; rail ≥ VDD − 50 mV; step < 2 mA | step > 10 mA: STOP that island (short / latch); pgood without rail: pgood logic |
| T11 | Ring oscillator (CLK_OBS 10, then counter 3 × 2) and digital ring (counter 7 × 2) | ring_osc 173.8 / 210.5 / 249.9 MHz at ss / tt / ff; dig_ring ~73 / 101 / 134 MHz (estimate) at 3.30 V | ring_osc 150-280 MHz, CLK_OBS and counter within 1 %; dig_ring 45-160 MHz | set the supply trim (section 6) |
| T12 | TX ring: counter source 1 against target; DBG_OBS 10 lock | count = target ± tolerance | locked within 1 ms | band / modulus; ATB1 30 VCTRL not at a rail |
| T12a | Per-switch power-good with each group on | `status.health.switch_pg` bits of the group set | exact | a dead switch inside an AND group: STOP that group |
| T13 | Host link, div4: training window (FPGA tap sweep); H2D health 0xFF b10/b11 = 0 | D2H budget 2.06 ns of a 3.2 ns UI at full rate (interface-requirements 3.1) | div4 ≥ 6 ns of 12.8 ns; div2 ≥ 3 ns of 6.4 ns (fpga-connection-plan); full rate ≥ 0.6 ns | stay at the slower rate; check stagger / slew |

### pt_rf

| # | Measure | Expected (basis) | Pass |
|---|---|---|---|
| R1 | Current steps per block enable (rf island) | LNA 18.9-21.4 mA (19.0 limit), rxmix 3.01-3.09 each, bbfilter 5.22-5.32 each (power_budget.py MEASURED, extracted) | ±30 % of nominal; LNA ≤ 21.4 mA |
| R2 | conv island: ADC, DAC, refbuf | ADC 5.73 / 5.72 mA, DAC 2.07 each, refbuf 0.55 mA (+1 mA delivered) | ±30 %; DBG_OBS 13 refbuf_ready = 1; ATB1 36 VREF_CONV recorded |
| R3 | Internal DAC → BBF → ADC loopback (`dir_tx=1, rx_direct=1`) on the fabbed rf v12 (CNV-09, partly fixed: simulated pass at TT 27 °C nominal only; fails at SS 3.15 V / 85 °C). On slow dies or on failure use the separate TX and RX diagnostics below. | loopback gain about 1 V/V at TT ([fab-run3.md](fab-run3.md)) | Typical die: record SNDR and ENOB. Slow die: not expected; use diagnostics. |
| R4 | On-chip LO band search, counter source 6 (LO_FB = f_VCO / 2N), even `lo_n = 20` (`f_ref = 60.00–62.09 MHz`, slow die at 3.50 V; `lo_n = 22` only with host clock off), `lo_icp = 2` (75 µA nominal, `Kv`-scaled at 75 MHz/V for `PM ≥ 41°`), `lo_preset = 1` held ≥ 10 ms | count = f_ref × 1024 / 1024 at lock for the band chosen (`LO-17` / `LO-11` clean band, `pt_lo_vreg` settled) | a band locks for 2.400-2.4835 GHz; CLK_OBS 1 = f_LO / 8 / 2^N agrees |
| R5 | RX tone at BB_I/Q taps, then ADC | gain per the rf_rx README chain rows | recorded; I/Q 90° ± 10° before trim |
| R6 | RF_TX output (spectrum analyser, B17) | per rf_tx README matched powers minus placement loss (test-board-models 3) | recorded; mute drops it > 30 dB |
| R7 | ATB1 15-21, 33, 38, 39 bias nodes | no published node values (OBS row gap) | record; flag a node at a rail (< 0.1 V or > VDD − 0.1 V) |

**R3 diagnostics on the v9 layout (CNV-09).** With RF, converter and debug
islands ready, start with the filter isolated, tap off and external BB
drivers disconnected. Stop traffic before configuration changes.
For TX, select TX direction and `observe_tx` (mode 5) with `rx_direct=0`.
Observe the DAC tone through the TX filter at BB_I/Q. Turn the tap off,
disable the DACs and commit isolated direction before changing to RX.
For RX, with both mixers off, select RX direction and `inject_rx`
(mode 4). Only then drive the BB inputs within the board limits.
Check the converter clock and record signed MEMORY codes. Disconnect
the external stimulus before disabling injection. Treat these as
separate checks. They cannot measure internal DAC-to-ADC ENOB.
See the [switch and SPI tests](../../../scratch/v11/rf/README.md).

**R5 connected diagnostic.** Confirm lock and sustained 40 MHz sampling before
enabling payload. With buffered mode 3 and 2400 MHz LO, record signed I and Q
for mute and for 2405 and 2395 MHz. Compare the 5 MHz peaks with mute on
each channel. Check Q relative to I at +90° and −90° respectively, each
within 10°. The [v11 replay](../../../scratch/v11/rf/README.md#connected-buffered-lo-measurement)
showed the expected reversal, but the clocks were irregular and all eight
switch banks missed turn-off. Stop on a clock fault. Keep LO drive and
leakage qualification separate.

### pt_wired

| # | Measure | Expected (basis) | Pass |
|---|---|---|---|
| W1 | pll island: CDR ring current step | 6.85-10.2 mA (power_budget.py pll_cdr) | within |
| W2 | Wired TX: `status.wired.tx_state` = 3, ring ready; MAIN tail step | tail 9.05 mA at code 109 (wired_tx INTEGRATION) | ±30 %; eye on WIRE_TX (scope, B22) recorded per rate |
| W3 | Fallback route WTX_EXT → WIRE_TX (B12) | data through at 0.5 Gb/s (check_chip_fallback.py) | 0 errors in 10^4 bits |
| W4 | Termination by SMU on the pads (powered, term on/off, ≤ 1 mA, B7): USB_DP/DN and WIRE_RX_P/N | USB `pad_wirepad`: 40.5-49.5 Ω per leg in candidate b5, 165-255 Ω in the published cell (PC-50); WIRE_RX `pad_hspad`: per the pads README after the PAD-09 fix | USB 40-55 Ω with the b5 cell; record which cell shipped; off > 10 kΩ |
| W5 | Wired RX loopback cable TX → RX, PRBS7, `status.pattern.errors` | 0 errors at 1.25 Gb/s (wired_rx README real-neighbour rows) | 0 in 10^9 bits at 1.25 Gb/s; record 2.5 / 3.24 Gb/s |
| W6 | USB HS amplitude (B11) | 360-440 mV after `usbhs.bias.code` calibration | within |
| W7 | ATB1 23, 24, 26, 27, 28, 40 | no published node values | record; flag a node at a rail |

## Open items that change this sequence

OBS-2 / 6 / 14 / 17 / 3 (status) are implemented (OBS-IMPL-1..6, e3bfb4b2); open: OBS-3 / 4 / 5 / 7 / 11 sense leaves,
OBS-12 dead codes, the routed dig_ring frequency,
PWR-13 (brownout and slow-corner ramps not run), HL-03 / PKG-08 (full-rate SSO on the real ground bonds, section 7 of
[test-board-models.md](test-board-models.md)).
