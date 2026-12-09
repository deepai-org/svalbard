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
| 1 | RFR-19: metal-only relayout inside `pt_lna` (`rf_in`, `src`, `tank`, `rf_out`; wider metal, multi-cut vias), with outline and pins frozen | B | Full-mesh extraction of the candidate with the v6 loads: gain ≥ 2.0 V/V at tt and ≥ 1.6 V/V at ss 3.50 V. **And** the receiver chain on the new GDS: chain NF better than v6 at tt and ss; IIP3 not worse than v6 at any corner (RFR-05); pre-filter headroom (RXR-01) not reduced. **And** the RFR-18 common-mode stability check rerun on the coupled bond model for ff RX and duplex, with Re(Zcm) not worse than v6. DRC and LVS 0 | v6 LNA plus the B25 board LNA |
| 2 | INT-39 wired: widen only `TX_MAIN/POST` and `HSRX`, with a keep-out so the router cannot short `TXPH[3]`. **Decided by Item 3:** if Item 3 fails reproducibly, locate that failure first and spend the routing window on it | A | Measured extracted-R improvement; route 0 shorts; protected rails (PDN-18) keep their resistance and via-count checks; K2IR 0/482; K4 9/9; first light 0/2092 rerun on the new SPEF with link margin kept | v6 routing |
| 3 | WRX-01: closed loop at the supported slow-die point (ss, 3.50 V, 2.4 Gb/s, FLL hand-over aimed slow) with a transistor-level TX → channel → RX → CDR. Runs first: it decides Item 2 | A | Report only. Add a bring-up rule if needed | v6 erratum |
| 4 | WTX-08: `pad_txpad` output-stack headroom (only if Item 2 is done by T+12) | A | Swing ≥ PCIe minimum at tt (reported as a tt result only), and WTX-12 still holds | v6 cell |
| 5 | Verification: re-pin a K4 ngspice image; make the solver-option ladder an automatic retry in `run_deck.sh`; MOD-21 full-mesh extraction of `rxmix` and the `bbfilter` input to find the next RFR-19-type loss | shared | K4 reproducible from the repo; extraction records published | — |

## Assumptions and readiness checks

- **External LO is acceptable for rf TX first light.** On-chip TX Q drive at ss is 0.014 Vpk on `TXLO_Q` (LO-16); an external LO of 260 mVppd restores quadrature at all three corners, and the board sets the LO level per board (PKG-05). If autonomous on-chip RF TX at the slow corner becomes a requirement, LO_QP moves ahead of Item 1.
- **INT-30 / WRX-26 (deep n-well in `rfdriver` and `pt_ctle`):** wafer.space has not confirmed DNWELL in writing (`scratch/reviews/wafer-space-answers.md`). Needs the user's email; no design change in v7.
- **HL-05 (FPGA reference gateware not written):** outside the chip sprint; noted as a first-light dependency for the board work.

## Cut

HL-06 (the derating rule covers it), TIM-38 (risk-accepted), ATB codes 10/25, LO-12, and LO_QP Q-drive (see Assumptions). Keep the B25 and external-LO bring-up guidance until system tests clear them.
