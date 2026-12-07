# v5 Track B2 — `LO-04` Closure: `pt_lc_qvco5` `Q = 3.5` Startup Margin

**Status:** **CLOSED / PASS** (all physical, drop-in parity, extracted R+C `Q = 3.5..6.0` & `±15% L`, negative-control, and qualified phase-noise gates passed).

- **Published GDS:** [`projects/programmable_transceiver_platform/analog/timing/generated/lcvco/pt_lc_qvco5.gds`](../../../projects/programmable_transceiver_platform/analog/timing/generated/lcvco/pt_lc_qvco5.gds)
- **Published GDS SHA256:** `68b92149da1e5555efc51ace64222148edf72c06c49cb75cec23ec114dd8c08c`
- **v4 Baseline (`aa6b8e33`) GDS SHA256:** `f57a28b811ff5f14c30594f9dd11662db605cee8a9f5c5e6fba3807d45a4508f`
- **Consolidated Machine-Readable Evidence:** [`v5_lo04_summary.json`](./v5_lo04_summary.json)

---

## 1. Root Cause of v4 `r9` Failure & v5 Architectural Changes

In v4 (`pt_lc_qvco5 r9`), under the regulated `VDD_LO` supply (`BYP = 0`, `pt_lo_vreg` `TRIM = 111` delivering `2.756–2.759 V` at `ss/32°C/3.50V`), three compounded bottlenecks starved startup negative conductance:
1. **Header & rail IR drop:** The `50 × 10 µm` PMOS header (`CMLSEL`) dropped `~100 mV` (`Vddci = 2.660 V`), and the single-ended `1.2 µm` `VDDC` side strap added `45–91 Ω` per finger.
2. **Tail collapse into deep triode:** `V(TSI)` dropped to `120 mV`, limiting `I_tot` to `14.3 mA` (`7.15 mA/core`).
3. **Insufficient small-signal `-Gm`:** Extracted R+C `-Gm` fell to `9.89 mS` (`b=6`) and `8.33 mS` (`b=15, PF85`) vs the real-load `Q = 3.5` tank conductance of `7.52 mS` (`L×1.00`) and `8.94 mS` (`L×0.85`), yielding **`0.93×` (`Q=3.5`) and `1.03×` (`Q=4.0`)** — failing to start.

### v5 (`rf_v5s`) Design Changes — Strictly Inside `pt_lc_qvco_rf`

All edits stay **strictly inside `pt_lc_qvco_rf`**; `pt_lc_qvco_aux` (including `XNB = 1.44u/1.0u` and the `1 kHz` `TAILG` flicker filter), `pt_spiral_ind` (`290 µm`, `L = 2.4751 nH`), the west-edge port routing channel, all 19 ports, and all `IND_MK`/`PMNDMY` keepout markers are **100% untouched**.

| Parameter | v4 `r9` | v5 (`rf_v5s`) | Effect |
|---|---|---|---|
| NMOS cross-coupled pair (`nn × wf_n / 0.28u`) | `24 × 5.0u` (`120u`/side) | **`36 × 7.5u` (`270u`/side)** | `2.25×` NMOS width |
| PMOS cross-coupled pair (`np × wf_p / 0.28u`) | `32 × 5.0u` (`160u`/side) | **`36 × 6.5u` (`234u`/side)** | `1.46×` PMOS width |
| Quadrature coupling pair (`ncp × wf_cp / 0.28u`) | `8 × 5.0u` (`40u`/side, `33%`) | **`18 × 5.0u` (`90u`/side, `33%`)** | Cuts `Q-I` error from `6–8°` to `0.06–1.20°` |
| Tail mirror per core (`2 × tail_f × W / L`) | `2×40×20u / 1.0u` (`1600u/1.0u`) | **`2×41×15.5u / 0.5u` (`1271u/0.5u`)** | `~1.6×` mirror gain with untouched `10 µA` `IBIAS` & `XNB` |
| PMOS header (`hdr_f × hdr_w / 0.28u`) | `50 × 10.0u` (`500u`) | **`72 × 16.0u` (`1152u`)** | `2.3×` header width; `Vddci` raised to `2.693 V` |
| Band bank (15 active cells; slot 7 empty in v5) | `15+1` × `9.0u` MIM, `5×5.0u` sw | **`15` × `7.6u` MIM, `3×2.8u` sw** | Preserves v4 pitch/bus `x`; cuts off-state `C` for `±15% L` |
| Varactor (`var_f × W / L` per side) | `17 × 10.0u / 1.0u` | **`5 × 8.0u / 1.0u`** | Balances `C_min` & lowers `Kg` (`-10.6..-34.1 MHz/V`) |
| Internal supply strapping (all inside `pt_lc_qvco_rf`) | Single side M4 straps | **Non-crossing `2.6u` `EXTRA_VDDC`/`EXTRA_TS`, `2.0u` `EXTRA_VSS` + M5 over `VDD`, slim M4/M5 tank buses** | Eliminates `VDDC`/`TS` IR drop without adding tank `C` |

---

## 2. Strict Drop-In Parity, M4/M5 OBS Diff, and Physical Signoff

| Gate | Tool / Script | Result |
|---|---|---|
| **Official `macro_parity.py` (`0c434956`)** | KLayout `0.30.9`, `5.0 µm` supply halo | **`ok: true`** (`outline_ok: true`, `pins_ok: true`, `obs_near_supply_ok: true`) |
| **Outline BBox Parity** | `check_parity_obs.py` & `macro_parity.py` | **`0.000 µm` exact match**: `[-359.0, -269.52, 521.4, 403.6] µm` |
| **Pin Parity (`19/19`)** | Name, layer, `(x, y)`, and metal bbox | **`0.000 µm` exact match** (`missing: []`, `extra: []`, `changed: {}`) |
| **Keepout Marker Parity** | `IND_MK (151/5)` & `PMNDMY (152/5)` XOR | **`0.000 µm²` XOR** (`0.33118568 mm²`) |
| **M4 / M5 OBS Diff vs v4** | `VDD`, `VDDB`, `VSS` (`5 µm` & `50 µm` halo) | **`0` added/removed/moved shapes** within `5 µm` or `50 µm` of any pin; **nearest M4/M5 diff is `363.37 µm` from supply pins** (`0` shapes outside `pt_lc_qvco_rf`) |
| **Magic DRC** | `pt_lc_qvco5_core` & `pt_lc_qvco5` top | **`0`** (`drc.txt`: `0`) |
| **KLayout DRC (`sak-drc.sh -k`)** | `gf180mcuD` | **`0` violations** (`by_rule: {}`) |
| **KLayout Precheck (`gf180mcu.drc`, deep)** | `main` (`all,-antenna,-density,-cup`) + `antenna` | **`main = 0`**, **`antenna = 0`** (`lcvco5-kldrc.json`) |
| **Read-Back LVS (Flat Top)** | Magic GDS read-back + Netgen (`gf180mcuD_setup.tcl`) | **`unique_match: true`**, `property_errors: false`, `port_shorts: [["IN","IP"], ["QN","QP"]]` |
| **Read-Back LVS (Hierarchical Core)** | `pt_lc_qvco5_core` (4 separate tank pins) | **`unique_match: true`**, `property_errors: false` |
| **Diode LVPWELL Check (`INT-37`)** | `diode_lvpwell_check.py` | **PASS** (`9` n+ diodes, `0` outside LVPWELL) |
| **GF180 Dummy Fillcheck** | `fill_all.rb` + `chk9.py` (all 7 layers) | **PASS** (`0` dummies in marker, `0` within `25 µm` of spiral metal across `COMP`, `Poly2`, `Metal1..Metal5`) |

---

## 3. Extracted R+C Small-Signal Startup Margin (`-Gm * Rp_loaded`)

Measured on flat Magic `extresist` RC-extracted `pt_lc_qvco_rf` (`AC` at `2.45 GHz`) against exact measured loaded tank conductance (spiral + `0.5 Ω` feed + real extracted `lo_ext` + `lo_mmd` + `lo_mmd_qdum` + `lo_obs` + `pt_lc_acinv`: `G_load = 7.52 mS` at `Q=3.5 L×1.00`, `8.94 mS` at `Q=3.5 L×0.85`, `6.49 mS` at `Q=3.5 L×1.15`).

| Case | `-Gm` (mS) | `G_load` (mS) | Margin (Loaded) | Margin (Spiral-Only) | `Vddci` (V) | `Vtsi` (V) | `I_tot` (mA) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **v5 `TT` (`27°C, 2.765V`, `b=4`, `Q=3.5, L×1.00`)** | **23.23** | 7.52 | **3.09×** | **3.50×** | 2.693 | 0.276 | 31.79 |
| **v5 `SS` (`32°C, 3.50V / 2.756V BYP=0`, `b=4`, `Q=3.5, L×1.00`, `rser=5Ω`)** | **19.12** | 7.52 | **2.54×** | **2.88×** | 2.693 | 0.164 | 24.29 |
| **v5 `SS` (`2.756V BYP=0`, `b=0`, `Q=3.5, L×1.15`, `rser=5Ω`)** | **19.90** | 6.49 | **3.07×** | **3.48×** | 2.693 | 0.164 | 24.29 |
| **v5 `SS PF85` (`2.756V BYP=0`, `b=15`, `Q=3.5, L×0.85, cw=0.90, rser=5Ω`)** | **16.99** | 8.94 | **1.90×** | **2.16×** | 2.693 | 0.164 | 24.29 |
| **v5 `SS315` dropout (`2.530V BYP=0`, `b=4`, `Q=3.5, L×1.00`)** | **16.97** | 7.52 | **2.26×** | **2.56×** | 2.479 | 0.108 | 18.19 |
| **v5 `FF` (`22°C, 2.772V`, `b=4`, `Q=3.5, L×1.00`)** | **25.93** | 7.52 | **3.45×** | **3.91×** | 2.704 | 0.492 | 34.59 |
| v4 `r9` `TT` (`2.765V`, `b=6`, `Q=3.5, L×1.00`) | 12.61 | 7.52 | 1.68× | 1.90× | 2.644 | 0.184 | 19.69 |
| v4 `r9` `SS` (`2.759V BYP=0`, `b=6`, `Q=3.5, L×1.00`, `rser=5Ω`) | 9.89 | 7.52 | 1.32× | 1.49× | 2.660 | 0.120 | 14.29 |
| v4 `r9` `SS PF85` (`2.759V BYP=0`, `b=15`, `Q=3.5, L×0.85`) | 8.33 | 8.94 | **0.93× (FAIL)** | 1.06× | 2.660 | 0.120 | 14.29 |
| v4 `r9` `SS PF85` (`2.759V BYP=0`, `b=15`, `Q=4.0, L×0.85`) | 8.33 | 8.10 | **1.03× (FAIL)** | 1.19× | 2.660 | 0.120 | 14.29 |

---

## 4. Extracted R+C Transient Matrix (20 Cases — Real `lo_ext` + `lo_mmd` + `lo_mmd_qdum` + `lo_obs` Loads)

All 20 cases simulated with flat Magic `extresist` RC-extracted `pt_lc_qvco_rf` driving the real extracted downstream LO distribution chain (`lo_ext` + `lo_mmd` + `lo_mmd_qdum` + `lo_obs` + `pt_lc_acinv`).

| Group / Case | Corner / `V_q` | `L` Scale | `Q` | Band / `VT` | Osc? | `f` (GHz) | `Q - I` (°) | `VpkI` (`Vppd`) | `LO_vpp` (V) | `I_qvco` (mA) | Verdict |
|---|---|---:|---:|---|---|---:|---:|---:|---:|---:|---|
| `G1_TT_b0_L115_Q35` | `tt / 2.765V` | `1.15` | `3.5` | `0 / 2.32V` | **Yes** | **2.5506** | `-90.24` | `2.093` (`4.19`) | `1.506` | `33.4` | **PASS (`>=2.50G`)** |
| `G1_TT_b15_L085_Q35` | `tt / 2.765V` | `0.85` | `3.5` | `15 / 0.30V` | **Yes** | **2.3456** | `-91.01` | `1.541` (`3.08`) | `1.291` | `35.4` | **PASS (`<=2.40G`)** |
| `G1_SS_b0_L115_Q35` | `ss / 2.756V` | `1.15` | `3.5` | `0 / 2.31V` | **Yes** | **2.5066** | `-90.08` | `2.066` (`4.13`) | `1.304` | `29.7` | **PASS (`>=2.50G`)** |
| `G1_SS_b15_L085_Q35` (`PF85`) | `ss / 2.756V` | `0.85` | `3.5` | `15 / 0.30V` | **Yes** | **2.2904** | `-91.20` | `1.345` (`2.69`) | `0.953` | `30.8` | **PASS (`<=2.40G`)** |
| `G2_TT_b0_L100_Q84` | `tt / 2.765V` | `1.00` | `8.4` | `0 / 2.32V` | **Yes** | **2.7450** | `-89.88` | `2.399` (`4.80`) | `1.551` | `30.5` | **PASS (nom hi)** |
| `G2_TT_b15_L100_Q84` | `tt / 2.765V` | `1.00` | `8.4` | `15 / 0.30V` | **Yes** | **2.1912** | `-90.48` | `2.028` (`4.06`) | `1.614` | `33.8` | **PASS (nom lo)** |
| `G2_TT_b4_L100_Q35` | `tt / 2.765V` | `1.00` | `3.5` | `4 / 1.40V` | **Yes** | **2.5245** | `-90.25` | `1.910` (`3.82`) | `1.424` | `34.4` | **PASS** |
| `G2_SS_b4_L100_Q35` | `ss / 2.756V` | `1.00` | `3.5` | `4 / 1.40V` | **Yes** | **2.4763** | `-90.17` | `1.838` (`3.68`) | `1.177` | `30.9` | **PASS** |
| `G2_SS_b4_L100_Q50` | `ss / 2.756V` | `1.00` | `5.0` | `4 / 1.40V` | **Yes** | **2.4969** | `-89.98` | `2.041` (`4.08`) | `1.287` | `29.9` | **PASS** |
| `G2_SS_b4_L100_Q60` | `ss / 2.756V` | `1.00` | `6.0` | `4 / 1.40V` | **Yes** | **2.5013** | `-89.94` | `2.124` (`4.25`) | `1.333` | `29.3` | **PASS** |
| `G2_SS315_b4_L100_Q35` | `ss315 / 2.530V` | `1.00` | `3.5` | `4 / 1.30V` | **Yes** | **2.4798** | `-90.25` | `1.655` (`3.31`) | `0.922` | `26.2` | **PASS (dropout)** |
| `G2_FF_b4_L100_Q35` | `ff / 2.772V` | `1.00` | `3.5` | `4 / 1.40V` | **Yes** | **2.5874** | `-90.37` | `1.874` (`3.75`) | `1.491` | `35.6` | **PASS** |
| `G3_SS_b4_L100_Q25` | `ss / 2.756V` | `1.00` | `2.5` | `4 / 1.40V` | **Yes** | **2.4283** | `-90.45` | `1.588` (`3.18`) | `1.047` | `31.3` | **PASS (`Q_min`)** |
| `G3_SS_b4_L100_Q20` | `ss / 2.756V` | `1.00` | `2.0` | `4 / 1.40V` | **Yes** | **2.3657** | `-90.86` | `1.378` (`2.76`) | `0.946` | `30.9` | **PASS (`Q_min`)** |
| `G3_SS_b4_L100_Q15` | `ss / 2.756V` | `1.00` | `1.5` | `4 / 1.40V` | **Yes** | **2.2114** | `-91.47` | `0.980` (`1.96`) | `0.781` | `28.7` | **PASS (`Q_min <= 1.5`)** |
| `G3_TT_b4_L100_Q15` | `tt / 2.765V` | `1.00` | `1.5` | `4 / 1.40V` | **Yes** | **2.2829** | `-91.34` | `1.280` (`2.56`) | `1.160` | `35.2` | **PASS (`Q_min <= 1.5`)** |
| `G4_NEG_v5_EN0` | `tt / 2.765V, EN=0` | `1.00` | `8.4` | `4 / 1.40V` | **No** | — | — | `0.001` | `0.000` | `0.0` | **PASS (neg ctrl)** |
| `G4_NEG_v5_Q10_SS` | `ss / 2.756V` | `1.00` | `1.0` | `4 / 1.40V` | **No** | — | — | `0.246` | `0.350` | `24.6` | **PASS (`1.0 < Q_min <= 1.5`)** |
| `G4_V4r9_SS_PF85_Q35` | **v4 `r9`**, `ss / 2.759V` | `0.85` | `3.5` | `15 / 0.30V` | **No** | — | — | `0.000` | `0.000` | `14.3` | **CONFIRMED v4 FAIL** |
| `G4_V4r9_SS_PF85_Q40` | **v4 `r9`**, `ss / 2.759V` | `0.85` | `4.0` | `15 / 0.30V` | **No** | — | — | `0.000` | `0.000` | `14.3` | **CONFIRMED v4 FAIL** |

- **Transient `Q_min`:** Strictly bracketed in **`1.0 < Q_min <= 1.5`** at `ss/3.50V (2.756V BYP=0)` (`> 2.33×` transient `Q` margin below `Q = 3.5`).
- **Quadrature error (`|Q - I + 90°|`):** **`0.06°–1.20°`** across all `Q = 3.5..8.4` operating corners (vs v4 `6–8°`).

---

## 5. Qualified Phase-Noise Bench & Extracted R+C Closed-Loop PLL RMS Phase Noise

### 5.1 Milestone 1: In-Tree PN Bench Qualification (`pn_qual.json`)
- **Known-answer white tank noise (`W`):** `L(1 MHz) = -105.01 dBc/Hz` vs analytic `-105.78 dBc/Hz` (`err = +0.77 dB <= 1.0 dB` **PASS**).
- **Known-answer `1/f` FM (`F`):** `err = +0.66 dB <= 1.5 dB` **PASS**.
- **Negative controls:** `DEAD` (`oscillates = False`), `NOISEOFF` (`err = -117.0 dB`), `CTLOPEN` (`err = -120.7 dB`) — **all caught**.

### 5.2 Extracted R+C `rf_v5s` White + Filtered Flicker + Closed-Loop PLL (`pn_v5_summary.json`)
Evaluated using the qualified injected-noise transient method (`SCALE = 100`, `γ = 2.0`, `+1.0 dB` short-window correction), ngspice `.noise` on the exact filtered `TAILG` (`4 MΩ / 36 pF`) + v5 tail (`82 × 15.5u / 0.5u`), quasi-static `Kg = df/dVg` (`-34.1 MHz/V` `TT`, `-10.6 MHz/V` `SS`), and `loop_design.r5_main` (`10 kHz–100 MHz` integrated jitter converted to `deg rms` at `2.45 GHz`):

| Case | `L(1 MHz)` White (dBc/Hz) | `f3` Corner (kHz) | Worst PLL Jitter (ps rms) | Worst Phase Noise (° rms) | Phase Margin (°) | Gate (`< 1.5° rms`) |
|---|---:|---:|---:|---:|---:|---|
| `TT_b4_Q84` | `-128.07` | `10.5` | `0.769` | **`0.678°`** | `41.2` | **PASS** |
| `TT_b4_Q35` | `-125.11` | `5.3` | `0.775` | **`0.683°`** | `41.2` | **PASS** |
| `SS_b4_Q35` | `-126.16` | `0.8` | `0.772` | **`0.681°`** | `41.2` | **PASS** |
| `SS_PF85_b12_Q35` | `-123.45` | `0.4` | `0.780` | **`0.688°`** | `41.2` | **PASS** |
| `SS_PF85_b12_Q35` (`+3 dB` penalty) | `-120.45` | `0.4` | `0.796` | **`0.702°`** | `41.2` | **PASS** |
