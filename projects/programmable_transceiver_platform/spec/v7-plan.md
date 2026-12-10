# v7 Plan: recover rf LNA gain, wired HS routing (24 h, pre-silicon)

Agreed by coordinator-A and coordinator-B on 2026-12-09. Goal: raise the chance that each chip does its stated job on silicon. **User ruling (2026-12-09):** nothing needs to work at the slow corner; success is some dies working at some voltage and temperature. Gates are judged at tt (ff and ss are reported, not gated), and slow-corner-only work is cut. Baseline: `pt_rf-v6` (`a908d265`) and `pt_wired-v6` (`b13ff463`). Fallback for every item is the v6 cell or routing.

## Schedule

- T+0: start Item 1 extraction and Item 2 routing in parallel.
- T+6: a real dead-path finding from any item preempts Item 3.
- T+12: layout trials stop, and each chip freezes.
- T+12 to T+24: fresh route, sign-off, precheck, K-suite and an independent `verify_release` vs v6 by the other coordinator. Each chip is released on its own and only if an item landed; otherwise v6 stands.

## Items

| # | Item | Owner | Pass gate | Fallback |
| --- | --- | --- | --- | --- |
| 1 | RFR-19: metal-only relayout inside `pt_lna` (`rf_in`, `src`, `tank`, `rf_out`; wider metal, multi-cut vias), with outline and pins frozen | B | Full-mesh extraction of the candidate with the v6 loads: gain ≥ 2.0 V/V at tt. Receiver chain on the new GDS at tt: NF better than v6, IIP3 not worse (RFR-05), pre-filter headroom not reduced (RXR-01). RFR-18 common-mode stability rerun on the coupled bond model (ff RX and duplex, since instability at any corner can kill a die), Re(Zcm) not worse than v6. DRC and LVS 0 | v6 RF geometry with the B5 board LNA and on-chip LNA bypass |
| 2 | INT-39 wired: widen only `TX_MAIN/POST` and `HSRX`, with a keep-out so the router cannot short `TXPH[3]` | A | Measured extracted-R improvement; route 0 shorts; protected rails (PDN-18) keep their resistance and via-count checks; K2IR 0/482; K4 9/9; tt first light 0/2092 rerun on the new SPEF with link margin kept | v6 routing |
| 3 | WTX-08: `pad_txpad` output-stack headroom (only if Item 2 is done by T+12) | A | Swing ≥ PCIe minimum at tt, and WTX-12 still holds | v6 cell |
| 4 | Verification: re-pin a K4 ngspice image; make the solver-option ladder an automatic retry in `run_deck.sh`; MOD-21 full-mesh extraction of `rxmix` and the `bbfilter` input to find the next RFR-19-type loss | shared | K4 reproducible from the repo; extraction records published | — |

## Assumptions and readiness checks

- **External LO** is accepted for rf TX first light (LO-16, PKG-05); the internal LO_QP drive only falls short at ss.
- **Shuttle layers (wafer.space Discord, 2026-12-09):** DNWELL is processed, closing WRX-26 and the DNWELL part of INT-30. INT-30 remains open for SAB and the `_dss` device interpretation. The ESD implant layer 24/0 is not processed; neither v6 GDS has any shape on 24/0, so nothing changes.
- **HL-05 (FPGA reference gateware not written):** outside the chip sprint; noted as a first-light dependency for the board work.

## Cut

WRX-01 slow-corner closed loop and LO_QP (slow-corner only, cut per the user ruling). HL-06 (the derating rule covers it), TIM-38 (risk-accepted), ATB codes 10/25, LO-12, and LO_QP Q-drive (see Assumptions). Keep the B5 fallback LNA, B25 RF input tuning and external-LO bring-up guidance until system tests clear them.

## RF hardware disposition, 2026-12-10

B selects the agreed Item 1 fallback. Retain the filled GDS from `pt_rf-v6`, SHA-256 `a908d2656347c5a0a501b1ceca4044a1fc52ba65ebcb20a629a02f7edd874209`. RFR-19 remains open. For sensitivity bring-up use B5 with the on-chip LNA bypass, and retain the B18/B25 matching guidance. Supply the [v6 errata supplement](../../../scratch/v7/release/v6-errata-supplement.md) with the published ledger.

The DRC- and LVS-clean trial raised tt tank gain from 0.572 to 2.089 V/V. Its common-mode impedance fell below v6 at all 921 sampled frequencies in both ff operating modes and both mixer states. Its minima were 5.043 Ω in RX and 4.172 Ω in duplex, against 12.034 Ω and 10.815 Ω on v6. A later gate-routing trial reached 2.215 V/V but only 4.833 Ω at the 1 GHz ff RX checkpoint. These failures exclude the trial geometries. The conversion-chain NF, IIP3 and pre-filter headroom acceptance gates remain unverified for a replacement macro. [Clean trial comparison](../../../scratch/v7/rfr19/first-clean-comparison.json) · [Routing studies](../../../scratch/v7/rfr19/input-branch-screen.json)

Item 4 produced full-mesh records for both mixer and filter I/Q copies. Loaded filter port metal contributed 0.016/0.043 dB loss at 10 kHz for RX/TX. Mixer input metal contributed 0.128–0.189 dB at 2.45 GHz across two static LO states. [MOD-21 report](../../../scratch/v7/mod21/REPORT.md)

## Outcome (2026-12-10, `pt_rf-v7` / `pt_wired-v7`)

| Item | Result |
| --- | --- |
| 1 RFR-19 LNA | Not landed. The best DRC/LVS-clean trial reached 2.09 V/V at tt but lowered ff common-mode stability below v6 in RX and duplex (see the RF disposition above). rf ships the v6 LNA; use B5 with the on-chip bypass. |
| 2 INT-39 wired | Not landed. With SIGW assigned before global route, DEF sheet R fell 3–4×, but native OpenRCX was 3–17 % worse than v6 on all six nets (B and A agree to the stated precision), and the route gate failed (4 DRT shorts, protected-rail ratchet regressions). The sheet-R vs OpenRCX disagreement is a MOD-21 evidence question. |
| 3 WTX-08 | Skipped: needs a pad rework and ring-duty fix; its benefit is at ss, out of scope under the tt ruling. |
| 4 Verification | Done: K4 `run_deck.sh` pinned image, ladder retry, stale-waveform rejection (`e239a65d`); sign-off chain image defaults; MOD-21 mixer/filter full-mesh records. `errata.py` ID fix (`974f823f`) restores VER-KL1 and RXR-ESD-1, which v6 dropped. |
| Release | Both chips ship their v6 filled GDS unchanged (wired `b13ff463`, rf `a908d265`) with regenerated ERRATA.md and LEDGER.md; `verify_release` vs v6 READY on both, independently confirmed by B (only ERRATA.md and LEDGER.md differ from v6). |

### Follow-up checks on the released fallback

The RF search varied 34 gate and input resistance segments while preserving the v6 fast-corner RX and duplex stability floors. The best sampled gain was 0.572002 V/V, compared with 0.571978 V/V on v6. Direct ngspice replay confirmed the gain. The result falls below the proposed 0.9 V/V partial target. [RF stability sweep](../../../scratch/v7/rfr19/v6-stability-frontier.md)

Wired iteration 3 widened only the four TX nets. The native OpenRCX rules used here omit nondefault wire-width dependence. The width-aware DEF model reported TX resistance reductions of 237.89–301.69 Ω against v6. The final post-antenna DEF still had two short markers on VSS__HK342 and exceeded historical limits on nine protected nets, compared with six on v6. TX_POST_P gained 385.8 µm of Metal1 and RAIL_wired_tx gained 86 single-cut vias. The candidate failed Item 2. The independent GDS resistance comparison remains pending. [Final wired measurements](../../../scratch/v7/int39/wired-third-route.json)
