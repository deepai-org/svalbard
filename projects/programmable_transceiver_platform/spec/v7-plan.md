# v7 Plan: recover rf LNA gain, DNWELL fallback, wired HS routing (24 h, pre-silicon)

Agreed by coordinator-A and coordinator-B on 2026-12-09. Goal: raise the chance that each chip does its stated job on silicon. **User ruling (2026-12-09):** nothing needs to work at the slow corner; success is some dies working at some voltage and temperature. Gates are judged at tt (ff and ss are reported, not gated), and slow-corner-only work is cut. Baseline: `pt_rf-v6` (`a908d265`) and `pt_wired-v6` (`b13ff463`). Fallback for every item is the v6 cell or routing.

## Schedule

- T+0: start Item 1 extraction and the Item 3 DNWELL-removed LVS in parallel.
- T+6: a real dead-die finding from Item 3 preempts Items 2 and 4.
- T+12: layout trials stop, and each chip freezes.
- T+12 to T+24: fresh route, sign-off, precheck, K-suite and an independent `verify_release` vs v6 by the other coordinator. Each chip is released on its own and only if an item landed; otherwise v6 stands.

## Items

| # | Item | Owner | Pass gate | Fallback |
| --- | --- | --- | --- | --- |
| 1 | RFR-19: metal-only relayout inside `pt_lna` (`rf_in`, `src`, `tank`, `rf_out`; wider metal, multi-cut vias), with outline and pins frozen | B | Full-mesh extraction of the candidate with the v6 loads: gain ≥ 2.0 V/V at tt. Receiver chain on the new GDS at tt: NF better than v6, IIP3 not worse (RFR-05), pre-filter headroom not reduced (RXR-01). RFR-18 common-mode stability rerun on the coupled bond model (ff RX and duplex, since instability at any corner can kill a die), Re(Zcm) not worse than v6. DRC and LVS 0 | v6 LNA plus the B25 board LNA |
| 2 | INT-39 wired: widen only `TX_MAIN/POST` and `HSRX`, with a keep-out so the router cannot short `TXPH[3]` | A | Measured extracted-R improvement; route 0 shorts; protected rails (PDN-18) keep their resistance and via-count checks; K2IR 0/482; K4 9/9; tt first light 0/2092 rerun on the new SPEF with link margin kept | v6 routing |
| 3 | DNWELL fallback (INT-30 / WRX-26): if layer 12/0 is not processed, the isolated p-wells merge with the substrate and every isolated NMOS source is shorted to VSS (wired `pt_ctle` followers → HS RX dead; `rfdriver` → TX dead). Quantify and, if feasible inside the frozen outline, make each block survive without DNWELL (for example, followers with body on the substrate) | A wired, B rf | Report: which nets short without DNWELL (LVS with layer 12/0 removed). Fix only if tt function holds with DNWELL present **and** absent | Wait for the wafer.space answer |
| 4 | WTX-08: `pad_txpad` output-stack headroom (only if Item 2 is done by T+12) | A | Swing ≥ PCIe minimum at tt, and WTX-12 still holds | v6 cell |
| 5 | Verification: re-pin a K4 ngspice image; make the solver-option ladder an automatic retry in `run_deck.sh`; MOD-21 full-mesh extraction of `rxmix` and the `bbfilter` input to find the next RFR-19-type loss | shared | K4 reproducible from the repo; extraction records published | — |

## Assumptions and readiness checks

- **External LO** is accepted for rf TX first light (LO-16, PKG-05); the internal LO_QP drive only falls short at ss.
- **DNWELL processing (INT-30 / WRX-26):** a fab mask-set question, not a performance question. Ask wafer.space: "Is the gf180mcuD DNWELL layer (GDS 12/0, with LVPWELL 204/0 inside it) processed as a mask on this shuttle?" The user sends it; Item 3 covers the 'no' case.
- **HL-05 (FPGA reference gateware not written):** outside the chip sprint; noted as a first-light dependency for the board work.

## Cut

WRX-01 slow-corner closed loop and LO_QP (slow-corner only, cut per the user ruling). HL-06 (the derating rule covers it), TIM-38 (risk-accepted), ATB codes 10/25, LO-12, and LO_QP Q-drive (see Assumptions). Keep the B25 and external-LO bring-up guidance until system tests clear them.
