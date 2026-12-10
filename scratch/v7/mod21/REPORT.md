# MOD-21 receiver input mesh extraction

Extracted the published v6 I and Q mixer and baseband filter GDS with the diag recipe in `scratch/reviews/rc_audit/rcx.py`. The adjacent JSON records identify the GDS by SHA-256, the Magic container by immutable ID, selection thresholds, supply treatment and capacitance checks. Each input file reports effective resistance in ohms from the macro port to an individual extracted device terminal, with other terminals open. `measure.py` computes these values from the diagonal of the inverse grounded conductance matrix. These are DC path measurements. The resulting loaded gain, phase and noise depend on the device impedances and frequency.

| Input | Terminal count per polarity | Positive range (Ω) | Negative range (Ω) |
|---|---:|---:|---:|
| rxmix RF | 12 | 10.684–17.496 | 10.675–17.448 |
| bbfilter RX | 15 | 47.573–63.972 | 48.165–65.906 |
| bbfilter TX | 6 | 145.633–148.221 | 152.104–154.692 |

The I and Q copies return identical values. The baseband TX input has the largest port resistance; the RX input also reaches the lower end of the LNA resistance range. Carry the extracted filter inputs into the receiver/transmitter chain simulations when assessing their performance impact.

## Loaded input comparison

The same four full-mesh netlists were simulated at tt, 3.3 V, 27 °C. The control replaces only the extracted resistor segments connecting nodes of the driven input port with 1 mΩ per segment. It preserves device models, all capacitances, other signal routing and supplies. Each polarity is driven differentially. The I and Q copies agree within 0.001 dB.

| Macro and mode | Comparison metric | Loss from input-route resistance |
| --- | --- | --- |
| Baseband filter RX | Differential gain at 10 kHz / 20 MHz, reset Q trim, 1 pF per output leg | 0.016 / 0.019 dB |
| Baseband filter TX | Same measurements, TX direction | 0.043 / 0.051 dB |
| Mixer, LO positive / negative | Source-to-switch-output differential gain at 2.45 GHz with 300 Ω and 4 pF in series per RF input leg | 0.189 / 0.128 dB |

The mixer result uses two fixed LO states (2.81/2.07 V and the reverse). Conversion gain and noise with a switching LO remain unmeasured in this comparison. Filter bandwidth stayed near 14.04 MHz in RX and 14.03 MHz in TX. The maximum 3 dB bandwidth shift was 2.3 kHz. The measured input routing makes a small contribution to signal loss under these loads, including on the higher-resistance TX filter input.

[Per-case results and bench templates](loaded-ac.json) include netlist and waveform digests. To replay a template, replace the PDK directory and block-name tokens, place the indicated full mesh or input-resistance control at its include path, and run ngspice with `set ngbehavior=hs` in the working directory’s .spiceinit.
