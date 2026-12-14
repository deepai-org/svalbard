# RF v11 evidence

## R3 converter loopback is unavailable on the v9 layout

The ADC input switch selects the RX mixer when `rx_direct=1`.
The DAC has no enabled path to that switch. This prevents a MEMORY
capture of the proposed internal DAC loopback. No R3 SNDR or ENOB is
available. The v10 direct ADC test checks a different path.

The generated RF top connects each DAC to the corresponding filter
`tx_in` and each RX mixer to `rx_in`. The two ADC inputs come from
`out_rx`. Both extracted filter control cells have the same switches.
With the islands active and tap off, TX direction enables `k_intx`
and `k_otx`, connecting DAC through the core to the TX mixer input.
TX direction also pulls `k_orx` low, disconnecting the core from
the ADC. Direct mode enables `k_rxd` from the RX mixer to the ADC.
The separate island-off clamp is inactive. Selecting RX direction
instead disconnects the DAC. The two enables cannot provide an
internal DAC-to-ADC loopback in any legal static mode.

The 1 MHz SPI test exercises the digital macro with analog stubs.
It checks rejection of direct mode in RX (0x1B) and an immediate
RX-to-TX change (0x8B), then commits isolated mode before TX plus
direct. Both DACs and ADCs are enabled and both DAC hold-zero controls
are clear. The test also selects TX observation (mode 5), turns off
the tap and DACs with the filter isolated, selects RX injection
(mode 4, mixers off), then returns to isolation. This checks only
the register sequence and control pins. The short simulated reset
does not replace the board power and reset procedure.

The differential small-signal test at TT, 3.3 V and 27 °C uses the
extracted filter and disabled tap. Inject 1 V differential AC around
1.65 V at one input, hold the other at common mode and measure at
5 MHz. Numbers below are V/V. Each ADC input leg sees a 1 pF test load.

| Channel | Drive | Core input | ADC input | TX output |
|---|---|---:|---:|---:|
| I | DAC port | 0.99619 | 0.00020503 | 0.99246 |
| Q | DAC port | 0.99619 | 0.00020503 | 0.99247 |
| I | Mixer port | 0.00000558 | 0.99999 | 0.00022231 |
| Q | Mixer port | 0.00000558 | 0.99999 | 0.00022232 |

The small residual coupling is not an enabled signal path. These
port stimuli isolate the failure before conversion. They do not
simulate DAC switching, ADC loading, the recovered clock or leakage
on the board. Use separate TX observation and RX injection for
debug. Qualify reception separately with R5.

### Replay

Run from this directory with Python, NumPy, Icarus and vvp.

```sh
OPENBLAS_NUM_THREADS=1 python3 -B path_check.py --rtl
```

This checks the RF filled-stream inventory and filter GDS digests,
both polarities of the published switch netlists, generated chip
connections and a substituted-input negative control. It regenerates
each deck, evaluates archived traces and reproduces the control replay.
The v10 filled-stream inventory links the master hashes to the v9
layout. This check does not rerun extraction. To rerun one AC test
in a fresh directory, substitute i/q and dac/mix for the four cases.

```sh
d=$(mktemp -d)/path-i-dac
python3 -B path_ac.py "$d" i dac
bash ac.sh "$d"
gzip -dc evidence/path-i-dac/tran.txt.gz | cmp "$d/tran.txt" -
```

## R5 clock selection and connected pilot

The [v10 TT board trace](../../v10/rf-startup/evidence/board-sparse-tt/metrics.json)
only recorded two rising edges at the HF mux input through 320 ns.
They were 36.91 ns apart. That cannot establish 40 MS/s.

A separate alternate path takes a 40 MHz H2D reference through the TX
ring, WIRE_CK and the converter divider. Both combinations below reached
RX with buffered external LO, both ADCs enabled and the CDR ring off
in the 1 MHz SPI replay. This checks digital selection only. The stub
does not measure rate, lock or oscillator startup. The TX path cannot
clear the separate CDR startup gate.

| Feedback divisor | Modulus code | Converter prescale code | TX target (MHz) |
| --- | --- | --- | --- |
| 4 | 2 | 2 | 160 |
| 16 | 0 | 4 | 640 |

The connected 2405 MHz pilot used the v10 matched contact deck, both
mixers, filters and ADCs, with the shared VCM source resistance set to
40 kΩ. The first 4 ns took 906 s on 0.25 CPU including operating point.
VCM stayed between 1.64989 and 1.64990 V. This run ends before ADC
enable at 10 ns or the first ideal clock at 40 ns. It yields no codes,
gain, sideband sense or R5 pass. Supply and reference sources are ideal.

Replay the archived pilot checks and both RTL command traces as follows.

```sh
set -eo pipefail
export OPENBLAS_NUM_THREADS=1
python3 -B pilot_check.py
for n in 4 16; do
  python3 -B spi_tx.py "$n" | cmp - "evidence/tx-select/tx$n.json"
done
```

For a fresh pilot run use the following commands.

```sh
d=$(mktemp -d)/chain-pilot
python3 -B rx_chain.py "$d" plus pilot
bash ac.sh "$d"
for name in analog tran; do
  gzip -dc "evidence/chain-pilot/$name.txt.gz" | cmp "$d/$name.txt" -
done
```

## Shared short checks for Item 4

### Supply and reset

Both released streams contain references to the DVDD, DVSS and corner
cells (provider names with the $1 suffix). The optional release check
verifies the v9 stream digests and these references. Simulations use
the common provider SPICE models in verification/bootpath/models and
the K4 finger splitting convention. Each cell is driven separately
by a stiff 0 to 3.30 V ramp starting at time zero. These results are
per cell. They omit bond inductance, regulator impedance, other die
loads and pad interaction. No package current or damage limit follows.

| Corner | 12 µs (0.275 V/µs) | 11 µs (0.300 V/µs) | 1 µs control (3.3 V/µs) |
| --- | ---: | ---: | ---: |
| TT 27 °C | 16.94 µA | 18.51 µA | 1.832 A |
| FF with slow R and MOS caps 22 °C | 15.13 µA | 16.63 µA | 2.266 A |
| SS 32 °C | 22.98 µA | 25.77 µA | 1.430 A |

Entries are the largest peak among the three cells. The archived
[measurements](evidence/power/metrics.json) include each cell separately.
The checker distinguishes gross turn-on above 100 mA from ramp current
below 1 mA in this test only. An initial 1 µs zero-voltage dwell caused
a MOS capacitor solver abort and was discarded. The accepted traces
cover 0–20 µs with a maximum 5 ns step. Keep B52 and PWR-12.

The shared POR bypass RTL bench passed 22 checks and detected all six
mutants. The POR path bench ran 2,102,920 checks each at zero delay and
with 0.5 ns override clock delay. All 36 mutants were detected. These
are digital tests. They do not simulate POR release on a slow supply
ramp or brownout. Keep RESET_N low throughout power-up with either
strap state and for at least 50 ms in window. Keep PWR-13.

### Observation selection

On both chips the RTL SPI bench tested the debug island with PLL power
off and on, sources 8, 14, 4, 9 and off, divider codes 0 and 2 on sources
8 and 14, and reset shutoff. The pad OE and the predivider controls were
sampled after each change. Switching directly from 8 to 14 returned
0x87 and left source 8 selected. Committing off in between worked.
The analog stubs establish no output frequency. INT-04 remains open.

```sh
set -eo pipefail
export OPENBLAS_NUM_THREADS=1
python3 -B supply_check.py --rtl --release /home/ubuntu/svalbard/scratch/release
python3 -B spi_obs.py | cmp - evidence/spi-obs.json
```

Omit --release to replay without local GDS files. To repeat an individual
supply simulation, choose tt, fastslow or ss and 12, 11 or 1 µs.

```sh
d=$(mktemp -d)/edge-tt-12
python3 -B supply.py "$d" tt 12
bash ac.sh "$d"
gzip -dc evidence/power/edge-tt-12/tran.txt.gz | cmp "$d/tran.txt" -
```

## Internal CDR ring startup

The FF run at 3.30 V and 22 °C repeats the v10 RF board-rate SPARSE
deck with eight internal nodes added and the stop time moved to 55 ns
after enable. The checker regenerates the source deck, verifies the
earlier long trace hash, and compares all original signals and time
points before 54 ns exactly. FF reproduced 26,337 rows. This is
regulator waveform playback with prescribed loads. The ring current
does not feed back into the supply solution.

From 20 to 55 ns all eight XRING.O0–O7 outputs were below 23.2 mV
against a 2.773–2.848 V RX rail. No alternating high and low state
appeared with 80% and 20% thresholds. HOLD was released, the reference
rose twice and PH0 never rose. The bias pin rose from roughly 0.227 to
0.641 V while VCTRL stayed below 0.096 V. This early observation gives
no evidence for a wired-style alternating latch in RF. It cannot exclude
a later latch or identify which mechanism delayed startup.

Three steps exceeded 4.1 ps (maximum 5.28 ps). The [longer FF run](../../v10/rf-startup/evidence/board-sparse-ff/metrics.json)
recorded the first in-window PH0 rise around 229 ns. Neither run qualifies
TIM-04. The short replay alone took about 50 minutes at one CPU.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B node_check.py evidence/nodes-ff
```

To rerun from scratch use a fresh directory and the resource guards.

```sh
d=$(mktemp -d)/nodes-ff
python3 -B nodes.py "$d" ff
bash run.sh "$d"
gzip -dc evidence/nodes-ff/tran.txt.gz | cmp "$d/tran.txt" -
```

### Wired keeper change on the RF FF deck

The same startup circuit with 16 keeper widths doubled gave 26,761
rows. The ring deck matches the [wired experiment](../peer/README.md)
byte for byte. This width-only test keeps v9 parasitics. From 20 to
55 ns the largest voltage across the eight outputs was 23.136 mV
(original 23.129 mV). Both runs had two reference rises, no PH0 rise
and no alternating latch. The maximum step was 5.28 ps with three
steps above 4.1 ps in each. Widening the keepers gave no early startup
benefit here. The comparison ends before the original first PH0 rise
and cannot establish relative lock time.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B node_check.py evidence/keeper-ff
d=$(mktemp -d)/keeper-ff
python3 -B keeper.py "$d"
bash clock_run.sh "$d"
gzip -dc evidence/keeper-ff/tran.txt.gz | cmp "$d/tran.txt" -
```

### RF observation pad loading (INT-04)

At TT, 3.30 V, the test drives the source end of the PH1 net with
80 ideal 640 MHz pulses at 2.96 V. It uses the v9 RF max SPEF for PH1,
OBS4, CLK_OBS_DBG and clk_obs. It connects the checked-in extracted
predivider and 16-input mux, isolation and pull-down PEX, and a
K4-style re-fingered bi_24t model with the provider debug pin ties.
Pad load is 10 pF to ground. This is a lumped diagnostic load, with no
package or FPGA threshold model. Supplies, select pins and enables are
ideal. The model omits unrelated loads and grounds external coupling.
The derived figures apply to this circuit and load only.

Rising edges are counted from 5 ns through 160 ns. The enable at 2 ns
causes a predivider transition around 2.76 ns before the first source
pulse at 10 ns. It is excluded. At the 1.65 V threshold each prescaler
received 80 rises and produced 20. All expected edges reached the pad
driver input. Pad crossing counts depend on the selected extra division.

| Source | divider_log2 | Pad driver input | Pad rises at 0.99 / 1.65 / 2.31 V |
| --- | ---: | ---: | --- |
| TX PH1 (8) | 0 | 20 | 4 / 6 / 9 |
| TX PH1 (8) | 2 | 5 | 5 / 5 / 5 |
| CDR PH1 (14) | 0 | 20 | 2 / 2 / 2 |
| CDR PH1 (14) | 2 | 5 | 5 / 5 / 5 |

With divider_log2 = 2 each measured interval was within 0.1 ns of 25 ns
at all three thresholds. Use this setting for the initial RF count and
multiply the measured rate by 16. The source is ideal in these controls.
A clean observation path alone cannot establish oscillator startup or lock.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B obs_compare.py
d=$(mktemp -d)/burst14-n2
python3 -B obs_sweep.py "$d" 14 2
bash ac.sh "$d"
gzip -dc evidence/burst14-n2/tran.txt.gz | cmp "$d/tran.txt" -
```

### Switched bias and slow corner

SS at 3.50 V and 32 °C also had no alternating or complementary phase
state from 20 to 55 ns. The highest internal output was 18.27 mV.
PH0 had no rising edge, REF had two, and the maximum solver step was
5.28 ps with three above 4.1 ps. The same prefix check passed.

The v10 long traces locate the delay relative to the switched bias.
Times are ns after enable. The IBIAS crossing is relative to its value
at 150 ns, a comparison point chosen before the first PH0 edge on
all corners. It is not a lock or bias readiness criterion.

| Corner | Bias enable at 90% VDD | IBIAS at 90% of comparison value | First PH0 at half RX rail | Route charging scale (µA) |
| --- | ---: | ---: | ---: | ---: |
| TT | 4.489 | 79.150 | 257.288 | 8.678 |
| SS | 4.498 | 91.616 | 285.475 | 8.873 |
| FF | 4.449 | 73.332 | 229.183 | 8.264 |

The bias bank switches its nominal 10 µA source on EN1. Before enable,
the ring clamps IBIAS via XNBC (extracted X603). Multiplying the top
route capacitance of 0.698271 pF by the mean IBIAS slope from 20 to
55 ns gives the scales above. This approximation omits local devices
and coupling dynamics and is not a branch current measurement. Early
low IBIAS is consistent with startup of the switched branch. FF IBIAS
was already 0.805 V by 100 ns, when VCTRL was still only 0.059 V.
The measurements do not isolate the cause of the full delay.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B node_check.py evidence/nodes-ss
python3 -B bias_start.py
```

### RF CDR clock replay at the pad

The v10 TT board trace provides the PH1 waveform from 10 ns before
enable through 320 ns after it. The source is resampled every 10 ps
and drives the PH1 route at the ring pin. It holds its last voltage for
25 ns to let the path drain. This one-way playback cannot load the
original oscillator or cure its time-step violations. All other
observation path assumptions match the 640 MHz controls above.

| Source 14 | PH1 rises | Predivider | Mux output | Pad driver input | Pad rises at 1.65 V |
| --- | ---: | ---: | ---: | ---: | ---: |
| divider_log2 = 0 | 27 | 7 | 7 | 7 | 6 |
| divider_log2 = 2 | 27 | 7 | 2 | 2 | 2 |

Each full predivider interval contained four PH1 rises. Extending
the capture from 335 to 355 ns included the final pad rise at
337.83 ns with code 0. The missing intermediate crossing persisted.
With code 2 the two pad rises were 37.66 ns apart. A single interval
in a late burst cannot establish a sustained frequency. Keep TIM-04
and INT-04 open.

```sh
export OPENBLAS_NUM_THREADS=1
for n in 0 2; do
  python3 -B observe_check.py "evidence/replay14-n$n"
done
d=$(mktemp -d)/replay14-n2
python3 -B obs_sweep.py "$d" 14 2 ../../v10/rf-startup/evidence/board-sparse-tt
bash ac.sh "$d"
gzip -dc evidence/replay14-n2/tran.txt.gz | cmp "$d/tran.txt" -
```

## Alternate TX clock waveform

The source selection above also needs an electrical check. The TT
diagnostic takes the 40 MHz H2D clock through the extracted clock mux,
TX ring core, WIRE selector, converter prescaler and isolation to both
ADC clock pins. The TX ring master hash matches the v10 filled-stream
inventory. The circuit includes max SPEF routes and the bias bank.
The 12 µs supply ramp, bias trunk, bypass and TX enable times use
the board-rate replay. The TX rail is the v10 prescribed-load waveform.
After TX enable, wire and converter selection are compressed to 15
and 31 ns. This checks propagation and startup with payload clocks
selected early. It omits regulator feedback, ADC device input loading,
unselected consumers and the actual SPI delays after TX enable.
This alternate path cannot qualify the CDR startup gate.

At feedback /16 and prescale /16, PH0 first crossed half rail
224.86 ns after enable. The final 200 ns contained 32 rises at a mean
311.73 MHz, well short of 640 MHz. LOCK stayed below 6 mV during
40–325 ns. Each ADC clock had only two 1.65 V rises. The sampled
prescaler interval covered 16 wire clock cycles.

| ADC | First rise (ns) | Second rise (ns) | Interval (ns) |
| --- | ---: | ---: | ---: |
| I | 237.264 | 294.110 | 56.846 |
| Q | 235.187 | 292.033 | 56.846 |

One interval per channel gives no sustained sample rate. The about
2.08 ns difference between the two first rises is specific to this
unloaded diagnostic. One step exceeded 4.1 ps, reaching 5.232 ps.
Do not enable payload on this result.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B tx_check.py evidence/txplay16
d=$(mktemp -d)/txplay16
python3 -B tx_clock.py "$d" evidence/tx-select/tx16.json 16
bash clock_run.sh "$d"
gzip -dc evidence/txplay16/tran.txt.gz | cmp "$d/tran.txt" -
```

The recorded run started capped at 0.25 CPU and was raised to one CPU
when the SS job completed. The memory limit stayed at 512 MiB.

### RF TX PH1 replay at the pad

Replaying the TX PH1 trace through source 8 with divider_log2 = 2
gave 30 PH1 rises at 1.65 V through 320 ns after TX enable. The
predivider produced eight rises, with four input cycles per full
interval. Two rises reached the mux output, isolation output and
10 pF pad. They were 57.04 ns apart at the pad. The replay uses the
same time range, drain interval, voltage threshold and one-way
loading assumptions as the CDR observation test. The TX startup
analysis above uses a different PH1 threshold and ends 5 ns later.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B observe_check.py evidence/replay8-n2
d=$(mktemp -d)/replay8-n2
python3 -B obs_sweep.py "$d" 8 2 evidence/txplay16
bash ac.sh "$d"
gzip -dc evidence/replay8-n2/tran.txt.gz | cmp "$d/tran.txt" -
```

### Extended TX clock capture

The same circuit ran through 825 ns after TX enable. The saved interval
from 420 to 825 ns contains 202,510 samples with a maximum step of
4.010 ps (rounded up). The 40 MHz reference measured 39.997 MHz. PH0
averaged 596.849 MHz and feedback averaged 37.115 MHz. LOCK remained
below 8.50 mV. Each ADC pin had 15 rising crossings, with means of
37.240 MHz on I and 37.239 MHz on Q. The I periods spanned 22.078 to
37.073 ns. These are first-to-last crossing rates during acquisition.
They establish neither a steady 40 MHz clock nor failure to lock by
the 1 ms bench deadline.

The connected R5 diagnostic replays the 425–825 ns segment separately
at I and Q. It preserves skew and varying periods. Piecewise linear
reduction allows at most 0.2 mV deviation at the recorded samples.
There is no feedback from ADC loading into the clock circuit. A tone
response under this stimulus cannot qualify a locked receiver.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B tx_check.py evidence/long16
d=$(mktemp -d)/long16
python3 -B tx_long.py "$d"
bash run.sh "$d"
gzip -dc evidence/long16/tran.txt.gz | cmp "$d/tran.txt" -
```

### Connected buffered-LO measurement

With 2400 MHz LO and a lagging Q LO, RF multiplication gives upper
sideband Q leading I by 90° and lower sideband Q lagging I by 90°.
The phase comparison uses the [v10 mixer convention](../../v10/rf-signal/stages.py).
The separate direct-injection control used the opposite convention.
The v11 synthetic control multiplies both tones by sine and negative
cosine LO waveforms, fits the difference frequencies and checks that
reversing either recovered sign fails.

The 400 ns runs feed the buffered mode 3 mixer, filter and ADCs with
a shared common-mode reference. Analog phase fits use 200–400 ns.
Signed 10-bit fits use the last eight complete conversions with actual
aperture times and a bank offset term. Two final incomplete intervals
are retained without codes. The clock diagnostic flags any period
more than 0.1 ns away from 25 ns. This is a diagnostic tolerance.

Each run produced 15 clock rises and 13 complete signed records per
channel without overload or ambiguous bits. The clock means were
37.23955 MHz on I and 37.23913 MHz on Q in all three tests. The
5 MHz peaks below use the measured source node (28.259 mV peak for
both tones) as the gain reference. The gain excludes stages before
that node. The muted signal is too small for a useful phase estimate.

| Input (MHz) | ADC pin I/Q (mV peak) | ADC pin I/Q gain (V/V) | Signed I/Q (codes peak) | Signed I/Q gain (codes/V) | Signed Q−I |
|---|---|---|---|---|---|
| 2405 | 135.70 / 145.95 | 4.802 / 5.165 | 85.80 / 84.40 | 3036 / 2987 | +88.02° |
| 2395 | 135.04 / 144.91 | 4.779 / 5.128 | 84.53 / 94.21 | 2991 / 3334 | −90.66° |
| Mute | 0.015 / 0.042 | — | 0.96 / 1.95 | — | — |

Both signs and amplitudes clear the tone checks. All six channel
records fail the clock test. The circuit uses the alternate TX path
in one-way replay, with LOCK low. It does not demonstrate recovered
clock operation or a memory read. Keep R5 open. In each of the three
runs, each of eight switch banks missed the 0.50 V lower-terminal
turn-off limit in 480 of 480 sampled periods. The worst cycle minimum
was 0.644 V. This check leaves LO-05 and XT-08 open.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B r5_check.py long16
# To rerun one stimulus, choose plus, minus or mute.
stim=plus
d=$(mktemp -d)/r5-long16-$stim
python3 -B r5.py "$d" "$stim" long16
bash run.sh "$d"
for name in analog tran; do
    gzip -dc "evidence/r5-long16-$stim/$name.txt.gz" | cmp "$d/$name.txt" -
done
```
