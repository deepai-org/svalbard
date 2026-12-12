# Distributed LO sensitivity

Run `python3 check.py` from a full checkout to regenerate the min and max simulation inputs. The SHA-256 files identify the decks launched for the two runs. The audit reads each generated SPICE tree back, verifies the driver paths to both loads and sums the capacitors against the SPEF totals. It also removes the first resistor and requires rejection.

The four 22 fF wires in the nominal contact deck are replaced together. Each reciprocal LO coupling is counted once. Coupling to other nets is grounded. The RX mixers are connected at their extracted terminals. The TX end retains the nominal dummy transistor loads. The RF and baseband networks stay at maximum RC in both runs. The maximum SPEF is shared with the TX replay.

The networks come from the unfilled routed candidate. OpenRCX resistance on wide wires can overestimate the width-aware values. Use these decks to check sensitivity to the wire model. They cannot establish a bonded operating range or a worst-case bound.
