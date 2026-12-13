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
