# First DRC-clean v7 LNA metal trial

Apply `first-clean-overlay.gds` to the released macro source using `apply_overlay.py BASE OVERLAY OUTPUT`. The overlay was obtained by geometric subtraction of the v6 GDS. Flattened comparison found identical outline and text labels, zero removed area on every layer, and additions only on M2–M5 and their vias. No active, passive-device, implant or MIM marker geometry changed.

The v6 standalone full-mesh bench uses 27 °C, 3.30 V, reset tank code 9, the v6 tank and degeneration models, and the same 100 kΩ differential output loads. At 2.45 GHz the tank differential gain improved from 0.572 to 2.089 V/V. The I-output differential gain improved from 0.477 to 1.590 V/V. The trial passed Magic full DRC, KLayout DRC and unique Netgen read-back LVS against the released LNA LVS reference.

The first clean candidate fails the RFR-18 comparison with the v6 full mesh. On the RF_max coupled bond model at ff, 3.35 V and 32 °C, with 1.70 nF decoupling and 0.03 Ω ESR, the 5 MHz–1 GHz sweep returned minimum real common-mode impedance of 5.043 Ω in RX and 4.172 Ω in duplex. The corresponding v6 values were 12.034 Ω and 10.815 Ω. Both mixer switch states were evaluated. See `first-clean-comparison.json` for values and result hashes.

At tt the matched LNA-only noise figure with the noiseless equivalent mixer load improved from 16.074 to 9.787 dB on the same board network. This test measures the LNA contribution. The conversion-chain test includes both switched mixers. The released v6 macro remains the fallback.
