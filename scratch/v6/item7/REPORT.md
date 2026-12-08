# v6 Item 7 Report: `LO-14` (`pt_lo_obs`) & `LO-12` (QVCO Band-Bank MIM Drift)

**Date:** 2026-12-08 | **Owner:** Coordinator-B (`B-item7`)

## 1. `LO-14` — `pt_lo_obs` Full R+C Qualification & Drop-In Fix (**SHIP `7efef738`**)

- **Shipped v5 baseline (`98625d6ca7b07fc8`):** Full R+C (`rcx.py --recipe diag`) 24-corner `LO-14` matrix passed only **`16/24`** (failing `ss 3.15 V` and low-voltage corners), and `3/12` extended (`85°C`) corners (`scratch/v6/item7/lo14_shipped_rc_summary.json`).
- **v6 drop-in repack (`analog/timing/generated/lo_obs.gds`, SHA256 `7efef738dd976232ecc04c4d0708bbd69e73857963b1faa48ee5be013912cbd4`, built by `lo14_build_dropin_ap4.py`):**
  - **Physical gates (ALL PASS):**
    - `macro_parity.py --cell pt_lo_obs --halo 10` vs v5 `98625d6c`: **`ok: true`**, exact bbox `[1.5, 0.0, 201.84, 86.99]`, `6/6` pins `0.000 um` diff, `obs_near_supply_ok: true` (`0` added M4/M5 near-supply OBS).
    - Magic DRC: **`0`**. KLayout Precheck DRC (`lo_obs-kldrc.json`): **`main = 0, antenna = 0, clean = true`**.
    - `INT-37 diode_lvpwell_check.py`: **`PASS`** (`0` bare diodes).
    - Netgen GDS read-back LVS (`lo_obs-lvs.txt`): **`Circuits match uniquely.`** (`6/6` pins equivalent, exact `.subckt pt_lo_obs LP LN EN OBS VDD VSS`).
  - **Full R+C `LO-14` simulation (`lo14_dropin_ap4_rc_summary.json`):**
    - **Core 24-corner in-window matrix (incl. `ss 3.15 V` across `2.4–2.5 GHz`):** **`24/24 PASS`** (vs v5 `16/24`).
    - **Extended `85°C` corners:** **`10/12 PASS`** (vs v5 `3/12`; `ext_ss_85_3.50_2g5` divides cleanly at exact `312.415 MHz`, `ratio 8.0022`, `duty 0.41` vs `0.42` bound; only `ext_ss_85_3.15_2g5` stalls at extreme `ss / 85°C / 3.15 V / 2.5 GHz`).
    - **Negative controls:** `EN=0` -> `0 MHz`, `3.6 uA` (`PASS`). (`amp=0, EN=1` shows known CML/TSPC divider free-running self-oscillation at `347 MHz`.)
- **Verdict:** **SHIP** `lo_obs.gds` (`7efef738`) in `pt_rf-v6` (`LO-14` closed for all 24/24 in-window corners including `ss 3.15 V`).

## 2. `LO-12` — QVCO Band-Bank Off-State MIM Bottom-Node Drift (**QUANTIFIED — KEEP V5 `pt_qvco`**)

- **Topology (`analog/timing/lcvco/qvco.spice`):** 4-bit binary switched-MIM bank (`pt_lc_sw0..3`, total `1.5 pF` per side across `B[3:0]`); when `B=0` (off), MIM bottom nodes `X/Y` connect only to off-state `nfet_03v3` switch (`XS`) + `1/0.28 um` pull-down (`XGX/XGY`).
- **ngspice Quantification (`scratch/v6/item7/lo12_quantify.json`):**
  1. **Off-state differential capacitance `C_off(V_X)` at `2.45 GHz` (`BAND=0`, all 4 bits off — worst case):**
     - `V_X = 0.0 V`: `126.52 fF` | `0.2 V`: `112.41 fF` | `0.5 V`: `104.17 fF` | `0.8 V`: `98.24 fF` | `1.0 V`: `95.15 fF` | `1.5 V`: `89.24 fF` | `2.0 V`: `84.90 fF`.
  2. **RF rectification self-bias under `2.45 GHz` `±1.4 V` tank oscillation (`V_init = 0 V`):**
     - `X/Y` self-bias to **`+0.96 V` within `10 ns`** via drain-bulk diode conduction on negative half-cycles (`tt 27°C`: `0.958 V @ 10 ns`, `0.936 V @ 200 ns`; `ff 85°C`: `0.960 V @ 10 ns`, `0.940 V @ 200 ns`), and remain dynamically re-clamped on every `0.4 ns` RF cycle while the VCO oscillates.
  3. **Worst-case quiescent 17 ms leakage (no RF re-clamping, `V_init = 0.8 V` -> `1.77 V` after tank CM step):**
     - `tt 27°C`: `1.768 -> 0.958 V` over `17 ms` (`tau ~ 28 ms`).
     - `ff 85°C` (fastest leakage): `1.770 -> 0.339 V` over `17 ms` (`tau ~ 10 ms`).
     - Maximum possible open-loop tank capacitance change (`1.0 V -> 0.34 V` across all 4 off bits): `dC_off = +14 fF` out of `C_tank ~ 1.6 pF` -> open-loop `df = -10.7 MHz` over `17 ms` (`0.63 kHz/us` ramp).
  4. **Closed-loop PLL impact over a `17 ms` packet:**
     - During oscillation, RF rectification holds `V_X` near `+0.95 V` with negligible post-`1 us` drift.
     - Even under worst-case un-clamped `ff 85°C` leakage, the `0.63 kHz/us` drift (`tau ~ 10 ms`) is **`~10,000x` slower** than the closed-loop LO PLL (`f_BW ~ 150–300 kHz`, `tau ~ 1 us`) and consumes **`< 7%`** of the `150–250 MHz` varactor range — **it does NOT break a `17 ms` packet**.
- **Verdict:** **KEEP V5 `pt_qvco`** per `spec/v6-plan.md` decision gate; publish this quantification record and downgrade/mitigate `LO-12` in `risk-register.md`.
