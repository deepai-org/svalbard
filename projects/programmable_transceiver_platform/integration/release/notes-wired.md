## Summary for bring-up (pt_wired)

**Operating rules** (spec/bring-up.md, tools/bringup/sequence.py):
- Boot over SPI first. Keep the host word clock at 120 MHz or less until the die is trimmed (DIG-08/09).
- Slow dies run at the 3.50 V trim and are capped at 2.4 Gb/s line rate (user rule: slow dies may be derated).
- Use the separate, keyed pt_wired test board. Never cross-mate it with pt_rf (BP-5a).
- Fit the test-board USB OVP switch and the TMDS power-off isolation switch (PP-03, B46/B9).

**Biggest known deficiencies in this revision.** The status of each is in the table below.
- Serializer jitter against the macro supply ripple is over the 0.15 UI limit on slow dies, and at tt with the pessimistic network (PDN-15).
- The CDR closed loop is unproven (WRX-01), and the CTLE collapses with its real load (WRX-20).
- The ring-PLL reference spur comes from coupling (TIM-39), and the pll_vreg2 jitter share is open (TIM-38).
- Some high-current block pins are still on single router hooks: the plate-code fix is in a later revision.
