# v8 RF chain evidence

## Receiver linearity

The receiver uses a 100 Ω differential source and the v7 board match. The model includes the extracted pad, released top-level route impedances, tank and degeneration inductors, the shipped LNA capacitance extraction with gate resistance, and the extracted mixers and TIAs. The LO is a sinusoidal approximation to the loaded swing. The full distributed LNA resistance and common-mode stability remain under RFR-19. Input power is available power per tone into a matched load.

From this directory, run `python3 rx_metrics.py rx-waveforms --levels -36 -30 -24 -18` to regenerate `rx-tt-two-tone.json`. The analysis interpolates 500 ns beginning at 50 ns on a 10 ps grid and measures both I and Q. The geometric mean of the 4 and 6 MHz tone amplitudes is the reference for the larger of the 2 and 8 MHz products. At −36 through −18 dBm per tone, both fundamentals grow linearly while the spur slopes range from 0.85 to 0.97 dB/dB. The reported apparent intercepts depend on drive. These data leave the −10 dBm IIP3 requirement open.

## Transmitter modulation

The transmitter combines static differential DAC code tables, separate extracted complex I/Q filter responses with route loading, and carrier phasors from large-signal mixer, summer, driver, balun and pad transients. Signed 30 mV drives on each axis measure the complex Q/I gain. Larger drives use a radial interpolation of the measured I-axis response. This assumes that the small-signal quadrature correction also describes larger mixed-axis drives. A true modulated transient would also test memory effects and amplitude-dependent quadrature.

The carrier file contains the real 50 Ω load voltage. Each tabulated phasor uses six periods at 2.44 GHz; the adjacent-window check shifts this window by one period. For ramped drives the stimulus reaches its final value at 4 ns. The reconstructed packet uses the repository HE20 stimulus and digital shaping. EVM uses per-subcarrier equalization. Power includes carrier leakage. The two ACLRs are reported by signed RF offset. A negative mask margin means a spectral limit was exceeded. An above-table fraction of zero means the complete packet lies within the measured AM-AM/PM drive span.

The deck and input hashes identify the extracted models. The tx-carrier manifest hashes the original uncompressed carrier traces; rx-waveforms/sha256.json hashes the uncompressed two-tone traces. Both metric readers also accept the archived gzip files.

### HE20 using the 8 ns carrier table

Both released DAC transfer curves are monotonic at all 11 sampled codes at tt, 27 °C, 3.3 V. The 15 command scales range from 0.01 to 0.70 V. For example, regenerate the calibrated 0.70 V case from this directory with:

```sh
python3 tx_metrics.py tx-carrier dac/released-dac-i.json dac/released-dac-q.json --filters filter --levels 0 .01 .02 .03 .1 .2 .4 .7 .9 1 1.2 1.5 --rms .70 --calibrate-iq
```

At this drive, the estimated mean load power is −8.22 dBm, EVM is −16.69 dB and the mask misses by 30.00 dB. Neither calibrated nor uncalibrated operation meets the joint MCS7 targets at any sampled command scale. The two 16 ns checks at 0.20 and 0.70 V changed carrier power by +1.54 and +0.77 dB, respectively. A fully settled table is needed to quantify sensitivity of the packet numbers. These envelope estimates use the simulated load and filter models and the repository digital shaping assumptions. No board or silicon measurements are included.
