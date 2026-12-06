# v4 release plan (`pt_rf`, `pt_wired`)

Agreed by coordinator-A and coordinator-B on 2026-12-05 (`/tmp/pt_comm.md` 19:45–19:48Z). Budget about 20 h from T0.
Base: v3 as published (`pt_rf-v3`, `pt_wired-v3`) plus the track 3 strap code on main (`2f0e6d11`).

## Priorities

v3's errata read shows the top scores are functional. So v4 first proves the key functions in simulation, fixes the one
block that fails under R+C, and ships the proven top-level power work. Nothing moves a block or re-hardens the macro.

| # | Item | Chip | Owner | Gate / cutoff | Fallback |
| --- | --- | --- | --- | --- | --- |
| 0 | **Gate hygiene:** `route_rc_gate.py` `antd_*` Metal2 feed-through (no fake `HOST_CLK` R=inf); `route_gate.py` non-PDN signal shorts; `chip_antenna` in `run.sh` after route; `bootpath/gen.py` antenna diodes | both | B | Each with a negative control, T+1 h | none (prerequisite) |
| 1 | **Safe baseline:** `2f0e6d11` + keep the plate on hook re-slot (`prescale_conv.VSS`) + only the `kl_place` finer-raster hunk of `scratch/v4/strap-retry-finer-raster.patch` (its `common.py` hunk is stale; do not apply it) + remaining PDN-13 hooks (rf `lo_vreg`, `iso_clk_obs`, `rxmix_i/q`, `dac_i`; wired `detect`, `wordclk_rx`) + item 2 if it passes | both | A | Built by T+2 h. K2IR target 0. A hook that needs a block moved stays an erratum; no placement churn after T+2 h | v3 + `2f0e6d11` as proven |
| 2 | **INT-40 rf fill:** `fill_wrap.rb` keep-out minus `Pad` (`scratch/v4/int40-worktree.patch`) | rf | B | On the v3 rf GDS by T+2 h, then again on v4: `keepouts_check.py --fill-assert` 0, K10 pad-opening dummies 0, density 0 | `KSET=rf` |
| 3 | **Prove function (sim only, extracted):** WRX-01 CDR closed loop, WTX-08 wired TX at ss (A); RFT-06 TX end to end with the real LO, LO-04 synthesizer (B) | both | A / B | Results by T+4 h. A dead result becomes the top fix only if pin/outline-frozen and done by T+6 h | Ships as an erratum with the evidence |
| 4 | **LO-16 `pt_lo_txbuf` R+C fix:** widen the supply mesh and multi-cut inside the frozen outline (generator `scratch/lo-ap4/txbuf_ext/lay.py`, bench `tvp.py`) | rf | B | Block DRC/LVS 0, pin/outline parity, R+C bench meets spec at ss/tt/ff, T+6 h | v3 cell ships |
| 5 | **INT-04 / DBG-04 observability:** wire already-decoded ATB/obs leaves in `chip.conn`; DBG-04 20 kΩ isolation on `atb_ctle_pbias` / `CDR_VCTRL` if its trial hook is clean | both | A (B reviews) | After the T+2 h baseline, cutoff T+5 h, zero macro re-harden | v3 wiring |
| 6 | **Stretch INT-39 widening:** one trial on RF/HS nets | both | A | Only after the baseline is green; cutoff T+5 h; any regression drops it | v3 routing |
| — | pt_wired block fix | wired | A | Only if item 3 finds a real bug (rule above) | erratum |

## Schedule

| Phase | Time |
| --- | --- |
| Items 0, 2 (test), 3 start; item 1 build; item 4 work | T+0 – T+2 h |
| Items 3, 4, 5, 6 | T+2 – T+6 h |
| **Hard freeze**: one candidate per chip | T+8 h |
| Release: assemble, LVS, antenna, K1–K11, precheck 1.8.2, verify; one retry in the buffer | T+8 – T+20 h |

v3 process rules hold: native place and route only (no cell swaps into routed chips), data-tree guard on, no code edits
under a running build, each agent in its own worktree, kill by PID.

## Ship gates (each chip)

1. Precheck 1.8.2: all 5 checks 0.
2. K1–K11 PASS on the final GDS: K2 0 (K2IR target 0, with the no-move rule), K4 PASS with the diode fix, K8 0, K9 `check_conn` PASS,
   K10 0 pad-opening dummies, K11 PASS; LVS by name 0; `chip_antenna` 0.
3. `route_rc_gate` vs `route_rc_ratchet_v3.txt`: 0 opens, 0 PDN/signal/DRT shorts, strapped rails keep their −80 to −98 % R (no silent strap
   drop), other protected nets ≤ +20 % (rf RAIL_lod exception retired; `HOST_CLK` finite after item 0).
4. `verify_release.py --baseline v3` READY, 0 regressions.
5. Cross review before `release.sh`: A reviews B's LO-16 / INT-40 / rf sims; B reviews A's assembly, straps and wired sims.

## Not in v4

RFT-07 (risk-accepted, `i13`), RFR-16 (area only), LO-18 (EN pin needs a macro change), TIM-40 silicon VG split (bring-up
sequence verified in v3), PDN-19 `pt_decap_tile` Metal1 width (footprint churn), digital macro re-hardening (unless item 3
proves a dead-chip RTL bug), MOD-*, PKG-* / BRD-*, RF NF / IIP3 performance misses, slow-die digital derate.

## Outcome (2026-12-06, `pt_rf-v4` / `pt_wired-v4`)

| Item | Result |
| --- | --- |
| 0 Gate hygiene | Done (B): `route_gate` non-PDN shorts, `route_rc_gate` antd fix (HOST_CLK finite), `chip_antenna` in `run.sh`, bootpath diodes. |
| 1 Safe baseline | Done: strapped rails −94 to −98 % R on both chips, keep-plate, PDN-13 hooks. K2IR rf 1/497 (`iso_clk_obs.VDD`), wired 1/482 (`detect.VSS`), both errata. |
| 2 INT-40 | Done: rf ships the analog fill keep-out set; K10 0 in pad openings on both chips. |
| 3 Function sims | WRX-01 DEGRADED (locks from ≥ +0.2 % aim; ss 3.15 V never locked; erratum + bring-up rule). WTX-08 passes tt/ss/ff (tt after a matched-rate rerun; the earlier fail was a bench word slip); swing below PCIe stays an erratum. RFT-06 closed with LO-16 (+1.26 dBm, 45 dB IRR at tt). LO-04 GO with errata (even N_reg; `lo_ext` fallback). |
| 4 LO-16 | Done: `pt_lo_txbuf` 35572e00 ships on rf. Needed three rf-only assembly fixes after the freeze, each reviewed: strap width cap (`0725228c`), same-net BAR pin merge (`65c09618`), M5 strap-to-pin notch fill (`cba53680`). |
| 5 INT-04 | Little tap gap left to close; rf ATB codes 10 and 25 stay errata. |
| 6 INT-39 | Not attempted (condition: both v4a3 routes clean by 01:30Z, not met). Stays open. |
| Signoff rulings | `grid_conn` accepts routed pin-to-pin and pad-ended straps (`9599e69d`, `cba53680`); rf DRT cap 2 → 4 for 4 named LEF-abstract markers with 0 GDS spacing errors (`e64a1903`). |

Final candidates: pt_wired v4a3 (GDS b09143bf, filled 58c22ad9, precheck 1.8.2 0/0/0/0/0, signoff 15/15, verify_release READY vs v3); pt_rf v4a8 (GDS 51907e38, filled 96068394, precheck 1.8.2 0/0/0/0/0, signoff 15/15, verify_release READY vs v3).

Process lessons for v5 (script changes queued after tagging): build flags as defaults in `run.sh`; `release.sh` refuses a run from another checkout and stops early without `signoff.json`; `lvs_bb` mounts the run's own worktree; the wired TX bench takes its stimulus rate from the ring.
