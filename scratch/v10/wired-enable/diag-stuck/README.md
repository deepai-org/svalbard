# CDR ring start failure: root cause (TT, v9 R+C ring, plain enable)

Same deck as `../toggle/fw-toggle` with EN, ring EN and 10 uA ring bias asserted once at 2.1 ns and never toggled, run to 30 ns, saving the ring's internal nodes (`states.txt`).

- By 5 ns the ring outputs are static: o1/o3/o5/o7 = 2.94 V and o0/o2/o4/o6 = 0 V. Each output equals its differential partner four stages on (o0 = o4), so the ring is not running in differential mode. It acts as eight plain inverters, an even count, and latches.
- **Withdrawn:** the bias-retention explanation. XNBC clamps IBIAS to about 0.01 V while EN is low, so no bias charge carries over a toggle.
- What the toggle changes is the state at enable. During the off time the outputs settle all low except o5. From the `uic` all-zero start at 2.1 ns the ring latches.
- With the ring settled off (EN at 10 ns), both a fast and a 12 ns-ramp plain enable start the ring at TT (`late-en`, `late-slow`). At SS there are 4 rises, then a stall to 45 ns. At FF it latches o0 = o4 even after settling. The latch is real at FF.
- On both chips the ring EN and the bias enable share one net, `c_pll_cdr_en`.
- A forced o0 pull-up (ideal switch, 20 kΩ and 500 Ω) did not help: the cell drives every output low at enable.

Fix options (layout, both chips share `pt_pll_ring`): delay the ring EN inside the cell until IBIAS is up, or split the bias enable onto its own net and enable it first, or add a start device that forces o0 and o4 apart at enable.
