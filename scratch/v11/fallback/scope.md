# v11 review of the v9 fallback layouts

Use this document with the original ERRATA.md and LEDGER.md for each
chip. The following tables apply only to the two v9 GDS digests below.
The checks compare the original reports against their v10 supplement
hashes and regenerate the changes to the current risk register.

Both owners froze geometry at the published v9 layouts. The widened
keepers broke the wired FF latch in a short open-loop test. With the
loop active, the longest measured TT gap between PH0 rises was 53.899 ns
on the original and 30.795 ns with the proposed change. CKP0 also paused.
The candidate missed the sustained-clock gate and was never substituted
into either release. The RF FF startup trace showed all eight nodes low
during early bias startup, a different initial state from the wired latch.

## Open electrical gates and bring-up limits

| Chip | Gate | Current evidence limit |
|---|---|---|
| Both | TIM-04 | Regulated startup, sustained divided frequency and legal restart remain unqualified. |
| Both | PWR-12 and PWR-13 | Retain the 0.3 V/µs slew limit and external reset through power-up. The common pad and RTL tests omit brownout and full die POR behavior. |
| Both | INT-04 | Commit CLK_OBS off between different sources. Start with divider code 2 on sources 8 and 14. Confirm frequency before enabling payload. |
| Wired | WRX-23, TIM-13 and WRX-01 | Clock acquisition, phase spread and receiver first light remain open. The 10,000-bit n5 diagnostic missed 4,290 bits. The nominal TX eye still fails WTX-08. |
| RF | CNV-09 and R3 | The direct ADC switch selects the mixer. The proposed DAC loopback is absent. Separate observation and injection give no loopback ENOB. |
| RF | R5 and LO-05 | Both signed channels exceeded mute with Q−I +88.02° and −90.66°. The alternate clock averaged 37.24 MHz with LOCK low. All eight switch banks missed turn-off. R5 and XT-08 remain open. |
