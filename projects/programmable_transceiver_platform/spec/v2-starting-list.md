# v2 starting list (initial thoughts, not a plan)

These are candidates gathered from the v1 errata and deferrals. The scope is not chosen yet; pick from this list when
planning v2. Errata IDs refer to `spec/risk-register.md`.

## Largest known issues in v1 (both chips)

- **Thin power and RF routing (audit, cd23ec1e).** PLL regulator outputs, VDD_LO, the RF TX/RX pad nets and the LO lines
  are on 1 µm or minimum-width wire. Fix: wide NDRs or drawn straps on every power and RF net; add a width gate per net
  class to the route gate. Rows include PDN-18/19, INT-39–42, RFT-08, LO-18 and RFR-18.
- **PLL jitter.**
  - TIM-39 ring PLLs: 32.7–105 ps against a 20 ps target, after the DN–VCTRL fix. The remaining coupling path is not found
    yet, and the ss/ff corners and the CDR-mode path were not rerun.
  - TIM-38 `pll_vreg2` r2: 7.96 ps against 5 ps. It needs ~0.09 mm² more capacitance, and pt_rf still uses r1.
- **WRX-02:** slicer common-mode check on the real ring clocks; v1 checked it with ideal clocks only. Also
  `pt_rxselect`: the USB direct path has no R+C or sf/fs runs.
- **CTLE gain spread:** 4.67 dB against a 2 dB gate, relaxed in v1.

## Deferred in the v1 plan ("Not in v1")

- LO-11 dedicated `lo_mmd` regulator (−60 dBc spur); LO-17 odd-N fix.
- WRX-01 / WRX-19 CDR redesign.
- WTX-08 / TIM-13 / HL-06 full-rate slow-die TX and host link.
- RFR-01 / RFR-16 / RFT-03 / RFT-06 LNA relayout and end-to-end TX closure.
- `pll_vreg2` r2 on pt_rf (it needs floorplan space).
- PP-09 `lo_vreg` TRIM/BYP control.
- ATB code 10 on pt_rf.
- VSS on plates for `slicer`, `rx_aux_clk`, `wordclk_rx` and `dac_q` (each needs its block pins reworked).
- Always-on grid MIM; core decap target 2.45 nF.
- pt_wired debug-cluster re-plan (notes-wired item 17).

## Flow improvements

- **Windowed DRC around drawn shapes** at placement, so a strap DRC error shows in minutes, not after routing.
- **Earlier width and short checks.** Every late catch in v1 (antenna, TERM_VCM, the VSS short) should get an
  early-stage gate.
- **Analog benches:** treat a missing output file as a deck error, not a solver failure. In v1, falling back to the slow
  solver cost ~30 h.
- **Shared-checkout safety:** agents work only in their own worktrees. In v1 a `git checkout` in the shared tree lost
  an uncommitted edit.
- **Characterization chip** (`docs/characterization-chip.md`) to replace modelling guesses with measured data.
