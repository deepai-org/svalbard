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
