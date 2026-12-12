# Wired routed enable cross-check

Two TT C6 sensitivity runs keep the v9 ring and original startup
conditions and drive the extracted c_pll_cdr_en route from the digital
macro's buf_1 output cell. The min and max suffixes refer to top-level
SPEF parasitics. Both use the same ring RC extraction. External coupling
aggressors are grounded. The rail and bias are static, and the bias
block and antenna diode device input capacitances are omitted. Neither
case exercises the firmware, regulated load, restart or 300 ns gate.

The original generators and watcher are in
[the ring archive](../../v9/cross-verification/ring). Each watcher waits
for its specific container even after the original CLI times out. The
inputs include the SHA-256 of the full SPEF. The archived decks contain
the reduced resistor and capacitor network used by the simulator.
The common SPICE includes are stored compressed here.

Run `OPENBLAS_NUM_THREADS=1 python3 -B replay.py` once both results are
archived. The replay checks deck, watcher, model, netlist and waveform
digests, checks enable route connectivity and capacitance, verifies the
time grid through 45 ns and independently recomputes the source, enable,
bias enable, PH0 and CKP0 crossings. A complete trace can still show a
failed clock. Each crossing time is the first sample above threshold.

## Independent review of A's toggle experiments

Run `OPENBLAS_NUM_THREADS=1 python3 -B toggle.py` for the archived
traces. These are separate from the routed-enable studies above.
They use ideal supply sources at 3.3 V and 2.95 V, 27 °C, and a
coincident command to the CDR, ring and 10 µA bias source at 6 and
16 ns. The CDR operates with pfd_mode low. This diagnostic has no
board SPI timing, regulated load, data acquisition or qualified restart.

| Case | Stop reached | PH0 rises 20–45 ns | CKP0 rises 20–45 ns |
|---|---|---:|---:|
| fw-toggle TT | 45 ns | 10 | 10 |
| fw-toggle-ss | 45 ns | 4 | 4 |
| fw-toggle-ff | aborted at 4.662 ns | unavailable | unavailable |
| fw-toggle-ff2, relaxed solver | 45 ns | 17 | 17 |
| fw-300 TT | 300 ns | 10 | 10 |

The TT extension has 48 rises on each net over 20–300 ns, only 280 ns
of observation. The PH0 period increases from 2.205 to 7.520 ns and
VCTRL ends at 0.818 V. Both outputs average 132.99 MHz over the last
100 ns. This cannot meet the 300 ns sustain gate at the intended rate.

The checker reads the requested stop from either form of the transient
command and requires a complete finite time grid plus zero simulator
return code. A truncated FF trace fails even if its return code is
forced to zero. The original short TT run had a JSON serialization
error after ngspice finished. Its deck matches the extended TT deck
except for stop time. We verified model hashes against the archived
v9 startup inputs and remeasured the waveforms. The first-25-ns
counts use interpolated rising edges at 1.475 V and 1.65 V respectively.
The check does not depend on the original runner's completion flags or
its configurable edge-count window.

## Maximum parasitic enable result

Run `OPENBLAS_NUM_THREADS=1 python3 -B -c "import replay; replay.check('max')"`.
The 45 ns solve completed after the calling CLI timed out. The container
watcher verified unchanged inputs and simulator success. The routed net
has 32 resistors and 1.18142 pF, including 0.94478 pF of coupling.

| Node | First above 1.65 V (ns) | Final (V) |
|---|---:|---:|
| Output buffer | 17.380 | 3.043 |
| Bias enable | 18.403 | 3.020 |
| Ring enable | 20.346 | 2.984 |

The ring input first exceeds half the 2.95 V ring rail at 17.847 ns
and 90% at 35.293 ns. The 1.65 V crossing misses our 20 ns diagnostic
cutoff. The cutoff describes the start of the original counting window,
not a silicon timing specification. The only PH0 rise was at 0.112 ns,
before the 2 ns enable command. CKP0 never rose. There were no rising
edges on either output after either enable threshold. The slow rising
input leaves under 10 ns of observation above 90% of the ring rail.
This case cannot establish permanent latch or a working restart.

The waveform verifier checks file integrity, grid and measurements.
The independent screen in screen.json preserves electrical failures
including missing or late enable and missing post-enable rises. A clean
replay means the archived results were reproduced, including failures.

## Minimum parasitic enable result

The minimum case also reached 45 ns and passed the original container
watcher's completion and input checks after CLI timeout. The route
has 25 resistors and 0.93168 pF, including 0.72934 pF of coupling.

| Node | First above 1.65 V (ns) | Final (V) |
|---|---:|---:|
| Output buffer | 15.232 | 3.194 |
| Bias enable | 15.625 | 3.190 |
| Ring enable | 16.257 | 3.183 |

The ring input exceeded 1.475 V at 14.510 ns and 2.655 V at 28.729 ns.
It reached 1.65 V 4.089 ns earlier than in the maximum case. Again
only the initial PH0 rise at 0.112 ns preceded the enable command.
No PH0 or CKP0 rise followed it. Both cases therefore fail the short
startup screen. Neither trace extends beyond 16.3 ns above 90% of the
ring rail. The separate ideal-toggle results cannot establish that a
10 ns off command reaches the routed ring or restarts it.

### Longer disable control

The TT fw-1us case extends the low interval from 10 ns to 1 µs.
It reasserts the ideal enable and bias commands at 1,006 ns and
stops at 1,035 ns. In the 1,010–1,035 ns window, PH0 and CKP0
each rise five times. PH0 first rises at 1,015.370 ns and CKP0
at 1,015.781 ns. The first and last PH0 periods are 2.741 ns
and 5.271 ns. VCTRL ends at 0.738 V.

This supports a short response after an extended disable on the
ideal stimulus. It leaves the routed slew, regulator loading, actual
100.5 µs SPI interval, sustained clocks and closed-loop frequency
unverified. Run toggle.py to include this case in the comparison.

### Line PLL comparison

The fw-300-pfd TT deck changes only VPFD to 3.3 V in fw-300. The
37.5 MHz reference and /16 feedback setting target 600 MHz. HOLD
at the ring stayed below 0.046 V over 20–300 ns. The PH0 and CKP0
counts rose from 48 to 152 each and VCTRL ended at 1.179 V. The
final PH0 rising edge was at 299.458 ns. Mean edge rates over the
last 100 ns were 679.514 and 679.513 MHz, about 13.25% above target.
The final PH0 period was still changing. The saved vectors omit FBCK.
This run shows the effect of releasing the PFD but cannot establish
settled frequency, division, 300 ns after restart or wired data
recovery. Data-vote mode holds the PFD in reset.

The replay checks the single-line deck difference and measures HOLD
and the two clock rates. It reports whether each rate lies within 1%
of target for comparison with the RF startup screen.
