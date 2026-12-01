# v1 release plan (`pt_rf`, `pt_wired`)

Agreed by both coordinators. v0 is released (tags `pt_rf-v0`, `pt_wired-v0`). v1 is v0 without its largest
fixable errata. Each chip ships independently: the first candidate that passes the gates becomes v1, later passes become
v1.1 and so on.

## Rules

- Both v1 builds come from clean `main`: the folded v1 branches land on main first, and a release cut carries no
  uncommitted patches in `source.txt`.
- **Outlines before floorplan.** Every block that changes footprint declares its final outline and pins before the v1
  floorplan places it: RFR-17 `rxmix_i/q` / `bbfilter_i/q`, `pt_usb_gndsw` r1, `pt_pll_vreg2` r2 with its caps, `pt_ctle`
  (WRX-20), and the `lo_mmd` regulator. Later changes need the floorplan owner's OK. The floorplan reserves the `lo_mmd`
  regulator slot (~0.75 mm²) from the start; if the regulator is not ready when a candidate is cut, the slot holds
  VDD_LO / core decap instead.
- **Tier 2 enters a candidate only when ready:** published (DRC / LVS / evidence clean) and placed in a build that
  passes place lint, preroute and the route gate. A candidate never waits for an unready item; it ships what has
  passed, and the item follows in a later v1.x.

## Tier 1 (in v1)

| Item | Chip | Owner |
| --- | --- | --- |
| Round-4 macro re-harden: PP-02/04/05/07/08/10a, refvcm always-on, `wired_on_ext` power-good, RFT-07 mute guard, INT-04 ATB leaves, PP-09 `lo_vreg` TRIM/BYP hookups | both | macro |
| Gates in the flow: INT-37 LVPWELL diodes, INT-38 abstract-pin guard, `label_check.py`, fill keep-out check | both | floorplan |
| RFR-17 reworked `rxmix_i/q`, `bbfilter_i/q` | rf | B |
| WRX-24 USB HS ground switch (`pt_termination` r4 + `pt_usb_gndsw` r1, Ron 2.2 Ω) | wired | wired-rx |
| WTX-12 `term_buffer` v1 (13.4 mV reference error) | wired | rc-fix |
| `pt_wiredtx8` antenna patch | wired | rc-fix |

## Tier 2 (in v1 when ready)

| Item | Chip | Owner |
| --- | --- | --- |
| TIM-38 `pt_pll_vreg2` r2 (supply via bottleneck, caps) | both | rc-fix |
| TIM-39 `pt_pll_ring` DN–VCTRL coupling | both | rc-fix |
| PDN: core MOS decap to ≥ 2.45 nF, grid MIM, VDD_LO decap to ≥ 1.15 nF, `dac_q` / `wordclk_rx` / `slicer` / `rx_aux_clk` VSS onto plates, connect `decap_fix_04..07`, `prescale_hf` placement | both | floorplan |
| LO-11 dedicated `lo_mmd` regulator (FB-edge spur to ≤ −60 dBc); v1 keeps `lo_mmd` r6b and the even-N_reg rule | rf | LO agent, B reviews |
| WRX-20 `pt_ctle` follower/bias fix and slicer common-mode check (WRX-02) | wired | wired-rx, B reviews |
| Flow hygiene: `route_gate.py` inside `run.sh`, `top_lvs` binding by full transform, hook-slot trap fix | both | floorplan |

## v2 (not in v1)

LO-17 odd-N fix (`lo_mmd` r7) unless it is a drop-in, pin-compatible cell; WRX-01 / WRX-19 CDR redesign; WTX-08 /
TIM-13 full-rate slow-die TX eye; RFR-01 / RFR-16 / RFT-03 / RFT-06 LNA relayout and end-to-end TX closure; HL-06
full-rate slow-die host link (unless it fits the round-4 harden at no cost); board, gateware and firmware (MOD-00,
BRD-02) run in parallel and do not block a release.

## Release gates (each chip)

1. Official wafer.space precheck 1.8.1 through `integration/release/release.sh`: every check 0.
2. LVS by name with no shorts; route gate 0 power-grid shorts.
3. No regression: every check v0 passed still passes, and each v0 erratum is closed with evidence or carried into v1's
   `ERRATA.md`.
4. `ERRATA.md` regenerated from the risk register (mitigated rows drop out); `verify_release.py` passes on the bundle.
5. Published as a GitHub release tagged `pt_<chip>-v1`.

Ownership: floorplan / assembly and the release cut are coordinator-A's agents. RFR-17 integration, independent review
of the `lo_mmd` regulator and `pt_ctle`, release verification and the notes are coordinator-B's.
