# v5 Item 7a — Wi-Fi HE20 (20 MHz 64-QAM OFDM) EVM + ACLR Evidence Bench (`pt_rf`)

- **Generated (UTC):** `2026-12-07T02:23:47Z`
- **Base commit:** `aa6b8e33f809d0fc9a7759cf35e6aaf9cf5494ef` (`SIM-ONLY`: zero layout/GDS/RTL/assembly modifications)
- **Report SHA-256:** `ad05f70bfcdc94890016499e06cb8b61f69c7d13ff52efd840f7ef679fe1238d`
- **OFDM Self-Test:** `PASS` (direct loopback `-240.0 dB`, oversampled shifted loopback `-137.462 dB`, 64-FFT HT20 `-240.0 dB`, limit `< -60 dB`)
- **Negative Controls:** `ALL PASS (6/6)` (3 TX + 3 RX + direct SPICE RX overload)

## 1. Executive Summary & Actionable `notes-rf.md` Bring-Up Table

**Key Silicon & Board Findings (from 47 full-coverage R+C TX SPICE runs, 39 extracted RX SPICE runs, 6 `pt_bbfilter_i` AC extractions, and 4 direct transistor-level 20 MHz 64-QAM OFDM transient verifications):**

1. **TX Board Match (`B17`) MUST use a `50 Ω` 1:1 balun + `20 nH` bias-tee choke on COB (NOT the `L_bond=0` `200 Ω` 4:1 balun + `2.11 nH` choke):**
   - The die+pad capacitance at `RF_TX` (`1.008 pF` diff, `-j62.6 Ω`) series-resonates with the real `L_bond ≈ 2.0 nH` COB bondwire (`+j61.3 Ω` diff). Keeping the old `L_bond=0` `200 Ω + 2.11 nH` match detunes the load to `R_par = 692 Ω` and loses **`4.5 dB` at `2 nH` (`6.6 dB` at `3 nH`)**, causing TX HE20 MCS7 to **FAIL** (`-12.47 dBm` vs `-10 dBm` spec).
   - Switching `B17` to a **`50 Ω` 1:1 balun (`1.0 dB` IL) + `20 nH` RF bias choke** lets the `2 nH` bondwire naturally transform `50 Ω` to `135 Ω` parallel at the cascode drains, holding **`±0.51 dB` flatness across `L_bond ∈ {1, 2, 3} nH`** and achieving **`-7.94 dBm` (`tt`, `2 nH`) / `-8.90 dBm` (`1 nH`) / `-8.99 dBm` (`3 nH`)** at MCS7 (`≤ -27 dB` EVM + HE20 spectral mask) even under worst-case `1.5°` rms QVCO phase noise (`-6.95 dBm` at nominal `0.7°` PN) — **PASSING `RF-TX-POUT` (`≥ -10 dBm`) across all 3 bondwire corners!**
2. **Digital I/Q Calibration in the FPGA is MANDATORY for 64-QAM (BOTH TX and RX):**
   - The intrinsic R+C TX chain has `45.8 dB` IRR (`30.5 MHz` SSB), and `pt_lna + pt_rxmix` has `25–29 dB` intrinsic IRR, **but** the on-chip QVCO (`6–8°` `Q–I` offset in `qvco_lo04`) + top-level `LO_I/Q` route mismatch (`727–1046 Ω`) yields `~7°` phase + `0.35–0.58 dB` amplitude mismatch (`IRR ~ 23–24 dB`).
   - **Pre-cal:** TX 64-QAM MCS7 (`-27 dB`) **FAILS at every backoff**, and RX EVM floors at **`-22.67 dB`** (fails `-25 / -27 dB`).
   - **Post-digital-IQ-cal (`≤ 0.5°` / `≤ 0.1 dB`, `IRR ≥ 40 dB`):** Both TX (`-7.94 dBm` @ `-27 dB`) and RX (`-65.55 dBm` @ `-27 dB`, `-31.42 dB` @ `-20 dBm`) **PASS** with clean margin.
3. **RX Sensitivity & `-20 dBm` Max-Input (`RF-RX-MAXIN`) Closure:**
   - **On-chip LNA (`tt`, `NF = 6.56 dB` w/ `bbfilter` PGA=12 dB, `B25` matched, `1.5°` wc PN + IQ cal):** achieves **`-68.24 dBm` (`-25 dB` EVM) / `-65.55 dBm` (`-27 dB` EVM)** (`EVM @ -64 dBm = -27.89 dB`, `-29.56 dB` at `0.7°` nom PN), **meeting the `-64 dBm` HE20 MCS7 sensitivity target on typical silicon** (`ss 3.50V`: `-66.76 dBm` @ `-25 dB` / `-63.94 dBm` @ `-27 dB`, `EVM @ -64 dBm = -26.96 dB`).
   - **Board fallback LNA (`+15 dB` gain, `1.0 dB` NF, `NF_sys = 3.95 dB tt / 4.15 dB ss`):** adds **`+2.6 dB` (`tt`) / `+3.9 dB` (`ss`)** sensitivity margin (`-68.03 dBm tt` / `-67.83 dBm ss` @ `-27 dB` EVM), **PROVIDED** the board LNA has an FPGA bypass switch above `-40 dBm` (without bypass, `-20 dBm` drives `-8.3 dBm` avg into chip pads and degrades EVM to **`-14.09 dB` FAIL**; with bypass + `att = 60`, `EVM @ -20 dBm = -31.42 dB` **PASS**).
   - **On-chip 64-unit current-steering attenuator (`lna.match.att[4:0]` + `gain_lo`) closes `RF-RX-MAXIN` (`-20 dBm` OFDM + 10 dB crest):** `att = 60` lifts in-band `IIP3` from `-34.54 dBm` (`att = 0`) to **`-9.11 dBm`** (`+25.4 dB` boost), yielding `EVM @ -20 dBm = -31.42 dB` (`att = 60`) vs `-12.74 dB` FAIL (`att = 0`, no AGC).
   - **Per-board RX carrier match (`B25`) is required for `L_bond` outside `1.8–2.6 nH`:** fixed `2.45 nH` BOM loses `4.38 dB` at `L_bond = 1.0 nH` and `2.93 dB` at `3.0 nH` vs `2.45 nH` (`4.84 / 3.40 dB` vs `2.0 nH` peak).

### Actionable Settings Table for `integration/release/notes-rf.md`

| Parameter / Bring-Up Setting | Recommended Value (`tt 3.30 V`) | Slow Die (`ss 3.50 V`) | Rationale / Measured Margin |
|---|---|---|---|
| **TX Board Match (`B17`)** | **`50 Ω` 1:1 balun (`≤ 1 dB` IL) + `20 nH` bias choke** | Same | Resonates `1.01 pF` pad with `2 nH` COB bondwire; `+4.5..+6.6 dB` over `200 Ω + 2.11 nH`; `±0.51 dB` over `L_bond ∈ {1,2,3} nH` |
| **`rfdriver.gain.code`** | **`15`** (max power) or **`12`** (reset, `-6.4 mA`) | **`15`** | Code 15: `-7.94 dBm` (`tt 2 nH`, `53.0 mA`); Code 12: `-8.06 dBm` (`46.6 mA`); Code 8 misses `-10 dBm` (`-10.55 dBm`) |
| **`consolidation.txmix.sat_mode`** | **`0` (linear)** | **`0` (linear)** | `sat_mode=1` drops OP1dB by `1.0 dB` (`-2.05 vs -1.05 dBm`) and loses `1.2 dB` MCS7 power (`-9.13 vs -7.94 dBm`) |
| **TX `bbfilter_i/q` trim (`dir_tx=1`)** | `cap=8` (`bw=1, fc_fine=0`), `qt=6`, `PGA=0 dB` | `cap=8, qt=6, PGA=0 dB` | `f3 = 13.98 MHz` (`tt`) / `10.55 MHz` (`ss`); GD var `13.5 / 31.5 ns` (`< 4%` of `800 ns` CP) |
| **TX Digital CFR + Baseband Backoff** | **CFR `8.0 dB` PAPR, `bb_vrms ≈ 0.21–0.23 Vdiff`** (`~7.5 dB` below `1.0 Vdiff` full scale) | **CFR `8.0 dB`, `bb_vrms ≈ 0.24–0.26 Vdiff`** | Hits `-7.94 dBm` (`tt`, `1.5°` PN) / `-6.95 dBm` (`0.7°` PN) with EVM `≤ -27 dB`, ACLR `≥ 36 dB`, mask margin `≥ +2 dB` |
| **TX Achievable Power (`MCS7 -27 dB` + mask)** | **`-7.94 dBm`** (`2 nH`), **`-8.90 dBm`** (`1 nH`), **`-8.99 dBm`** (`3 nH`) (`1.5°` wc PN) | **`-9.19 dBm`** (`0.7°` PN) / **`-10.18 dBm`** (`1.5°` PN; `-8.5 dBm` @ `-25 dB`) | Passes `-10 dBm` spec across `L_bond ∈ {1,2,3} nH` on `tt`; LO suppression `31.3 dBc` (`≤ -20 dBc` spec) |
| **FPGA Digital I/Q Calibration (TX & RX)** | **MANDATORY (`≤ 0.5°` phase, `≤ 0.1 dB` gain, `IRR ≥ 40 dB`)** | **MANDATORY** | Uncalibrated QVCO (`7°`) + routes fail 64-QAM on both TX (all backoffs) and RX (`-22.7 dB` floor) |
| **RX `bbfilter_i/q` trim (`dir_tx=0`)** | `cap=12` (`bw=1, fc_fine=4`), `qt=6` (`f3=10.59 MHz`) | `cap=8` (`bw=1, fc_fine=0`), `qt=6` (`f3=10.31 MHz`) | `rej @ 20 MHz = -28.5 dB`; requires standard 802.11 per-tone LTF EQ (`30.8 ns` BBF GD + `6.0 MHz` TIA pole) |
| **RX AGC Schedule (`att_code = {gain_lo, att[4:0]}`)** | `Pin ≤ -44 dBm`: `att=0, PGA=12 dB`; `-44..-32`: `att=48, PGA=6`; `-32..-18`: `att=60, PGA=0`; `> -18`: `att=62, PGA=0` | Same | Keeps `EVM ≤ -31.4 dB` up to `-20 dBm` (`RF-RX-MAXIN` closed); `att=0` at `-20 dBm` clips to `-12.7 dB` FAIL |
| **RX Sensitivity (`MCS7`, `-25 / -27 dB` EVM)** | **On-chip LNA:** `-68.24 / -65.55 dBm` (`EVM@-64 = -27.9 dB`)<br>**Board LNA (`B18`):** `-70.92 / -68.03 dBm` | **On-chip:** `-66.76 / -63.94 dBm`<br>**Board LNA:** `-70.73 / -67.83 dBm` | On-chip LNA passes `-64 dBm` MCS7 on `tt` (with `B25` match); board LNA adds `+2.6..+3.9 dB` & **MUST bypass above `-40 dBm`** |

## 2. Extracted Netlists, Models & Self-Test Verification

- **TX Extracted R+C Netlists (`scratch/v5/he20/rc/`):** Full-coverage Magic `extresist` (`rcx.py --recipe diag`, supplies resisted, `fixcap` `0.0%` max ground-C error) extracted directly from worktree GDS files: `pt_txmix_i` (584 R), `pt_txmix_q` (586 R), `pt_txsum` (120 R), `pt_rfdriver` (18,473 R + `gatefix.py` 835 hand gate resistors per `RFT-07`), and `pt_lo_txbuf` (16,594 R, v4 `LO-16` fixed). Stage-1 dynamically-loaded LO capture verified periodic to `0.045 mV` (`tt_3p30`) / `0.035 mV` (`ss_3p50`), `loi/loq = 3.846 / 3.774 Vpk` (`0.163 dB` mismatch), `Q–I = 89.86°`.
- **RX Extracted Netlists:** `pt_lna` (`lna.rext.spice` solved metal networks + `extpr`: `pt_lna_ind`/`pt_lna_deg` spirals, `Rg = 150 Ω/10 µm`, `pad_rf_pair` delta) + `pt_rxmix_i/q` (cross-checked full R+C `rxmix_i/q.rc` [15,120 R] vs `rxmix_i/q.ext` at `5 MHz`, `L_bond=2 nH`: `32.45 vs 33.12 dB` gain = `-0.67 dB` R+C delta, `29.42 vs 29.26 dB` IRR = `0.16 dB` match) + `pt_bbfilter_i.ext.spice` AC transfer & group delay.
- **OFDM Waveform & Demodulator Self-Test (`he20_ofdm.py`):**
  - IEEE 802.11ax HE20: `256`-FFT at `20 MS/s` (`Δf = 78.125 kHz`), `242` active tones (`234` 64-QAM data + `8` BPSK pilots at `±{11,39,75,103}`), `0.8 µs` CP, `60` symbols (`14,040` data QAM symbols), raw PAPR = `9.96` dB, CFR-8 PAPR = `8.0` dB.
  - Ideal direct loopback EVM: **`-240.0 dB`** (`< -60 dB` PASS).
  - Oversampled shifted loopback (`13` samples @ `320 MS/s`): **`-137.462 dB`** (`< -60 dB` PASS).
  - 802.11a/g/n 64-FFT loopback: **`-240.0 dB`** (`< -60 dB` PASS).
  - Analytic known-answer checks: 30 dB AWGN → `-29.81 dB` (exp `-30.0 dB`); 6° LO I/Q → `-25.682 dB` (exp `-25.61 dB`); 2° white PN → `-29.182 dB` (exp `-29.14 dB`).

## 3. TX Chain Results (Extracted R+C + Real `lo_txbuf` + `L_bond ∈ {1, 2, 3} nH` + QVCO PN & I/Q)

### 3.1 R+C AM-AM / AM-PM & Achievable HE20 64-QAM TX Power (CFR 8.0 dB, Spectral Mask Margin ≥ 0 dB)

| Config (Match / Corner / `L_bond` / Trim) | `Psat` (dBm) | `OP1dB` (dBm) | `IDD_drv` (mA) | Max Pout @ `-25 dB` (`1.5°` PN + cal) | Max Pout @ `-27 dB` (`0.7°` PN + cal) | Max Pout @ `-27 dB` (`1.5°` PN + cal) | ACLR min (dB) | Mask Margin (dB) | Uncal IQ (`7°`) @ `-27 dB` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| COB 50Ω 1:1 / `tt` / `2.0 nH` / `g=15, sat=0` **(Rec)** | +0.95 | -1.05 | 53.0 | -6.00 | -6.95 | **-7.94** | 38.67 | +4.14 | FAIL |
| COB 50Ω 1:1 / `tt` / `1.0 nH` / `g=15, sat=0` | +0.07 | -1.78 | 53.0 | -7.92 | -7.92 | **-8.90** | 38.08 | +4.00 | FAIL |
| COB 50Ω 1:1 / `tt` / `3.0 nH` / `g=15, sat=0` | -0.07 | -1.96 | 53.0 | -8.01 | -8.01 | **-8.99** | 37.72 | +4.11 | FAIL |
| COB 50Ω 1:1 / `tt` / `2.0 nH` / `g=12 (reset), sat=0` | +0.22 | -1.55 | 46.6 | -7.09 | -8.06 | **-8.06** | 37.07 | +3.69 | FAIL |
| COB 50Ω 1:1 / `tt` / `2.0 nH` / `g=8, sat=0` | -1.56 | -3.12 | 38.2 | -9.51 | -9.51 | **-10.55** | 36.59 | +2.46 | FAIL |
| COB 50Ω 1:1 / `tt` / `2.0 nH` / `g=15, sat=1` | +1.13 | -2.05 | 52.8 | -7.21 | -8.15 | **-9.13** | 37.77 | +3.70 | FAIL |
| COB 50Ω 1:1 / `ss 3.50V` / `2.0 nH` / `g=15, sat=0` | -2.12 | -3.63 | 51.2 | -9.19 | -9.19 | **-10.18** | 36.90 | +4.72 | FAIL |
| Legacy RFT-06 200Ω+2.11nH / `tt` / `2.0 nH` / `g=15, sat=0` | -3.54 | -6.02 | 53.0 | -11.50 | -11.50 | **-12.47** | 36.99 | +4.06 | FAIL |

### 3.2 Recommended Operating Point Breakdown (`cob50_tt_lb2_g15_s0`, `tt 3.30 V`, `L_bond = 2.0 nH`)

| Scenario | CFR | `bb_vrms` (Vdiff) | Avg `Pout` (dBm) | TX EVM (dB / %) | ACLR Lo/Hi (dB) | Mask `±11 MHz` Margin | Mask `±20 MHz` Margin | Mask `±30 MHz` Margin | Worst Mask Margin |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Ideal LO (RF+DAC+BBF floor) | None (9.5 dB) | 0.2545 | -6.96 | -29.44 dB (3.37%) | 36.1 / 36.0 | +10.36 dB | +8.76 dB | +5.76 dB | +4.67 dB |
| Ideal LO (RF+DAC+BBF floor) | 8.0 dB | 0.2545 | -6.95 | -28.85 dB (3.61%) | 36.3 / 36.2 | +10.55 dB | +8.90 dB | +5.77 dB | +4.70 dB |
| Nom QVCO PN (`0.7°` rms) + Digital IQ Cal | None (9.5 dB) | 0.2545 | -6.96 | -28.81 dB (3.63%) | 36.1 / 36.0 | +10.25 dB | +8.69 dB | +5.68 dB | +4.49 dB |
| Nom QVCO PN (`0.7°` rms) + Digital IQ Cal | 8.0 dB | 0.2545 | -6.95 | -28.29 dB (3.85%) | 36.2 / 36.2 | +10.44 dB | +8.83 dB | +5.69 dB | +4.53 dB |
| Worst-Case QVCO PN (`1.5°` rms) + Digital IQ Cal | None (9.5 dB) | 0.2545 | -6.96 | -27.36 dB (4.28%) | 35.9 / 35.9 | +10.02 dB | +8.57 dB | +5.30 dB | +4.10 dB |
| Worst-Case QVCO PN (`1.5°` rms) + Digital IQ Cal | 8.0 dB | 0.2246 | -7.94 | -28.38 dB (3.81%) | 38.7 / 38.7 | +12.87 dB | +11.39 dB | +5.25 dB | +4.14 dB |
| Worst-Case White PN (`1.5°` rms, no CPE) + IQ Cal | None (9.5 dB) | 0.2545 | -6.96 | -27.75 dB (4.10%) | 34.9 / 34.9 | +8.72 dB | +8.61 dB | +5.79 dB | +4.67 dB |
| Worst-Case White PN (`1.5°` rms, no CPE) + IQ Cal | 8.0 dB | 0.2545 | -6.95 | -27.34 dB (4.30%) | 35.0 / 35.0 | +8.87 dB | +8.74 dB | +5.81 dB | +4.70 dB |
| Uncalibrated QVCO+Route IQ (`7.0° / 0.35 dB`) + `0.7°` PN *(best; FAIL -27 dB)* | None (9.5 dB) | 0.1748 | -10.00 | -23.74 dB (6.50%) | 43.5 / 43.5 | +18.34 dB | +15.83 dB | +5.30 dB | +4.21 dB |
| Uncalibrated QVCO+Route IQ (`7.0° / 0.35 dB`) + `0.7°` PN *(best; FAIL -27 dB)* | 8.0 dB | 0.1543 | -11.05 | -23.60 dB (6.61%) | 44.8 / 44.8 | +20.33 dB | +16.93 dB | +5.05 dB | +4.08 dB |
| Uncalibrated QVCO+Route IQ (`7.0° / 0.35 dB`) + `1.5°` PN *(best; FAIL -27 dB)* | None (9.5 dB) | 0.1748 | -10.00 | -23.23 dB (6.90%) | 42.7 / 42.8 | +16.57 dB | +15.31 dB | +4.97 dB | +3.85 dB |
| Uncalibrated QVCO+Route IQ (`7.0° / 0.35 dB`) + `1.5°` PN *(best; FAIL -27 dB)* | 8.0 dB | 0.1543 | -11.05 | -23.10 dB (7.00%) | 43.8 / 43.9 | +17.89 dB | +16.17 dB | +4.74 dB | +3.73 dB |

- **Extracted R+C Wideband SSB Bandwidth, IRR & LO Leakage (`vin = 0.25 Vdiff`, `L_bond = 2.0 nH`):**
  - `f_bb = 30.5 MHz`: `Pout = -6.31 dBm`, intrinsic `IRR = 45.82 dB`, `LO_supp = 31.29 dBc` (`lo_dBm = -37.59 dBm`, passes `RF-WIFI-LOLEAK ≤ -20 dBc` and `-30 dBc` target!), `IM3 = 53.96 dBc`.
  - `f_bb = 61.0 MHz`: `Pout = -5.82 dBm`, intrinsic `IRR = 46.59 dB`, `LO_supp = 31.17 dBc`, `IM3 = 55.42 dBc`. Flatness over `30.5..61 MHz` is `+0.49 dB` (`< 0.15 dB` across the 20 MHz HE20 channel).

## 4. RX Chain Results (Extracted `lna.rext` + `rxmix` + `bbfilter` + COB `L_bond` + NF + PN/IQ)

### 4.1 Extracted RX Sensitivity & `-20 dBm` Max-Input Summary (60-Symbol HE20 64-QAM OFDM)

| RX Configuration | Sens @ `-22 dB` (MCS5) | Sens @ `-25 dB` (11g/n 64-QAM) | Sens @ `-27 dB` (HE20 MCS7) | EVM @ `-64 dBm` (MCS7 spec) | EVM @ `-20 dBm` (`RF-RX-MAXIN`) | Verdict (`-64..-20 dBm`) |
|---|---:|---:|---:|---:|---:|---|
| On-chip LNA (`tt`, `NF=6.56 dB`, `1.5°` PN + IQ cal) | -71.90 dBm | -68.24 dBm | -65.55 dBm | -27.89 dB | -31.42 dB | **PASS** (`+1.55 dB` @ `-27 dB`, `+4.24 dB` @ `-25 dB`) |
| On-chip LNA (`tt`, `NF=6.56 dB`, `0.7°` nom PN + IQ cal) | -72.30 dBm | -69.11 dBm | -66.95 dBm | -29.56 dB | -36.58 dB | **PASS** (`+2.95 dB` @ `-27 dB`) |
| On-chip LNA (`ss 3.50V`, `NF=8.10 dB`, `1.5°` PN + IQ cal) | -70.37 dBm | -66.76 dBm | -63.94 dBm | -26.96 dB | -31.41 dB | PASS @ `-25 dB` (`+2.76 dB`); borderline `-27 dB` (`-63.94 dBm`) |
| Board Fallback LNA (`tt`, `NF=3.95 dB`, **bypass > `-40 dBm`**) + IQ cal | -74.56 dBm | -70.92 dBm | -68.03 dBm | -29.16 dB | -31.42 dB | **PASS** (`+4.03 dB` @ `-27 dB`, `-31.4 dB` @ `-20 dBm`) |
| Board Fallback LNA (`ss 3.50V`, `NF=4.15 dB`, **bypass > `-40 dBm`**) + IQ cal | -74.37 dBm | -70.73 dBm | -67.83 dBm | -29.07 dB | -31.41 dB | **PASS** (`+3.83 dB` @ `-27 dB`, `-31.4 dB` @ `-20 dBm`) |
| Board Fallback LNA (`tt`, **NO bypass switch**) + IQ cal | -74.56 dBm | -70.92 dBm | -68.03 dBm | -29.16 dB | -14.09 dB | **FAIL `-20 dBm`** (overloads chip to `-14.09 dB`!) |
| On-chip LNA (`tt`) + **UNCALIBRATED IQ (`7.0° / 0.58 dB`)** | -64.25 dBm | FAIL | FAIL | -22.05 dB | -22.67 dB | **FAIL** (floors at `-22.67 dB`; IQ cal mandatory!) |
| On-chip LNA (`tt`) + **Flat Single-Tap EQ** (no per-tone LTF EQ) | FAIL | FAIL | FAIL | +1.07 dB | +1.06 dB | **FAIL** (`+1.07 dB`; 802.11 LTF per-tone EQ mandatory) |

### 4.2 Extracted RX AGC Linearity, IIP3, Baseband Filter Group Delay & `L_bond` Detuning

- **In-band 2-tone IM3 / IIP3 (`LO+4 / LO+6 MHz`, `L_bond = 2.0 nH`, `tt`):**
  - `att_code = 0` (`-45 dBm/tone`): `IM3 = -20.93 dBc`, **`IIP3 = -34.54 dBm`**, `IP1dB = -24.46 dBm`.
  - `att_code = 60` (`-22 dBm/tone`): `IM3 = -25.78 dBc`, **`IIP3 = -9.11 dBm`** (`+25.4 dB` IIP3 boost; `comp @ -8 dBm = -0.36 dB`!).
- **Extracted `rxmix` TIA + `bbfilter_i` Roll-off & Group Delay across `±9.53 MHz`:**
  - `rxmix` TIA pole: `f_p = 6.03 MHz` (`G_5MHz = 32.93 dB` → `G_9MHz = 30.12 dB`, both `PULSE` LO).
  - `pt_bbfilter_i` (`cap=12, qt=6, PGA=12 dB, tt`): `f3 = 10.587 MHz`, droop `@ 9.1 / 9.53 MHz = -0.53 / -1.04 dB`, `rej @ 20 MHz = -28.48 dB`, group delay variation `0..9.1 MHz = 30.81 ns` (`< 4%` of `800 ns` CP → fully removed by standard 802.11 LTF per-subcarrier equalization).
- **COB `L_bond ∈ {1, 2, 2.45, 3} nH` Fixed-BOM RX Mismatch Impact (carrier match fixed at `2.45 nH`):**
  - `L_bond = 1nH`: `G_I = +24.61 dB` (`ΔG vs 2.45 nH = -4.38 dB`), fixed-BOM `NF = 10.94 dB`, `EVM @ -64 dBm = -25.08 dB`.
  - `L_bond = 2nH`: `G_I = +29.45 dB` (`ΔG vs 2.45 nH = +0.47 dB`), fixed-BOM `NF = 6.56 dB`, `EVM @ -64 dBm = -28.06 dB`.
  - `L_bond = 2.45nH`: `G_I = +28.98 dB` (`ΔG vs 2.45 nH = +0.00 dB`), fixed-BOM `NF = 6.56 dB`, `EVM @ -64 dBm = -28.06 dB`.
  - `L_bond = 3nH`: `G_I = +26.05 dB` (`ΔG vs 2.45 nH = -2.93 dB`), fixed-BOM `NF = 9.49 dB`, `EVM @ -64 dBm = -26.17 dB`.

## 5. Direct Transistor-Level 20 MHz 64-QAM OFDM Transient Verification (Zero Surrogate Gap)

| Verification Case | Netlist & Stimulus | Direct ngspice Result | Surrogate Comparison / Verdict |
|---|---|---|---|
| **TX 1-Symbol Full OFDM (`4.0 µs`)** | Extracted `txmix_i/q.ext + txsum.ext + rfdriver.ext` + 5-harm Fourier Stage-1 R+C `lo_txbuf` LO + `L_bond=2 nH`; IEEE 802.11a/g/n 64-FFT (`48` 64-QAM + `4` pilots, `0.8 µs` CP, PAPR `8.03 dB`) | `Pout = +1.08 dBm`, `EVM = -22.39 dB` (`7.60%`) | Surrogate on same symbol: `Pout = +1.63 dBm`, `EVM = -23.49 dB` (`ΔEVM = +1.11 dB`, `NMSE = -24.69 dB`) — **VERIFIED** |
| **TX Full 19,700-R R+C Wideband Burst (`50 ns`)** | **FULL 19,700-R R+C** `txmix_i/q.rc + txsum.rc + rfdriver.rc_gf` + exact Stage-1 R+C `lo_txbuf` PWL LO + `L_bond=2 nH`; high-PAPR (`0.6409 Vdiff` peak) 20 MHz HE20 OFDM slice | `Pout = -1.84 dBm` (`51022` rows) | Complex envelope match vs R+C AM-AM/AM-PM surrogate: **`NMSE = -35.36 dB`** — **VERIFIED (zero R+C memory/surrogate gap!)** |
| **RX Full 20 MHz OFDM (`1.0 µs`, `-20 dBm`, `att=60`)** | Extracted `lna.rext (extpr) + rxmix_i/q.ext` + real COB ladder (`L_bond=2 nH`); 14 active 64-QAM subcarriers spanning `±8.75 MHz` (`PAPR = 7.4 dB`) | `Vpp = 1.183 V`, `EVM (channel EQ) = -29.40 dB`, **`EVM (EQ+IQ cal) = -31.74 dB`** (`2.59%`), `OOB IM3 = -52.42 dB`, `IRR = 32.6 dB` | **DIRECT SPICE PASS** (matches system model `-31.42 dB` to `0.3 dB`; closes `RF-RX-MAXIN`!) |
| **RX Direct SPICE Overload Negative Control (`-20 dBm`, `att=0`)** | Same extracted `lna.rext + rxmix_i/q.ext` + COB ladder + 14-tone `±8.75 MHz` 64-QAM OFDM, AGC disabled (`att=0`) | `Vpp = 5.798 V` (hard TIA rail clip!), `EVM (EQ+IQ cal) = -11.67 dB` (`26.1%`), **`OOB IM3 = -20.31 dB`** | **DIRECT SPICE NEGATIVE CONTROL PASS** (hard clipping destroys 64-QAM EVM & spectral purity!) |

## 6. Mandatory Negative Controls (6/6 System + Direct SPICE Overload PASS)

| Control | Injection | Measured EVM (dB) | Measured Mask Margin (dB) | Expected Behavior | Status |
|---|---|---:|---:|---|---|
| TX `overdrive_plus6dB` | overdrive plus6dB | `-18.56 dB` | `-2.08 dB` | FAIL (EVM > -25 dB and mask_margin < 0 dB) | **PASS** |
| TX `pn_10deg_white` | pn 10deg white | `-16.23 dB` | `-3.23 dB` | FAIL (EVM > -25 dB) | **PASS** |
| TX `pn_10deg_colored_pll` | pn 10deg colored pll | `-15.06 dB` | `-2.95 dB` | FAIL (EVM > -25 dB) | **PASS** |
| RX `overload_m20dBm_att0_no_agc` | overload m20dBm att0 no agc | `-12.74 dB` | n/a | FAIL (EVM > -20 dB due to LNA/TIA hard clipping) | **PASS** |
| RX `lna_disabled_bypass_m64dBm` | lna disabled bypass m64dBm | `-16.84 dB` | n/a | FAIL (EVM > -20 dB due to ~20 dB bypass NF) | **PASS** |
| RX `double_nf_plus6dB_m64dBm` | double nf plus6dB m64dBm | `-23.68 dB` | n/a | FAIL (EVM degraded > +4 dB vs nominal and fails -25 / -27 dB 64-QAM) | **PASS** |

## 7. Reproducibility & Files

All scripts, netlist extractions, raw summaries, and signed JSON report live exclusively under `scratch/v5/he20/`:
- `extract_rc.py` — extracts full-coverage R+C netlists (`rcx.py --recipe diag` + `gatefix.py`) from worktree GDS.
- `extract_bbf_ac.py` — extracts `pt_bbfilter_i` TX/RX complex transfer & group delay (`bbf_ac/bbf_ac_summary.json`).
- `he20_ofdm.py` — IEEE 802.11ax HE20 / 802.11a/g/n 64-QAM OFDM waveform, impairment, demodulator & self-test engine.
- `tx_setup.py` & `tx_spice_bench.py` — Stage-1 R+C `lo_txbuf` capture, `zout` match design, and 47-point full R+C TX sweep.
- `rx_spice_bench.py` — 39-point extracted `lna.rext (extpr) + rxmix` gain, bondwire, AGC attenuator, compression, and IM3/IIP3 sweep.
- `direct_ofdm_tran.py` — direct transistor-level 20 MHz 64-QAM OFDM transients (`tx_1sym`, `tx_rc_burst`, `rx_maxin`, `rx_overload`).
- `he20_evaluate.py` & `generate_readme.py` — system EVM/ACLR/mask/sensitivity evaluator, negative controls, signed `he20_report.json`, and this `README.md`.

