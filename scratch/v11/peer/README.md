# Independent review of the wired keeper screen

The widened keeper experiment uses the same 16 device width edits as
the RF diagnostic. The netlist digest is
`3c62caf1f511ecddd33f123abc79b5d3c436eaad4d68e421fa5b6df23a54bcdf`.
The parasitics belong to the original layout. All four wired runs used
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
| FF relaxed | PH0 | 132 | 130 | 16.865 | 299.056 | 691.180 |
| FF relaxed | CKP0 | 131 | 130 | 16.848 | 299.400 | 689.224 |

The widened FF run uses relaxed solver tolerances after the original
run stalled. Both clocks show a gap above 16.8 ns at all three crossing
thresholds. A high late frequency does not establish sustained operation.

The original TT trace uses the same testbench and supporting decks as
the widened TT experiment. The checker compares their hashes and pins
both ring decks. The original already stalls during acquisition. Widening
the keepers shortens the longest observed TT pause but leaves a gap.

With widened keepers the longest PH0 gap ran from 70.876 to 101.670 ns at TT and from
37.313 to 77.319 ns at SS. Changing thresholds to 30% or 70% left
both clocks with gaps longer than 30 ns at TT and 40 ns at SS.
Late activity is clear. The TT and SS runs cover only 278 ns after the ramp and
miss 600 MHz in the late window. All four omit FBCK and LOCK readout,
legal restart and final-layout R+C. These traces cannot qualify Item 1.

The four clock.txt.gz files retain the original decimal samples for time
in seconds, PH0, CKP0, HOLD and VCTRL in volts. Each result.json pins
the full source trace, circuit, included device decks and the subset.
Recompute the statistics with `python3 -B wired_clock.py`. With A's
working data present, verify the source hashes and selection as well.

```sh
OPENBLAS_NUM_THREADS=1 python3 -B wired_clock.py /home/ubuntu/svalbard-coord/scratch/v9/cross-verification/ring/v10
```

## WRX-01 harness comparison

The [historical v6 scorer](../../v6/wrx01/cl6.py) counted violations
of the seven-bit recurrence. An all-zero stream also satisfies this
recurrence. The recorded zero violations cannot by themselves establish
zero direct errors against a nonzero PRBS7 rotation. The original
FL_tt_slrc branch also tied the 80 trim inputs low. Its archived
result lacks the samples needed for a direct rescore.

The new comparison uses the v9 10 cm word-grid stimulus, TT, 2.4 Gb/s
+300 ppm and the same R+C slicer with n5 asserted on all lanes. To
compare rings, the script replaces the C-only v9 ring with the C-only
v6 ring and changes its two initial conditions and precharge to the
respective calibration (1.1388 V or 1.1427 V). It verifies all three
other included device models against both historical manifests. This
isolates ring and calibration effects on the v9 stimulus. It does not
reproduce the historical v6 transmitter, pad and channel waveform.

On the archived v9 n5 run, direct and interpolated sampling both gave
304 mismatches against the best of 127 PRBS7 rotations, with 300
recurrence violations over 2,092 bits. The final error was +1319.79 ppm
and the phase span 0.992 UI despite HOLD above 3.24 V. The historical
swapped-input control failed with 1,016 direct mismatches. It used
behavioural samplers, so it cannot qualify a matched n5 swap test.

```sh
export OPENBLAS_NUM_THREADS=1
d=$(mktemp -d)/wired-matched-v6
python3 -B wired_match.py --build "$d"
bash ../rf/run.sh "$d"
```

For the extended test, change only the transient stop time of the
archived n5 deck from 1.549 to 4.870 µs. The repeated positive and
negative inputs have a 381-bit period. Use the first 10,000 checked
bits after settling. The checker also reports the number available and
refuses a numeric pass for a short stream. A swap changes only the two
input voltage source connections. Use a new output directory per test.
The long-run script allows up to 512 MiB per file, with a 6 GiB memory
limit, one CPU and the same free-space guards as the RF runs.

```sh
d=$(mktemp -d)/wired-v9-long
python3 -B wired_match.py --build "$d" --case=v9-long
bash run_wired.sh "$d"
python3 -B wired_match.py --archive "$d" --case=v9-long
```

## Frozen wired layout checks

Run `OPENBLAS_NUM_THREADS=1 python3 -B tx_replay.py`. The signed v9
layout is unchanged. The [bundle check](../fallback/wired.log) records
the filled GDS hash, routed regression check and v8 baseline comparison.

For TIM-13, the TT TX ring core trace matches the [v9 waveform digest](../../v9/wired-cross-verification/tim13/v9.json).
At a 1.475 V crossing threshold after 10 ns, nine full PH0 periods
gave 35.101 ps worst median spacing deviation. Across 71 complete
individual phase periods the high fraction ranged from 0.4922 to
0.5650. This TX core check is distinct from CDR enable and acquisition.

For WTX-08, rescoring the three [v9 far-end traces](../../v9/cross-verification/wired-tx/README.md)
reproduced zero errors over 400 bits each at 2.3935 Gb/s. The nominal
eye still fails at 48.5 mV and 0.219 UI. The minimum and width-aware
sensitivity cases gave 335.8 mV and 0.641 UI, and 544.3 mV and 0.766 UI
respectively. Neither substitutes for a process-qualified corner.
The unchanged layout and reproduced results establish no new regression.
Both errata stay open.

### Extended n5 result

The 4.870 µs trace provided 10,096 eligible bits. The first 10,000
gave 4,290 direct PRBS mismatches at the best rotation (40) and
1,664 recurrence violations. Linear interpolation gave the same
counts. The first 2,092 decisions and all overlapping QCK rise times
match the archived short run. Final frequency error over the last
400 ns was +4,838.9 ppm. Wrapped phase span after settling was
0.9994 UI, with HOLD at least 3.222 V after 75 ns. WRX-01 fails.

The raw 1,815,842-row trace has four pairs of identical printed times.
The largest voltage change within a pair is 65.89 µV. The capture
check requires no threshold straddle for PH0, CKP0 or QCK and no data
sample using either tied endpoint or interpolating next to it. The
largest positive step was 4.010 ps. The archive keeps events, timing
audit and original trace digest. Use `python3 -B wired_match.py --case=v9-long`
to verify the deck, event digest, prefix and reported scores.

### Matched v6 result

The v6 C-only ring at 1.1427 V gave 338 direct mismatches and 342
recurrence violations in 2,092 bits. Both sampling methods chose rotation
40 and gave identical counts. Final error was +1,370.69 ppm with
0.9932 UI phase span and HOLD ≥3.249 V. The trace contained 591,859 rows
with no timestamp ties. Replay with `python3 -B wired_match.py --case=v6`.

Both ring versions fail under this stimulus. Restoring the earlier
ring and precharge alone does not restore error-free reception.

### Matched swapped-input control

Reversing the two input source connections on the v9 n5 deck gave
973 direct mismatches and 1,605 recurrence violations in the first
2,092 of 2,096 eligible bits. Both sampling methods chose rotation 94.
Final error was +1,991.28 ppm and phase span 0.9976 UI. The 591,816
rows had no tied timestamps. The negative control fails as expected.
The original polarity also fails. This 1.549 µs test does not cover
10,000 bits. Replay with `python3 -B wired_match.py --case=v9-swap-short`.

## Independent CDR macro comparison

Replayed flat Magic extraction directly from the published v9 ring and
the new 3b2023c9 stream. The 804 devices became 808. Comparing the
multiset of transistor connections and sizes, resistors and diodes
showed exactly the 16 doubled keeper widths plus the expected four new
floor devices. The comparison permits MOS source/drain interchange
and omits diffusion areas, diffusion perimeters and parasitic caps.
It checks the entire device list, including the gate, body and internal
net names. Three intentional shorts from the new gate to XRING.VT,
XHF.ENB and ATB_VCTRL all fail. Replay with `python3 -B macro_diff.py`.

For fresh extraction create ext-old and ext-new under a temporary
directory, each with its corresponding in.gds and macro/extract.tcl
as ext.tcl. Run the following for each absolute directory d. In a copy
with the original macro archive moved aside, run macro_diff.py with
the temporary parent as its argument.

```sh
docker run --rm --network none --memory 768m --memory-swap 768m --cpus .5 \
  -v "$d:/w" -w /w --entrypoint magic \
  sha256:db734bc3cd7e1e3ea204e1d7b3d8bbd274824116af6dfc5bac950e716aabdb39 \
  -dnull -noconsole -rcfile /foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc /w/ext.tcl
```

## Unforced wired acquisition

Use the 27 °C PFD loop with the extracted v11 ring, 12 ns active
enable ramp, nominal 10 µA bias stimulus and ideal regulated supply.
Remove all forced capacitor initial values and the 1.1427 V external
precharge. Start from a DC operating point. The three decks differ
only in transistor, diode and resistor corner sections. The simulation
still has behavioural samplers and the inherited vote control after
250 ns. Measure the actual HOLD pins, both clocks, feedback, LOCK and
the floor gate separately. Do not infer data recovery from clock edges.

```sh
export OPENBLAS_NUM_THREADS=1
c=tt   # or ss, ff
d=/tmp/v11b/$c-unforced
python3 -B unforced.py build "$d" "$c"
bash ../floor/run_rf.sh "$d"
python3 -B unforced.py archive "$d" "$c"
python3 -B unforced.py "$c"
```

### Fast corner, 350 ns

First PH0 was 81.422 ns and CKP0 followed at 81.768 ns. Neither
paused for more than 3.323 ns. This leaves only 268 ns after startup.
In the last 100 ns, refp was 37.500 MHz, PH0 657.376 MHz and CKP0
656.166 MHz. Three complete feedback intervals each counted 16 PH0
edges. The target is 600 MHz. LOCK stayed below 29 mV after 22 ns.

The floor gate minimum was −0.703 V at 21.117 ns. The summed intervals
whose left sample was below −0.3 V total 6.72 ns. Investigate transient
junction current and model limits before drawing reliability conclusions.
Include the turn-on interval when inspecting the trace, since the summary
minimum after 22 ns excludes the deepest excursion. For a 1.2 µs test,
insert `--long` immediately before the corner in each Python command
and use a separate directory. Only the transient stop time changes.

### Typical and slow corners, 350 ns

| Corner | First PH0 ns | Longest PH0 ns | Longest CKP0 ns | PH0 MHz, final 100 ns | Complete /16 intervals, final 100 ns |
|---|---:|---:|---:|---:|---:|
| TT | 98.788 | 4.380 | 4.380 | 482.484 | 2 |
| SS | 123.758 | 5.212 | 5.211 | 420.605 | 1 |

The first SS period exceeds 5 ns. It is followed by 4.416 and 3.969 ns
periods. There are no other periods above 5 ns. The records cover less
than 300 ns after startup. The reference is near 37.5 MHz in both cases
and LOCK stays below 25 mV after 22 ns. Neither frequency passes.
Minimum gate voltage was −0.623 V at TT and −0.546 V at SS.

## Actual routed enable after a supply ramp

The FF v9 reference uses the maximum routed EN network from v10.
After a 12 µs linear supply ramp, the 3.3 V request starts at 10 ns
on a time axis referenced to the ramp end. The PLL pin crosses 1.65 V
at 25.284 ns. HOLD stays high and PH0 and CKP0 have no rising edges
through 60 ns. Maximum observed step after 5 ns is 3.921 ps or less.
This short observation uses PFD off, externally precharged VCTRL and
static inputs. It cannot establish a persistent stall. The v11 vf-cold
test changes the ring, removes precharge, enables PFD and extends
observation through 600 ns. The different configurations preclude
attributing a startup difference solely to the layout.

Verify archived results with `python3 -B startup.py cold`. To generate
the v11 case in a new run directory use

```sh
d=/dev/shm/v11b-r5/vf-cold
python3 -B startup.py build vf-cold "$d"
bash ../floor/run_rf.sh "$d"
python3 -B startup.py archive vf-cold "$d"
python3 -B startup.py vf-cold
```

### Unforced TT restart stress

Use `--restart tt` after the path in the build and archive commands,
or `python3 -B unforced.py --restart tt` for replay. The model removes
the bias with the enable command at 180 ns and reapplies it at 200 ns.
The driver has 2 ns fall and 12 ns rise. Vote injection stays off.
The 800 ns record includes separate statistics before shutdown and after
the second enable reaches full voltage. The full trace also contains
the intentional stop, which must be excluded from acquisition gaps.
This compressed interval does not reproduce board-rate SPI timing.

TT PH0 returns at 262.467 ns and continues for 537.53 ns. The initial
period is 5.459 ns, then 4.156, 3.632 and 3.290 ns. The final 100 ns
average is 600.073 MHz with FBCK at 37.558 MHz and three complete
divide-by-16 intervals. The final 300 ns average is 639.255 MHz.
LOCK ends at 17 mV.

### Extended unforced acquisition

Replay with `python3 -B unforced.py --long ff`. FF starts at 81.422 ns
and the longest PH0 gap including the tail is 3.322 ns. PH0 averages
600.089 MHz in the final 300 ns of 1200 ns. The final 100 ns give
599.618 MHz on PH0 and CKP0, 37.501 MHz on FBCK and 37.500 MHz on REFP,
with two complete divide-by-16 intervals. LOCK ends at 2.932 V but is
below 1.475 V as late as 1195.246 ns. Sustained lock remains open.
For each window use the elapsed time between first and last rising
crossings within the window, divided by the number of complete periods,
to obtain mean period. LOCK is the penultimate trace column.

Repeat with `--long tt` and `--long ss`. The same 1200 ns test gives

| corner | PH0 final 300 ns MHz | PH0 final 100 ns MHz | CKP0 final 100 ns MHz | FBCK final 100 ns MHz | last sample LOCK below 1.475 V (ns) |
|---|---:|---:|---:|---:|---:|
| TT | 600.198 | 599.975 | 599.958 | 37.504 | 1197.626 |
| SS | 596.942 | 600.696 | 600.643 | 37.546 | 1200.000 |

Both have three complete divide-by-16 intervals in the last 100 ns.
TT LOCK ends at 2.932 V. SS LOCK stays below 28 mV after 22 ns.
The 5.212 ns initial SS gap remains in this longer trace. The late
frequency and division results do not clear WRX-23.

The FF cold ramp VF replay above gives 303 PH0 and 302 CKP0 rises
in 600 ns after the 12 µs ramp. PH0 first rises at 81.889 ns and the
longest period is 3.836 ns. In the final 100 ns PH0 averages 602.097 MHz
and FBCK averages 37.662 MHz against REFP at 37.500 MHz. LOCK pulses.
The maximum step after 5 ns is 4.267 ps, above the 4.1 ps screen.

### Wired release fill comparison

Run `python3 -B wired_order.py PREVIEW.gds RELEASE.gds` on the sign-off
fill and the staged stream. KLayout LayoutDiff with flags and tolerance
both zero found equal layouts. The direct v9 check is sensitive to
structure order. COMP_fill_cell and Poly2_fill_cell traded positions.
Sorting whole structures by name before the unchanged v9 comparison
gives 2188 cells and canonical digest
`2e6b2d87d4de5dd311371b760da36ec98492ff7a81737c8e1c000d985ceea589`
for preview 1e663788 and release bfc44723.
