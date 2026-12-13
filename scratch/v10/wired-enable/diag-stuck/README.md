# CDR ring start failure: root cause (TT, v9 R+C ring, plain enable)

Same deck as `../toggle/fw-toggle` with EN, ring EN and 10 uA ring bias asserted once at 2.1 ns and never toggled, run to 30 ns, saving the ring's internal nodes (`states.txt`).

- By 5 ns the ring outputs are static: o1/o3/o5/o7 = 2.94 V and o0/o2/o4/o6 = 0 V. Each output equals its differential partner four stages on (o0 = o4), so the ring is not running in differential mode. It acts as eight plain inverters, an even count, and latches.
- The ring bias node is still charging when the latch forms: 0.05 V at 5 ns, 0.25 V at 10 ns, 0.86 V at 30 ns.
- In the firmware toggle the bias node keeps its charge during the off time, so on re-enable the stages come up biased and the ring oscillates. That is why the 10 ns and 1 us toggles start and a plain enable does not.
- On both chips the ring enable and its bias enable share one net, `c_pll_cdr_en` (`pt_ctl_decode.sv:264`, `chip.conn` EN_pll_ring_rx and pll_cdr.EN), so firmware cannot order them except by the toggle.

Fix options (layout, both chips share `pt_pll_ring`): delay the ring EN inside the cell until IBIAS is up, or split the bias enable onto its own net and enable it first, or add a start device that forces o0 and o4 apart at enable.
