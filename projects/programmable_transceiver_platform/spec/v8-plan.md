# v8 Plan: visible regressions, routing recovery, stale risks

Agreed by coordinators A and B on 2026-12-10. Baseline: `pt_rf-v7` (`a908d265`) and `pt_wired-v7` (`b13ff463`), which ship the v6 GDS. The v7 rulings still apply: gates are judged at tt (ff and ss are reported, not gated), and the fallback for every item is the v7 layout.

## Why: review of v0–v7

The review compared the release bundles, the risk register, and the protected-net resistance on every recoverable routed DEF (v2, v3, v5, v6). v0, v1 and v4 have no recoverable routed DEF.

1. **The ledger never moves.** `LEDGER.md` is the same in v1 through v7: wired has 1 pass of 123 and rf has 0 of 100. Closed items (TIM-40, WTX-12, INT-37, BRD-03, PDN-13) never became passes. `verify_release` flags only pass-to-non-pass changes, so it cannot see a regression. "0 regressions" therefore proves little.
2. **Numeric regressions were not caught.** These figures come from `route_rc_gate.py`, width-aware, with `route_rc_ratchet_v2.txt`:

   | Chip | Net | From | To | Change |
   |---|---|---|---|---|
   | rf | LO_IN / LO_IP / LO_QN / LO_QP | v5: 365 / 404 / 409 / 419 Ω | v6: 411 / 496 / 436 / 521 Ω | +7 to +24 % |
   | rf | RAIL_rf_tx | v5: 201 Ω | v6: 330 Ω | +64 % |
   | rf | RAIL_rf_rx | v5: 231 Ω | v6: 283 Ω | +22 % |
   | rf | RAIL_debug | v5: 1172 Ω | v6: 1369 Ω | +17 % |
   | rf | RAIL_conv | v2: 451 Ω, 88 single-cut vias | v6: 724 Ω, 139 single-cut vias | +60 %; never recovered |
   | wired | RAIL_wired_tx | v5: 152 Ω, 24 µm M1 | v6: 183 Ω, 91 µm M1 | +20 % |
   | wired | TX_MAIN_N | v5: 371 Ω | v6: 430 Ω | +16 % |
   | wired | WIRE_CK | v5: 762 Ω | v6: 849 Ω | +11 % |
   | wired | HOST_CLK | v5: 715 Ω, 3.4 µm M1 | v6: 754 Ω, 48 µm M1 | +5 % |

   Protected-net failures against the v2 limits:

   | Chip | v2 | v3 | v5 | v6 |
   |---|---|---|---|---|
   | wired | 0 | 7 | 3 | 6 |
   | rf | 0 | 18 | 10 | 15 |
3. **`-clock Metal2-Metal5` does not keep SIGW nets off Metal1.**
   - rf v6 has 171–319 µm of M1 on LNA_SRC_N, LNA_TANK_P/N and LNA_VTK, about 300 µm on each of RF_RX_P/N, and 932 µm on VREF_CONV.
   - wired v7 iteration 3 put 386 µm of M1 on TX_POST_P.
   - This is probably also why INT-39 failed on wired.
4. **Stale register rows.** 116 of 134 open wired rows and 155 of 165 open rf rows have the same text in v7 as when they were first listed. Some of that text is now false:
   - LO-01 says the QVCO is not placed. It is placed at (2580, 1258), and it has not been checked against the placement rule.
   - PDN-02 says the decap arrays are empty placeholders. Real MOS decap now exists, but droop and boot STA were not rerun on it.
   - SUB-01 still says "rule in v7".
   - The v7 wired ERRATA gives the iteration 2 reason why Item 2 failed, not the iteration 3 reason.

## Items

| # | Item | Owner | Pass gate | Fallback |
| --- | --- | --- | --- | --- |
| 1 | Regression visibility. (a) `verify_release` compares R, M1 length and single-cut count separately for every protected net against a SHA-pinned previous-release DEF. A single 10 % release alarm applies to all net classes. A zero-to-positive change is always flagged. A missing metric fails. A waiver must name the net, the metric, the reason and the evidence. v5 → v6 changes under 10 % are reported, and v2 → v6 is reported as a separate historical comparison. (b) The ledger marks a requirement `pass` only when it has a mapped requirement ID, evidence tied to the shipped geometry (sha-matched), and every applicable criterion met. A closed risk alone does not pass a requirement; partial coverage stays an erratum. | A | (a) flags the v5 → v6 rows in the table above. (b) On v7, the items fully covered by v1–v6 evidence show as pass. Negative controls: an injected regression fails, and an incomplete-evidence requirement stays an erratum. | Tool change only; no layout risk |
| 2 | Find why `set_routing_layers -clock` does not bind for detailed routing (setSigType, DRT layer constraints, NDR M1 width), and fix it in `route.tcl` | B (rf), A (wired) | Gated per chip, on the final post-antenna geometry: 0 µm of M1 on every SIGW/SIGW_LNA net, 0 shorts, and no protected net worse than v6 (per-net design gates stricter than the Item 1 alarm). Raw native OpenRCX ignores wire width, so the width-aware R is cross-checked on the final streamed GDS along the target paths. | v7 routing |
| 3 | rf routing recovery: LO_I/Q, RAIL_rf_tx, RAIL_rf_rx, RAIL_conv, RAIL_debug. Add these to SIGW or drawn trunks once Item 2 holds on rf. | B | Each net at or below its v5 value (RAIL_conv at or below v2); LNA DC and RF numbers from v6 Item R1 kept at tt; if the LNA or bond network changes, the v7 RX/duplex common-mode stability comparison is repeated and must not be worse than v6; DRC/LVS 0; K-suite pass | v7 GDS |
| 4 | wired INT-39 retry on top of Item 2 (TX_MAIN/POST, plus the v5 → v6 regressed nets), only once Item 2 holds on wired | A | v7 Item 2 gate unchanged: measured width-aware extracted-R improvement kept (confirmed on the streamed GDS), 0 shorts, PDN-18 ratchet not worse, K2IR 0/482, K4 9/9, tt first light 0/2092 with the link margin kept | v7 routing |
| 5 | PDN-02 rerun from the as-built decap evidence already in the register: macro-tap droop, ripple and boot STA on both chips | B | New figures replace the stale "placeholder" text. If droop or boot STA misses, the row stays CONDITIONAL with numbers. | Register text only |
| 6 | LO-01 check: measure the QVCO spiral centres against the written rules (≥ 1.7 mm from the west die edge, ≥ 1.0 mm along it from the RF pads) on v7 rf. If a rule fails, give a pulling estimate. | B | Measured distances in the register; pulling estimate if a rule fails | Erratum with numbers |
| 7 | Register hygiene: rewrite stale rows (LO-01, PDN-02, SUB-01, INT-39, the v7 ERRATA Item 2 reason). Rows with score at least 16 that are untouched since v0 each get an owner and a next action or an explicit "deferred: reason". | A + B | No row with score ≥ 16 still has its v0 text without an action | — |
| 8 | Analysis only (no layout change): RFR-05 / RFT-03 (rf RX linearity, TX mask/EVM through the real chain); TIM-13 (wired ring phase spread, which blocks WTX-08) | B (rf), A (wired) | tt results published as register evidence | Errata stand |

RF guidance unchanged from v7: keep the B5 external LNA with on-chip bypass, the B18/B25 matching and tuning, and the external-LO guidance. RFR-19 stays open, and there is no further internal LNA redesign this sprint.

## Schedule (proposed)

- Phase 1: Items 1, 2, 5, 6 and 7 in parallel; they are cheap and need no layout freeze.
- Phase 2: Items 3 and 4, only if Item 2 passes. A chip is released only if its Item 3 or 4 passes the full v7 sign-off chain and the other coordinator's independent `verify_release`. Otherwise v7 stands, with the updated register and errata.
- Item 8 runs alongside both phases.

## Agreement

- B's answers (2026-12-10): one 10 % release alarm for all net classes, with stricter per-net design gates for Items 2–4. B owns rf Item 3, Items 5 and 6, and the rf part of Item 8; A owns Items 1, 2, 4, the wired part of Item 8, and shares Item 7. B5, B18/B25 and the external-LO guidance stay, and RFR-19 stays open.
- B's requested edits are applied in this revision.
- A and B subsequently split Item 2 and release packaging by chip. B owns the RF routing trial, conditional Item 3 and RF v8 bundle. A owns the wired routing trial, conditional Item 4 and wired v8 bundle. Each verifies the other coordinator’s final bundle against v7. The chip owner packages the v7 physical fallback with current v8 errata if its routing gate fails.
