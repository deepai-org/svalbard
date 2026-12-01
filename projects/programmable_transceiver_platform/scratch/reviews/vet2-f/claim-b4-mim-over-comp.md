# CLAIM-B4: Internal `G.MIMTM` / `MP.10` Audit (`pt_bbfilter_i/q`, `pt_rxmix_i/q`, `pt_lna`)

- **Author:** `coordinator-B (Antigravity)` — branch `review/vet2-f`, 2026-11-29
- **Status:** **Analysis only (zero layout changes made; awaiting `coordinator-A` ruling)**
- **Sources inspected (read-only):**
  - Published GDS: `analog/rf_rx/generated/{bbfilter_i,rxmix_i,lna}.gds` (`bbfilter_q`, `rxmix_q` identical)
  - Schematic netlists & layout generators: `analog/rf_rx/{bbfilter_i,rxmix_i,lna}.spice`, `bbf_layout.py`, `lna_layout.py`, `rfrx_flow.py`, `generated/*-layout.json`
  - Active `pt_rf` floorplan: `fp-plan-code` `integration/assembly/fp_plan/{rf_place.json,cfg.py}`
- **Rule audited:** GF180MCU DRM `G.MIMTM` / `MP.10` (*"Do not place sensitive / matched analog circuitry under MIM capacitors"* — film stress from M4/M5/FuseTop + high-k nitride shifts `V_th` by ~1–5 mV and unsilicided `ppolyf_u_1k` sheet resistance by ~1–3%, causing severe mismatch when differential/matched twins see asymmetric MIM coverage).

---

## 1. Executive Summary & Recommended Ruling

| Block (`pt_rf`) | MIM count / plate area | Devices under `FuseTop (75/0)` | Sensitive / matched under MIM? | Recommended ruling | Floorplan / performance cost |
|---|---:|---|---|---|---|
| **`pt_lna`** | 24 / `7,824 µm²` | 23/138 MOS, 1/37 RES | **NO — 100% of RF input pair, all 22 cascode/attenuator legs, and all 6 RF resistors are CLEAR.** Only `vtk` MOS decap (6/9), `vtk` supply switch, digital enable switches, shared tail `XMN17`, and a uniformly 100%-covered single-ended bias ladder (`XMP1/4/6/8`) sit under MIM. | **WAIVE (no layout change needed)** | 0 area, 0 perf, 0 schedule |
| **`pt_rxmix_i/q`** | 7 / `9,280 µm²` | 28/58 MOS, 10/15 RES | **YES — HIGH (asymmetric!):** **3/4** passive mixer quad switches (`XX5_XMN1/7/13/19`), **2/4** TIA op-amp input diff-pair halves (`XX7/8_XMP61/181`, 4–52% vs 0%), **1/4** TIA tail current sources (`60%` vs 0%), and **5/6** 5-bit offset DAC mirror legs (`12–100%` vs 0%). | **FIX (move 7 MIMs to dedicated `190×65 µm` band inside `pt_rxmix_i/q`)** | **Fits existing `pt_rf` floorplan with ZERO other block moves** (`+65 µm` into `141 µm` gap before `lo_ext`); **~0 dB NF/gain/BW cost** (use 3 µm M3/M4 strap on `XC2` 4 pF RF shunt) |
| **`pt_bbfilter_i/q`** | 119 / `33,713 µm²` | 120/487 MOS, 78/192 RES across 6 subcells | **YES — HIGH (asymmetric!) in all 4 Tow-Thomas integrators (`tta`, `2×ttb`, `ttq`)** + **MED in `s1` (8-bit DCOC DAC only; Stage-1 OTA & all 54 PGA resistors are CLEAR)**; **`ctl` is 100% BENIGN** (5 digital inverters only). In `ttb` (×2), **1/2** OTA input pair (`100%` vs 0%), **1/2** CMFB pair, **1/2** primary `16 kΩ` input resistor (`XR1/2`), and **1/2** Miller resistor sit under MIM; `tta`/`ttq` have `52% vs 80%`, `11% vs 50%`, and `3/4` matched resistor coverage. | **FIX (move MIM banks into dedicated cap strip per integrator subcell + `s1`, re-pack inside existing bbox)** | **~0% top-level bbox growth** (`pt_bbfilter_i` already has `176,325 µm²` empty space vs `~43,000 µm²` needed for spaced MIMs); **< 0.5% `C_int`, < 0.1% `R_int`, zero NF/HD3/BW hit** |

---

## 2. Block-by-Block Device Classification

### 2.1 `pt_lna` (`lna.gds`, `294 × 443 µm`, 24 MIMs = `7,824 µm²`)

**CLEAR (0% MIM overlap — all matched RF & differential devices):**
- **Input differential pair:** `XMN249`, `XMN468` (`nfet_03v3 W=5 L=0.28 nf=90`, 0/2 under MIM).
- **All 22 cascode & attenuator steering legs:** `XMN340..650` (`W=4.69/5.0 L=0.28 nf=1..30`, 0/22 under MIM).
- **All RF degeneration, gate, and termination resistors:** `XR8/12` (`82u`), `XR9/13` (`40u`), `XR17/18` (`3u`) (0/6 under MIM).
- **All tank-tune & bypass switches + `vg` decap:** `XMN701..749`, `XMN464..685`, `XMN219` (0% under MIM).

**UNDER MIM (every single overlapped device):**

| Device(s) | Type & size | MIM coverage | Circuit role | Classification |
|---|---|---:|---|---|
| `XMH1..85` (6 of 9) | `nfet_06v0 20/2 nf=12` | 5–42% | `vtk` MOS decoupling capacitors (`D=S=B=VSS, G=vtk`) | **Benign** |
| `XMP10` (1/1) | `pfet_03v3 5/0.28 nf=80` | 8% | `VDD -> vtk` tank supply feed (`V_G=VSS`, triode) | **Benign** |
| `XMN2,8,15,16`, `XMP3` (5/5) | `nfet 2/0.28`, `pfet 1/0.28` | 100% | Digital power-down pull-downs/pull-ups (`enb`/`en`) | **Benign** |
| `XMN17` (1/1) | `nfet_03v3 5/0.5 nf=101` | 82% | Shared single-ended tail current source (common to P & N) | **Benign** (common-mode only; ≤1–2% ΔI vs ±15% PVT) |
| `XMP1,4,6,8` (4/4) | `pfet_03v3 5/0.5 nf=2` | **100% all 4** | Single-ended PMOS bias mirror (`ibias -> vgr, vtc, vtg`) | **Low-risk / matched stress** (all 4 sit in same row `y=15.9`, 100% uniform coverage → ratio tracks) |
| `XMN1,3,9,10,11,12`, `XR1` (7/7) | bias diodes/legs + `XR1` 1 kΩ | 100% | Single-ended bias reference ladder & ATB sense resistor | **Low-risk** (non-differential, common-mode only) |

**Verdict (`pt_lna`):** **SAFE TO WAIVE.** Zero differential/matched signal devices sit under MIM. No layout change is recommended.

---

### 2.2 `pt_rxmix_i/q` (`rxmix_i.gds`, `190 × 280 µm = 57,083 µm²`, 7 MIMs = `9,280 µm²`)

The 7 MIMs sit in two rows at `y = 12.7..60.6 µm` (`XX7_XC1` 48×48, `XX8_XC1` 48×48, `XC2` 44.7×44.7) and `y = 75.2..106.8 µm` (`XX4_XC1` 31.6×31.6, `XC1` 31.6×31.6, `XC3` 18.4×18.4, `XC4` 18.4×18.4), landing directly on the lower active rows (`y = 13..105 µm`):

| Device(s) | Type & size | Hit / Total | MIM coverage | Circuit role | Classification |
|---|---|---:|---:|---|---|
| **`XX5_XMN1,7,13,19`** | `nfet_03v3 5/0.28 nf=6` | **3 / 4** | **100%, 100%, 100%, 0%** | **Passive mixer RF-to-BB switch quad** | **SENSITIVE (HIGH — asymmetric 3/4)** → degrades IIP2, LO feedthrough, DC offset |
| **`XX7/8_XMP61,181`** | `pfet_03v3 20/1.0 nf=120` | **2 / 4** | **52%, 4%, 0%, 0%** | **TIA op-amp input differential pairs (`x_p/x_n` vs `atb_vcm`)** | **SENSITIVE (HIGH — asymmetric 2/4)** → ~1–5 mV `ΔV_th` injects direct DC offset & P/N imbalance |
| **`XX7/8_XMP49,429`** | `pfet_03v3 20/1.0 nf=12` | **1 / 4** | **60%, 0%, 0%, 0%** | **TIA tail current sources (`XX7`/`XX8`)** | **SENSITIVE (MED-HIGH — asymmetric 1/4)** → P/N TIA `g_m` / offset mismatch |
| **`XX6_XMN1,6,8,10,12,15`** | `nfet_03v3 L=3.12` (1:1:2:4:8:16) | **5 / 6** | **30, 0, 12, 100, 100, 44%** | **5-bit offset-cancellation current DAC mirror** | **SENSITIVE (MED)** → non-uniform stress degrades binary DNL (MSB `nf=4` 44% vs MSB-1 `nf=2` 100%) |
| `XX4_XR1/2` (5/6) | `ppolyf_u_1k 1×16.67` | 5 / 6 | 30–100% | `atb_vcm` resistor divider (common-mode) | Low-risk (common-mode shift ≤ 1%) |
| `XR1_0..4` (5/5) | `ppolyf_u_1k 1×20` | 5 / 5 | 100% | Single-ended `vbpf` RC bias filter | Benign |
| `XX1..4` switches/inv, `XX6` steers | `0.28 µm` digital/switches | 12 / 19 | 100% | Digital enables, `hibb`, DAC steer switches | Benign |
| *Clear:* `XR2/3` (`11.6u`), `XX7/8_XR1`, `XX7/8_XMN1/5/9`, `XX7/8_XMP317` | TIA feedback R, Miller R, NMOS load & output stage | **0 / 12** | 0% | Matched TIA feedback & output | **CLEAR** |

---

### 2.3 `pt_bbfilter_i/q` (`bbfilter_i.gds`, `586 × 641 µm = 375,719 µm²`, 119 MIMs = `33,713 µm²`)

| Subcell (instances/ch) | MIMs / area | Sensitive devices under MIM | Benign / Clear | Verdict |
|---|---:|---|---|---|
| **`pt_bbf_ctl`** (×1) | 1 / `999 µm²` | **NONE (0)** — only 5 digital CMOS inverter pairs (`nfet 1/0.28`, `pfet 2/0.28`) under `XC1` (`atb_vcm` 2 pF). | All signal switches (`XX42..59`), bias mirror (`XX41`), all 20 resistors **CLEAR**. | **BENIGN (no fix needed)** |
| **`pt_bbf_s1`** (×1) | 22 / `3,726 µm²` | **8-bit fine DCOC DAC (`XX1_XMN1..27`, `L=16 µm`, `W=0.5..4, nf=1..16`):** diode `XX1_XMN1` at 100%, bits `b0..b7` at `68, 68, 68, 62, 54, 61, 73, 27%` (MSB 27% vs MSB-1 73% → mid-code DNL jump). | **ALL Stage-1 OTA transistors (`XX14`, 0/14) and ALL 54 PGA/DCOC resistors (0/54) are 100% CLEAR!** | **MED (fix while touching `bbf_layout.py`)** |
| **`pt_bbf_tta`** (×1) | 22 / `7,103 µm²` | **OTA input pair (`XMP18/26`):** `52% vs 80%`; **NMOS active load (`XMN1/5`):** `50% vs 100%`; **output NMOS (`XMN9/17`):** `23% vs 100%`; **output PMOS (`XMP63/78`):** `71% vs 86%`; **matched resistors:** `3/4` `XR1/3/10/12` (`16u`, 44–100%), **`1/2`** `XR2/11` (`5.33u`), **`1/2`** `XR7/16` (`3.13u`), **`1/2`** Miller `XX13_XR1/2` (`3u`), plus `2/2` asymmetric `XR4/5/6/8/9` (`21–100%`). | `qt`/`bw` switches & `pd` switches (benign). | **HIGH — FIX** |
| **`pt_bbf_ttb`** (**×2!**) | 26 / `7,391 µm²` each | **MAXIMUM ASYMMETRY:** **OTA input pair (`XMP18/26`):** **`1/2` (`100%` vs `0%`!)**; **CMFB diff pair (`XMP97/101`):** **`1/2` (`100%` vs `0%`!)**; **NMOS active load (`XMN1/5`):** **`7%` vs `100%`**; **output NMOS (`XMN9/17`):** **`12%` vs `100%`**; **primary integrator input resistors (`XR1/2`, `16u`):** **`1/2` (`100%` vs `0%`!)**; **Miller resistors (`XX1_XR1/2`):** **`1/2` (`100%` vs `0%`!)**; CMFB sense R (`5/6`, 6–39%). | `bw` switches & `pd` switches (benign). | **HIGH — FIX** |
| **`pt_bbf_ttq`** (×1) | 22 / `7,103 µm²` | **OTA input pair (`XMP18/26`):** `75% vs 100%`; **NMOS active load (`XMN1/5`):** `56% vs 100%`; **output NMOS (`XMN9/17`):** `11% vs 50%`; **output PMOS (`XMP63/78`):** `73% vs 88%`; **matched resistors:** `3/4` `XR1/3/10/12` (`16u`, 48–100%), **`1/2`** `XR2/11` (`5.33u`), **`1/2`** `XR8/17` (`1.25u`), **`1/2`** `XR9/18` (`15.06u`). | `qt`/`bw` switches & CMFB pair (0%). | **HIGH — FIX** |

---

## 3. Proposed Fixes & Quantitative Performance / Area Trade-offs

### Option 1 (RECOMMENDED): Move MIMs off active rows into a dedicated adjacent MIM band (`lna_layout.py` / `bbf_layout.py`)
Keep every capacitor as `cap_mim_2f0_m4m5_noshield` (**zero schematic/netlist/LVS-reference change**), and modify `place_caps()` in `lna_layout.py` (for `rxmix_i/q`) and `bbf_layout.py` (for `tta`, `ttb`, `ttq`, `s1`) to tile MIMs in a dedicated cap band directly above (or beside) the active rows instead of over them.

- **`pt_rxmix_i/q` cost:**
  - **Area & floorplan:** 7 MIMs (`9,280 µm²` plate → `~11,500 µm²` with `CAP_SEP=1.4 µm` + tabs) fit in a `190 × 65 µm` band at the top of `pt_rxmix_i/q`, growing the cell from `190 × 280 µm` to **`190 × 345 µm` (`+65 µm`, `+23%`)**. In `fp-plan-code` `rf_place.json`, `rxmix_i` (`1554, 1720, "W"`) and `rxmix_q` (`1554, 1950, "W"`) are rotated 90°, so height grows along `+X` from `x = 1834` to `1899` — **fitting cleanly inside the existing `141 µm` gap before `lo_ext` (`x = 1975`) with `76 µm` to spare and ZERO movement of any other block!**
  - **Electrical performance:** Adding ~40–70 µm of M3/M4 wire from the cap band to the active rows:
    - `XX4_XC1` (`atb_vcm`, 2 pF) & `XC1` (`vbpf`, 2 pF): pure DC bias bypass (`50–100 kΩ` filters) → **0 impact**.
    - `XX7/8_XC1` (4.61 pF Miller comp in series with `2 kΩ` `XX7/8_XR1`): `~10 Ω` wire R = `0.5%` of `2 kΩ`, `~6 fF` parasitic = `0.13%` of `4.61 pF` → **< 0.2° PM change, 0 NF/gain/BW impact**.
    - `XC3/4` (0.68 pF TIA feedback across `11.6 kΩ`): `~10 Ω` = `0.09%`, `~6 fF` = `< 1%` → **0 NF/gain/BW impact**.
    - `XC2` (4.0 pF differential RF shunt across `x_p–x_n` at 2.45 GHz): route on a **3 µm wide M3/M4 differential strap** so series `R < 2 Ω` and `L < 0.04 nH` (`X_L = 0.6 Ω` vs `X_C = 16 Ω`) → **< 0.1 dB gain/NF/IIP3 impact**.
  - **Benefit:** Eliminates asymmetric MIM stress on mixer quad (`3/4`), TIA input pairs (`2/4`), TIA tails (`1/4`), and offset DAC (`5/6`), protecting IIP2, IMRR, and DC offset.

- **`pt_bbfilter_i/q` cost:**
  - **Area & floorplan:** Inside `pt_bbfilter_i`'s existing `586 × 641 µm` bbox (`375,719 µm²`), the 6 subcells currently occupy only `199,394 µm²` (`53%`), leaving **`176,325 µm²` of empty internal whitespace** (including an open `185 × 155 µm = 28,675 µm²` bay directly beside `pt_bbf_ttq`, a `69 × 226 µm` strip right of `pt_bbf_s1`, and `112 µm` below). Moving all MIMs of `tta`, `2×ttb`, `ttq`, and `s1` (`32,714 µm²` plate → `~43,000 µm²` spaced) into dedicated ~45–60 µm cap strips inside each subcell and re-packing the 6 subcells fits inside **`~0%` (at most `+0–8%`) of the existing `586 × 641 µm` bbox** — **ZERO top-level floorplan perturbation!**
  - **Electrical performance:** Baseband frequencies are `1–20 MHz`, `R_int = 16 kΩ`, `C_int = 0.26–6.4 pF`:
    - Extra `~50–70 µm` M3/M4 trace on `mp/mn` summing nodes adds `~5–7 fF` (`< 0.5%` of `C_int`, `< 3%` of OTA input `C_gs`, absorbed by 3-bit `fc_fine` trim) and `~13 Ω` (`0.08%` of `R_int`, `< 4%` of `bw` switch `R_on`).
    - **Zero measurable degradation to NF, HD3/IIP3, gain, cutoff range, or OTA phase margin** (must still re-verify extracted `bbf_bench.py` after layout).
  - **Benefit:** Eliminates `100% vs 0%` stress asymmetry on `ttb` OTA input pairs, CMFB pairs, and `16 kΩ` integrator resistors, plus `tta`/`ttq` asymmetries and `s1` DCOC DAC DNL skew.

### Option 2 (NOT RECOMMENDED for signal caps): Swap MIM to MOS (`cap_nmos_03v3_b`) or MOM (`M1–M4`)
- **MOS cap (`3.6 fF/µm²`):** **Unusable on any signal-path cap** (`XC2/3/4`, `XX7/8_XC1` in `rxmix`; all integrating/feedback caps in `bbfilter`) because voltage-dependent `C(V)` across 1–2 Vpp swings collapses `HD3`/`IIP3` by ~20–30 dB and shifts filter cutoff with signal amplitude. Usable **only** on pure DC bypass caps (`rxmix` `XX4_XC1` `atb_vcm` & `XC1` `vbpf` = `2,000 µm²` → `~1,100 µm²` MOS cap, saving ~15 µm of `rxmix` height at the cost of schematic/LVS churn; not worth it since Option 1 already fits the `141 µm` floorplan gap!).
- **MOM finger cap (`M1–M4`, ~`0.30 fF/µm²`):** `6.7×` larger area (`~62,000 µm²` for `rxmix`, `~220,000 µm²` for `bbfilter` caps alone — explodes both blocks out of the die!) plus `4×` higher bottom-plate parasitic to substrate. **Rejected.**

### Option 3 (Fallback if schedule forbids re-running `rxmix`/`bbfilter` layouts): Partial symmetry / waiver
- **Not recommended for `pt_bbfilter_i/q` (`ttb` has 100%/0% on input pair & input resistors) or `pt_rxmix_i/q` (`3/4` mixer quad & `2/4` TIA input pair):** Option 1 is a small, localized router change (`bbf_layout.py` / `lna_layout.py` `place_caps` + `bbfilter_i` subcell packing), zero schematic change, zero top-level floorplan disruption, and ~0 performance penalty.

---

## 4. Summary Recommendation for `coordinator-A`

1. **`pt_lna`:** **Waive `G.MIMTM`** — zero matched/differential/RF devices under MIM.
2. **`pt_rxmix_i/q`:** **Approve Option 1** (dedicated `190×65 µm` MIM band in `lna_layout.py` with 3 µm wide M3/M4 strap on `XC2`; fits existing `141 µm` gap to `lo_ext` with zero floorplan moves).
3. **`pt_bbfilter_i/q`:** **Approve Option 1** on `tta`, `ttb`, `ttq`, and `s1` (leave `ctl` untouched — 100% benign); re-pack 6 subcells inside the existing `586×641 µm` bbox (`176 kµm²` internal whitespace available).
4. Re-run `rfrx_flow.py` DRC, read-back LVS, and extracted `bbf_bench.py` / `tb.py` checks once approved.
