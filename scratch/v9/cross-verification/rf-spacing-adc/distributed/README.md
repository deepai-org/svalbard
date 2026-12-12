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

### Width-aware DC sensitivity inputs

Run `python3 check_match.py` to rebuild the four three-terminal resistor networks from the archived routed DEF, macro pin rectangles and the route gate's sheet and via resistance model. The maximum of the three pairwise resistances on each net must agree with strict.json. RX paths are 95.95–102.63 Ω and TX paths are 267.08–272.16 Ω. The resistances between RX and TX agree with the sum through the LO source within 0.001 Ω.

For each distributed corner, scale the resistors along each of the eight branches by the ratio of its DC target to its extracted resistance. Check all twelve pairwise distances independently and require the original resistances to fail that check. Only the resistor values change. The capacitance, coupling and device models are unchanged. Matching endpoint DC values does not identify the exact distribution of resistance or establish AC accuracy.

## Loaded results with matched DC paths

Run `OPENBLAS_NUM_THREADS=1 python3 replay_matched.py` from the parent directory. The replay checks the resistance targets and input hashes against the corresponding original run, then remeasures each trace and ADC frame. Each test uses 4 Vpp per leg at TT and 240 periods from 80 to 180 ns.

| Capacitance corner | I fundamental Vpp | Q fundamental Vpp | Q/I dB | Phase error | Highest cycle minimum V |
|---|---:|---:|---:|---:|---:|
| Min | 0.621 | 0.675 | 0.726 | +3.353° | 0.710 |
| Max | 0.600 | 0.661 | 0.849 | +4.129° | 0.716 |

Both runs missed the 0.50 V turn-off limit on every measured cycle for every path. The four ADC codes per channel stayed unchanged. The amplitude mismatch decreased relative to default extracted resistance at both corners. Matching DC paths did not restore switching.
