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

Run `python3 -B load.py /path/to/empty-directory` in a fresh checkout
without dc-tt, dc-ss or dc-ff to regenerate those three archives.
