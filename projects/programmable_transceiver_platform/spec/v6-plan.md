# v6 Plan: first-light proof and dead-path hunt (24 h, pre-silicon)

Goal (user, 2026-12-08): raise the likelihood that both chips work for their stated goals. The plan finds paths that are dead, not just marginal, before it polishes margins. Base: `pt_rf-v5` (`00f46722`) and `pt_wired-v5` (`7f99faae`). Every item falls back to v5. Ship gates are those of v5, ratcheted against v5 (`verify_release --baseline v5`). Memory rules: `shared-vm-memory-budget`.

## Schedule

| Window | Work |
| --- | --- |
| T+0–1h | Item 0 |
| T+1–6h | Items 1, 2, 3 |
| T+6h | **Preemption gate:** a dead block or path found by Items 1–3 becomes priority 1 for both coordinators |
| T+6–13h | Items 4–7, with whatever capacity is left |
| T+13–14h | Freeze and Rule-3 reviews; anything failing macro_parity, DRC, LVS or its bench falls back to v5 |
| T+14–24h | Fresh route per chip, `signoff.sh --all`, `release.sh` (precheck 1.8.2), K-suite, cross `verify_release --baseline v5`, tags `pt_rf-v6` and `pt_wired-v6`, GitHub releases |

## Items

| # | Item | Owner | Pass gate | Fallback |
| --- | --- | --- | --- | --- |
| 0 | Flow guards: `kl_stream` refuses to stream when any LEF changed after `routed.def`; `errata.py` runs the ledger check; clean K4 workaround for the OpenRCX crash on `VSS__HK242`; MOD-05 sha audit script (shipped GDS sha vs evidence records) prints the stale/missing shortlist | shared | Scripts on main; audit shortlist posted | — |
| 1 | **First-light**, extracted R+C, tt and ss 3.50 V, each with a negative control (LO off or one bias broken must kill the signal). **W:** wired TX → channel → RX → CDR at 2.4 Gb/s, 0 errors over ≥ 2k bits. **R1a:** `pt_lc_qvco5` + `lo_mmd` + `pt_lo_vreg` + top `LO_I/Q` RC + `pt_lo_txbuf`: LO amplitude and quadrature at the mixer gates. **R1b:** DAC → bbfilter → txmix → txsum → rfdriver → `pad_rf_tx` + B17 balun: power at the RF pad, DC/CM valid at every block boundary. **R1c:** `pad_rf_rx` + B25 → lna → rxmix → bbfilter → ADC input: gain, I/Q, CM inside the ADC input range | W: A; R1: B | No dead path. A marginal result goes in the notes, not into a fix | report only |
| 2 | WRX-01: PDFIX=1 extracted bench at ss 3.50 V, ss 3.15 V, ff and 3.24 Gb/s | A | ss 3.50 V 2.4 Gb/s locks and tracks (slow-die trim rule); ss 3.15 V is information only | v5 erratum |
| 3 | MOD-05: every shipped block gets a sha-matched DRC + LVS + function record; re-run any block with a stale, failing or missing record | A wired/pad/wired-core; B rf/timing/LO | Shortlist empty | erratum per block |
| 4 | INT-39 + INT-37: SIGW NDR on `RF_TX/RX`, `LNA_*`, `REF_IN`, `LO_EXT`, `HSRX`, `TX_MAIN/POST`, `WIRE_CK`, `HOST_CLK`; `atb_pad` LVPWELL fixed in its generator keeping the v4 origin `[-10.26, -0.5]` | B | K2IR 0/482 and 0/497, K4 9/9 (`spi_mosi` ≥ −0.1 V), route_rc improved with 0 regressions, INT-37 0 bare diodes on both chips | v5 routing |
| 5 | TIM-40/TIM-38: `pt_pll_vreg2` r3 (separate VG loops for VOUT_TX and VOUT_CDR, frozen outline and pins); time-box T+10h | B | DRC/LVS clean, 64-deck TIM-40 set passes without the bring-up sequence | rf moves r1 → r2 (`fe47e51e`); wired keeps r2 + the bring-up sequence |
| 6 | WTX-12/WTX-08: `pt_term_buffer` output path (pass PMOS, M3–M5 output, multi-cut vias); time-box T+10h, starts after Items 1–3 | A | WTX-12 ss 3.15 V ≤ 16.5 mV, swing improves, phase margin holds | v5 cell |
| 7 | LO-14 `pt_lo_obs` repack at ss 3.15 V; LO-12 quantify band-bank MIM drift (fix only if it breaks a 17 ms packet) | B, if time | Records published | v5 |

## Cut

HL-06 (the slow-die `div2` rule covers it); RFR-01 LNA NF (degraded, not dead; board LNA rule); RFT-07; MOD-00 (needs silicon). LO-11 decap and TIM-13 only if first-light trips them. Before redesigning any block, quantify the problem first: R+C models are only partly trusted (MOD-21).

## Outcome (2026-12-09, `pt_rf-v6` / `pt_wired-v6`)

| Item | Result |
| --- | --- |
| 0 Flow guards | Done (`9684fe04`, `9f097df1`): `kl_stream` LEF guard, `errata.py` ledger check, K4 OpenRCX sanitizer, `evidence_audit.py`. |
| 1-W First light | Done: tt `0/2092`, ss 3.50 V RX + CDR `0/2092`; negative controls fail. Not covered: a transistor-level TX at ss 3.50 V. |
| 1-R First light | Done (`58498f66`, `scratch/v6/r1/REPORT.md`). No dead path. `pt_lo_txbuf r6` (`27049b2e`) removes the v5 self-oscillation. New erratum `RFR-19`: `pt_lna` internal metal R cuts LNA gain from 2.33 to 0.57 V/V; the board LNA (B25) is the fallback, and the 3 RF SENS rows are now `unverified` (`05cc6374`). `LO_QP` is weak for TX Q at ss: use an external LO ≥ 260 mVppd. |
| 2 WRX-01 | Narrowed: ss 3.50 V 2.4 Gb/s locks and tracks once the FLL hand-over is aimed slow. Stays an erratum, with that bring-up rule. |
| 3 MOD-05 | Mitigated on both chips: every shipped block has a sha-matched record, 0 dead blocks. |
| 4 INT-39 / INT-37 | rf: `SIGW_LNA` + `SIGW` shipped (`3f8dcfd9`), LNA tank back in saturation. Wired: dropped (`1201182d`) because it failed the route gate; default-width HS routing stays an erratum. INT-37 is closed on both chips (`7343c60f`). |
| 5 TIM-40 | Closed on both chips (`pt_pll_vreg2 r3`, 91/91 decks). TIM-38 stays risk-accepted. |
| 6 WTX-12 / WTX-08 | WTX-12 closed (ss 3.15 V 4.07 mV). WTX-08 swing +4 %, still an erratum. |
| 7 LO-14 / LO-12 | LO-14 closed (`pt_lo_obs` `7efef738`, 24/24 corners). LO-12 drift measured as benign. |
| Release | rf filled `a908d265` (built at `0301b114`); wired filled `b13ff463` (built at `1201182d`). Both: signoff 16/16 PASS, precheck 1.8.2 0 in every check, `verify_release` vs v5 READY with 0 regressions, checked independently by both coordinators. K-suite PASS on both (K2IR 0/497 and 0/482). |
