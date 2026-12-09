# v7 Plan: recover rf LNA gain, close the wired coverage gap (24 h, pre-silicon)

Agreed by coordinator-A and coordinator-B on 2026-12-09. Goal: raise the chance that each chip does its stated job on silicon. Baseline: `pt_rf-v6` (`a908d265`) and `pt_wired-v6` (`b13ff463`). Fallback for every item is the v6 cell or routing.

## Schedule

- T+0: start Item 3 (wired slow closed loop) and Item 1 extraction in parallel, so Item 3 informs the Item 2 routing decision.
- T+6: a repeatable first-light failure preempts optional work (Item 4).
- T+12: layout trials stop, and each chip freezes.
- T+12 to T+24: fresh route, sign-off, precheck, K-suite and an independent `verify_release` vs v6 by the other coordinator. Each chip is released on its own and only if an item landed; otherwise v6 stands.

## Items

| # | Item | Owner | Pass gate | Fallback |
| --- | --- | --- | --- | --- |
| 1 | RFR-19: metal-only relayout inside `pt_lna` (`rf_in`, `src`, `tank`, `rf_out`; wider metal, multi-cut vias), with outline and pins frozen | B | Full-mesh extraction of the candidate with the v6 loads: gain ≥ 2.0 V/V at tt and ≥ 1.6 V/V at ss 3.50 V; receiver-chain gain, NF and ADC headroom re-simulated; DRC and LVS 0 | v6 LNA plus the B25 board LNA |
| 2 | INT-39 wired: widen only `TX_MAIN/POST` and `HSRX`, with a keep-out so the router cannot short `TXPH[3]` | A | Measured RC improvement; route 0 shorts; K2IR 0/482; K4 9/9; first light 0/2092 rerun on the new SPEF with link margin kept | v6 routing |
| 3 | WRX-01: closed loop at ss 3.50 V with a transistor-level TX → channel → RX → CDR | A | Report only. Add a bring-up rule if needed | v6 erratum |
| 4 | WTX-08: `pad_txpad` output-stack headroom (only if Item 2 is done by T+12) | A | Swing ≥ PCIe minimum at tt, and WTX-12 still holds | v6 cell |
| 5 | Verification: re-pin a K4 ngspice image; make the solver-option ladder an automatic retry in `run_deck.sh`; MOD-21 full-mesh extraction of `rxmix` and the `bbfilter` input to find the next RFR-19-type loss | shared | K4 reproducible from the repo; extraction records published | — |

## Cut

HL-06 (the derating rule covers it), TIM-38 (risk-accepted), ATB codes 10/25, LO-12, and LO_QP Q-drive (the external LO of 260 mVppd already passes at all three corners). Keep the B25 and external-LO bring-up guidance until system tests clear them.
