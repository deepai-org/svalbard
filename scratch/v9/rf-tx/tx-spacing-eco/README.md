# RF spacing ECO transmitter evidence

The [12 simulated points](tx.md) use the routed DAC and baseband loads
for DEF 7de6a920. The mixer and summer source netlist hashes match the
release 93f0647b geometry check. These TT simulations use 16 ns carrier
traces with trapezoidal integration and a maximum step of 2 ps. The
solver differs from v8. RFT-03 stays open.

Run the following commands in this directory with Python 3.11 or later,
NumPy and SciPy in the measurement environment. The packet and stage
replays compare the complete numerical output byte for byte. Changes to
the numerical libraries can affect this comparison.

- `python3 replay.py` checks the archived decks, carrier traces and
  routed loads. It compares normalized gains against v8 using the 30 mV
  reference in each run after zero-drive subtraction.
- `python3 replay_packet.py` rebuilds the 14 carrier input files, reads
  the I/Q DAC tables and routed filter responses, checks the 0.50 V RMS
  cases and solves for −10 dBm or reports the 1.10 V endpoint.
- `python3 replay_substitutions.py` repeats the four matched-power
  comparisons against the archived maximum-corner SPEF.

At code 3, 0.50 V RMS meets the EVM and spectral targets but misses
power by 3.20 dB. Raising the command to 0.7946 V RMS reaches nominal
−10 dBm and degrades EVM to −16.78 dB. Codes 7 and 15 fall short of
the power target even at 1.10 V RMS.

At matched power with unchanged command and clipping, replacing the
nonlinear mixer and driver transfer with a scaled linear AC response
improves EVM by 1.31–3.09 dB across codes 0–3. The best result is
−23.25 dB at code 1, short of −27 dB. Scaling the AC term is an
idealized comparison. If only the command changes to restore power,
the linear model cannot reach −10 dBm at code 3. All four unlimited
ideal DAC cases exceed the characterized carrier table. Exclude them
from compliance decisions.

The archived decks and hash manifests retain staging paths. Replays
use saved numerical data. Running ngspice again requires the original
circuit and PDK files listed in dependencies.sha256.
