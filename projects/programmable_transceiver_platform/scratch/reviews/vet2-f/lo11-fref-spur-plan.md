# LO-11 / LO-17 Reference-Frequency Plan (`N_reg = 20` Even-N v0 Rule, Superseding `N_reg = 21`)

> **v0 Update (`LO-17`, 2026-11-29):** Per coordinator-A and `lo-agent` (`r6b` `pt_lo_mmd`, `56f30d80` / `23a7c06f`), odd `N_reg = 21` is withdrawn for v0 because `r6b` cell-A's swallow path (`G = M(B) & P0`) has a layout-sensitive race in extracted R+C runs. v0 uses **even `N_reg = 20`** (`2N = 40`, `P0 = 0`, `f_ref = 60.00–62.09 MHz`, `156.25 MHz` alias `23.75–30.01 MHz`, spurs `−87.11 dBc` TD / `−84.26 dBc` CF at `Icp = 75 µA` nominal; typical/fast dies run 62.1 MHz at 3.15–3.30 V, slow dies trimmed to 3.50 V per Step 6 / `DIG-09` where ≤ 75 MHz is allowed and `pt_lo_mmd` requires 3.50 V) with `Icp` step-down scaled to `kv_ref = 75 MHz/V` (`lo_icp = 2` nominal, **`PM_min = 41.72° ≥ 41.0°`** across the full `r5` corner grid vs `39.22°` unscaled). `N_reg = 22` (`2N = 44`, `54.55–56.44 MHz`) is the even alternative when the 156.25 MHz host clock is off. `verify_lo11_fref.py`, `spec/bring-up.md`, and `tools/bringup/sequence.py` are updated accordingly.

- **Author:** `coordinator-B (Antigravity)` — branch `review/vet2-f`, 2026-11-29
- **For:** `coordinator-A` and LO owner (`afb947ccfce8b4bb2`)
- **Targets checked:**
  - `analog/timing/lcvco/loop_design.json` (published `r5` 4th-order `lo_lf`: `R = 10.377 kΩ`, `C1 = 5.433 pF`, `C2 = 486.4 pF`, `R3 = 10.0 kΩ`, `C3 = 8.842 pF`, `Kv_nom = 90 MHz/V`, `Icp = 100/75/50/25 µA`)
  - `analog/timing/lo_lf.spice` (published `r5` netlist)
  - `spec/bring-up.md` (`DIG-09` slow-die `REF_IN` limits: `≤ 60 MHz` untrimmed at 3.15–3.30 V, `≤ 75 MHz` trimmed at 3.50 V)
  - `spec/register-map.json` (`rfpll.config.lo_n` valid range `16..63`, integer-N divider `2 * N_reg = 32..126`)
- **Verification script:** `scratch/reviews/vet2-f/verify_lo11_fref.py` (closed-form + full `r5` corner grid + direct discrete-time state-space PFD/CP + 4th-order `lo_lf` ODE/FFT cross-check; includes negative control `N_reg = 24`).

## 1. Executive Summary

Under `LO-11`, `RAIL_lod` ripple at the host clock (`156.25 MHz` full rate, `78.125 MHz` RF div2 rate per `PWR-HOST-RF`/`HL-B6`, `39.0625 MHz` core/div4 rate) modulates the `pt_lo_mmd` feedback edge by up to `160 ps` (`dt_pk = 80 ps` for `160 ps` pk-pk; `dt_pk = 160 ps` conservative bound). Because the PFD samples at `f_ref = f_LO / (2 * N_reg)`, any host clock aliases into the loop filter at `f_alias = |f_clk - round(f_clk / f_ref) * f_ref|`.

- The previous `bring-up.md` plan (`N_reg = 24`, `2N = 48`, `f_ref = 50.00–51.74 MHz`) sits directly inside an alias danger zone: `156.25 MHz` folds to **`1.03–6.25 MHz`**, generating **`−17.95 dBc` to `−51.64 dBc`** nominal (`−19.05 dBc` in direct time-domain PFD/CP simulation at 2483.5 MHz) — failing `-60 dBc` by **42 dB**. (`N_reg = 23` is worse still: `f_alias = 0.27 MHz` → **`−4.24 dBc`**.)
- **Zero-silicon fix — `N_reg = 21` (`2N = 42`, `f_ref = 57.143–59.131 MHz`):**
  1. **Alias spur (RF clocks `156.25 / 78.125 / 39.0625 MHz`, full 2400–2483.5 MHz ISM band):** `min f_alias = 15.179 MHz` → **`≤ −70.98 dBc` closed-form / `≤ −71.27 dBc` time-domain FFT** (nominal `r5`, `160 ps` pk-pk; **`≤ −64.95 dBc`** even if `160 ps` is 0-to-pk). Across the **entire `r5` corner grid** (`Kv = 39.1..200 MHz/V`, `Icp ±20%`, `R ±25%`, `C1/C3 ±10%`, `C2 ±15%`, `Kv_meas ±15%`), worst-case spur is **`−63.93 dBc`** (`160 ps` pk-pk) — **passes `−60 dBc` at every corner**.
  2. **Synthesizer band & MMD range:** `N_reg = 21` is strictly inside `rfpll.config.lo_n ∈ [16, 63]` (`2N = 42 ∈ [32, 126]`). The `r5` QVCO guaranteed all-corner band (`2328.4–2533.2 MHz`) covers the entire ISM band (`2400–2483.5 MHz`).
  3. **Loop stability (`r5` filter unchanged):** At `N = 42` (`4.5%` below `loop_design.json`'s `N = 44`), nominal `fc = 318.9 kHz, PM = 59.1°` (vs `306.3 kHz, 59.8°` at `N = 44`). Across the full `r5` corner grid, **`PM_min = 40.3° ≥ 40.0°` PASS**.
  4. **`DIG-09` slow-die compliance:** `f_ref ≤ 59.131 MHz < 60 MHz` — **safe even on an untrimmed slow die at 3.15–3.30 V** (and 15.9 MHz below the 75 MHz trimmed slow-die limit). It is the **only** integer `N_reg` with `f_ref < 60 MHz` that clears `−60 dBc` across the ISM band.

## 2. Scan Across `N_reg = 18..26` (2400–2483.5 MHz ISM, `156.25 / 78.125 / 39.0625 MHz`)

| `N_reg` | `2N` | `f_ref` (MHz) | `DIG-09` untrimmed | `min f_alias` (MHz) | Worst spur (`160 ps` pp) | Worst spur (`160 ps` pk) | Binding host clock | Verdict |
|---:|---:|---|---|---:|---:|---:|---|---|
| 18 | 36 | 66.67–68.99 | needs 3.50 V trim | 9.139 | −57.25 dBc | −51.23 dBc | 78.125 MHz | FAIL |
| 19 | 38 | 63.16–65.36 | needs 3.50 V trim | 12.770 | −65.60 dBc | −59.58 dBc | 78.125 MHz | marginal (>60 MHz) |
| 20 | 40 | 60.00–62.09 | needs 3.50 V trim | 16.038 | −71.61 dBc | −65.59 dBc | 78.125 MHz | clean, >60 MHz untrimmed |
| **21** | **42** | **57.14–59.13** | **OK (< 60 MHz)** | **15.179** | **−70.98 dBc** | **−64.95 dBc** | **156.25 MHz** | **SELECTED** |
| 22 | 44 | 54.55–56.44 | OK (< 60 MHz) | 7.386 | −54.51 dBc | −48.49 dBc | 156.25 MHz | FAIL |
| 23 | 46 | 52.17–53.99 | OK (< 60 MHz) | 0.272 | −4.24 dBc | +1.78 dBc | 156.25 MHz | FAIL (in-band!) |
| 24 | 48 | 50.00–51.74 | OK (< 60 MHz) | 1.031 | −17.95 dBc | −11.93 dBc | 156.25 MHz | FAIL (previous plan) |
| 25 | 50 | 48.00–49.67 | OK (< 60 MHz) | 7.240 | −54.88 dBc | −48.86 dBc | 156.25 MHz | FAIL |
| 26 | 52 | 46.15–47.76 | OK (< 60 MHz) | 7.091 | −55.07 dBc | −49.05 dBc | 39.0625 MHz | FAIL |

## 3. Loop-Stability Cross-Check Against Published `r5` Grid (`loop_design.json:1725–1757`)

Swept `Kv ∈ {39.1, 60, 80, 90, 100, 125, 150, 200} MHz/V`, `Kv_meas ∈ {0.85, 1.0, 1.15}`, `Icp` rule `nearest(log)` to `100 µA · min(1, 90/Kv_meas)`, `Icp_tol ∈ {0.8, 1.2}`, `R_tol ∈ {0.75, 1.25}`, `C1/C3_tol ∈ {0.9, 1.1}`, `C2_tol ∈ {0.85, 1.15}`:

| `2N` | Nominal `fc` (kHz) | Nominal PM | Corner `fc` range (kHz) | Min PM (limit ≥ 40°) | Worst-PM corner |
|---:|---:|---:|---|---:|---|
| **42 (`N_reg=21`)** | **318.9** | **59.1°** | **95.6–515.1** | **40.3° (PASS)** | `Kv=150, Icp=75µ×1.2, R×1.25, C1/3×1.1, C2×0.85` |
| 44 (`N_reg=22`) | 306.3 | 59.8° | 91.8–497.8 | 41.2° | same |
| 48 (`N_reg=24`) | 283.7 | 61.0° | 85.0–466.7 | 43.0° | same |
| 49 (r5 nominal) | 278.6 | 61.2° | 83.7–459.2 | 43.5° | same |
| 56 | 247.4 | 62.8° | 74.7–414.4 | 46.2° | same |

## 4. Direct Time-Domain PFD/CP + 4th-Order `lo_lf` ODE/FFT Cross-Check

Discrete-time state-space integration (`expm(A * T_ref)` over 16,384 cycles after 4,096-cycle settle, Hann-windowed FFT of VCO phase `phi(t)`, `160 ps` pk-pk ⇒ `dt_pk = 80 ps`, nominal `r5`):

| Case | `f_ref` (MHz) | `f_alias` (MHz) | Time-domain FFT | Closed-form | Δ (TD − CF) |
|---|---:|---:|---:|---:|---:|
| OLD `N_reg=24` (`2400.0 MHz`, `156.25 MHz`) | 50.000 | 6.250 | −51.65 dBc | −51.64 dBc | 0.00 dB |
| OLD `N_reg=24` (`2440.0 MHz`, `156.25 MHz`) | 50.833 | 3.751 | −41.82 dBc | −41.15 dBc | −0.67 dB |
| OLD `N_reg=24` (`2483.5 MHz`, `156.25 MHz`) | 51.740 | 1.033 | **−19.05 dBc** | −17.95 dBc | −1.11 dB |
| **NEW `N_reg=21` (`2400.0 MHz`, `156.25 MHz`)** | **57.143** | **15.179** | **−71.27 dBc** | **−70.98 dBc** | **−0.29 dB** |
| **NEW `N_reg=21` (`2440.0 MHz`, `156.25 MHz`)** | **58.095** | **18.034** | **−76.76 dBc** | **−75.11 dBc** | **−1.66 dB** |
| **NEW `N_reg=21` (`2483.5 MHz`, `156.25 MHz`)** | **59.131** | **21.142** | **−80.61 dBc** | **−78.94 dBc** | **−1.67 dB** |
| **NEW `N_reg=21` (`2400.0 MHz`, `78.125 MHz`)** | **57.143** | **20.982** | **−80.50 dBc** | **−79.05 dBc** | **−1.46 dB** |
| **NEW `N_reg=21` (`2483.5 MHz`, `78.125 MHz`)** | **59.131** | **18.995** | **−77.09 dBc** | **−76.25 dBc** | **−0.84 dB** |

## 5. Caveats & Action for LO Owner (`afb947ccfce8b4bb2`)

1. **Operating host clocks only:** If a `125 MHz` pre-trim boot clock runs simultaneously with the on-chip LO at `2483.5 MHz` (`f_ref = 59.131 MHz`), `2 * f_ref = 118.262 MHz` gives `f_alias = 6.738 MHz` (`−53 dBc` nom / `−46.0 dBc` worst corner). RF payload operation always runs post-trim at `156.25 / 78.125 MHz` (`HL-B6`, `PWR-HOST-RF`), so `125 MHz` is never active during RF TX/RX.
2. **LO owner update:** Update the `LO-11` spur model and `loop_design.json` `r5` grid to include `N = 42` (`N_reg = 21`, `f_ref = 57.143–59.131 MHz`). `spec/bring-up.md` and `tools/bringup/sequence.py` are already updated on `review/vet2-f` (`9581d856`).
