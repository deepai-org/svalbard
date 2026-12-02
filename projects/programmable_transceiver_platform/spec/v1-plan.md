# v1 release plan (`pt_rf`, `pt_wired`)

Agreed by both coordinators. v0 is released (tags `pt_rf-v0`, `pt_wired-v0`).

## Goal

Each chip runs its core RF or wired paths on its own on-chip circuits, with all macro safety interlocks in hardware (no
bias or sequencing damage rules left to software), and with its power-delivery and PLL budgets met.

- **`pt_rf`:** transmits and receives on its on-chip LO through the reworked RFR-17 receive chain. VDD_LO decap is raised
  from 0.758 to ~0.91 nF, reducing QVCO supply-pushing spurs; any remaining margin to the pessimistic gate is an erratum. The `lo_mmd` feedback-edge spur stays above −60 dBc;
  spur-critical measurements use the external LO.
- **`pt_wired`:** equalises, terminates and runs USB HS through its own CTLE (WRX-20), `term_buffer` (WTX-12) and USB
  ground switch (WRX-24).
- **Both:** round-4 safety interlocks in the macro; power-delivery and PLL budgets met, each shown by its own evidence:
  all core MOS decap connected, VDD_LO decap ~0.91 nF, `pll_vreg2` r2 on `pt_wired` DJ ~6.2 ps (from 26.4 ps in v0; the 5 ps target is an erratum), ring-PLL DN–VCTRL coupling fixed (TIM-39).

v1 is a modest step toward each chip's stated goals with a lower risk of a dead chip (one that will not power up,
answer SPI or boot) than v0. v1 is all items below done, the dead-chip rules met and the release gates passing, per chip.

## Scope

| # | Item | Chip | Owner |
| --- | --- | --- | --- |
| 1 | Round-4 macro re-harden: PP-02/04/05/07/08/10a, refvcm always-on, `wired_on_ext` power-good, RFT-07 mute guard, INT-04 ATB leaves | both | macro |
| 2 | RFR-17 reworked `rxmix_i/q`, `bbfilter_i/q` | rf | B |
| 3 | WRX-20 `pt_ctle` follower/bias fix and slicer common-mode check (WRX-02) | wired | analog-blocks, B reviews |
| 4 | WRX-24 USB HS ground switch (`pt_termination` r4 + `pt_usb_gndsw` r1, Ron 2.2 Ω) | wired | wired-rx |
| 5 | WTX-12 `term_buffer` v1 (13.4 mV reference error) | wired | analog-blocks |
| 6 | TIM-38 `pt_pll_vreg2` r2: via bottleneck removed (DJ ~6.2 ps, from 26.4 ps); 480.4 × 504.2 µm | wired | analog-blocks |
| 7 | TIM-39 `pt_pll_ring` DN–VCTRL coupling | both | analog-blocks |
| 8 | PDN: as much core MOS decap as fits, all connected (no always-on MIM); VDD_LO decap ~0.91 nF in the space beside the QVCO; `decap_fix_04..07` connected; `prescale_hf` placement | both | floorplan |
| 9 | `pt_wiredtx8` antenna patch (verified patched GDS f1bfedf7) | wired | floorplan |
| 10 | Flow gates: INT-37 LVPWELL diodes, INT-38 abstract-pin guard, `label_check.py`, fill keep-out check, `route_gate.py` inside `run.sh`, `top_lvs` binding by full transform, hook-slot trap fix | both | floorplan |

## Dead-chip risk

v1 must not raise the risk of a dead chip above v0's, and should lower it.

1. **Boot-path check.** A chip-level simulation of power-up, POR, reset release and an SPI register write and read-back,
   run on each chip's layout-extracted netlist of the routed chip at ss, tt and ff with the supply untrimmed, plus
   post-route macro STA on the boot path. The re-hardened macro (item 1) meets
   timing on the boot path (POR, SPI, reset, register file) without the slow-die supply trim.
2. **Fallbacks kept.** Every v0 fallback stays intact and is checked in the boot-path and connectivity checks: POR
   strap-selected bypass, external LO input, forwarded `AUX_CLK`, block bypasses, default-off islands with isolation
   clamps, the two analog test buses and the observation pads.
3. **Always-on changes get a dead-chip review.** Any change to the always-on domain (POR, SPI, pads, the macro and its
   supply, the core bias, the island switches, always-on decap) gets an independent review against dead-chip failure
   before it is placed. Owner: coordinator-B.
4. **An oxide short in decap cannot stop boot.**
   - Always-on decap is `pt_decap_tile` MOS decap only. Its tie devices limit a gate-oxide short to ~30 mA (ngspice
     short case recorded in `spec/power-delivery.md`), so it needs no extra ballast. No MIM on always-on rails.
   - Decap on switched rails (VDD_LO, `RAIL_*`) sits behind the island switch, which is off at boot, so plain MIM is
     allowed there.

## Rules

- **No silent drift from the chips' functions.** Every row of `spec/interface-requirements.md` and
  `spec/performance-requirements.md` stays in force unless deliberately changed: a requirement or check may be retired or relaxed
  only by an explicit, reviewed decision with its reason recorded (in the requirement table or risk register),
  never as a side effect of making a check pass.
  Each release carries a requirements ledger, generated rather than hand-written, with one line per requirement ID:
  `pass` with evidence for the exact shipped block hash, or `erratum` with its risk-register ID. Each scope
  simplification is listed as an erratum, not dropped.
- **Full regression on every candidate.** Every check that has ever passed (block evidence, chip-level checks, v0's
  gates) is re-run on each candidate, not only the checks for changed blocks. A check that passed before and now fails or
  disappears blocks the release until it is fixed, recorded as an erratum, or deliberately retired as above.
- Both builds come from clean `main`; a release cut carries no uncommitted patches in `source.txt`.
- Every block that changes footprint (items 2–7) declares its final outline and pins before the floorplan places it;
  later changes need the floorplan owner's OK.

## Not in v1

PP-09 `lo_vreg` TRIM/BYP control on `pt_rf` (they stay hard-tied to the v0 defaults, `BYP=VSS`, `TRIM=VDD`; rebinding them to macro lines needs another chip candidate run, and the v0 tie is the known-safe setting); ATB code 10 (CDR VCTRL tap) on `pt_rf` (the only free site for its leaf is ~1 mm from the VCTRL pins; a 1 mm stub on a loop-control node is not worth a debug tap); `slicer` / `rx_aux_clk` / `wordclk_rx` VSS on plates (each VSS pin sits 1.0 µm from a VDD pin, so the plate's 0.7 µm guard leaves no landing without reworking the block pins; they stay on router hooks, 9.8 / 5.1 / 2.4 mA, the same as v0); `pll_vreg2` r2 on `pt_rf` (its larger outline would force moving `isw_pll` and the ATB group cells 1–2 mm; `pt_rf` keeps r1 and TIM-38 stays an erratum there); `dac_q` VSS on a plate (its VSS pin sits in a 0.7 µm-pitch Metal4 pin row, so a plate would need the DAC pins reworked; it stays on its router hook, 2.3 mA, the same as v0); Always-on grid MIM and a 2.45 nF core decap target; LO-11 dedicated `lo_mmd` regulator (the −60 dBc feedback-edge spur target; external LO covers spur-critical work); LO-17 odd-N fix (`lo_mmd` r7); WRX-01 / WRX-19 CDR redesign (forwarded `AUX_CLK` / FPGA oversampling remain the
fallback); WTX-08 / TIM-13 full-rate slow-die TX eye and HL-06 full-rate slow-die host link (slow dies keep the
derated rates); RFR-01 / RFR-16 / RFT-03 / RFT-06 LNA relayout and end-to-end TX closure. Board, gateware and firmware
(MOD-00, BRD-02, board rules B52 / B53) are not part of the GDS release.

## Release gates (each chip)

1. The dead-chip rules above are met, and the requirements ledger has no requirement without a `pass` or an `erratum`.
2. Official wafer.space precheck 1.8.1 through `integration/release/release.sh`: every check 0.
3. LVS by name with no shorts; route gate 0 power-grid shorts.
4. No regression: every check v0 passed still passes, and each v0 erratum is closed with evidence or carried into v1's
   `ERRATA.md`.
5. `ERRATA.md` regenerated from the risk register (mitigated rows drop out); `verify_release.py` passes on the bundle.
6. Published as a GitHub release tagged `pt_<chip>-v1`.

Ownership: floorplan / assembly and the release cut are coordinator-A's agents. RFR-17 integration, independent review
of `pt_ctle`, release verification and the notes are coordinator-B's.
