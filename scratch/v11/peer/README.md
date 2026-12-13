# Independent review of the wired keeper screen

The widened keeper experiment uses the same 16 device width edits as
the RF diagnostic. The netlist digest is
`3c62caf1f511ecddd33f123abc79b5d3c436eaad4d68e421fa5b6df23a54bcdf`.
The parasitics belong to the original layout. All three wired runs used
27 °C, ideal 3.30 V and 2.95 V rails, a 37.5 MHz reference, forced PFD
mode and an initialized operating state including VCTRL = 1.1427 V.
The enable command starts at 10 ns and the ramp ends at 22 ns.

I remeasured A's traces using rising crossings at half the respective
rail (PH0 at 1.475 V, CKP0 at 1.65 V). Rates use the first and last
rises within 250–300 ns. Gaps use successive rises after 22 ns.

| Corner | Node | Total rises | Rises after ramp | Largest gap (ns) | Last rise (ns) | Late rate (MHz) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Original TT | PH0 | 91 | 90 | 53.899 | 297.833 | 497.144 |
| Original TT | CKP0 | 90 | 90 | 53.899 | 298.243 | 497.146 |
| TT | PH0 | 90 | 89 | 30.795 | 298.711 | 493.333 |
| TT | CKP0 | 89 | 89 | 30.778 | 299.122 | 493.333 |
| SS | PH0 | 77 | 76 | 40.006 | 299.723 | 436.899 |
| SS | CKP0 | 75 | 75 | 40.006 | 298.364 | 432.829 |

The original TT trace uses the same testbench and supporting decks as
the widened TT experiment. The checker compares their hashes and pins
both ring decks. The original already stalls during acquisition. Widening
the keepers shortens the longest observed TT pause but leaves a gap.

With widened keepers the longest PH0 gap ran from 70.876 to 101.670 ns at TT and from
37.313 to 77.319 ns at SS. Changing thresholds to 30% or 70% left
both clocks with gaps longer than 30 ns at TT and 40 ns at SS.
Late activity is clear. The runs cover only 278 ns after the ramp and
miss 600 MHz in the late window. They omit FBCK and LOCK readout,
legal restart and final-layout R+C. These traces cannot qualify Item 1.

The three clock.txt.gz files retain the original decimal samples for time
in seconds, PH0, CKP0, HOLD and VCTRL in volts. Each result.json pins
the full source trace, circuit, included device decks and the subset.
Recompute the statistics with `python3 -B wired_clock.py`. With A's
working data present, verify the source hashes and selection as well.

```sh
OPENBLAS_NUM_THREADS=1 python3 -B wired_clock.py /home/ubuntu/svalbard-coord/scratch/v9/cross-verification/ring/v10
```
