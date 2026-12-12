# v10 backlog (carried from v9)

v9 shipped with errata under the v9-plan fallbacks (user ruling 2026-12-12: submit with errata, push open work to v10). Tags `pt_wired-v9` (GDS `67dd90ed`) and `pt_rf-v9` (GDS `93f0647b`).

- **TIM-13 (wired):** ring phase spread 36.8 ps tt (ff 15.1, ss 91.5) vs ±20 ps; v9-plan Item 3 gate missed.
- **CDR startup (both):** extracted R+C `pt_pll_ring` does not start from the C6 clamp-precharge state; signed v8 ring fails the same test. A VENR low/high re-enable starts it; no firmware path yet.
- **RFT-03 (rf):** 0/330 cases pass the joint power, EVM, ACLR, mask and carrier-table screen; v9-plan Item 3 gate missed.
- **WRX-01 (wired):** n5 closed loop misses 304/2092 at +1320 ppm.
- **rf LO mixer turn-off, RFR-01 RX noise:** open.
- **Raw by-name LVS:** 8 wired / 11 rf findings (release LVS gate passes).
- **Ledger (Item 4):** rows without shipped-geometry evidence remain errata.
- **Signoff self-test:** add a hand-ECO route.log fixture and negative control; drt baseline is provisional (`ad4d3ed1`).

## RF follow-up from the released layout

- **TX headroom and distortion (RFT-03).** Of 66 settings, 17 passed all non-power checks on five payloads. The strongest worst-case output was −12.14 dBm at code 1 and 0.475 V RMS, 2.14 dB short with only 0.61 dB mask margin. Extend the carrier table to cover the six out-of-range cases. Isolate DAC clipping and driver gain expansion before repeating the joint screen at one setting. The matched-output linear mixer and driver control still missed the −27 dB EVM limit.
- **Driver bypass and stability.** Recheck nominal-gain bypass at 0.3 V differential drive (−42.11 dBm in the chain against a target above −40 dBm). Verify the high-gain workaround and the carrier match separately. The open-load 22 nH kick decayed 7.8× against 10×. Include the full extracted driver and its package load.
- **LO-01, LO-05, XT-01 and XT-08.** Preserve the v9 clearances and six shield grounds. With passive external LO (mode 1) at 2.4 GHz and 4 Vpp per leg, all eight RX paths missed the 0.50 V off limit on 240/240 periods at both width-corrected corners. Measure switch drive, leakage and quadrature together under realistic source impedances. Check internal QVCO pulling with substrate and package coupling.
- **RF direct ADC control.** With an ideal 40 MS/s clock the extracted pair recovered the 5 MHz tone on both channels. Reversing the injection changed Q relative to I from −89.994° to +90.000°. Muting removed the 5 MHz component but left alternating −16 and −14 codes. Check offset and bank mismatch in loopback. R3 ENOB, the real clock and R5 remain open. See [signed samples and replay](../../../scratch/v10/rf-signal/README.md#direct-adc-results).
- **RF receiver bench correction.** The v9 receiver decks tied the four filter injection nodes to 1.65 V, clamping the stage-1 differential input. With the extracted disabled tap, removing those sources restored 5 MHz small-signal gain from −83.24 to −0.10 dB on each channel. The four ADC codes cannot locate a silicon fault. Retest tones through the corrected path, including external CML (mode 3) with EXT, INT and CMLSEL high. See the [six controls and SPI replay](../../../scratch/v10/rf-signal/README.md).
- **Receiver noise and blocking (RFR-01, RFR-05, RFR-13).** Refit the actual carrier match before repeating channel noise and linearity tests. The ideal-LO blocker test showed +2.17 dB wanted gain change at 167 ns and +0.010 dB at 250 ns. Sweep gain states, blocker level and ADC residual offset with the connected LO. The four sampled levels did not locate the 1 dB compression point.
- **Physical exceptions.** Preserve isolation when revisiting the 64.84 µm Metal2 TX rail crossing. Check the new PDK exclusion list before regenerating bias macros. Both chips contain 49 inherited diode_2 instances with identical placement and geometry to v8.

Use the full [RF errata](../../../scratch/v9/cross-verification/release-pair/rf/ERRATA.md) and [wired errata](../../../scratch/v9/cross-verification/release-pair/wired/ERRATA.md) for the remaining register rows.
