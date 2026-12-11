# RF receiver mixer turn-off erratum

All eight switch paths missed the 0.50 V off limit in **240 of 240 periods each** from 80 through 180 ns. The highest cycle minimum across all paths was 0.617 V. The lowest cycle peak was 1.059 V. This is a sampled drive check on the connected candidate model with nominal LO wiring, a 2.4 GHz package drive and an ideal ADC clock. It cannot establish receiver performance or prove continuous conduction.

The test derives the gate and both diffusion nets from 48 extracted nMOS instances grouped into eight paths. It measures gate voltage relative to the lower diffusion at every sample. The last four periods reproduce the release diagnostic. The four periods ending at 4 ns in the separate archived startup control also miss the off limit for every path.

Both channels completed four conversions with identical signed codes of −20, −8, −8 and −8 and no overload flags. Completion alone does not validate the RF signal chain.

Run `bash replay.sh` with Python, NumPy and zstd to check hashes and reproduce the ADC and switch measurements from the compressed captures. The SPICE decks retain their original host include paths. The replay reads the two local mixer netlists and requires no simulator.
