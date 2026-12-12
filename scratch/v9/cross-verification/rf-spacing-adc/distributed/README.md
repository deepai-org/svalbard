# Distributed LO sensitivity

Run `python3 check.py` from a full checkout to regenerate the min and max simulation inputs. The SHA-256 files identify the decks launched for the two runs. The audit reads each generated SPICE tree back, verifies the driver paths to both loads and sums the capacitors against the SPEF totals. It also removes the first resistor and requires rejection.

The four 22 fF wires in the nominal contact deck are replaced together. Each reciprocal LO coupling is counted once. Coupling to other nets is grounded. The RX mixers are connected at their extracted terminals. The TX end retains the nominal dummy transistor loads. The RF and baseband networks stay at maximum RC in both runs. The maximum SPEF is shared with the TX replay.

The networks come from the unfilled routed candidate. OpenRCX resistance on wide wires can overestimate the width-aware values. Use these decks to check sensitivity to the wire model. They cannot establish a bonded operating range or a worst-case bound.

## 4 Vpp per leg results at TT

Run `python3 replay_balance.py` from the parent directory. It checks both inputs, replays the ADC frames and remeasures switch drive and differential LO fundamentals from 80 to 180 ns. The phase error is relative to a 90° Q lag. Synthetic controls cover gain, phase and reversed quadrature.

| LO wiring | I fundamental Vpp | Q fundamental Vpp | Q/I dB | Phase error | Highest cycle minimum V |
|---|---:|---:|---:|---:|---:|
| 22 fF per wire | 0.961 | 0.982 | 0.187 | −0.138° | 0.617 |
| Distributed min | 0.533 | 0.626 | 1.388 | +4.209° | 0.743 |
| Distributed max | 0.299 | 0.387 | 2.240 | +2.443° | 0.803 |

All eight paths missed the 0.50 V turn-off test in every measured period for every model. The ADC returned the same four codes at both corners as with nominal wires. These codes do not establish switching or RF fidelity.
