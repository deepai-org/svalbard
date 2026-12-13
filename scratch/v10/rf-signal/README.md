# RF receiver boundary checks

## Correction to the v9 ADC diagnostic

The v9 [ideal](../../v9/cross-verification/rf-spacing-adc/ideal/candidate.spice)
and [external LO](../../v9/cross-verification/rf-spacing-adc/distributed/matched-max/contact.spice)
decks drive BBI_INJ_P/N and BBQ_INJ_P/N from ideal 1.65 V sources.
These are the first stage's differential inputs. The two XXX1 calls
in the extracted filters connect inj_p and inj_n to pt_bbf_s1.
Disabling injection enables the RX input switches and leaves these
four voltage sources across the signal path. In the chip wiring,
each injection node goes to a disabled debug tap switch during RX.
See integration/chips/rf/chip.conn and analog/rf_rx/bbf_fd.py.

The resulting four signed ADC codes remain reproducible. They cannot
diagnose a silicon failure or compare tone recovery between the two
LO sources. The off-limit results describe the measured bench load.
Retain the mixer erratum pending a corrected connected run.

## Small-signal isolation test

The TT 27 °C control uses a 1 V differential small-signal excitation,
1.65 V input common mode, the archived 0 dB filter controls and pin
order, and a 1 pF load per output. The extracted disabled tap uses
3.3 V debug power, both enables low and no external pad source.
The tap cases include the maximum SPEF capacitance on each injection
wire. Other wiring and ADC switching are omitted.

| Case at 5 MHz | I gain (V/V) | Q gain (V/V) |
|---|---:|---:|
| Archived clamps | 0.00006841 | 0.00006841 |
| Disabled tap and clamps | 0.00006887 | 0.00006887 |
| Disabled tap | 0.988468 | 0.988481 |

The last two rows isolate the effect of the sources with the same
switches and capacitance. Removing them restores roughly 83 dB of gain.
This establishes a testbench error. End-to-end RX remains open.

Run `python3 -B tap_check.py` for offline checks. To regenerate in a
fresh directory on the build host, run from this folder with Bash

```bash
set -e
out=$(mktemp -d)
for ch in i q; do
  for kind in clamp both tap; do
    d="$out/ac-$ch-$kind"
    python3 -B tap.py "$d" "$ch" "$kind"
    bash ac.sh "$d"
  done
done
python3 -B tap_check.py "$out"
```

## Direct conversion control

Use `python3 -B inject.py DIR plus` then `bash ../rf-startup/run.sh DIR`
and `python3 -B capture.py --archive DIR`. Repeat with fresh directories
for minus and mute. The drive is 400 mV differential peak at ±5 MHz
with an ideal 40 MHz sample clock and nominal references. The decoder
checks internal sample-gate falls, alternating banks and completion
events. It discards eight conversions, then measures three periods
from 24 signed words per channel. `python3 -B capture.py --selftest`
exercises synthetic data only. This injection bypasses the filter,
mixer, DAC and physical clock path. It cannot qualify R3 or R5.

## RX control replay

In ../rf-startup run `python3 -B spi.py --board --receiver` and compare
with receiver-cml.json. Add `--passive` for receiver-passive.json.
The replay exercises test injection with both mixers off, disconnects
the tap, then activates the LNA and mixers. It checks gain 4 (0 dB),
cut 0, Q trim 6, both interleaved ADCs and the HF clock selection.

| Source | lo_mode | EXT | INT | CMLSEL | QVCO enable |
|---|---:|---:|---:|---:|---:|
| External passive | 1 | 1 | 0 | 0 | 0 |
| External CML | 3 | 1 | 1 | 1 | 0 |

Both v9 width-aware decks selected the passive path. Those turn-off
measurements cannot qualify or disqualify the buffered driver. See
analog/timing/lo_ext.spice for the two input pairs. The SPI test uses
analog stubs and cannot measure driver swing or analog clock lock.

### Connected receiver diagnostics

Run from this directory with OPENBLAS_NUM_THREADS=1. Use a fresh path
for each solve. The scripts require the same local image as rf-startup.

```sh
python3 -B stages.py
python3 -B check_receive.py --test
python3 -B receive.py /tmp/rx-cml-op cml plus op
bash ac.sh /tmp/rx-cml-op
python3 -B check_receive.py --archive /tmp/rx-cml-op
python3 -B check_receive.py evidence/cml-plus-op
```

The SPARSE DC solve for buffered mode gives 1.61218–1.61220 V at the
four filter injection nodes. This tests initialization only. The first
KLU attempt encountered a singular matrix and was stopped. The decks
use the v9 nominal ideal LO or matched maximum contact loads with passive
or CML control. The historical external source amplitude is 2 V peak
per leg open circuit. Board drive limits remain unverified.

For transient experiments use `screen` or `settled` instead of `op`,
and ../rf-startup/run.sh instead of ac.sh. The latter observation mode
discards 1 µs with the receiver already enabled. The controls are
`plus`, `minus` and `mute` at 2405 MHz, 2395 MHz and zero signal.
All use a synthetic 40 MHz ADC clock and ideal supplies. The input
is a sine, the Q LO lags I by 90°, so upper-sideband Q leads I by 90°
after real multiplication. The switch check samples each period at
8 ps spacing and measures gate voltage relative to the lower terminal.
It cannot certify leakage. No DC result qualifies a transient or R5.

The passive and ideal DC controls also settled within 1.61217–1.61220 V.

### Direct ADC results

Run `python3 -B capture.py` to regenerate all three input decks, verify
the raw trace hashes and decode both channels. The 40 MS/s tests retain
24 conversions per channel after eight discarded samples. Each active
channel receives a 0.400 V peak differential input. The 5 MHz bin covers
three periods. The phase column reports Q relative to I.

| Injection | I peak (codes) | Q peak (codes) | Phase |
|---|---:|---:|---:|
| Positive | 224.95 | 224.62 | −89.994° |
| Reversed | 224.95 | 224.95 | +90.000° |
| Muted | 0 | 0 | undefined |

Both active cases peak at 5 MHz. The muted response alternates between
−16 (A) and −14 (B) for both channels in all 24 retained samples. Its
mean is −15 and it contains an interleave component at 20 MHz. Do not
interpret the zero 5 MHz component as a noise or linearity measurement.
The stimulus bypasses the RF and filter chain. The clock is ideal.
This establishes an injection control only. R3 requires DAC loopback
and ≥4 ENOB. R5 needs the connected receiver and actual clock.

### Front end isolation

`front.py` stops before the extracted filter and ADC. It retains both
mixers, RF input, LNA, and the chosen LO path. Four 1 pF loads replace
the downstream circuit. This is a diagnostic for finding the earliest
failing signal boundary. The 4 ns CML pilot checks the saved vectors and
simulation path only. Its peak-to-peak values include startup.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B front.py evidence/front-cml-plus-pilot-0
python3 -B front_compare.py --test
python3 -B front.py /tmp/front-cml-plus cml plus settled 0
bash front_run.sh /tmp/front-cml-plus
python3 -B front.py --archive /tmp/front-cml-plus
# Repeat in fresh directories for minus and mute before comparing.
python3 -B front_compare.py cml settled 0
```

The settled experiment delays the RF source by 1 µs with the LO running
and the receiver already enabled. It measures 1.24–1.84 µs, spanning
three 5 MHz cycles and 1,440 LO cycles. The screen uses 240–840 ns
without the delay. Both retain 8 ps samples. The peak bin check covers
the first 24 non-DC bins (through 40 MHz). The test checks sideband
sign, ±10° phase error and the 5 MHz amplitude relative to mute on
both channels. Each of the eight banks must reach ≤0.50 V gate drive
relative to the lower terminal in every measured LO cycle. This sampled
test leaves leakage open.

Use ideal, passive or cml. The external source starts at the historical
4 Vpp open-circuit setting. Negative trims from −0.5 to −2 dB in
0.5 dB steps model B31 attenuation. The current package has no
requalified B3 window. These levels are simulation inputs only.

### Settled mixer observations

Each row uses a 1 pF load per output and the three-cycle interval above.
The amplitudes are differential peak values at 5 MHz. The last columns
count switch paths with any missed cycle and show the largest per-cycle
minimum gate drive across all paths. These measurements omit the filter,
ADC and recovered clock. They cannot establish R5 or leakage.

| LO | RF MHz | I mV | Q mV | Q − I | Paths missing off | Worst minimum V |
|---|---:|---:|---:|---:|---:|---:|
| Ideal | 2405 | 161.43 | 161.50 | +91.27° | 0/8 | 0.4622 |
| Ideal | 2395 | 159.81 | 159.88 | −93.36° | 0/8 | 0.4622 |
| Ideal | Muted | <0.000001 | <0.000001 | — | 0/8 | 0.4588 |
| Buffered mode 3 | 2405 | 140.79 | 153.49 | +87.70° | 8/8 | 0.6407 |
| Buffered mode 3 | 2395 | 140.01 | 152.47 | −92.56° | 8/8 | 0.6404 |
| Buffered mode 3 | Muted | 0.00589 | 0.00799 | — | 8/8 | 0.6369 |
| Buffered mode 3, −0.5 dB | 2405 | 140.50 | 153.01 | +87.67° | 8/8 | 0.6439 |

At nominal drive both LO configurations recovered the 5 MHz beat above
mute on both channels and reversed quadrature within ±10°. The first
failed mixer criterion was switch turn-off. Every buffered path missed
every measured cycle with either tone and with mute. The ideal runs
had zero misses. The single attenuated upper-tone run at approximately
3.776 Vpp open circuit per leg slightly increased the worst minimum.
It did not restore turn-off. No attenuated reversal or mute is claimed.

Run `python3 -B front_compare.py ideal settled 0` for the passing control.
The same command with `cml` reports 24 failures, one per path per
stimulus. The parent replay checks that exact failure set. Use
`python3 -B front.py evidence/front-cml-plus-settled--0.5` for the
attenuated case.
