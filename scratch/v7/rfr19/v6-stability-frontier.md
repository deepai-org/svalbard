# Gain with v6 common-mode stability floors

Starting with the released v6 LNA full-mesh macro, vary each of 34 gate and RF input resistance segments independently from its extracted value down to 3% of that value. Capacitances and operating conditions remain fixed. Five SLSQP starts maximize typical 2.45 GHz tank gain subject to fast-corner real common-mode impedance at the v6 RX and duplex minimum frequencies. Those minima occur at 1 GHz and 565.44 MHz, respectively. This is a local search over these resistance changes.

| Quantity | Released | Best sampled |
| --- | ---: | ---: |
| Tank gain (V/V) | 0.571977899 | 0.572001835 |
| RX real impedance at 1 GHz (Ω) | 12.03359466 | 12.03359466 |
| Duplex real impedance at 565.44 MHz (Ω) | 10.81550095 | 10.81562982 |

Direct ngspice gain was 0.5720018 V/V. Across 921 frequencies from 5 MHz to 1 GHz in each of two mixer states, the RX minima remained 12.0335947 and 12.0335777 Ω to the reported precision. Duplex minima rose by 0.0001289 Ω in each state. The largest pointwise RX reduction was 0.0000003 Ω. The 0.0042% gain increase leaves the result below the proposed 0.9 V/V partial target. Retain the released RF geometry and B5 fallback.
