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
