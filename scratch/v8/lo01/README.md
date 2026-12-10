# LO-01 on pt_rf-v7

Streamed GDS SHA-256 a908d2656347c5a0a501b1ceca4044a1fc52ba65ebcb20a629a02f7edd874209. Coordinates below are micrometres. The top bounding box starts at (0,0). KLayout readback gives the QVCO transform r0 (2939,1527.52) and its pt_spiral_ind children r90 (-189,233.6) and m45 (351.4,233.6). The winding generator defines the local origin at the centre of its 290 µm outer turn. Leads extend beyond the outer turn.

| Spiral | West-edge clearance | y | Nearest RF_RX opening Δy | Nearest RF_TX opening Δy |
|---|---:|---:|---:|---:|
| West | 2750.0 | 1761.12 | 61.38 | 2593.38 |
| East | 3290.4 | 1761.12 | 61.38 | 2593.38 |

Both RF pairs have opening centres at x=58 (layer 37/0). TX y=4354.5 and 4565.5; RX y=1822.5 and 2033.5. The nearest point of the streamed RF driver bounding box (462,4061;1024.85,4311.66) is 2.87 mm from the west spiral centre. The off-die PA location depends on the board. The 1.7 mm west clearance and 1.0 mm TX along-edge spacing pass. RX misses its 1.0 mm along-edge minimum by 938.62 µm.

The bond.py screen integrates the magnetic field of two straight coplanar outward bonds with opposite RF currents over the three square turn centre lines. At 2.45 GHz, the extracted-QVCO calibration in scratch/reviews/integration-m23.md §6 gives 0.71 × f0 × induced voltage / (2 × 1.42 V). For lengths 1.5, 2.4 and 3.5 mm, the largest estimated one-sided pulling range across both spirals is 3.56 kHz for TX at 35 mA peak, and 1.53 kHz per mA peak for RX. At 2.4 mm the west spiral estimates are 2.25 kHz TX and 1.35 kHz/mA RX. These values describe magnetic pickup for the assumed bond directions. Package return currents, actual three-dimensional wire shapes, paddle shielding, LO leakage, substrate and rail coupling require separate characterization. RX aggressor current is unspecified. Keep LO-01 open and retain external LO for first light.
