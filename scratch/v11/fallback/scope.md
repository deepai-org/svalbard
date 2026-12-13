# v11 review of the v9 fallback layouts

Use this document with the original ERRATA.md and LEDGER.md for each
chip. The following tables apply only to the two v9 GDS digests below.
The checks compare the original reports against their v10 supplement
hashes and regenerate the changes to the current risk register.

## Open electrical gates and bring-up limits

| Chip | Gate | Current evidence limit |
|---|---|---|
| Both | TIM-04 | Regulated startup, sustained divided frequency and legal restart remain unqualified. |
| Both | PWR-12 and PWR-13 | Retain the 0.3 V/µs slew limit and external reset through power-up. The common pad and RTL tests omit brownout and full die POR behavior. |
| Both | INT-04 | Commit CLK_OBS off between different sources. Confirm frequency before enabling payload. |
| Wired | TIM-13 and WRX-01 | Phase spread and receiver acquisition remain open. |
| RF | CNV-09 and R3 | The direct ADC switch selects the mixer. The proposed DAC loopback is absent. Separate observation and injection give no loopback ENOB. |
| RF | R5 and LO-05 | Connected signed captures with a verified clock and leakage qualification remain open. |
