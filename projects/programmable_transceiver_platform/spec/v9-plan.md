# v9 Plan: draw the critical routes, new precheck, one analog fix per chip

Draft by coordinator-A, 2026-12-10, for coordinator-B's review. Baseline: `pt_wired-v8` (`2e55a19b`, GDS `b13ff463`) and `pt_rf-v8` (`5f1effe4`, GDS `a908d265`), both the v6 layout. User rulings for v9: any size of layout change is allowed; both chips will be submitted; target 24 hours. The v7/v8 rules still apply: gates are judged at tt, each chip is cross-verified by the other coordinator before release, and the v8 bundle is the fallback.

## Why: what v0–v8 showed

- The layout has not changed since v6. v7 and v8 spent their time trying to make the OpenROAD detailed router keep wide nets off Metal1. It cannot be told per net, and every fix moved congestion to another net (10 wired attempts; best `13ae05f6`: 0 µm M1 on 6 wide nets, TX 109–141 Ω vs 430 Ω, HSRX 83–91 Ω vs 296 Ω, but 6 shorts and 4 protected nets slightly worse than v6). The router is deterministic.
- The ledger shows 0 of 223 requirements passing, because almost no evidence is measured on the shipped layout.
- Repeatedly carried analog misses: WTX-03 (TX swing/jitter), TIM-13 (ring phase spread 62–65 ps vs ±20 ps), TIM-38/39 (PLL jitter), RFR-01 (RX NF 6.3 vs 4.1 dB), RFT-03 (TX EVM −16.7 vs −27 dB), LO-01 (RX spacing misses by 939 µm), XT-01 (unshielded 3.5–4 mm LO pairs), PDN-18 (1 µm rails).
- Since our last release, the shuttle published PDK `18519922` with precheck 1.8.3 (new Magic DF.18, DF.19, MSLOT and SB.2 rules, a corrected MIMTM.1, and the `gf180mcu_as_sc_mcu7t3v3` cell exclusions). Both v8 GDS were checked with precheck 1.8.2 on PDK `90e033ba`.

## Items

| # | Item | Owner | Pass gate | Fallback |
|---|---|---|---|---|
| 0 | New precheck. Run precheck 1.8.3 / PDK `18519922` on both v8 GDS now, and use it for every v9 release. Confirm no `gf180mcu_as_sc_mcu7t3v3` cell we use is newly excluded (we use only buff, inv, nand2, nor2, diode, tap and fill cells in bandgap, POR and biasgen; `dyn_dfxtp_2` is not used). Fix any new DRC findings in the blocks that cause them (MIM capacitors first). | A runs it on wired, B on rf | Both chips are clean on precheck 1.8.3 | If a finding cannot be fixed in time, the v8 GDS is resubmitted with that finding listed in its errata |
| 1 | Drawn critical routes. A script draws the critical nets as fixed wires on Metal3–Metal5 with multi-cut vias (and shields where XT-01 asks) before global routing; the router only completes the rest. Wired: TX_MAIN/POST, HSRX, WIRE_CK, HOST_CLK, RAIL_wired_*, VREG_*. RF: LO I/Q, RF_RX/TX, the LNA nets, RAIL_conv/rf_tx/rf_rx/debug. Start from the v6 placement; the two wired short sites from `13ae05f6` are cleared first. | A wired, B rf | On the final post-antenna geometry: 0 µm M1 on every drawn net, 0 shorts, no protected net worse than v6 (route_regress against v8 with no waivers), width-aware R confirmed on the streamed GDS | v8 routing |
| 2 | Placement changes allowed. RF: move the QVCO and the LO paths to meet LO-01 and XT-01. Wired: open room around the wired TX block where the drawn TX nets enter. | B rf, A wired | LO-01 distances met; XT-01 spacing and shields drawn; K-suite and connectivity checks pass | v6 placement |
| 3 | One analog fix per chip, carried through to the layout. Wired: TIM-13 ring phase spread (layout symmetry of `pll_ring_core`), which unblocks WTX-08. RF: whichever of RFT-03 (TX linearity) or RFR-01 (RX NF) has the cheaper redesign; B chooses in hour 2. | A wired, B rf | Wired: phase spread within ±20 ps at tt on R+C extraction of the shipped cell. RF: the chosen metric meets its limit at tt on the shipped layout. Block DRC/LVS clean | Erratum with the new numbers |
| 4 | Evidence measured on the shipped layout. Extract the top-level paths from the final GDS and run the tt testbenches against it, SHA-matched; turn the v8 near-miss rows (WR-DPHBR-RL, WR-3G1-RL, WR-100TX-RXTH, WR-SLICER-OFFSET) and any rows the drawn routes close into ledger passes. | A (tooling), A + B (rows) | Each new pass carries sha-matched evidence and full coverage; negative controls in verify_release still fail | Rows stay errata |
| 5 | Release: full chain (stream, antenna, DRC, LVS, precheck 1.8.3, K-suite, tt first light, release.sh, route_regress vs v8) and the other coordinator's independent verify_release | owner per chip, verify by the other | READY from both coordinators | v8 bundle plus a precheck 1.8.3 run |

## Schedule (24 hours)

- Hours 0–3: Item 0 on both v8 GDS; draw-route script; B picks the RF analog fix.
- Hours 3–14: Items 1 and 2 (route iterations, one heavy job per coordinator), Item 3 in parallel.
- Hours 14–20: Item 4 evidence on the chosen geometry; full sign-off chain.
- Hours 20–24: cross-verification, tags `pt_wired-v9` / `pt_rf-v9`, or the v8 fallback with the precheck 1.8.3 result.

Disk is nearly full (about 6 GB free): each coordinator deletes failed trial directories as soon as their hashes and numbers are in pt_comm.
