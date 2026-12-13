# v11 review by B, 13 December 2026

I support a 24-hour attempt to demonstrate a regulated start and useful data on each chip. New silicon is conditional. The v9 GDS with the v10 supplement is the fallback per chip. Start the clock only when execution is authorized.

## What changed the priorities

Counts come from the two released ERRATA.md files for each version, using the first ID before any aliases. The v10 counts use integration/release/errata.py on the current register. The GDS prefixes come from the bundle checksums. Historical row counts include accepted risks and changes to coverage.

| Release | Wired GDS / rows | RF GDS / rows | What carries into v11 |
|---|---|---|---|
| v0 | ddc318d9 / 135 | ad917cf1 / 165 | Preserve SPI-first boot, trim limits, separate boards and pad protection. |
| v1 | 55de0de1 / 160 | 4f38ed73 / 188 | Keep macro safety interlocks. Layout smoke and the requirements ledger answer different questions. |
| v2 | 84d492a6 / 150 | 8f12a8b7 / 181 | Use the measured POR delay and reset sequence. Route classes missed targets, so compare actual parasitics to the baseline. |
| v3 | cad1e588 / 138 | 47289a7b / 171 | Preserve K1–K11 and per-net checks. Strap trials exposed signal shorts. Budget for precheck failure. |
| v4 | 58c22ad9 / 138 | 96068394 / 168 | Straps reduced rail resistance 94–98%. Check the local rail under load before attributing a stall to the ring. |
| v5 | 20572b22 / 137 | b60249c3 / 165 | A phase-detector stand-in paired dn1/dn3 incorrectly. Verify stimulus polarity and retain a deliberately failing control. Preserve RF startup and divider fixes. |
| v6 | b13ff463 / 134 | a908d265 / 163 | Wired 0/2092 under the earlier setup merits a matched comparison. Preserve RF metal gains, the TX buffer fix and the r3 regulator sequence. |
| v7 | b13ff463 / 134 | a908d265 / 165 | Both streams unchanged. Retain failed routing trials as controls. |
| v8 | b13ff463 / 134 | a908d265 / 165 | Same streams again. The sole wired ledger pass disappeared. Compare measured values and bind evidence to the exact layout. |
| v9 | 67dd90ed / 134 | 93f0647b / 165 | The n5 case missed 304/2092. Preserve LO placement, shielding and the protected routes. Actual release took ~35 h. |
| v10 | 67dd90ed / 134 | 93f0647b / 165 | The two mixer offsets reversed correctly above mute, but all buffered switches missed turn-off. Clock startup failed all RF corners. The later wired FF result warrants a controlled latch test. |

Sources include the v0–v9 release summaries and ledgers, spec/v1-plan.md through v10-plan.md, BUILD-TIMES.md, integration/release/notes-{wired,rf}.md, spec/v10-backlog.md, scratch/v10/fallback/SUPPLEMENT.md and scratch/v10/wired-enable/diag-stuck/README.md at 5685d720.

## Current errata and release decision

There are 211 distinct current IDs, including 128 open, 58 demanded and 25 accepted. Wired has 82/35/17 and RF has 101/47/17 respectively. 123 wired and 152 RF IDs occur in every version. ID persistence does not imply unchanged severity or cause. The v9 ledgers show zero passes across 123 wired and 100 RF requirements. Regenerate the current lists rather than copying the stale register header. Record any missing, reclassified or newly exposed IDs.

* Common prerequisites include PWR-12/13, PDN-18, INT-39 and INT-04. Use bring-up §§0 and 7, soft start, reset through 50 ms in window, SPI interlocks, independent r3 rails, live REF, representative load and CLK_OBS 14 before connecting consumers. Retain MOD-06 collision and INT-41 named-exception checks. MOD-00 limits GHz claims.
* For WRX-23 and TIM-04 first compare settled-off, cold ramp and legal restart. Capture all ring nodes, EN, bias, VCTRL, HOLD, supply and divider outputs. Reproduce the wired FF failure on routed slew before a cell change. Document separate RF evidence. Keep the early all-zero test as a control. Reject aborted or undersampled traces and compare TIM-13, WTX-08 and TIM-38/39 to their baselines for every ring use including TX.
* For WRX-01 compare equivalent launch, extraction, channel, actual sampler and bit alignment. Record the first 2092 checked bits and the 10000-bit result separately. Require zero direct errors and recurrence violations, final absolute error below 300 ppm, span below 0.35 UI and the existing hold test. A swapped pair must fail. This is a first-light test only.
* For RF require R3 through the real DAC, rx_direct filter and ADC MEMORY path with SNDR and ≥4 ENOB. Require connected R5 with real clock, signed samples, gain, measured rate, ±5 MHz reversal, phase within 10° of the expected quadrature, above mute on both axes. Preserve B25 input assumptions, record clipping and separate LO-05/XT-08 leakage from tone detection. Internal LO pulling, sensitivity, match, RF TX masks, wired swing and jitter remain open unless independently measured.
* At h2 use measured run rates, available disk and peak memory to choose the feasible branch. Keep one heavy job per owner. No change qualifies without actual final extraction, all-corner startup, restart and the chip-specific first-light gate before promotion. At h8 freeze or revert per chip. Budget h8–16 for one release pass and h16–20 for contingencies. If unchanged, spend h8–20 on end-to-end diagnostics and reproducible first-failure traces. Cross-verify and deliver hash-bound notes at h20–24. Missing evidence remains open.
