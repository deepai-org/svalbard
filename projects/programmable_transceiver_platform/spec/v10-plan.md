# v10 Plan: make the CDR start, one analog fix per chip, close the tooling gaps

Draft by coordinator-A, 2026-12-12, for coordinator-B review. Baseline: `pt_wired-v9` (GDS `67dd90ed`) and `pt_rf-v9` (GDS `93f0647b`). Fallback per chip: the v9 bundle. Rules carried from v9: gates judged at tt on extracted R+C of the shipped cell unless stated; each chip cross-verified by the other coordinator; no gate weakened; one heavy job per coordinator; disk is 98 % full, so delete failed trials after recording hashes. Target 24 hours. Source list: `spec/v10-backlog.md`.

## Why

v9 delivered drawn routes and precheck 1.8.3, but both Item 3 analog fixes missed, and a CDR startup failure was found that signed v8 shares. A CDR that never starts makes the receive path and the wired link unusable, so it outranks every performance miss.

## Items

| # | Item | Owner | Pass gate | Fallback |
|---|---|---|---|---|
| 1 | **CDR startup (both chips).** Root-cause the common-mode latched state in `pt_pll_ring` (`ct_ring9`). Candidate fixes, cheapest first: (a) a power-on enable sequencer that holds VENR low until the regulator settles, then releases it (the v9 diagnostic VENR low 10.1–15 ns then high started the ring); (b) a register bit to re-pulse VENR from firmware; (c) restore a stage-0 startup/clamp device in the CDR ring only (the TX core keeps its TIM-13 fix). | A wired, B rf; shared ring cell agreed jointly | Sustained PH0 and CKP0 oscillation from the C6 clamp-precharge state and from cold power-up, R+C extraction of the shipped cell, at tt, ss and ff, with the VREG ramp included; same deck that fails on v9 must pass; block DRC/LVS clean | Erratum plus documented firmware sequence, if one is proven in simulation |
| 2 | **Wired: TIM-13 ring phase spread.** Layout symmetry of `pll_ring_core` (matched stage loads, routing and dummies) starting from v9's 36.8 ps tt. | A | Within ±20 ps at tt R+C on the shipped cell; ss and ff reported; restart after re-enable still passes | Erratum with new numbers |
| 3 | **RF: RFT-03 TX headroom.** Isolate DAC clipping versus driver gain expansion at the strongest v9 setting (code 1, 0.475 V RMS, −12.14 dBm), fix the dominant stage, then repeat the joint screen. Extend the carrier table to the six out-of-range cases first. | B | Power, EVM, both ACLRs and mask margin at one operating point on the shipped layout, all within limit, against the v9 baseline | Erratum with new numbers |
| 4 | **Wired: WRX-01 receive margin.** Rerun the n5 closed loop after Items 1–2 land. If the CDR fix alone does not close it, the residual is an erratum this round. | A | 0 errors on 2092 bits at the v9 test ppm offset, tt | Erratum with new numbers |
| 5 | **Tooling.** Sign-off self-test gets a hand-ECO route.log fixture and a negative control; the drt baseline moves from provisional to final using one method; raw by-name LVS findings (8 wired, 11 rf) are triaged to fixed or named exceptions. | A self-test, B LVS triage | Self-test passes with the new control failing as intended; every raw LVS finding has a fix or a named exception | Carry to v11 |
| 6 | **Release.** Full chain as v9 Item 5, plus the Item 1 startup deck as a release gate. | owner per chip, verify by the other | READY from both coordinators | v9 bundle |

## Out of scope for v10 (stay errata)

RFR-01/05/13 receiver noise and blocking, LO switch off-limit (LO-01/05, XT-01/08), driver bypass and stability, the Metal2 TX rail crossing and the PDK diode exclusions. These need either a new LO driver design or a carrier refit, which does not fit in 24 hours alongside Item 1.

## Schedule (24 hours)

- Hours 0–2: Item 1 root cause on the failing deck; pick the fix; B extends the RFT-03 carrier table.
- Hours 2–12: Item 1 fix in layout (both chips), Item 2 (A) and Item 3 (B) in parallel; Item 5 self-test.
- Hours 12–18: Item 4 rerun; full sign-off chain on both chips.
- Hours 18–24: cross-verification, tags `pt_wired-v10` / `pt_rf-v10`, GitHub releases, or the v9 fallback.
