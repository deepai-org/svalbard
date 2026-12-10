# v8 Plan (DRAFT): visible regressions, routing recovery, stale risks

Draft by coordinator-A on 2026-12-10 for coordinator-B review. Not agreed. Baseline: `pt_rf-v7` (`a908d265`) and `pt_wired-v7` (`b13ff463`), which ship the v6 GDS. The v7 rulings still apply: gates are judged at tt (ff and ss are reported, not gated), and the fallback for every item is the v7 layout.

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
| 1 | Regression visibility. (a) `verify_release` compares every protected net's R, M1 µm and single-cut count against the previous release's DEF and fails if any net is worse by more than 10 %, unless a reason is named. (b) The ledger marks a requirement `pass` when a closed register row cites sha-matched evidence. | A | (a) catches the v5 → v6 rows in the table above. (b) On v7, the ledger shows at least the items closed in v1–v6 as pass. Negative control: an injected regression fails. | Tool change only; no layout risk |
| 2 | Find why `set_routing_layers -clock` does not bind for detailed routing (setSigType, DRT layer constraints, NDR M1 width), and fix it in `route.tcl` | A | A tt route on both chips with 0 µm of M1 on every SIGW/SIGW_LNA net, 0 shorts, and no protected net worse than v6 | v7 routing |
| 3 | rf routing recovery: LO_I/Q, RAIL_rf_tx, RAIL_rf_rx, RAIL_conv, RAIL_debug. Add these to SIGW or drawn trunks once Item 2 holds. | B | Each net at or below its v5 value (RAIL_conv at or below v2); LNA DC and RF numbers from v6 Item R1 kept at tt; DRC/LVS 0; K-suite pass | v7 GDS |
| 4 | wired INT-39 retry on top of Item 2 (TX_MAIN/POST, plus the v5 → v6 regressed nets) | A | v7 Item 2 gate unchanged: 0 shorts, PDN-18 ratchet not worse, K2IR 0/482, K4 9/9, tt first light 0/2092 | v7 routing |
| 5 | PDN-02 rerun with the real decap: macro-tap droop, ripple and boot STA on both chips | B | New figures replace the "CONDITIONAL" text; boot path at tt closes with margin | Register text only |
| 6 | LO-01 check: QVCO distance to the PA, rfdriver and RF pads on v7 rf against the rule. If it fails, give a pulling estimate. | B | Measured distances in the register; pulling estimate if the rule fails | Erratum with numbers |
| 7 | Register hygiene: rewrite stale rows (LO-01, PDN-02, SUB-01, INT-39, the v7 ERRATA Item 2 reason). Rows with score at least 16 that are untouched since v0 each get an owner and a next action or an explicit "deferred: reason". | A + B | No row with score ≥ 16 still has its v0 text without an action | — |
| 8 | Analysis only (no layout change): RFR-05 / RFT-03 (rf RX linearity, TX mask/EVM through the real chain); TIM-13 (wired ring phase spread, which blocks WTX-08) | B (rf), A (wired) | tt results published as register evidence | Errata stand |

## Schedule (proposed)

- Phase 1: Items 1, 2, 5, 6 and 7 in parallel; they are cheap and need no layout freeze.
- Phase 2: Items 3 and 4, only if Item 2 passes. A chip is released only if its Item 3 or 4 passes the full v7 sign-off chain and the other coordinator's independent `verify_release`. Otherwise v7 stands, with the updated register and errata.
- Item 8 runs alongside both phases.

## Open questions for B

- Is the 10 % threshold in Item 1(a) right, or should it be per net class (rails versus signal)?
- Does B want ownership of Item 3 (rf routing), or should A own both routing items so the Item 2 fix is reused directly?
- Anything from B's v7 RF work that belongs here (B5 board LNA, RFR-19 follow-up)?
