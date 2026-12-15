# RF acquisition and VCTRL floor evaluation

## Baseline

The [board-rate SPARSE traces](../../v10/rf-startup/README.md) have
late PH0 startup. The maximum interval below includes the tail through
320 ns after the last rise. It excludes the delay until the first rise.
The first 20 ns include switching glitches on LOCK. Its highest voltage
after the enable command was under 46 mV in all three runs.

| Corner | First PH0 (ns) | Rises | Longest interval after start (ns) | Mean MHz | Lowest VCTRL after first rise (V) |
|---|---:|---:|---:|---:|---:|
| TT | 257.29 | 26 | 3.606 | 406.06 | 0.924 |
| SS | 285.48 | 14 | 3.942 | 381.34 | 1.076 |
| FF | 229.18 | 41 | 3.589 | 444.67 | 0.776 |

There is no observed >5 ns pause after startup over these short bursts.
They leave just 34.5–90.8 ns of post-start observation, have 21–27
steps above 4.1 ps and fail the 640 MHz and division screens. The
wired acquisition pause and RF initial bias delay need separate checks.

## Candidate A

An NMOS follower (2 µm / 1 µm) uses a 45 kΩ upper and 60 kΩ lower
gate divider between the regulated rail and ground. The DC comparison
uses the same FF/TT/SS model sections and temperatures as the RF board
decks (22/27/32 °C). “Wired” below designates the 2.95 V rail. The
wired transient deck uses 27 °C at all corners. The low/high RF rails
come from the recorded 20–320 ns window. The separate 3.3 V point is
a sensitivity check.

| Corner | Reset VCTRL at 2.95 V (V) | Reset load (µA) | Source at VCTRL 0.7 V (µA) | Low RF rail (V) | Source at VCTRL 0.7 V on low rail (µA) |
|---|---:|---:|---:|---:|---:|
| TT | 0.132 | 79.71 | 1.758 | 2.661 | 0.074 |
| SS | 0.112 | 60.16 | 0.230 | 2.773 | 0.022 |
| FF | 0.153 | 103.56 | 6.772 | 2.707 | 1.321 |

Reset load is the drain current with X225 asserted on ATB_VCTRL
and X54 asserted behind X133. The two reset gates are tied to the
rail for this calculation. Add 28.10 µA of divider current at 2.95 V.
The separate VCTRL sweep forces voltage and omits both reset devices.
These tests omit the remaining loop, regulator feedback, routing and
other loads. They do not predict a minimum oscillating frequency or
establish a safe reset state.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B gaps.py
python3 -B load.py
```

## Candidate B

Two diode-connected NMOS devices (each 2 µm / 1 µm) in series set the
gate voltage of a 4 µm / 1 µm follower. At the minimum recorded RF rail,
the 1 µA output point tracks the corner in the same direction as the
measured onset of oscillation.

| Upper resistor | FF (V) | TT (V) | SS (V) | SS current at 1 V (µA) |
|---|---:|---:|---:|---:|
| 200 kΩ | 0.871 | 0.935 | 1.021 | 1.59 |
| 150 kΩ | 0.915 | 0.974 | 1.058 | 3.24 |

Both variants contend with the reset devices. The follower alone draws
172–189 µA at 2.95 V and leaves VCTRL at 0.275–0.383 V during reset.
At the low RF rails it draws 160–174 µA. Check disabled current,
reset release, acquisition and sustained tracking before selecting a
layout. These DC runs omit transient loads and regulator feedback.

Run `python3 -B load.py` to verify all twelve archived sweeps. To regenerate
them in a disposable copy, move all twelve dc* archive directories aside
and run `python3 -B load.py /path/to/empty-directory`.

## RF transient screening

Generate a fresh diagnostic using the original SPARSE board rail
playback. This omits changes in regulator loading. The flB1 and flB2
runs use doubled keepers and respectively 200 and 150 kΩ bias.
The xr10 and xr5 runs shorten only the 20 kΩ loop resistor in the model.
The passive extraction stays fixed. Each candidate requires a fresh
extraction and verification after layout.

```sh
d=/tmp/v11b/rf-flB1-tt
python3 -B ring_trial.py "$d" tt flB1 640
bash ../peer/run_wired.sh "$d"
python3 -B trial_score.py --archive "$d"
python3 -B trial_score.py rf-flB1-tt-640
```

The early screen retains the original 20–320 ns window. Full records
include both HOLD probes, sampling gaps, PH0 and prescaler latency,
longest gap through the final sample, last 100 ns frequency and PH0
counts between feedback edges. A delayed burst can still fail sustained
operation, division or frequency. A single start cannot prove restart.

## Candidate C and reset release

With 2 µm / 2 µm diodes, a 300 kΩ bias and an 8 µm / 1 µm follower,
the unswitched follower draws 234–256 µA at reset on 2.95 V, leaving
VCTRL at 0.426–0.539 V. On the minimum RF rails it draws 217–235 µA.

A separate calculation adds a 1 µm / 0.28 µm NMOS from the gate to
ground driven by ENB. It holds the gate below 20 mV during reset, with
8.8–9.8 µA through the bias resistor. The transient clamps the follower
source to 0.8 V and measures from the midpoint of a 300 ps ENB fall.
The extra 1 fF and 25 fF loads are sensitivity cases. Actual delay also
depends on routed capacitance, the changing source voltage and ENB slew.

| Rail | Added capacitance | First 1 µA (ns) | First 90% of final current (ns) |
|---|---:|---:|---:|
| 2.95 V | 1 fF | 5.25–6.65 | 10.80–15.03 |
| 2.95 V | 25 fF | 11.03–13.60 | 21.07–28.22 |
| Low RF | 1 fF | 6.07–7.42 | 11.66–16.38 |
| Low RF | 25 fF | 12.78–15.15 | 23.11–30.87 |

Verify with `python3 -B delay.py`. Regenerate using a fresh scratch
directory argument with the delay-* archives moved aside and the
dc300-* archives in place. These tests do not qualify a restart.

## Wired loop resistance check

Halving X133 from 20 kΩ to 10 kΩ in the doubled-keeper TT model
retained a 26.67 ns PH0 pause and a 26.69 ns CKP0 pause at half rail.
VCTRL reached 0.656 V. The last 50 ns averaged 177.4 MHz at both
points. This fails the 5 ns screen. The deck inherits the initial
conditions, 12 ns enable slew and PFD setup of kx2L-tt. Only the
resistor length and stop time (150 ns) change. Layout parasitics
remain fixed. Verify with `python3 -B xr.py xr10-tt`.

```sh
d=/tmp/v11b/xr10-tt
python3 -B xr.py build xr10-tt "$d"
bash ../peer/run_wired.sh "$d"
# In a copy with the xr10-tt archive moved aside
python3 -B xr.py archive xr10-tt "$d"
```

## Switched RF trials

`switched.py` takes the same arguments as ring_trial.py. For flD and
flE it connects the added devices inside the ring to the extracted
X225 drain (ATB_VCTRL.t3) and reset gate (XHF.ENB.t10). The former
uses a 300 kΩ resistor and shunt, the latter a 1 µm / 14 µm PMOS.
These probes exercise reset loading, with ideal local wiring and
unchanged rail playback. Both use a 6 ps edge on the disconnected
timestep stimulus. Use `bash run_rf.sh "$d"` and trial_score.py as
above. Each simulation has a 1 GiB RAM and 768 MiB single-file limit.

For PH0 and CK_IN we report every period exceeding 5 ns as a count
and separately identify isolated periods longer than twice each of
their immediate neighbours. The latter test misses consecutive long
periods and endpoints. Keep first-rise delay, longest gap including
the final tail, total observation after first rise, division and
frequency alongside these counts.

## Extracted v11 RF candidate

`final_ring.py /absolute/output tt vf 640` generates the TT board test.
Repeat for ss and ff. Use run_rf.sh and trial_score.py as described
above. The ring extraction fb6d1fbc is shared with the wired vf runs
and comes from macro 3b2023c9. The unchanged top-level routed SPEF
and prescribed rails are inherited from the board-rate sparse deck.
The new transistor probes include both floor nodes and the reset gate
on the PMOS. This first-enable run leaves restart and regulator load
feedback untested.

## RF warm restart stress

Run `python3 -B restart.py "$d" tt`, `bash run_restart.sh "$d"` and
`python3 -B trial_score.py --archive "$d"`. The v11 extracted TT ring
sees 500 ns active, 100 ns disabled and 640 ns active again. The test
maintains reference phase, keeps the downstream converter clock
unselected and applies the same command ordering as the separate
SPI test. It retains the measured rail transitions at each command
and interpolates across the shortened plateaus. Treat this as a
stress case. It cannot establish full 1 MHz board timing with
100.5 µs between commits. Run on a filesystem with space for
1.5 GiB of simulation output. The memory cap is 2 GiB.

### RF extracted v11 first enable, 640 ns

The line PLL receives 40 MHz. PH0 should reach 640 MHz and both
dividers should deliver 40 MHz. Times are relative to enable. Rates
use only complete periods inside the final 100 ns.

| corner | first PH0 ns | longest PH0 gap ns | PH0 MHz | FBCK MHz | HF MHz | peak LOCK V |
|---|---:|---:|---:|---:|---:|---:|
| FF | 77.512 | 4.660 | 640.229 | 40.095 | 40.003 | 2.745 |
| TT | 112.368 | 5.778 | 693.028 | 43.216 | 43.490 | 0.040 |
| SS | 138.788 | 5.467 | 605.565 | 37.439 | 38.206 | 0.039 |

Each corner runs for over 500 ns after its first PH0 rise. TT and SS
exceed 5 ns in the first two periods. No later PH0 gap exceeds 5 ns.
At all corners the final complete HF intervals each span 16 PH0 rises.
SS FBCK counts are 16, 16, 17, so feedback division remains unqualified.
All three traces have zero steps above 4.1 ps. Peak LOCK is insufficient
to demonstrate sustained lock. TIM-04 remains open.

The records directory contains decks, inputs and measurements including
edge times and full trace digests. Rebuild in a fresh directory with
`python3 -B final_ring.py "$d" tt vf 640` and substitute ff or ss as
needed. Run `bash run_rf.sh "$d"` then
`python3 -B trial_score.py --archive "$d"` from this directory.
Compare result.json under rf-vf-tt-640 with the corresponding record.
For local replay without simulation the compressed waveforms are in
`/tmp/v11b/memory-recovery/rf-vf-tt-640` and its ff and ss siblings.
Pass that directory directly to trial_score.py.
