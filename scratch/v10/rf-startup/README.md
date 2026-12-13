# v10 startup tests

## SPI interlock

Use Icarus and run `python3 -B spi.py --board > /tmp/v10-board.json`.
Compare the output with spi-board.json. This variant uses 1 MHz SPI as
specified in bring-up.md §2. RF uses a 50 MHz startup reference and wired
uses 25 MHz. The distinct 110 µs and 220 µs waits each deliver 5,500 cycles.
TX actually turns on 244 µs (RF) or 354 µs (wired) after bypass falls,
including SPI overhead. Both chips measure **100,500 ns low** between ring
commands. Keep the reference running through regulator readiness.
The exact interval depends on the command sequence and SPI implementation.

`python3 -B spi.py` reproduces spi-replay.json, an accelerated 10 MHz test
outside the board SPI limits. Only this diagnostic uses the timing below. The test uses the real pt_digital_macro, generated analog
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


## Short pulse and rail-load controls

The 10 ns RF pulse (rf-brief) produces 14 PH0 rises and one HF rise
during 25–65 ns. The final PH0 period reaches 4.64 ns against the 1.5625 ns
target. A short burst does not demonstrate sustained operation.

Run `python3 -B rail.py /tmp/r3-tt tt`, `bash run.sh /tmp/r3-tt` and
`python3 -B rail_check.py /tmp/r3-tt` to regenerate and archive the TT case.
Repeat for ss and ff. Use `python3 -B rail_check.py` to verify all saved
waveforms against regenerated netlists. These R3 screens use accelerated
SPI events and the prior regulator bench's 10 µs supply ramp. The ramp
exceeds B52's 0.3 V/µs limit. The TX and RX currents are modeled steps
of 7 mA above a 50 µA floor, rising in 1 µs and 100 ns respectively.
The recorded minima are sampled values. Neither current is measured
from a running ring.

`python3 -B routes.py` reconstructs 18 signal routes. The deck retains
mutual capacitance between included routes and grounds external couplings.
It verifies summed capacitances against the v9 maximum SPEF. The
cold.py deck connects R3 directly. playback.py substitutes saved R3
outputs. Both use the published root and bank3 schematics with a nominal
10 µA source, an estimated 100 Ω logic driver, and start the H2D stimulus
100 ns before enable. The simulation omits TX clock activity, models
the TX load separately, and leaves converter clock selection off during
the first enable as in the SPI trace. Treat these as diagnostic controls.

## Host training regression

From the project directory run `python3 -B tools/bringup/sim_rtl.py rf`
and repeat with `wired`. Then repeat both with `--negative-pll-bias`.
The corrected host setup enabled the bias trunk before TX and trained
at all 16 simulated delay taps on each chip. Forcing the trunk off
prevented training at every tap on both. See evidence/host. This
test gates the stub clock on digital pins. It does not simulate a
transistor-level oscillator.

## Board-rate regulator and ring diagnostics

`python3 -B board.py DIR tt rail` generates the 1 MHz SPI load-step
variant. Run it with `bash run.sh DIR`, using a new directory named
board-rail-tt. Then run `python3 -B rail_check.py DIR`. Use the same
suffix convention for ss and ff. The 12 µs ramp reaches 3.5 V at
0.292 V/µs or less. The 100.5 µs pause is measured by the RTL replay.

Use `python3 -B board.py DIR tt ramp` for the corresponding PWL rail
playback or replace ramp with loaded for the directly connected
regulator. The first 320 ns after ring enable are observed. H2D starts
100 ns before enable in this model. The digital readiness timer is
represented by the recorded SPI command times. No cold-start model
here demonstrates a full restart. Running the loaded case still uses
a TX current model. The optional step-limit source is isolated from
the circuit. Its 12 ps slope and plateaus yielded 3.53 ps maximum
step in a separate breakpoint test. The checker independently tests
the realized time grid on every waveform.

Use `python3 -B clock_check.py --archive DIR` to retain the raw trace
and remeasure it. A nonzero exit after archiving denotes a failed
screen. Run the checker without options for synthetic tests. It checks
300 ns of continuous edges and uses ±1% over the final 100 ns as an
initial frequency screen at PH0 (640 MHz), reference, feedback and HF
(40 MHz). It checks division by counting PH0 cycles between consecutive
output edges. The analog LOCK bit alone is unreliable according to
analog/timing/README.md. Even a passing screen needs settled operation,
a restart, and all release gates before any qualification.

The 1 MHz regulator simulations completed the initial enable, disable
and restart at all three corners. Replay with
`python3 -B rail_check.py --board`. These are prescribed load currents.
The RX minima in the first 5 µs after each enable are as follows.

| Corner | Before first enable (V) | Initial minimum (V) | Restart minimum (V) |
|---|---:|---:|---:|
| tt | 2.9642 | 2.6607 | 2.6607 |
| ss | 3.1324 | 2.7729 | 2.7729 |
| ff | 2.9657 | 2.7075 | 2.7075 |

For ring playback use `python3 -B sparse.py DIR tt` in place of the
ramp generation command. It changes only the linear solver. The KLU
attempt was stopped early at 1.637 µs due to slow progress. SPARSE
completed a short 14 µs ramp pilot with unchanged tolerances. Neither
the pilot nor the regulator-only restart establishes ring startup.

For line PLL mode, HOLD at the ring must be high before enable (−5 to
−1 ns) and low throughout the 20–320 ns measurement window. The 90%
and 10% screening thresholds use the CDR's VDD_PLL_SW supply, modeled
as VDD. See analog/wired_rx/cdr.spice, XMN13–14 and XMP13–14. This
is specific to line PLL mode. Wired recovery mode holds the PFD in reset.
The time-grid check includes the sample interval crossing 20 ns.

## Restart interlocks

Run `python3 -B spi.py --board --recover > /tmp/recovery.json`, then
`cmp /tmp/recovery.json recovery.json`. The test runs on both RTLs with
idle payload. Use the [bench procedure](../../../projects/programmable_transceiver_platform/spec/bring-up.md)
for sequencing. The JSON contains intentional rejected commits, so it
must not be sent blindly to hardware.

| Control | Observed effect |
|---|---|
| RF converter alone selects host_follow | Clearing line_pll rejected, error 0x35 |
| RF host alone selects host_follow | Same rejection, no enable edge |
| Wired CDR state cleared with line_pll set | Ring and bias remain enabled |
| Both requests cleared with consumers idle | Ring and bias fall, TX and regulator readiness stay high |
| One request restored | Third rising enable edge after 100,500 ns low on both chips |

The RF negative controls check ERROR_INFO and clear CONFIG_ERROR via
Regs.commit. They restore the rejected shadow field before the next
commit. The final restart leaves both consumers disconnected. The test
checks digital controls only. Analog lock and restart remain open.

### TT board-timing clock result

Replaying `OPENBLAS_NUM_THREADS=1 python3 -B clock_check.py evidence/board-sparse-tt`
must report a failed screen and exit 1. The transient reached 320 ns
after enable with 137,351 rows including the supply ramp. This is
the first enable with replayed R3 rail voltages under prescribed
load. The regulator does not respond to instantaneous ring current.
The 40 MHz H2D source begins 100 ns before enable. The test excludes
the first 20 ns after enable and checks through 320 ns.

| Node | Rises in 20–320 ns | First rise in window (ns) | Mean rate between rises in final 100 ns (MHz) |
|---|---:|---:|---:|
| Ring reference | 12 | 27.595 | 40.006 |
| PH0 | 26 | 257.288 | 406.059 |
| FBCK | 1 | 285.427 | unavailable |
| HF at mux | 2 | 264.187 | 27.095 |

HOLD stayed below 56 mV during observation. PH0 began late and
missed 640 MHz. The one HF interval spans 16 PH0 rises, insufficient
to establish division. No FBCK interval fell entirely in the final
100 ns. HF did not establish 40 MHz. This is a delayed burst during
a finite observation, with no evidence of sustained lock or restart.

The waveform also fails the 4.1 ps resolution criterion. There are 27
intervals above it with a maximum of 6.320 ps rounded up. The checker
records this as a failure while retaining the raw trace for diagnosis.
Do not use the crossing times as precision timing or sign-off evidence.

The SS board replay completed with 137,437 rows. PH0 first rose
285.475 ns after enable. In the 20–320 ns window PH0 rose 14 times,
FBCK once and HF once. The late PH0 edge spacing gave 381.34 MHz,
against a 640 MHz target, with a 39.99 MHz reference. Neither divider
produced a complete interval within the observation window. There
were 21 sampling intervals over 4.1 ps, reaching 6.354 ps. The same
startup and sampling gates failed as at TT.

The FF board replay completed with 137,319 rows. PH0 first rose
229.183 ns after enable. The 20–320 ns window contained 41 PH0,
two FBCK and three HF rises. Late PH0 measured 444.67 MHz with a
39.99 MHz reference. The two HF intervals spanned 17 and 16 PH0
rises. The one FBCK interval spanned 16. There were 23 sampling
intervals over 4.1 ps, with a maximum of 6.398 ps rounded up.
All three corners fail the startup and sampling checks. These
observations do not establish restart or settled division.
