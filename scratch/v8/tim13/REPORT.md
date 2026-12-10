# v8 Item 8 (wired): TIM-13 ring phase spacing at tt

Shipped `pt_pll_ring_core` (GDS sha256 `ff4eaad6…`, R+C extraction `analog/timing/generated/pll_ring_core.rc.spice`), open loop, tt / 27 °C, ring supply 2.95 V, VCTRL 1.0551 V: the operating point of the v5/v6 first-light TX run `A_tt25_c255_l2`. 60 fF per phase. Bench: `tb.sp`, 45 ns, measured after 10 ns.

| Quantity | Result |
|---|---|
| Frequency | 293.9 MHz (8 phases → 2.35 Gb/s, matching the first-light 2.36 Gb/s stimulus) |
| Ideal spacing | 425.3 ps |
| Measured spacings (sorted phases) | 489.9, 379.8, 425.4, 444.6, 440.6, 393.9, 409.2, 418.8 ps |
| Worst deviation | **64.6 ps (0.15 UI)**, against the accepted ±20 ps |
| PH0 duty | 0.451 |

The spacing error is not only a slow-corner problem: at tt it is about 3× the accepted limit. Even so, the tt first-light chain (TX on this ring → 10 cm FR4 → RX + CDR) runs 0/2092 errors (`scratch/v6/firstlight-wired/REPORT.md`), so the TX path tolerates this spread at 2.35 Gb/s. TIM-13 stays open; WTX-08 work has to size the TX trim for about ±65 ps at tt.
