# v3 release plan (`pt_rf`, `pt_wired`)

Agreed by both coordinators in `/tmp/pt_comm.md` (v3-P1, v3-P2 and the amendments). v2 is released (tags `pt_rf-v2`,
`pt_wired-v2`).

## Goal and budget

Raise quality and lower risk and errata as far as possible, with an 80% chance of a true release within 20 h of T0.
T0 is when v3 work starts. v2 took T+23.5 h against the same target, so v3 plans to finish by T+14 h. v3 makes no
analog block redesigns and does not re-harden the digital macro.

| Phase | Time |
| --- | --- |
| Track work in parallel, each landing on main separately; T+0 precheck 1.8.2 runs on the v2 GDS | T0 – T+6 h |
| **Hard freeze:** anything not landed with its evidence becomes, or stays, an erratum | T+6 h |
| Two candidates per chip in parallel: **safe** (v2 routing + tracks 1, 2 and 4) and **straps** (safe + track 3, only if its go/no-go passed) | T+6 – T+10 h |
| Release (`release.sh` on precheck 1.8.2, bootpath, `verify_release --baseline v2`, publish) of the candidate with more scope that passes | ~4 h, done by ~T+14 h |

Lessons from v2 applied here:
- **Safe candidate:** one is always built at the freeze.
- **New routing:** tried on a small region before the full chip.
- **Fill changes:** run through the targeted precheck DRC, not only the density check, before they merge.

## Scope

| Track | Item | Chip | Owner | Gate / cutoff |
| --- | --- | --- | --- | --- |
| 1 | **Precheck 1.8.2 / PDK 90e033ba.** Build the 1.8.2 environment and run it on the published v2 GDS of both chips at T+0, in parallel. Diff our placed `gf180mcu_ocd_io` cells against 90e033ba; if they changed, re-import them and check pins, outline and ESD (Rule-3 review by B), then pad LVS, top LVS and bootpath. Diff the 90e033ba fill scripts (`dummy_metal.rb`, `fill_metal.rb`, `fill_comp.rb`) by T+0.5 h. | both | A | Hard release gate. A pad re-import lands before the freeze or v3 stops and is re-planned. List any DRC workaround the KLayout false-positive fixes make unnecessary; remove one only if the 1.8.2 run proves it unneeded. |
| 2 | **INT-40 on pt_rf:** analog keep-outs plus a dense Metal1/Metal2 refill (`scratch/int40-rf-v3.patch`). | rf | A | By T+2.5 h on the v2 pt_rf build: density plus a targeted 1.8.2 main DRC (dummy metal, Metal1, Metal2, COMP) all 0, and the `--fill-assert` count of 0. Fallback: `KSET=rf`, and the erratum stays. |
| 3 | **Track A, straps only (PDN-18, INT-39):** drawn M4/M5 straps for the p1-proven power and RF-TX trunks, plus the `wmon_sel` re-home. The trunks are RF_TX_P/N, VREG_TX, VREG_CDR, VDD_LO, RAIL_rf_tx, RAIL_pll, RAIL_lo/lod/conv, RAIL_wired_rx and RAIL_wired_cap. No `rc_ndr` / DRT NDR; nothing else changes in `route.tcl`. | both | A | Full place and route by T+2.5 h. DRT over 90 min is killed, the congested strap is pruned, and it gets 1 retry. Go/no-go at T+5 h needs all of the following, or v2 routing ships: place lint (≥ 2-cut Via4 at every strap end), route gate 0 shorts, LVS by name, and no net worse than v2 in `route_rc_gate`. A net that gets worse means its strap is pruned; the limit is never relaxed. On a go, `route_rc_ratchet_v3.txt` = min(v2, new). |
| 4a | **Stale errata audit:** INT-32, INT-33, INT-38, PDN-12, INT-34; also audit INT-36, INT-37, WRX-24 and WTX-12. | both | B | Close a row only with hash-matched evidence from the v2 bundles (`signoff.json`, `lvs.json`, `chip_smoke` and the specific check) cited in the row. A reviews the list before it merges. Anything unproven stays open. |
| 4b | **INT-41 remnants:** add explicit `risk_ids` to the remaining `performance-requirements.json` rows, then remove the domain-prefix / MOD-00 fallback in `verify_release.py`. Check the KLayout black-box filter (≤ 2 h, else it stays report-only). | both | B | One commit with a negative-control selftest. A row left without a `risk_id` fails `verify_release`. |
| 4c | **Bring-up limits:** TIM-40 safe BYP bring-up sequence (ngspice on the shipped `pt_pll_vreg2`, ≤ 1 h); PDN-19 safe trim ceiling (≤ 3.45 V, so trim plus ripple ≤ 3.63 V); PAD-19 `pad_tlp` VDD/VSS on pt_wired, either wired if a trial hook is clean, or its float documented. | both | B | Documented in `notes-{rf,wired}.md`; nothing on the GDS path unless the `pad_tlp` hook passes. |
| 4d | **RFR-18 disposition:** from the Track E evidence (`scratch/v2-track-e/rfr18/`), risk-accepted or left open for v4. | rf | B | No rerun. |

B also does independent `verify_release.py --baseline v2` on both chips before publish.

## Not in v3

- **Full Track A widening** to the `route_rc_limits.txt` targets, and the DRT NDR classes (RF_RX, HSRX, LO_I/Q, clocks).
- **TIM-38 / TIM-39 / TIM-40** block re-layouts.
- **Template 1.6.2 / LibreLane update:** its SPEF and macro-blockage fixes only matter when LibreLane hardens a design that contains macros. The digital macro is flat and is not re-hardened in v3.
- **New analog pad options in 90e033ba** (PAD-18 tolerance, RF pads): a pad-family change, so v4.
- **v2's carried items:** LO-11, LO-17, CDR redesign and LNA relayout.

## Release gates (each chip)

1. Official wafer.space precheck 1.8.2 through `release.sh`: every check 0.
2. LVS by name with no shorts; route gate 0 power-grid shorts; route R/C ratchet passes.
3. `verify_release.py --baseline v2` READY with 0 regressions. `ERRATA.md` and the ledger are regenerated from the
   risk register.
4. Published as a GitHub release tagged `pt_<chip>-v3`.
