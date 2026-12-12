**RFT-03 routed packet simulation at TT.** The DAC and baseband loads use DEF `7de6a920` and maximum-corner SPEF `c9e921ee`. The HE20 MCS7 screen requires mean power ≥ −10 dBm, EVM ≤ −27 dB, both ACLRs ≥ 28 dB, mask margin ≥ 0 dB and full carrier table coverage at one operating point.

The first point for each filter code uses a 0.50 V RMS command. The second targets −10 dBm or reports the 1.10 V endpoint when power falls short. The screen uses unrounded measurements. DAC clipping is included.

| Code | RMS (V) | Power (dBm) | EVM (dB) | Lower / upper ACLR (dB) | Mask margin (dB) | I / Q clipping | Outside table | Joint screen |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 0.5000 | -11.76 | -25.63 | 31.53 / 31.40 | -31.68 | 0.43% / 0.84% | 0.0000% | fail |
| 0 | 0.6401 | -10.00 | -20.07 | 25.92 / 25.77 | -31.50 | 2.75% / 3.88% | 0.0000% | fail |
| 1 | 0.5000 | -11.73 | -26.29 | 33.14 / 33.36 | 0.31 | 0.43% / 0.84% | 0.0000% | fail |
| 1 | 0.6372 | -10.00 | -20.16 | 28.22 / 28.67 | -0.90 | 2.68% / 3.81% | 0.0000% | fail |
| 2 | 0.5000 | -12.12 | -26.63 | 35.34 / 35.29 | 3.42 | 0.43% / 0.84% | 0.0000% | fail |
| 2 | 0.6754 | -10.00 | -19.07 | 31.06 / 31.08 | 1.77 | 3.74% / 4.96% | 0.0000% | fail |
| 3 | 0.5000 | -13.20 | -27.76 | 38.08 / 38.06 | 10.00 | 0.43% / 0.84% | 0.0000% | fail |
| 3 | 0.7946 | -10.00 | -16.78 | 34.24 / 34.13 | 6.89 | 7.58% / 9.32% | 0.0000% | fail |
| 7 | 0.5000 | -16.43 | -26.51 | 49.35 / 49.23 | 19.89 | 0.43% / 0.84% | 0.0000% | fail |
| 7 | 1.1000 | -11.24 | -13.05 | 46.33 / 46.30 | 16.86 | 19.79% / 22.42% | 0.0000% | fail |
| 15 | 0.5000 | -19.86 | -25.49 | 62.57 / 62.55 | 32.42 | 0.43% / 0.84% | 0.0000% | fail |
| 15 | 1.1000 | -14.36 | -13.07 | 62.51 / 62.42 | 32.27 | 19.79% / 22.42% | 0.0000% | fail |

0 of 12 simulated points passed the joint screen. Boundary data SHA-256 `a5f7a120292fe432aa122ff4e8bf9a009864e6b9b133c0b48fcda56d0e70722c`.
