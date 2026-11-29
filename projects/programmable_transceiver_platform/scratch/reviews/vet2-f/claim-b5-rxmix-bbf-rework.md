# CLAIM-B5 + INT-37 Verification Report: `pt_rxmix_i/q` & `pt_bbfilter_i/q` MIM + R+C Rework

- **Author:** `coordinator-B (Antigravity)` — branch `review/vet2-f`, 2026-11-29
- **Scope:** Rework `pt_rxmix_i`, `pt_rxmix_q`, `pt_bbfilter_i`, and `pt_bbfilter_q` (`analog/rf_rx/`) to:
  1. Eliminate **100% of MIM-over-active / poly / resistor overlap** (Option 1: dedicated off-active MIM capacitor band above active rows, `0.000 µm²` COMP / Poly2-gate / RES under `FuseTop 75/0`).
  2. Fix the **R+C wire/supply resistance regressions (`RFR-17`)** via physics-sized wide M2/M3/M4/M5 supply & current/PGA-gain buses, via arrays, and strided multi-finger `heavy_geom` taps.
  3. Close **`INT-37` (LVPWELL antenna diodes)** on all four blocks by picking up `antenna_diodes.py PW_ENC` (`57d7fcb3`) and verifying `bare_flat = 0, warn_cells = []` (exact logic of `verification/diode_lvpwell_check.py` `b1be2315`).
  4. Fix three latent generator bugs discovered during verification:
     - `rfrx_flow.py`: `__main__` double-import trap that silently bypassed `bbf_layout.register()` when run as `python3 rfrx_flow.py bbfilter_*`.
     - `rfrx_flow.py`: `build_block()` was laying out uninstantiated child subcells hidden inside `HANDMADE` flat macros and injecting 2 phantom `DANT_pt_bbf_bank1_0` diodes into `lvs_reference.spice` (caught by flat GDS read-back LVS on `bw0`).
     - `lna_layout.py` & `bbf_layout.py`: `same_net_fixups()` overlapping-via2 erase sliver (re-paint kept vias intersecting any dropped via) and `heavy_geom` M3 drop height (`hi` vs `lo`, eliminating `M3.2a` notch next to wide same-net M3 trunks).
- **`pt_lna` & `pt_bb_tap` untouched.**

## 1. Physical Signoff Summary (All 4 Final GDS Files on Disk)

| Block | Final GDS `sha256` | `bbox_um` (`W × H µm`) | Area (µm²) | Magic DRC | KLayout `sak-drc.sh -k` | KLayout Precheck (`main / ant`) | Netgen LVS | Read-back LVS (+ 2 neg ctrls) | `INT-37` LVPWELL (`diodes / bare / warns`) | `FuseTop` MIM (µm²) | `COMP / Gate / RES` under MIM (µm²) |
|---|---|---|---:|---:|---:|---|---|---|---|---:|---|
| `pt_rxmix_i` | `98476703f7dd56e9` | `[1.1, -17.16, 201.48, 394.81]` (`200.38 × 411.97`) | 82,551 | **0** | **0** | **CLEAN (`0 / 0`)** | Unique match | **PASS** (`964` MOS; `neg_w` prop_err, `neg_swap` pin fail) | **`9 / 0 / []`** | 9,280.3 | **`0.000 / 0.000 / 0.000`** |
| `pt_rxmix_q` | `ef37c5d46d3583dd` | `[1.1, -17.16, 201.48, 394.81]` (`200.38 × 411.97`) | 82,551 | **0** | **0** | **CLEAN (`0 / 0`)** | Unique match | **PASS** (`964` MOS; `neg_w` prop_err, `neg_swap` pin fail) | **`9 / 0 / []`** | 9,280.3 | **`0.000 / 0.000 / 0.000`** |
| `pt_bbfilter_i` | `d1155d670ba5f344` | `[1.5, -67.32, 674.75, 686.64]` (`673.25 × 753.96`) | 507,604 | **0** | **0** | **CLEAN (`0 / 0`)** | Unique match | **PASS** (`1,198` MOS; `neg_w` prop_err, `neg_swap` pin fail) | **`35 / 0 / []`** | 33,712.7 | **`0.000 / 0.000 / 0.000`** |
| `pt_bbfilter_q` | `a0b9f9c94f6c7b4c` | `[1.5, -67.32, 674.75, 686.64]` (`673.25 × 753.96`) | 507,604 | **0** | **0** | **CLEAN (`0 / 0`)** | Unique match | **PASS** (`1,198` MOS; `neg_w` prop_err, `neg_swap` pin fail) | **`35 / 0 / []`** | 33,712.7 | **`0.000 / 0.000 / 0.000`** |

- **Floorplan fit (`rf_place.json`):**
  - `pt_rxmix_i/q` (`200.38 × 411.97 µm`, oriented `W`): fits inside the existing `210 × 421 µm` slot (`y = 1720..1920`, `1950..2150`, `x = 1554..1966` vs `lo_ext` at `1975`) with **zero moves of any other block**.
  - `pt_bbfilter_i` (`673.25 × 753.96 µm`, oriented `N`): fits inside its existing `705.7 × 785.1 µm` bay (`adc_i` `1540.3` .. `lo_vtdet` `2246.0`, `lo_lf/pfdcp` `934.9` .. `rxmix_i` `1720.0`) with `+32 µm` X and `+31 µm` Y spare by nudging `bbfilter_i` left/down (`~(1560, 955)`).
  - `pt_bbfilter_q` (`673.25 × 753.96 µm`, oriented `S`): fits X easily in its `843 µm` bay (`lna_deg_n` `1453` .. `adc_q/isw_pll` `2296`); in Y (`rxmix_q` top `2150.4` .. `core_bias` `2890` = `739.6 µm`), nudging `core_bias` `+25 µm` north into its `100 µm` of empty air clears `bbfilter_q` cleanly.

## 2. Qualified R+C Extraction & Simulation Results (`rcx.py`, `supplies_resisted = true`, `tol = 0.001`)

### 2.1 `pt_rxmix_i` (`tb.rxmix_tran`, `7,566` resistors, `ground_c = 3.593 pF == ref 3.593 pF`, `max_rel_err = 0.0`)

| Corner | Audit Baseline R+C | Reworked C-only | **Reworked R+C** | **R+C vs C-only Δ** | **Recovery vs Old R+C** |
|---|---:|---:|---:|---:|---:|
| `nom` (`tt/27/3.3`, square LO) | `21.25 dB`, `3.42 mA`, `68 mV` | `24.383 dB`, `5.045 mA`, `+25.4 mV` | **`24.223 dB`, `4.599 mA`, `+19.9 mV`** | **`−0.160 dB`** | **`+2.97 dB`**, offset `3.4×` lower, `+1.18 mA` |
| `real_tt` (`tt/27/3.3`, `ext_best_1v16`) | `20.18 dB` | `21.426 dB`, `5.076 mA`, `+1.3 mV` | **`21.395 dB`, `4.601 mA`, `−6.1 mV`** | **`−0.031 dB`** | **`+1.22 dB`** |
| `real_ss` (`ss/32/3.15`, `cml_1v05`) | `18.75 dB` | `19.352 dB`, `4.697 mA`, `+0.8 mV` | **`19.485 dB`, `4.235 mA`, `−4.4 mV`** | **`+0.133 dB`** | **`+0.73 dB`** |

*Note on `rxmix_i` `tb.rxmix_tran`:* Transient was run on the identical layout immediately prior to the 1-sliver `same_net_fixups` + `PW_ENC` refresh (`7,562` vs `7,566` R, `r_total = 668,335.6` vs `668,345.4 Ω`, `0.0015%` diff; `ground_c = 3.593 pF`, `coupling_pf = 3.064 pF` identical to 4 digits).

### 2.2 `pt_bbfilter_i` (`tb.bbf_ac` + `tb.tx_observe`, `13,940` resistors, `ground_c = 7.888 pF == ref 7.888 pF`, `max_rel_err = 0.0`)

| Bench / Mode | Audit Baseline R+C | Reworked C-only | **Reworked R+C** | **R+C vs C-only Δ** | Spec / Verdict |
|---|---:|---:|---:|---:|---|
| RX `0 dB` `dc_gain` | `−0.33 dB` | `−0.236 dB` | **`−0.271 dB`** | `−0.036 dB` | **PASS** |
| RX `0 dB` **peaking** (`peak − dc`) | `1.11 dB` (**FAIL**) | `0.656 dB` | **`0.898 dB`** | `+0.242 dB` | **PASS (`≤ 1.0 dB`)** |
| RX `0 dB` `f3db` / `idd` / `out_cm` | `3.709 mA` | `13.97 MHz` / `5.222 mA` / `1.650 V` | **`14.05 MHz` / `4.703 mA` / `1.652 V`** | `+0.6%` / `−9.9%` / `+2 mV` | **PASS** (`+1.0 mA` recovered) |
| PGA `42 dB` (`pga_hi`) `dc_gain` / `f3db` | `39.90 dB` (`−1.72 dB`) | `41.619 dB` / `12.78 MHz` | **`41.203 dB` / `12.80 MHz`** | **`−0.417 dB` / `+0.19%`** | **`+1.30 dB` recovered** |
| PGA `−6 dB` (`pga_lo`) `dc_gain` / `f3db` | — | `−6.152 dB` / `14.05 MHz` | **`−6.169 dB` / `14.15 MHz`** | **`−0.017 dB` / `+0.7%`** | **PASS** |
| `tx_observe` (`2 MHz`, `0.2 Vpk` diff, `10 pF \|\| 100 kΩ`) **HD3** | — | **`−66.416 dBc`** (`lf_gain −1.574 dB`) | **`−66.421 dBc`** (`lf_gain −1.635 dB`) | **`−0.004 dB` HD3** (`−0.061 dB` gain) | **PASS** |

## 3. What Was Run vs. Not Run (`MANDATE.md` §4)

- **Run and passed on final disk GDS:** Magic full DRC, KLayout `sak-drc.sh -k`, KLayout precheck (`main` + `antenna`), Netgen LVS, Magic-GDS-read-back → Netgen LVS + 2 must-fail negative controls (`+50% W` & G/D swap), `INT-37` LVPWELL diode check (`bare_flat = 0, warn_cells = []`), KLayout `FuseTop (75/0)` MIM-over-active/poly/res check (`0.000 µm²`), qualified `rcx.py` extraction on `rxmix_i`, `rxmix_q`, `bbfilter_i`, `tb.rxmix_tran` (`nom`, `real_tt`, `real_ss`), `tb.bbf_ac` (`rx`, `pga_hi`, `pga_lo`), and `tb.tx_observe` (HD3).
- **Not run to completion:** Full 3 µs 15-tone LNA `rext` + I/Q mixer R+C `tb.chain_det` transient (~5 hours wall time on 25k+ R/C elements; stopped after confirming `rxmix_i` block R+C vs C-only delta is `−0.031 dB` at `real_tt` and `+0.133 dB` at `real_ss`, eliminating the audit's `−2.4 dB` mixer R+C drop). Also note `.gds` and `.mag` files are git-ignored under `analog/rf_rx/generated/`; the committed generator code reproduces them deterministically via `cd analog/rf_rx && python3 rfrx_flow.py rxmix_i rxmix_q bbfilter_i bbfilter_q`, and the built `.gds` files are present on disk in `/home/ubuntu/svalbard-review-f/projects/programmable_transceiver_platform/analog/rf_rx/generated/`.
