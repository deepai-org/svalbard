# RF supply cross-check

Run `python3 check_rf_supply.py /tmp/v9b-route-staging/rf813-ground-link` on the staging host. The K2 check on d1209c1b reports zero supply failures and 173 NOINST warnings. Its transform lookup does not find those instances. The supplemental audit compares terminal probes extracted from d1209c1b and 124fe0f8, the independently extracted raw layout smoke netlist and the design intent in nets.json. Cluster numbers are local to each extraction.

All 166 flagged I/O pins resolve to the expected domain (33 VDD and 133 VSS), including in the independent raw smoke netlist. The other seven are antenna diode A pins, one per switched rail. Each probe shares a single connected component with all intended rail loads. The raw smoke netlist independently connects those loads to the appropriate switch outputs, including both RF TX switches. It omits the diodes themselves.

The probes cover 367 groups on ten distinct domains. Three hooks absent from the frozen-route probe set are checked in the raw smoke netlist only (atb1_leaf46.VDD, atb1_leaf52.VDD, txmix_q.VSS). The unfilled K2 result and the filled probe comparisons have different coverage. Six report mutations must be rejected per stream. They supplement the separate physical K2 break, short and current-density controls.
