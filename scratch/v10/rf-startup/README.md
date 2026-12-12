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
then set core.refchain.dist_en_pll (0x59 from 0x0011 to 0x0111
in these runs, preserving other fields). Verify the PLL trunk via ATB 29
on the bench. With the trunk disabled, both chips can show ring and bank
output enables high while the root mirror leg remains disabled. See
integration/core_bias.py for the two distinct gates. The digital test
observes the pins only. Once distribution is enabled,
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
RF programs prescale_hf /16 before the first enable and selects
host_follow for CONV_CLK after the last enable. Before disabling
line_pll again, deselect host_follow for both host and converter clocks.
Otherwise the register file refuses the commit (rule 0x35).
There is no wired-style CKP0 receiver on RF.

In the negative control, external LO selection comes before regulation.
Both regulated enables stay low through the entire toggle sequence even
though the SPI commits succeed and the converter clock mux selects HF.
This is a cause of a stopped clock independent of the analog startup risk.

## RF layout and startup controls

On the build host, run `bash bind.sh` to check placement and recursive
geometry in the unfilled and signed v9 RF chips. Run `bash extract.sh DIR`
with an empty existing directory, then `python3 models.py DIR` to archive.
Use `python3 models.py` alone to verify hashes and pin order offline. The
generic extractor picks the first subcircuit for its reference comparison,
which flags clockmux and prescale. The named master ports match in order.
Only 17 of 43 regulator nets have extracted resistance. See the retained
coverage list before interpreting any regulator result.

Use `python3 trace.py` to remeasure saved transients. Replay one with
`python3 trace.py --prepare rf-tt1 /tmp/replay` then `bash run.sh /tmp/replay`
with a fresh destination. The original generators use local staging paths.
These C6 controls use the older CDR model, capacitive prescaler, fixed
rails, idealized bias current, lumped maximum routing capacitances and
artificial VCTRL precharge. TT has no PH0 rises from 25 to 65 ns. SS has
13 and one prescaler rise. Neither establishes lock or a cold start.
The initial FF solve was interrupted after advancing only 0.09 ns in
over two minutes. It provides no circuit verdict.
