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
