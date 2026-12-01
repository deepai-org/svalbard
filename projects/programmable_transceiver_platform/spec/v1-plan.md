# v1 release plan (`pt_rf`, `pt_wired`)

Agreed by both coordinators. v0 is released (tags `pt_rf-v0`, `pt_wired-v0`).

## Goal

Each chip runs its core RF or wired paths on its own on-chip circuits, with all macro safety interlocks in hardware (no
bias or sequencing damage rules left to software), and with its power-delivery and PLL budgets closed.

- **`pt_rf`:** transmits and receives on its on-chip LO (LO-11 spur within spec, no external LO required), through the
  reworked RFR-17 receive chain.
- **`pt_wired`:** equalises, terminates and runs USB HS through its own CTLE (WRX-20), `term_buffer` (WTX-12) and USB
  ground switch (WRX-24).
- **Both:** round-4 safety interlocks in the macro, and closed PDN / PLL budgets (decap, plates, `pll_vreg2` r2, TIM-39),
  which closes the pessimistic-network fails.

v1 is all items below done and the release gates passing, per chip.

## Scope

| # | Item | Chip | Owner |
| --- | --- | --- | --- |
| 1 | Round-4 macro re-harden: PP-02/04/05/07/08/10a, refvcm always-on, `wired_on_ext` power-good, RFT-07 mute guard, INT-04 ATB leaves, PP-09 `lo_vreg` TRIM/BYP control | both | macro |
| 2 | RFR-17 reworked `rxmix_i/q`, `bbfilter_i/q` | rf | B |
| 3 | LO-11 dedicated `lo_mmd` regulator (FB-edge spur ≤ −60 dBc); `lo_mmd` r6b with the even-N_reg rule | rf | LO agent, B reviews |
| 4 | WRX-20 `pt_ctle` follower/bias fix and slicer common-mode check (WRX-02) | wired | wired-rx, B reviews |
| 5 | WRX-24 USB HS ground switch (`pt_termination` r4 + `pt_usb_gndsw` r1, Ron 2.2 Ω) | wired | wired-rx |
| 6 | WTX-12 `term_buffer` v1 (13.4 mV reference error) | wired | rc-fix |
| 7 | TIM-38 `pt_pll_vreg2` r2 (supply via bottleneck, caps) | both | rc-fix |
| 8 | TIM-39 `pt_pll_ring` DN–VCTRL coupling | both | rc-fix |
| 9 | PDN: core MOS decap ≥ 2.45 nF, grid MIM, VDD_LO decap ≥ 1.15 nF, `dac_q` / `wordclk_rx` / `slicer` / `rx_aux_clk` VSS onto plates, `decap_fix_04..07` connected, `prescale_hf` placement | both | floorplan |
| 10 | `pt_wiredtx8` antenna patch | wired | rc-fix |
| 11 | Flow gates: INT-37 LVPWELL diodes, INT-38 abstract-pin guard, `label_check.py`, fill keep-out check, `route_gate.py` inside `run.sh`, `top_lvs` binding by full transform, hook-slot trap fix | both | floorplan |

## Rules

- Both builds come from clean `main`; a release cut carries no uncommitted patches in `source.txt`.
- Every block that changes footprint (items 2–7) declares its final outline and pins before the floorplan places it;
  later changes need the floorplan owner's OK.

## Not in v1

LO-17 odd-N fix (`lo_mmd` r7); WRX-01 / WRX-19 CDR redesign (forwarded `AUX_CLK` / FPGA oversampling remain the
fallback); WTX-08 / TIM-13 full-rate slow-die TX eye and HL-06 full-rate slow-die host link (slow dies keep the
derated rates); RFR-01 / RFR-16 / RFT-03 / RFT-06 LNA relayout and end-to-end TX closure. Board, gateware and firmware
(MOD-00, BRD-02, board rules B52 / B53) are not part of the GDS release.

## Release gates (each chip)

1. Official wafer.space precheck 1.8.1 through `integration/release/release.sh`: every check 0.
2. LVS by name with no shorts; route gate 0 power-grid shorts.
3. No regression: every check v0 passed still passes, and each v0 erratum is closed with evidence or carried into v1's
   `ERRATA.md`.
4. `ERRATA.md` regenerated from the risk register (mitigated rows drop out); `verify_release.py` passes on the bundle.
5. Published as a GitHub release tagged `pt_<chip>-v1`.

Ownership: floorplan / assembly and the release cut are coordinator-A's agents. RFR-17 integration, independent review
of the `lo_mmd` regulator and `pt_ctle`, release verification and the notes are coordinator-B's.
