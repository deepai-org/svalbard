# RF TX packet check on the 813-net route

RFT-03 remains open. The 16 ns carrier table uses the final routed DAC loads and a 2 ps maximum step with trapezoidal integration. The negative-I Gear control stalled. The 13 other matched carrier simulations differ by at most 0.0082 dB and 0.0181 degrees between solvers. Relative to 30 mV drive, gain at 1.8 V falls by 2.85 dB on v9 and 7.93 dB on v8. The smaller gain drop at high drive does not establish packet linearity.

At 0.50 V RMS command, all six routed filter codes miss the −10 dBm power requirement. Code 3 meets the EVM target at −27.76 dB but delivers −13.20 dBm. At the same command and code 0, replacing the v8 filter loads with v9 loads on the v9 carrier improves EVM from −23.37 to −25.63 dB and power from −12.32 to −11.76 dBm. See final-filter-contrast.json for the complete comparison.

| Code | RMS command at −10 dBm (V) | EVM (dB) | Mask margin (dB) |
|---|---:|---:|---:|
| 0 | 0.6401 | −20.07 | −31.50 |
| 1 | 0.6372 | −20.16 | −0.90 |
| 2 | 0.6754 | −19.07 | +1.77 |
| 3 | 0.7946 | −16.78 | +6.89 |

All four solutions stay inside the carrier table and miss the −27 dB EVM limit. Codes 7 and 15 reached only −11.24 and −14.36 dBm at the 1.10 V upper endpoint. This test samples the boundary and does not exclude other operating points.

From scratch/v9/rf-tx run `python3 power-boundary.py filter-codes/ground-link` to reproduce power-boundary.jsonl. Run `python3 filter_contrast.py filter-codes/ground-link/trap-sweep` to reproduce the numerical matrix. The archive compresses packet data losslessly so input paths and hashes differ from the original staging manifests. The fixed-command directory uses v8 filters. The routed-command directory uses v9 filters. Its v9b-filter files solve for the v8 reference power of −9.375 dBm.
