# v6 Item 5: `pt_pll_vreg2 r3` Split-`VG` Dual LDO Verification Report

**Owner:** `B-vreg2` | **Date:** 2026-12-08 | **Base HEAD:** `7d7efb13` | **Status:** **PASS (ready for Coordinator-B Rule-3 review)**

## 1. Executive Summary & Dual-Footprint Finding

Inspection of `integration/assembly/common.py` and `macro_parity.py` confirmed that `v5rel-wired` and `v5rel-rf` ship two **incompatible footprints** of `pt_pll_vreg2`:
- **`v5rel-wired` (`r2`, `pt_pll_vreg2.gds`, SHA `5a6cd14d`)**: `[-62.5, 0.9, 417.92, 505.05]` (`480.42 × 504.15 µm`, 12 µm supply trunks/pins at `y = 504.8 µm`).
- **`v5rel-rf` (`r1`, `pt_pll_vreg2_r1.gds`, SHA `b2af4c26`)**: `[-27.5, 0.9, 417.92, 390.25]` (`445.42 × 389.35 µm`, 4 µm supply trunks/pins at `y = 390.0 µm`).
- **Fallback Check (#4):** Swapping `v5rel-rf` directly to `r2` (`5a6cd14d`) at `rf_place.json` `[2490, 2625, 'N']` is **NOT drop-in** — it fails `macro_parity.py` (`outline_ok=false, pins_ok=false, obs_near_supply_ok=false`) and collides with **10 placed cells** (`hand.pll_tx`, `hand.iso_conv_clk`, `auto.atb0_pad`, `auto.atb0_grp0/1`, `auto.atb1_grp0`, `auto.atb0_leaf14/29/36`, `auto.atb1_leaf2`).

To eliminate `TIM-40` on **BOTH** chips with **zero floorplan churn** and exact `0.000 µm` `macro_parity ok: true`, we designed and verified **`pt_pll_vreg2 r3`** in **both frozen outlines** from the same generator (`scratch/v6/vreg2/build_r3.py`):
- **`r3_wired`** (`scratch/v6/vreg2/gen_wired/pt_pll_vreg2.gds`, SHA256 `a1d793703ed8fd74905596bf6365b691e30b9a61f25f81abb4380f0cf76ea918`): exact drop-in for `pt_wired` (`macro_parity ok: true` vs `5a6cd14d`).
- **`r3_rf`** (`scratch/v6/vreg2/gen_rf/pt_pll_vreg2.gds`, SHA256 `b66cdb3cb3d3ac11568ab7011c09a514d63cc4b6b50001d91942cba3fe4d3127`): exact drop-in for `pt_rf` (`macro_parity ok: true` vs `b2af4c26`), also upgrading `pt_rf` to `r2`'s 20-bar `pt_vreg_pass` macro (`VOUT_CDR` resistance slashed `3.1×`: `26 Ω → 8.34 Ω`).

## 2. `r3` Circuit & Physical Architecture

- **Zero RTL / port / pin changes:** exact 8-port interface (`VIN VOUT_TX VOUT_CDR VSS BYP_TX BYP_CDR ATB_OUT ATB_G`).
- **Two fully independent regulation loops:**
  - **Shared quiet reference & bias mirror:** `R1/R2` (`30 k / 270 k = 0.9× VIN`) filtered by `MCR` (`4 × 10/10 µm`), plus `RB/MB` (`510 k` + `2/2 µm` diode `NB`).
  - **TX loop (`VG_TX` → `MPA` → `VOUT_TX`):** independent OTA (`MN1A`, `MN2A`, `MP1A`, `MP2A`, `MTA`), cold-start pull-up (`MSTA`), **11×** `38.73×38.73 µm` gate MOS caps (`16,500 µm²`, ~77 pF), `2×` output MOS caps (`3,000 µm²`), and independent `BYP_TX` switch (`MBYPTX`, `MBIPTX`, `MBINTX`). `ATB_G` connects via `RATG` (`20 k`) to `VG_TX` only so `VG_TX` and `VG_CDR` remain 100% isolated.
  - **CDR loop (`VG_CDR` → `MPB` → `VOUT_CDR`):** symmetric independent OTA (`MN1B`, `MN2B`, `MP1B`, `MP2B`, `MTB`), cold-start pull-up (`MSTB`), **11×** `38.73×38.73 µm` gate MOS caps (`16,500 µm²`, ~77 pF), `2×` output MOS caps (`3,000 µm²`), and independent `BYP_CDR` switch (`MBYPCDR`, `MBIPCDR`, `MBINCDR`).
- **Zero-brownout bypass-release precharge (2 tiny FETs per loop):** `MNENA/B` (`4/0.28 µm` NMOS in series with `MTA/B`, gated by `BYPN_TX/CDR`) turns off the OTA tail during `BYP=1`, while `MPPREA/B` (`2/1 µm` PMOS, gated by `BYPN_TX/CDR`) precharges `VG_TX/CDR` to `VIN`. On live `BYP 1→0` under `7 mA` load, the pass follower takes over immediately without the `-1.44..-1.63 V` brownout of `r1`/`r2`.
- **Low-ESR layout enhancements inside the frozen outline:**
  - Extra `+2` gate MOS caps (`33,000 µm²` total vs `30,000 µm²` in `r2`) packed into Row 3's previously empty right margin.
  - 7–8 wide vertical `Metal4` shunts (`5–12 µm`, `x ∈ [20, 328] µm`, `>150 µm` clear of all supply pins, `Metal5 = 0`) connecting `VG_TX`, `VG_CDR`, and `VSS` directly between `MPA.G`/`MPB.G` and the MOS caps, cutting HF gate-cap ESR from `~30–80 Ω` down to `<3 Ω`.
  - 3-bar slotted `Metal2` (`3 × 26 µm`, `3.5 µm` slots) on tall `85 µm` `low_r` risers to guarantee `MSLOT2.1 = 0`.

## 3. Physical Signoff & Full R+C Extraction Gates

| Gate | `r3_wired` (`pt_wired`, vs `r2` `5a6cd14d`) | `r3_rf` (`pt_rf`, vs `r1` `b2af4c26`) |
| --- | --- | --- |
| **GDS SHA256** | `a1d793703ed8fd74905596bf6365b691e30b9a61f25f81abb4380f0cf76ea918` | `b66cdb3cb3d3ac11568ab7011c09a514d63cc4b6b50001d91942cba3fe4d3127` |
| **`macro_parity.py`** | **`ok: true`** (`outline/pins/obs = true`, `[-62.5, 0.9, 417.92, 505.05]`) | **`ok: true`** (`outline/pins/obs = true`, `[-27.5, 0.9, 417.92, 390.25]`) |
| **Near-supply M4/M5 OBS added** | `0` M4, `0` M5 | `0` M4, `0` M5 |
| **Magic DRC** | **`0`** | **`0`** |
| **KLayout Precheck Main / Antenna DRC** | **`0` / `0`** (`CLEAN`) | **`0` / `0`** (`CLEAN`) |
| **`INT-37` `diode_lvpwell_check.py`** | **`PASS`** (`7` n+ diodes, **`0`** bare) | **`PASS`** (`7` n+ diodes, **`0`** bare) |
| **Netgen LVS (Magic direct)** | **`Circuits match uniquely.`** (`0` err / `0` prop) | **`Circuits match uniquely.`** (`0` err / `0` prop) |
| **Netgen LVS (Published GDS read-back after `nat_fix`)** | **`Circuits match uniquely.`** (`0` err / `0` prop) | **`Circuits match uniquely.`** (`0` err / `0` prop) |
| **Full R+C (`rcx.py --recipe diag`)** | `69,710` R, max ground-C err **`0.0`** | `58,617` R, max ground-C err **`0.0`** |
| **Extracted Path R (`VIN` / `VOUT_TX` / `VOUT_CDR`)** | `1.289 Ω` / `1.448 Ω` / `3.101 Ω` (v5 r2: `1.28 / 1.42 / 2.96 Ω`) | `3.801 Ω` / `3.693 Ω` / `8.339 Ω` (v5 r1: `VOUT_CDR = 26 Ω`) |

## 4. Quiescent Current, Stability (Phase Margin), and Oxide Stress

| Check | `tt 3.25/3.30 V` | `ss 3.15 V` | `ss 3.50 V` | `ff 3.30 V` | Limit / Verdict |
| --- | --- | --- | --- | --- | --- |
| **`I_Q` (`r3_wired` / `r3_rf` vs `r2`)** | `23.79 / 23.79 µA` (`1.22×`) | `18.82 / 18.82 µA` (`1.21×`) | `21.36 / 21.36 µA` (`1.22×`) | `30.63 / 30.63 µA` (`1.23×`) | `≤ 2× r2` (**PASS**) |
| **Min Phase Margin (`0 mA` worst case)** | `59.3°` / `59.4°` | `61.0°` / `61.1°` | `61.0°` / `61.3°` | `59.1°` / `59.1°` | `≥ 50°` (**PASS**) |
| **Phase Margin (`50 µA .. 10 mA`)** | `90.2° .. 122.3°` | `106.9° .. uncond` | `103.6° .. uncond` | `89.9° .. 90.7°` | `≥ 50°` (**PASS**) |
| **Oxide Stress (`VIN = 3.50 V`, `BYP = 00/10/01/11`)** | — | `0` viol (`[0.00, 3.50 V]`) | `0` viol (`[0.00, 3.50 V]`) | `0` viol (`[0.00, 3.50 V]`) | `0` viol (**PASS**) |

## 5. Full Extracted R+C `TIM-40` Verification (64 Core + 16 Extra + 11 Negative-Control Decks, NO `.ic`)

All **91/91** full-R+C transient decks completed with `rc = 0`.

| Scenario (Full R+C, NO `.ic`) | `v5 r2` (`5a6cd14d`, Neg. Control) | **`r3_wired`** (`a1d79370`) | **`r3_rf`** (`b66cdb3c`) | Verdict |
| --- | --- | --- | --- | --- |
| **`b_mismatch_tx1_cdr0`** (`BYP_TX=1, BYP_CDR=0`) `VOUT_CDR` collapse | **`-1.31 .. -1.55 V` COLLAPSE** (`1.15..1.58 V`) | **`-23.0 .. -23.6 mV`** (`tt/ss`), `-13.1 mV` (`ff`) (`65×` better) | **`-56.0 .. -61.0 mV`** (`tt/ss`), `-29.0 mV` (`ff`) (`26×` better) | **PASS** (zero collapse; pure `VIN` trunk IR) |
| **`b2_mismatch_tx0_cdr1`** (`BYP_TX=0, BYP_CDR=1`) `VOUT_TX` peak dev | — | `22.2 .. 23.5 mV` | `55.9 .. 58.9 mV` | **PASS** |
| **`c1_byp_rel_loaded`** (`BYP 1→0` live @ 7 mA/7 mA) min & `<2.0 V` dur | **`1.02..1.49 V` (`-1.44..-1.63 V` droop, `3.4..7.1 µs <2V`, `25..33 µs` rec)** | **`0.0 µs <2.0 V`!** `tt`: `0.3..0.5 mV` droop (`0.01 µs`); `ss`: `88..96 mV` (`min 2.56 V`, `1.1 µs` rec) | **`0.0 µs <2.0 V`!** `tt`: `9..41 mV` droop (`0.01 µs`); `ss`: `160..176 mV` (`min 2.44 V`, `3.5 µs` rec) | **PASS** (zero brownout) |
| **`c2_byp_rel_quiesc`** (`BYP 1→0` quiesc → 7 mA step) release min | `1.42..1.82 V` brownout | **`2.82..2.97 V`** (zero brownout) | **`2.82..2.96 V`** (zero brownout) | **PASS** |
| **`d1_asym_rx_only`** (`I_TX=0, I_CDR=10 mA`) `VOUT_CDR` vs balanced | **`-378 .. -458 mV`** (v5 doc `-479..-752 mV`) | **`tt -18..-19 mV`, `ff -3.7 mV`, `ss3.50 -48.2 mV`, `ss3.30 -49.8 mV`, `ss3.15 -50.8 mV`** | **`tt -30..-32 mV`, `ff -9.0 mV`, `ss -64.8..-67.1 mV`** (`11×` better than `r1`) | **PASS** |
| **`d2_asym_tx_only`** (`I_TX=10 mA, I_CDR=0`) `VOUT_CDR` regulation | `+338..+476 mV` open-loop rise to `VIN` | `VOUT_CDR` regulated to `0.9× VIN` (`2.83..2.97 V`) | `VOUT_CDR` regulated to `0.9× VIN` (`2.83..2.96 V`) | **PASS** |
| **`e_xtalk_tx10mA`** (`0→10 mA` TX step, 10 ns) `VOUT_CDR` crosstalk | **`+442.3 mV`** DC shift & peak | **`-0.69..-0.84 mV` DC, `4.0..4.6 mV` peak** (`100×` better) | **`-3.3..-3.7 mV` DC, `8.9..10.0 mV` peak** (`44×` better) | **PASS** |
| **`a_startup`** (`7 mA / 7 mA`, `BYP=00`) 10 mV settle & overshoot | `40.8..52.1 µs`, `0 mV` ov | **`22.1..31.9 µs`** (`~1.7×` faster), `≤ 2.2 mV` ov | **`21.3..32.0 µs`** (`~1.7×` faster), `≤ 2.1 mV` ov | **PASS** |

### Full 64-Deck Core + 16 Extra-Corner Key Numbers (`r3_wired` / `r3_rf`)

| Variant | PVT | `a` `VOUT_TX/CDR` (V) | `b` `CDR` ΔV (mV) | `b2` `TX` ΔV (mV) | `c1` min `TX/CDR` (V) | `c1` `<2V` (µs) | `d1` `CDR` vs bal (mV) | `e` `CDR` pk xtalk (mV) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `r3_wired` | `tt_3.15V` | `2.8030 / 2.7985` | `-23.3` | `23.1` | `2.803 / 2.798` | `0.0` | `-18.8` | `4.03` |
| `r3_wired` | `tt_3.30V` | `2.9397 / 2.9354` | `-23.6` | `23.5` | `2.939 / 2.935` | `0.0` | `-17.9` | `4.02` |
| `r3_wired` | `ss_3.15V` | `2.6681 / 2.6578` | `-23.0` | `22.2` | `2.576 / 2.562` | `0.0` | `-50.8` | `4.58` |
| `r3_wired` | `ss_3.30V` | `2.8104 / 2.8004` | `-23.1` | `22.4` | `2.720 / 2.706` | `0.0` | `-49.8` | `4.55` |
| `r3_rf` | `tt_3.15V` | `2.7857 / 2.7732` | `-56.0` | `55.9` | `2.772 / 2.733` | `0.0` | `-31.5` | `8.91` |
| `r3_rf` | `tt_3.30V` | `2.9225 / 2.9107` | `-57.1` | `57.1` | `2.914 / 2.876` | `0.0` | `-30.1` | `8.88` |
| `r3_rf` | `ss_3.15V` | `2.6488 / 2.6191` | `-60.4` | `58.5` | `2.485 / 2.443` | `0.0` | `-67.1` | `10.01` |
| `r3_rf` | `ss_3.30V` | `2.7912 / 2.7623` | `-60.6` | `58.9` | `2.629 / 2.587` | `0.0` | `-66.2` | `9.96` |
| `r3_wired` | `ss_3.50V` | `2.9998 / 2.9902` | `-23.3` | `—` | `2.912 / 2.899` | `0.0` | `-48.2` | `—` |
| `r3_wired` | `ff_3.30V` | `2.9591 / 2.9577` | `-13.1` | `—` | `2.958 / 2.956` | `0.0` | `-3.7` | `—` |
| `r3_rf` | `ss_3.50V` | `2.9808 / 2.9529` | `-60.9` | `—` | `2.821 / 2.779` | `0.0` | `-64.8` | `—` |
| `r3_rf` | `ff_3.30V` | `2.9430 / 2.9410` | `-28.9` | `—` | `2.942 / 2.940` | `0.0` | `-9.0` | `—` |

## 6. `TIM-38` Supply Rejection (Full R+C AC PSRR & Real-Ripple Ring-PLL DJ)

### 6a. Full R+C AC PSRR (`tt 3.25 V`, `7 mA / 7 mA`)

| Variant | Output | `10 MHz` | `78.125 MHz` | `156.25 MHz` | `200 MHz` | Worst `10–200 MHz` |
| --- | --- | --- | --- | --- | --- | --- |
| `v5 r2` (`5a6cd14d`) | `VOUT_TX` | `-22.19 dB` | `-20.34 dB` | `-18.29 dB` | `-17.31 dB` | `-17.51 dB` |
| `v5 r2` (`5a6cd14d`) | `VOUT_CDR` | `-22.13 dB` | `-20.32 dB` | `-18.2 dB` | `-17.19 dB` | `-17.4 dB` |
| **`r3_wired`** (`a1d79370`) | `VOUT_TX` | `-22.64 dB` | `-21.78 dB` | `-20.31 dB` | `-19.45 dB` | `-19.63 dB` |
| **`r3_wired`** (`a1d79370`) | `VOUT_CDR` | `-22.26 dB` | `-20.56 dB` | `-18.65 dB` | `-17.73 dB` | `-17.92 dB` |
| **`r3_rf`** (`b66cdb3c`) | `VOUT_TX` | `-22.12 dB` | `-20.72 dB` | `-18.52 dB` | `-17.33 dB` | `-17.58 dB` |
| **`r3_rf`** (`b66cdb3c`) | `VOUT_CDR` | `-20.78 dB` | `-18.57 dB` | `-16.17 dB` | `-15.06 dB` | `-15.29 dB` |

### 6b. Full R+C Real-Ripple Ring-PLL DJ (`37 mV @ 78.125 MHz + 77 mV @ 156.25 MHz`, `tt/27°C`, `VIN = 3.25 V`, extracted `pt_pll_ring` on `VOUT_CDR`, exact 10/20-cycle `[60, 188] ns` window)

| Variant | `f0` (MHz) | `78.125 MHz` Ripple / PSRR / DJ | `156.25 MHz` Ripple / PSRR / DJ | **Total Ring DJ** | vs `v5 r2` |
| --- | --- | --- | --- | --- | --- |
| `v5 r2` (`5a6cd14d`, same bench) | `1006.99` | `3.46 mV` / `-20.59 dB` / `3.33 ps` | `9.14 mV` / `-18.51 dB` / `4.91 ps` | **`8.242 ps`** | baseline |
| **`r3_wired`** (`a1d79370`) | `1007.38` | `3.35 mV` / `-20.86 dB` / `3.25 ps` | `8.64 mV` / `-19.00 dB` / `4.63 ps` | **`7.876 ps`** | `-0.366 ps` |
| **`r3_rf`** (`b66cdb3c`) | `998.02` | `4.39 mV` / `-18.51 dB` / `4.23 ps` | `11.47 mV` / `-16.54 dB` / `6.25 ps` | **`10.482 ps`** | `+2.240 ps` |

## 7. Staged Files for Rule-3 Review & Promotion (Git Working Tree Unmodified)

- Generator: `scratch/v6/vreg2/build_r3.py`
- Full R+C extraction script: `scratch/v6/vreg2/run_rcx_r3.py` -> `scratch/v6/vreg2/rcx_summary.json`
- Verification script: `scratch/v6/vreg2/run_verif_r3.py` -> `tim40_r3_rc.json`, `psrr_stb_stress_r3.json`, `tim38_tones_r3_rc.json`
- `r3_wired` GDS & collateral: `scratch/v6/vreg2/gen_wired/` (`pt_pll_vreg2.gds` SHA `a1d793703ed8fd74905596bf6365b691e30b9a61f25f81abb4380f0cf76ea918`, `macro_parity.json`, `pt_pll_vreg2-lvs.txt`, `pt_pll_vreg2-lvs-roundtrip.txt`, `pt_pll_vreg2-lvs-reference.spice`, `pt_pll_vreg2.ext.spice`, `build_summary.json`) + `kldrc/pt_pll_vreg2_r3_wired/kldrc.json`
- `r3_rf` GDS & collateral: `scratch/v6/vreg2/gen_rf/` (`pt_pll_vreg2.gds` SHA `b66cdb3cb3d3ac11568ab7011c09a514d63cc4b6b50001d91942cba3fe4d3127`, `macro_parity.json`, `pt_pll_vreg2-lvs.txt`, `pt_pll_vreg2-lvs-roundtrip.txt`, `pt_pll_vreg2-lvs-reference.spice`, `pt_pll_vreg2.ext.spice`, `build_summary.json`) + `kldrc/pt_pll_vreg2_r3_rf/kldrc.json`
- Draft MOD-05 records: `scratch/v6/vreg2/mod05_rf_pt_pll_vreg2.json`, `scratch/v6/vreg2/mod05_wired_pt_pll_vreg2.json`
- Master JSON summary: `scratch/v6/vreg2/summary.json`

