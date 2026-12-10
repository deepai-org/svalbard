# v8 RF chain evidence

## Receiver linearity

The receiver uses a 100 Ω differential source and the v7 board match. The model includes the extracted pad, released top-level route impedances, tank and degeneration inductors, the shipped LNA capacitance extraction with gate resistance, and the extracted mixers and TIAs. The LO is a sinusoidal approximation to the loaded swing. The full distributed LNA resistance and common-mode stability remain under RFR-19. Input power is available power per tone into a matched load.

From this directory, run `python3 rx_metrics.py rx-waveforms --levels -36 -30 -24 -18` to regenerate `rx-tt-two-tone.json`. The analysis interpolates 500 ns beginning at 50 ns on a 10 ps grid and measures both I and Q. The geometric mean of the 4 and 6 MHz tone amplitudes is the reference for the larger of the 2 and 8 MHz products. At −36 through −18 dBm per tone, both fundamentals grow linearly while the spur slopes range from 0.85 to 0.97 dB/dB. The reported apparent intercepts depend on drive. These data leave the −10 dBm IIP3 requirement open. The matched zero-input and single-tone controls isolate cross-products by complex phasor subtraction. Run `python3 rx_mixed.py rx-waveforms --levels -30 -24 -18` to reproduce `rx-tt-mixed.json`. The larger isolated product is −81.56, −77.16 and −70.60 dBc at −30, −24 and −18 dBm per tone. The 2 MHz product grows at 1.73 and 2.09 dB per input dB across the two intervals. The corresponding 8 MHz slopes are 2.43 and 3.32. This spread limits an intercept extrapolation. The stronger two-tone runs at −12/−6 dBm and single-tone runs at −6/0 dBm reached ngspice’s minimum transient timestep before 0.38 ns. The measurement window starts at 50 ns, so these four runs supply no additional compression or intercept bound. See `rx-high-drive-solver.json`.

## Transmitter modulation

The transmitter combines static differential DAC code tables, separate extracted complex I/Q filter responses with route loading, and carrier phasors from large-signal mixer, summer, driver, balun and pad transients. Signed 30 mV drives on each axis measure the complex Q/I gain. Larger drives use a radial interpolation of the measured I-axis response. This assumes that the small-signal quadrature correction also describes larger mixed-axis drives. A true modulated transient would also test memory effects and amplitude-dependent quadrature.

The carrier file contains the real 50 Ω load voltage. Each tabulated phasor uses six periods at 2.44 GHz; the adjacent-window check shifts this window by one period. For ramped drives the stimulus reaches its final value at 4 ns. The reconstructed packet uses the repository HE20 stimulus and digital shaping. EVM uses per-subcarrier equalization. Power includes carrier leakage. The two ACLRs are reported by signed RF offset. A negative mask margin means a spectral limit was exceeded. An above-table fraction of zero means the complete packet lies within the measured AM-AM/PM drive span.

The deck and input hashes identify the extracted models. The tx-carrier manifest hashes the original uncompressed carrier traces; rx-waveforms/sha256.json hashes the uncompressed two-tone traces. Both metric readers also accept the archived gzip files.

### HE20 using the 8 ns carrier table

Both released DAC transfer curves are monotonic at all 11 sampled codes at tt, 27 °C, 3.3 V. The 15 command scales range from 0.01 to 0.70 V. For example, regenerate the calibrated 0.70 V case from this directory with:

```sh
python3 tx_metrics.py tx-carrier dac/released-dac-i.json dac/released-dac-q.json --filters filter --levels 0 .01 .02 .03 .1 .2 .4 .7 .9 1 1.2 1.5 --rms .70 --calibrate-iq
```

At this drive, 0.00553% of calibrated samples exceed the 1.50 V endpoint (peak 1.595 V). The estimated mean load power is −8.22 dBm, EVM is −16.69 dB and the mask misses by 30.00 dB. Neither calibrated nor uncalibrated operation meets the joint MCS7 targets at any sampled command scale. The two 16 ns checks at 0.20 and 0.70 V changed carrier power by +1.54 and +0.77 dB, respectively. The corresponding 16 ns screen is reported below. These envelope estimates use the simulated load and filter models and the repository digital shaping assumptions. No board or silicon measurements are included.

Across these command scales, the calibrated mask reaches its minimum at +30.859375 MHz and the uncalibrated mask at −31.171875 MHz. Both lie beyond the adjacent-channel integration bands. At +30.859375 MHz the first image of a 40 MS/s DAC mirrors 9.140625 MHz. The ideal zero-order hold gives a −10.57 dB image-to-signal ratio. The extracted I and Q filter magnitudes at the image exceed their magnitudes at the mirrored in-band frequency by 0.44 and 2.28 dB, respectively. This supports checking DAC images and the test-board reconstruction response at ±31 MHz. See `tx-first-image-check.json`.

The high-gain pulsed blocker uses the same −42 dBm wanted and −15 dBm blocker. It ramps off between 1050 and 1051 ns. The 166.67 ns wanted-tone windows ending 167 and 250 ns later show +2.173 and +0.010 dB gain changes. By the 250 ns endpoint, TIA DC shifts are −3.64/−0.65 µV. RF-RX-RECOV also specifies every gain state, higher blocker levels and ADC offset. Regenerate this case with `python3 rx_recovery.py rx-waveforms/recovery.dat.gz`.

### HE20 using the 16 ns carrier table

At 0.50 V command scale, after nominal host I/Q correction, the peak radial drive is 1.389 V, within the 0–1.8 V measurement table. The 50 Ω load sees −9.375 dBm, EVM is −19.334 dB, lower/upper ACLR is 27.03/26.92 dB and the mask margin is −30.06 dB. The best calibrated EVM among fully interpolated packets is −25.04 dB at −18.30 dBm. This confirms the MCS7 miss after extending the carrier simulation from 8 to 16 ns. See `tx-tt-packet-16ns.json`.

```sh
python3 tx_metrics.py tx-settling dac/released-dac-i.json dac/released-dac-q.json --filters filter --levels 0 .03 .1 .2 .4 .7 .9 1 1.2 1.5 1.8 --rms .50 --calibrate-iq
```

The 1.8 V endpoint bounds every packet sample across all 15 command scales in both calibration modes. None of these 30 settled screens met the joint MCS7 limits.
