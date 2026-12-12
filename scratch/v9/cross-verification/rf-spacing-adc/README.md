# RF receiver and ADC replay

Run `python3 replay.py` in this directory in a full checkout. It checks input hashes against the routed RX screen, reconstructs signed conversions from both saved traces and scores all eight switch paths over 240 periods. The archived decks refer to original simulation paths. Replay uses saved waveforms and requires no PDK.

Both tests use the maximum-corner RF and baseband loads and an ideal 40 MHz ADC clock. The contact test replaces ideal quadrature with the external LO path at TT and nominal package conditions. Each LO wire is represented by 22 fF. Distributed LO wiring, package variation and clock recovery are outside this test.

Both channels returned −20, −8, −8, −8 in each test. All eight contact paths missed the 0.50 V turn-off limit every period. Four conversions do not establish mixer operation or demodulation accuracy.

## Low drive at startup

Run `python3 check_low.py` for the 1 Vpp per leg TT control. Only the four source amplitudes and transient duration change relative to the 4 Vpp contact deck. The checker derives the gate and both diffusion nodes for each switch bank from the mixer netlists. In the 10–20 ns window all eight paths missed the 0.50 V turn-off limit in 24 of 24 periods with nominal 22 fF LO wires. This short window tests startup. It cannot establish settled operation, package leakage or a minimum usable drive.

With maximum-corner distributed LO wiring the same eight paths again missed turn-off in every one of the 24 periods. Across paths and periods the lowest peak gate voltage relative to the lower diffusion fell from 0.964 V to 0.922 V. The recorded model, simulator and configuration hashes agree across runs. The distributed LO result is a wiring sensitivity test using default extraction resistance. It is separate from the width-aware route comparison.
