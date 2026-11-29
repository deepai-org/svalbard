## Summary for bring-up (pt_rf)

**Operating rules** (spec/bring-up.md, tools/bringup/sequence.py):
- Boot over SPI first. Keep the host word clock at 125 MHz or less until the die is trimmed (DIG-08/09).
- Slow dies run at the 3.50 V supply trim. The derated RF modes are TX playback with D2H off, or RX at div4 with 25 MS/s or less (PDN-02, user rule: slow dies may be derated).
- The LO reference plan is N_reg = 21 (f_ref about 57–59 MHz), or even N_reg if lo_mmd is the r6b cell (LO-11, LO-17).
- Hold rfdriver warm for at least 2 µs before TX (RFT-07). The macro enforces it with the mute guard.
- Use the separate, keyed pt_rf test board. Never cross-mate it with pt_wired (BP-4a).

**Biggest known deficiencies in this revision.** The status of each is in the table below.
- The LO and RF paths have thin margin against the macro's 156 MHz supply ripple (PDN-02, LO-11). The LO spur meets −60 dBc only with the VDD_LO decap.
- On slow dies rfdriver output power is about 2.3 dB under 0 dBm (RFT-07, accepted).
- The lo_txbuf R+C failure (LO-16) and the lo_mmd slow-corner race (LO-17) are fixed only in the revision noted in their rows.
- The ring-PLL reference spur comes from coupling (TIM-39), and the pll_vreg2 jitter share is open (TIM-38).
