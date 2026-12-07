# v5 Item 6 — Assembly / Hygiene Quick Wins (Both Chips)

- **Worktree:** `/home/ubuntu/svalbard-v5b-asm` (branched from `aa6b8e33`, Item 0 defaults `KH_CONN=1`, `PLAN_FP=1`, `SIG_M1=1` active)
- **Trial builds (both verified end-to-end):**
  - `pt_wired`: `scratch/integration/v5t-item6-wired` (GDS sha256 `0b7e9b5aa0bf2832...`)
  - `pt_rf`: `scratch/integration/v5t-item6-rf` (GDS sha256 `13d40fe5effef535...`)
- **Dropped sub-items:** **6b (`rf` ATB codes 10 & 25)** intentionally skipped after RTL/conn verification (see §2 below). Sub-items **6a (both chips), 6c (`rf`), and 6d (`rf`)** all **PASS 100%** of trial build gates.

---

## 1. Gate Summary (Before v4 vs After v5 Item 6)

| Gate | `pt_wired` v4 (`v4a3`) | `pt_wired` v5 Item 6 (`v5t-item6-wired`) | `pt_rf` v4 (`v4a8`) | `pt_rf` v5 Item 6 (`v5t-item6-rf`) |
|---|---|---|---|---|
| `place_lint` | PASS (`616/616 = 1.000`, `0` unhooked) | **PASS** (`616/616 = 1.000`, `82` decaps / `2745.4 pF`, `0` unhooked) | PASS (`483/483 = 1.000`, `0` unhooked) | **PASS** (`483/483 = 1.000`, `41` decaps / `1703.8 pF`, `0` unhooked) |
| `preshort` | `0` findings | **`0` findings** | `0` findings | **`0` findings** |
| Unreachable pins | `0` | **`0`** | `0` | **`0`** |
| `route_gate` (DRT shorts) | `0 pdn + 0 non-pdn` | **`0 pdn + 0 non-pdn`** | `0 pdn + 0 non-pdn` | **`0 pdn + 0 non-pdn`** |
| DRT total markers (vs baseline cap) | `<= 6` (cap `6`) | **`2`** (cap `6`) | `4` (cap `4`) | **`4`** (cap `4`) |
| `route_rc_gate` band (vs `ratchet_v2`) | `15/15` in band | **`15/15` in band** (worst `+3.6%`) | `27/27` in band (worst `+12.9%`) | **`27/27` in band** (worst `+15.6%`; `LO_I/Q` **`-46%..-57%`**) |
| `chip_antenna` (KLayout DRC) | `0` | **`0`** (`869 s`) | `0` | **`0`** (`710 s`) |
| `MT.2a` / `metaltop` DRC | `0` | **`0`** (`41 s`, all M5 rules `0`) | `0` | **`0`** (`38 s`, all M5 rules `0`) |
| `metal,via` DRC (`rf` check) | `0` | — | `0` | **`0`** (`6363 s`, all M1–M5 & V1–V4 rules `0`) |
| `lvs_name` / `lvs_short_gate` | `0` | **`0`** (`check_conn 0/0/0/0`, `padsup OK`, `devices 227/227`, `wellmerge 0`) | `0` | **`0`** (`check_conn 0/0/0/0`, `padsup OK`, `devices 195/195`, `wellmerge 0`) |
| **`K2IR` (real)** | `1 / 482` (`detect.VSS` 1 cut, `10.8 mV`) | **`0 / 482` PASS** (`detect.VSS` `4` cuts, `2.7 mV`) | `1 / 497` (`iso_clk_obs.VDD` `NO JOINT`) | **`0 / 497` PASS** (`iso_clk_obs.VDD` `4` cuts, `1.19 µm²`, `0.0 mV`) |
| **`K2IR` (`NEG=onecut`)** | DETECTED | **DETECTED** (`1/482`) | DETECTED | **DETECTED** (`1/497`) |
| `K4` `d2h_pin[6..8]` → `spi_mosi` | PASS (`25.8 fF`) | unchanged | `54.8 fF` (`−0.43 V` undershoot) | **`23.4 fF` (`-57.3%`)** (`Ccc_tot 368.9 → 158.5 fF`, `-57.0%`) |

---

## 2. Sub-Item Breakdown & Exact Before/After Metrics

### (6a) Close the Last 2 `K2IR` Errata → `0/482` (`pt_wired`) and `0/497` (`pt_rf`)

#### `pt_wired`: `detect.VSS` (`2.4 mA`)
- **Root cause in v4 (`v4a2`):** `pt_detect` (`r90` at `[2440.0, 452.0, 3130.44, 703.26]`) has a `0.44 µm`-wide `Metal5` `VSS` pin (`y = 498.00..498.44`) sitting `0.56 µm` from `RX_N` (`URX_N`, `y = 499.00..499.44`). Putting `detect.VSS` in `HOOK_CFG['wired']['mc_pins']` applied `HOOKMC` (`1.2 µm` untapered M2–M5 with `setAutoTaper 0`), causing 4 Metal5 spacing errors against `URX_N` and a Metal4 PDN short at `(2386.50, 509.62)` on the west edge of slot `HK264` (`[2387.0, 498.0, 2397.5, 516.93]`).
- **Fix (`common.py`, `kl_place.py`, `route.tcl`):**
  - Added `mc_narrow_pins={('detect', 'VSS')}` to `HOOK_CFG['wired']`.
  - Added `HOOKMC_N` NDR in `route.tcl` (`Metal2-4 0.56 µm`, `Metal5 0.44 µm` matching pin pitch beside `URX_N`, `HMC_Via{1..4}_2X2`, auto-taper kept enabled).
  - Inset the `pt_pdn` LEF `PIN` rect for `mc_narrow_pins` by `0.5 µm` on all sides (when `min(w,h) >= 3.0 µm`) while keeping full `pt_pdn` GDS metal, keeping the `2×2` via landing safely inside `HK264` away from the `2386.5..2387.0` halo.
- **Measured `K2IR` result (`v5t-item6-wired/k2/k2_wired_ir.json`):**
  - Before (v4): `OVER detect.VSS (VSS) 2.4 mA, 1 cuts, direct 0.11 um2, joint_drop 10.8 mV` (`1/482` FAIL).
  - After (v5 Item 6): **`ok detect.VSS (VSS) 2.4 mA, 4 cuts, direct 0.81 um2, joint_cap 41.2 mA, joint_drop 2.7 mV`** → **`K2IR wired real PASS 0 of 482`** (`NEG=onecut` DETECTED).

#### `pt_rf`: `iso_clk_obs.VDD` (`0.0 mA`)
- **Root cause in v4:** `VDD__HK7` (`iso_clk_obs.VDD` → `pt_pdn/HK7`, `Metal4 [602.0, 1256.08, 607.5, 1269.33]`) approached from the west through a narrow halo gap at `y = 1256.40` and terminated with a flush `Metal4` segment ending at `x = 602.000` (`ext = 0`). Edge-touching rectangles satisfied LVS connectivity, but `pm[M4] & grid[M4]` had `0.0 µm²` overlap and `0` cuts → `NO JOINT` in `k2_hookir.py`.
- **Fix (`common.py`, `kl_place.py`):**
  - Added `pin_inset_pins={('iso_clk_obs', 'VDD')}` to `HOOK_CFG['rf']`.
  - Insetting `PIN HK7` in `pt_pdn.lef` by `0.5 µm` (`[602.5, 1256.58, 607.0, 1268.83]`) turns the outer `0.5 µm` perimeter into `OBS Metal4`, forcing TritonRoute to land a vertical `HMC_Via3_2X2` (`4` cuts) directly inside `HK7`.
- **Measured `K2IR` result (`v5t-item6-rf/k2/k2_rf_ir.json`):**
  - Before (v4): `NO JOINT iso_clk_obs.VDD (VDD) 0.0 mA, 0 cuts, direct 0.0 um2` (`1/497` FAIL).
  - After (v5 Item 6): **`plate iso_clk_obs.VDD (VDD) 0.0 mA, 4 cuts, direct 1.19 um2, joint_cap 45.2 mA, joint_drop 0.0 mV`** → **`K2IR rf real PASS 0 of 497`** (`NEG=onecut` DETECTED).

---

### (6b) `pt_rf` `INT-04` ATB Codes 10 and 25 — **Documented & Skipped**

Verified directly against `rtl/pt_regfile.sv`, `spec/chips.json`, `integration/chips/rf/chip.conn`, `spec/v1-plan.md`, and `spec/risk-register.md` (`DBG-04`):
1. **ATB1 code 10 (`atb1_sw[9]`, `CDR_VCTRL`):**
   - Explicitly rejected at register-write time in `pt_core_rf` RTL (`spec/chips.json:10` `"atb_no_leaf": {"atb1": [..., 10, ...]}` landed in v2 `DBG-04` fix `decfa53c`). Cannot be enabled without modifying `pt_core_rf` RTL (out of scope for Item 6).
   - Physically has no safe leaf site near `cdr`/`pll_cdr` VCTRL pins (`spec/v1-plan.md:74`, `rf/chip.conn:45, 312`): the nearest free site would hang an unbuffered `~1 mm` stub directly onto the sensitive `CDR_VCTRL` loop-control node (`DBG-04`).
2. **ATB1 code 25 (`atb1_sw[24]`, `wiredtx_trunk` / `TRK_WIRED_TX`):**
   - Wired-only signal (`pt_wiredtx8` / `TRK_WIRED_TX` does not exist on `pt_rf`), gated by `island_on[0] && island_pgood[0]` (`wired` island, absent on `pt_rf`, `rtl/pt_regfile.sv:1391`).
   - `atb1_leaf25` is already placed in `rf/chip.conn:306-307` as a dead leaf (`NODE~VSS`, `# DEAD on pt_rf (wired-gated)`).
- **Disposition:** Neither code has a connectable node on `pt_rf` without RTL/macro/floorplan churn; both remain documented and skipped.

---

### (6c) `K4` `d2h_pin[6..8]` → `spi_mosi` Spacing / Keepaway (`pt_rf`)

- **Root cause in v3/v4:** `SPC2` in `route.tcl` omitted `Metal1` spacing (`Metal2-5` only), allowing `spi_mosi` to route `~1.0 mm` on `Metal1` at minimum `0.23 µm` spacing and run parallel to `d2h_pin[6..8]` on `Metal2` at `2×` spacing (`0.56 µm`), yielding `54.8 fF` (`−0.43 V` pad undershoot in v4 K4).
- **Fix (`common.py`, `kl_place.py`, `route.tcl`):**
  - Added `Metal1` spacing to `SPC2` (`0.56 µm`) and added `SPC3` / `SPC4` tailored to the exact `gf180mcu_fd_io__bi_24t` `Metal2` pad-exit clearance (`PIN Y` is `0.35 µm` from `PIN OE`; empirical ceiling `< 1.20 µm` on `spi_sclk` / `< 1.63 µm` on `spi_mosi`):
    - `SPC3` (`spi_cs_n`, `spi_sclk`, `spi_miso`): spacing `{Metal1 1.12 Metal2 1.12 Metal3 1.68 Metal4 1.68 Metal5 1.84}`
    - `SPC4` (`spi_mosi`): spacing `{Metal1 1.40 Metal2 1.40 Metal3 1.96 Metal4 1.96 Metal5 2.00}`
- **Measured OpenRCX SPEF (`top_max.spef`) coupling delta on `pt_rf`:**

| Victim net | Baseline `d2h[6..8]` (fF) | v5 Item 6 `d2h[6..8]` (fF) | Δ `d2h[6..8]` | Baseline `Ccc_tot` (fF) | v5 Item 6 `Ccc_tot` (fF) | Δ `Ccc_tot` |
|---|---:|---:|---:|---:|---:|---:|
| **`spi_mosi`** | **`54.8`** (v4 K4) | **`23.4`** (`d2h[8]=18.8`) | **`-57.3%`** | `368.9` (v3) | **`158.5`** | **`-57.0%`** |
| `spi_cs_n` | `159.3` (v3 `d2h_all`) | **`11.1`** (`d2h_all=26.7`) | **`-93.0%`** | `398.1` (v3) | **`179.0`** | **`-55.0%`** |
| `spi_sclk` | `65.8` (v3 `d2h_all`) | **`24.7`** (`d2h_all=40.9`) | **`-62.5%`** | `338.4` (v3) | **`192.3`** | **`-43.2%`** |
| `spi_miso` | — | **`9.6`** (`d2h_all=9.6`) | — | `174.4` (v3) | `183.6` | `+5.3%` |

---

### (6d) Widen Existing OpenROAD `LO_I/Q` Routes via `SIGW` NDR Only (`pt_rf`)

- **Root cause in v3/v4:** `LOSH` had `1.2 µm` spacing on `Metal2-5` and omitted `Metal1` width/spacing completely (`[WARNING ODB-1003]`), causing TritonRoute to drop `LO_I/Q` onto skinny `0.23 µm` `Metal1` (up to `~1.2 mm` in v4) with `27–64` single-cut vias (`4.5 Ω` each), resulting in `658–1225 Ω` top-level route resistance.
- **Fix (`common.py`, `route.tcl`, `route_rc_gate.py` — OpenROAD NDR only, NO new `kl_place` router):**
  - Assigned `LO_IP`, `LO_IN`, `LO_QP`, `LO_QN` to `SIGW_NETS['rf']`.
  - Updated `SIGW` in `route.tcl` to widen all 5 metal layers (`{Metal1 0.84 Metal2 0.84 Metal3 1.12 Metal4 1.12 Metal5 1.32}`, spacing `{Metal1 0.56 Metal2 0.56 Metal3 0.56 Metal4 0.56 Metal5 0.92}`) with `2×2` multi-cut vias (`HMC_Via{1..4}_2X2`).
  - Fixed 1-line via regex in `route_rc_gate.py:96` (`(?:HMC_)?Via(\d)\S*`) so `route_rc_gate` properly parses `HMC_Via*_2X2` multi-cut vias on protected nets.
- **Measured `LO_I/Q` resistance & via delta (`route_rc_gate.py`):**

| Net | v2 ratchet R (Ω) | v3.1 R (Ω) | v5 Item 6 R (Ω) | ΔR vs v3.1 | ΔR vs v2 | M1 µm (v3.1 → v5; width `0.23 → 0.84 µm`) | 1-cut vias (v3.1 → v5) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `LO_IN` | `875.03` | `727.22` | **`391.47`** | **`-46.2%`** | **`-55.3%`** | `6.2 → 164.1` (`0.84 µm`) | `27 → 0` (`48/48` 2×2) |
| `LO_IP` | `925.51` | `853.72` | **`375.10`** | **`-56.1%`** | **`-59.5%`** | `282.8 → 73.9` (`0.84 µm`) | `43 → 0` (`41/41` 2×2) |
| `LO_QN` | `1022.04` | `769.00` | **`400.59`** | **`-47.9%`** | **`-60.8%`** | `18.5 → 320.9` (`0.84 µm`) | `31 → 0` (`60/60` 2×2) |
| `LO_QP` | `1118.11` | `1046.12` | **`452.77`** | **`-56.7%`** | **`-59.5%`** | `992.9 → 1066.8` (`0.84 µm`) | `34 → 0` (`62/62` 2×2) |

- **All other protected nets (`23/23` `rf`, `15/15` `wired`) remain in band vs `route_rc_ratchet_v2.txt`:**
  - `pt_rf` worst non-LO net vs `ratchet_v2`: `RAIL_rf_rx` `331.0 / 286.45` (`+15.6% <= +20%`, 1-cut `53/45` `+17.8% <= +50%`), `VREF_CONV` `1491.38 / 1435.46` (`+3.9%`), `LNA_VTK` `+2.8%`, `HOST_CLK` `+0.7%`; `RF_RX_P/N` improved (`-3.2% / -4.1%`), `RAIL_lod` `9.24 Ω` (`-96.9%`), `RAIL_rf_tx` `116.71 Ω` (`-73.2%`), `VDD_LO` `2.29 Ω` (`0 µm` M1).
  - `pt_wired` worst net vs `ratchet_v2`: `RAIL_debug` `737.82 / 711.84` (`+3.6% <= +20%`); strapped rails `VREG_TX 9.06 Ω`, `VREG_CDR 13.07 Ω`, `RAIL_pll 3.30 Ω`, `RAIL_wired_cap 18.50 Ω`, `TX_MAIN_N/P 371.2/386.0 Ω`.

---

## 3. Code Changes Summary (4 files, +48 / -19 lines)

Separated into two clean local commits for easy cherry-picking (`wired` vs `rf`):
1. **Commit 1 (`wired` + shared `6a` + `route_rc_gate`):**
   - `integration/assembly/common.py`: `HOOK_CFG['wired']['mc_narrow_pins'] = {('detect', 'VSS')}`
   - `integration/assembly/kl_place.py`: `0.5 µm` `pt_pdn` LEF pin inset for `pin_inset_pins | mc_narrow_pins` + write `/run/hookmc_n.txt`
   - `integration/assembly/route.tcl`: `HOOKMC_N` NDR (`0.56` M2–M4 / `0.44` M5 + `HMC_Via*_2X2`, auto-taper enabled)
   - `integration/assembly/route_rc_gate.py`: parse `(?:HMC_)?Via(\d)\S*`
2. **Commit 2 (`rf` `6a/6c/6d` + report):**
   - `integration/assembly/common.py`: `HOOK_CFG['rf']['pin_inset_pins']`, `SPC3_NETS`, `SPC4_NETS`, `SIGW_NETS`
   - `integration/assembly/kl_place.py`: write `/run/spc3.txt` and `/run/spc4.txt`
   - `integration/assembly/route.tcl`: `Metal1` rules in `LOSH`/`SPC2`, `SPC3`/`SPC4`, and widened `SIGW` (`0.84–1.32 µm`, `HMC_Via*_2X2`)
   - `scratch/v5/item6/README.md`: this verification summary
