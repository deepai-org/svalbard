# v10 startup tests

## SPI interlock

Run `python3 -B spi.py > /tmp/v10-spi.json` with Icarus and compare the JSON
to spi-replay.json. The test uses the real pt_digital_macro, generated analog
stubs, the SPI helper and register map. It gates a 50 MHz reference on the
receiver enable and models a free-running 40 MHz H2D clock. The power-on
reset edge and supply flags are simulated. Silicon must still follow
bring-up.md, including the 50 ms POR wait and board sequencing. No analog
settling, clock amplitude or lock is inferred here.

With both rings off, enable the reference input and bias, apply island power,
clear both regulator bypass bits and allow the regulator sequencer to finish.
This run used 110 µs (5,500 REF cycles) following the commit readback. The
wait is clocked. Wall time without REF does not advance the counter.
Select H2D and enable the TX ring. On RF select external LO only after the
wait. The board would need to remove the reference source before applying
LO to those same pads. Do not drive both at once. This is a digital test,
not a qualified procedure for source switching on a physical board.

RF toggles ring_c.config.line_pll 1→0→1 with cdr.state off. Wired toggles
cdr.state 2→0→2 with line_pll clear. The generated core bias and ring EN
pins move together while TX remains enabled. Both edges reached the
regulator-gated output on each chip. The low interval is **10,050 ns** at
this SPI rate, roughly a thousand times the short diagnostic pulse.
RF routes PH0 into prescale_hf /16 and selects host_follow for CONV_CLK.
There is no wired-style CKP0 receiver on RF.

In the negative control, external LO selection comes before regulation.
Both regulated enables stay low through the entire toggle sequence even
though the SPI commits succeed and the converter clock mux selects HF.
This is a cause of a stopped clock independent of the analog startup risk.
