# LO-17 Closure Report — `pt_lo_mmd` Odd-`N_reg` Race & `MOD1` Loop Fix (`optc4`)

**Item:** v5 Item 4 (`LO-17`, Track B1a)  
**Block:** `pt_lo_mmd` (`projects/programmable_transceiver_platform/analog/timing/generated/lo_mmd.gds`)  
**v4 Reference:** commit `aa6b8e33`, `lo_mmd.gds` SHA256 `b3a45a2684ca289fcabb7490430fae5bdb7f2212de20d77f156eadacd5a51e03`  
**v5 Published GDS:** `projects/programmable_transceiver_platform/analog/timing/generated/lo_mmd.gds`  
**v5 Published GDS SHA256:** `3436200de1508f24dae7b9fdff83f236bc61a51c07e9de6afa2b6c0961b63911`  
**RC-Verified GDS Parity:** `0` total XOR shapes across all GDS layers vs `scratch/v5/lo17/optc4_exact/lo_mmd.gds` (`3df36edd...`, header timestamp only)

---

## 1. Root Cause Analysis

Full extracted R+C (`rcx.py --recipe diag` + `gadd.py`) investigation of v4 `lo_mmd r6b` exposed **two distinct timing bugs** on odd `N_reg` (and nonzero `P0`/`P1`):

1. **LO-17 Cross-Domain `G = M(B) & P0` Swallow Race (Cell 1 → Cell 0):**
   - In v4 `r6b`, both master (`XG1`) and slave (`XG2`) of the `G` register in `pt_m_cell1` were clocked by cell 1's clock (`K1`), which lags cell 0's clock (`K0`) by `t_cq(A) + t_fol` (~1.2–1.6 VCO cycles).
   - Because `G` feeds cell 0's swallow gate (`XC1`, clocked on `K0` falling), the cross-domain skew left `G` racing the 2-VCO-cycle window on odd `N_reg`, causing `v4 r6b` to slip (`N3 = 50.7068`, `max_n1_dev = 1.8929` on `ss 3.15V 2.48G Nr25`).
2. **Pre-Existing Cell-B ↔ Cell-C `MOD1/MOD1B` `2 T_K1` Phase Dead-Zone:**
   - v4 only tested `N_reg = 20` (`P0 = P1 = 0`). On `tt 3.30V 3.03G Nr21` (`P0 = 1`), `v4 r6b` also failed (`SLIP`, `N3 = 40.0279`, `max_n1_dev = 2.0838`) because the `MOD1` (`~169 fF`) / `MOD1B` (`~76 fF`, driven by a `1u/2u` `pt_t_inv1`) loop plus two redundant serial CMOS clock buffers (`XK2I` + `XK2P`) pushed `MOD1/MOD1B` arrival into a `2 T_K1` (`~2.64 ns`) setup/hold dead-zone at `C1`.

---

## 2. Circuit & Layout Changes (`optc4`)

### Schematic (`projects/programmable_transceiver_platform/analog/timing/lo_mmd.spice`)
1. **Half-Stage Retimed `G` Register (`pt_m_cell1`):**
   - `XG1` (master latch `M & P0 -> G1`) remains clocked by cell 1 (`CKN/CKP = K1`) so `G1` locks during `K1 = 1`, giving `+330..600 ps` hold margin past `K0` rising.
   - `XG2` (slave latch `G1 -> G`) is moved to cell 0's clock (`K0P/K0N`) so `G` launches cleanly on `K0` rising with zero cross-domain `t_cq(A) + t_fol` race into `XC1`.
2. **Cell-B ↔ Cell-C `MOD1/MOD1B` Loop Speedup:**
   - Upgraded `XM1I` (`MOD1 -> MOD1B`) from `pt_t_inv1` to `pt_t_inv4` (4×).
   - Added `pt_m_nor2x2` (`16u` P / `4u` N), `pt_m_tg2` (`4u/8u`), `pt_m_sdff_m`, and `pt_m_ccell_c` for `XC2` (cell C's `MOD1` flop) to drive the `~170 fF` `MOD1` trunk sharply.
   - Removed the two redundant serial CMOS clock buffers `XK2I` (`inv4`) and `XK2P` (`inv8`) and upgraded `XK2` (`pt_m_c2c`, `1.0 mA`, `XC=nand2x`, `XI=inv4`) plus `XS1/XS2` source followers (`16u/32u`, `0.5 mA` each) so `CK2` drives `XC2` directly at FO2.

### Layout (`projects/programmable_transceiver_platform/analog/timing/lo_rows.py`)
- Updated `_mmd_r6()` with Row-6-private `net_space={'C1.A2.T': 0.36, 'C1.A2.S': 0.36}` (exact `+1.44 µm` compensation for the two removed `CK2N`/`CK2P0` tracks) and preserved v4 `pin_cuts` exclusions (`M1I_`, `C2_FM_S1_XN`, `C2_FM_M1_`, `K2_I_`, `K2_C_`) so all 12 pin coordinates and macro outline match v4 to `0.000 µm`.

### `pt_lo_mmd_qdum` Parity Check
- Extracted total port capacitance comparison (`rc_v4` vs `rc_optc4_exact`, summing all resisted subnodes):
  - `LP`: `54.079 -> 54.080 fF` (`+0.001 fF`)
  - `LN`: `17.831 -> 17.831 fF` (`+0.000 fF`)
  - `EN`: `27.082 -> 27.082 fF` (`+0.000 fF`), `N0`: `+0.000 fF`, `N1`: `+0.000 fF`, `N4`: `+0.000 fF`, `FB`: `+0.057 fF`
- **Verdict:** RF tank loading (`LP`/`LN`) is unchanged (`<= 0.001 fF`). **`pt_lo_mmd_qdum` requires NO modification.**

---

## 3. Drop-In Parity, M4/M5 OBS Diff & Physical Signoff

| Gate | Tool / Evidence | Result |
|---|---|---|
| Outline Parity (`0.000 µm`) | `macro_parity.py --halo 5.0` (`macro_parity_published.json`) | **PASS** — `[-0.5, 0.0, 383.76, 479.8]` (0.000 µm delta all 4 edges) |
| Pin Parity (12/12) | `macro_parity.py` | **PASS** — `missing=0, extra=0, changed=0` |
| M4/M5 OBS Diff within `5 µm` of `VDD`/`VSS` | `macro_parity.py --halo 5.0` | **PASS** — `Metal4 near_supply_added=0, removed=0`; `Metal5 near_supply_added=0, removed=0` |
| Magic DRC (full) | `generated/lo_mmd-drc.txt` | **0 errors** |
| KLayout Precheck DRC | `generated/lo_mmd-kldrc.json` (KLayout 0.30.9, deep) | **CLEAN** (`main=0`, `antenna=0`) |
| INT-37 LVPWELL Diode Check | `verification/diode_lvpwell_check.py` | **PASS** (`14` n+ diodes, `0` outside LVPWELL) |
| Hierarchical LVS | `generated/lo_mmd-lvs.txt` | **PASS** (`Circuits match uniquely.`, 0 property errors) |
| GDS Read-Back LVS | `scratch/v5/lo17/published_readback_lvs/lvs_readback.txt` | **PASS** (`Circuits match uniquely.`, 510 merged devices, 242 nets, 0 property errors) |
| Peak `ff` Supply Current (EM) | `ff 3.35V 3.04G Nr16` | **34.02 mA** `< 34.8 mA` `island_trunks.py` booking |

---

## 4. Extracted R+C Verification Summary

- **Extraction:** `rcx.py --recipe diag` (`supplies_resisted=true`, `243` signal nets, `237` resisted, `17,970` unmerged resistors, `6.313 pF` ground C with `0.0` max rel err, `4.208 pF` coupling C) + `gadd.py` + `rmerge 0.1 Ω`, plus unmerged full-R cross-check (`17,975` resistors).
- **Pass Criteria:** `|N3 - N_set| < 0.5` and `max |N1 - N_set| < 0.5` (`N_set = 2 * N_reg`).
- **Totals:** **49 / 49 active cases PASS (100%)**, **3 / 3 negative controls detected**.

### 4.1 Full `N_reg = 16..26` Sweep Across `tt`, `ss (3.50V)`, `ff (3.35V)` — **33 / 33 PASS**

| `N_reg` | `N_set` | `tt` (`27C, 3.30V, 3.03G`) `N3` / `N1_dev` / `idd` | `ss` (`85C, 3.50V, 2.96G`) `N3` / `N1_dev` / `idd` | `ff` (`22C, 3.35V, 3.04G`) `N3` / `N1_dev` / `idd` |
|---:|---:|---|---|---|
| 16 | 32 | `31.9850` / `0.0453` / `26.15 mA` (PASS) | `31.9465` / `0.1623` / `23.20 mA` (PASS) | `32.0010` / `0.0032` / `34.02 mA` (PASS) |
| **17** | **34** | `33.9840` / `0.0481` / `25.99 mA` (PASS) | `33.9481` / `0.1573` / `23.03 mA` (PASS) | `34.0010` / `0.0032` / `33.83 mA` (PASS) |
| 18 | 36 | `35.9838` / `0.0487` / `25.84 mA` (PASS) | `35.9478` / `0.1581` / `22.88 mA` (PASS) | `36.0010` / `0.0033` / `33.65 mA` (PASS) |
| **19** | **38** | `37.9837` / `0.0490` / `25.72 mA` (PASS) | `37.9478` / `0.1579` / `22.75 mA` (PASS) | `38.0010` / `0.0032` / `33.51 mA` (PASS) |
| 20 | 40 | `40.0151` / `0.0456` / `25.91 mA` (PASS) | `39.9459` / `0.1635` / `22.96 mA` (PASS) | `40.0010` / `0.0033` / `33.75 mA` (PASS) |
| **21** | **42** | `41.9848` / `0.0457` / `25.79 mA` (PASS) | `41.9459` / `0.1635` / `22.83 mA` (PASS) | `42.0010` / `0.0032` / `33.62 mA` (PASS) |
| 22 | 44 | `44.0151` / `0.0453` / `25.70 mA` (PASS) | `43.9461` / `0.1626` / `22.70 mA` (PASS) | `44.0010` / `0.0031` / `33.50 mA` (PASS) |
| **23** | **46** | `45.9849` / `0.0455` / `25.58 mA` (PASS) | `45.9462` / `0.1624` / `22.61 mA` (PASS) | `46.0010` / `0.0032` / `33.40 mA` (PASS) |
| 24 | 48 | `47.9848` / `0.0457` / `25.90 mA` (PASS) | `47.9456` / `0.1639` / `22.94 mA` (PASS) | `48.0010` / `0.0032` / `33.77 mA` (PASS) |
| **25** | **50** | `49.9848` / `0.0458` / `25.79 mA` (PASS) | `49.9456` / `0.1639` / `22.83 mA` (PASS) | `50.0010` / `0.0032` / `33.66 mA` (PASS) |
| 26 | 52 | `51.9849` / `0.0455` / `25.69 mA` (PASS) | `51.9459` / `0.1630` / `22.72 mA` (PASS) | `52.0010` / `0.0033` / `33.55 mA` (PASS) |

### 4.2 Low-VDD `ss (3.15V, 2.48G)`, Boundary Codes & Unmerged R+C — **8 / 8 PASS**

| Group | Corner / Conditions | `N_reg` (`N_set`) | `N3` | `max_n1_dev` | `idd` | Verdict |
|---|---|---:|---:|---:|---:|---|
| `ss 3.15V` | `ss 85C 3.15V 2.48G` | 17 (34) | `34.0223` | `0.0669` | `18.75 mA` | **PASS** |
| `ss 3.15V` | `ss 85C 3.15V 2.48G` | 20 (40) | `40.0217` | `0.0653` | `18.70 mA` | **PASS** |
| `ss 3.15V` | `ss 85C 3.15V 2.48G` | 21 (42) | `41.9783` | `0.0662` | `18.63 mA` | **PASS** |
| `ss 3.15V` | `ss 85C 3.15V 2.48G` | 25 (50) | `49.9782` | `0.0663` | `18.62 mA` | **PASS** |
| Boundary | `ss 85C 3.50V 2.96G` | 31 (62) | `61.9457` | `0.1634` | `22.54 mA` | **PASS** |
| Boundary | `ss 85C 3.50V 2.96G` | 32 (64) | `64.0001` | `0.0002` | `22.93 mA` | **PASS** |
| Boundary | `ss 85C 3.50V 2.96G` | 63 (126) | `126.0000` | `0.0001` | `22.58 mA` | **PASS** |
| Unmerged R+C (`17,975` R) | `ss 85C 3.50V 2.96G` | 21 (42) | `41.9441` | `0.1686` | `22.66 mA` | **PASS** |

### 4.3 Robustness Perturbation (`+50 fF` & `-30%` on all 10 Control/Mod Nets) — **8 / 8 PASS**

Perturbed nets simultaneously: `GP, GN, C1.G1P, C1.G1N, C1.MP, C1.MN, MOD1, MOD1B, P0, P0B`.

| Corner / Code | `+50 fF` (`N3` / `N1_dev` / `idd`) | `-30%` (`N3` / `N1_dev` / `idd`) |
|---|---|---|
| `ss 85C 3.50V 2.96G Nr21 (N=42)` | `42.0545` / `0.1634` / `22.87 mA` (**PASS**) | `42.0555` / `0.1666` / `22.82 mA` (**PASS**) |
| `tt 27C 3.30V 3.03G Nr21 (N=42)` | `41.9848` / `0.0456` / `25.82 mA` (**PASS**) | `41.9862` / `0.0414` / `25.77 mA` (**PASS**) |
| `ff 22C 3.35V 3.04G Nr25 (N=50)` | `50.0010` / `0.0033` / `33.68 mA` (**PASS**) | `50.0009` / `0.0029` / `33.64 mA` (**PASS**) |
| `ss 85C 3.15V 2.48G Nr25 (N=50)` | `49.9780` / `0.0667` / `18.64 mA` (**PASS**) | `49.9798` / `0.0614` / `18.61 mA` (**PASS**) |

### 4.4 Negative Controls — **3 / 3 DETECTED**

| Case | Target | `N_reg` (`N_set`) | Measured `N3` | `max_n1_dev` | `idd` | Status |
|---|---|---:|---:|---:|---:|---|
| `EN = 0` (`optc4`) | `tt 27C 3.30V 3.03G` | 21 (42) | `None` | `None` | `0.00 mA` | **`NO_DIV`** (detected) |
| v4 `r6b` (`b3a45a26`) | `ss 85C 3.15V 2.48G` | 25 (50) | `50.7068` | `1.8929` | `17.99 mA` | **`SLIP`** (detected) |
| v4 `r6b` (`b3a45a26`) | `tt 27C 3.30V 3.03G` | 21 (42) | `40.0279` | `2.0838` | `25.04 mA` | **`SLIP`** (detected) |

---

## 5. Artifacts

- `projects/programmable_transceiver_platform/analog/timing/lo_mmd.spice`
- `projects/programmable_transceiver_platform/analog/timing/lo_rows.py`
- `projects/programmable_transceiver_platform/analog/timing/generated/lo_mmd.{gds,ext.spice,lvs.spice}`
- `projects/programmable_transceiver_platform/analog/timing/generated/lo_mmd-{drc.txt,kldrc.json,lvs.txt}`
- `scratch/v5/lo17/lo17_summary.json`
- `scratch/v5/lo17/macro_parity_published.json`
- `scratch/v5/lo17/run_rc_bench.py`
