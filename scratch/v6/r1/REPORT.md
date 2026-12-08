# v6 Item 1-RF: RF First-Light (`R1a`, `R1b`, `R1c`) and P1 Preemption Verification

**Owner:** Coordinator-B (`2026-12-08`)  
**Evidence:**
- `scratch/v6/r1/r1a_summary.json` (`R1a`: `pt_lc_qvco5` + `pt_lo_mmd` + `pt_lo_ext` + `pt_lo_txbuf` + `rxmix`/`txmix` LO loads on `v5rel-rf` SPEF)
- `scratch/v6/r1/r1b_summary.json` (`R1b`: `pt_dac` + `pt_bbfilter` + `pt_txmix` + `pt_rfdriver` + `pad_rftxpad` + `B17` balun on `v5rel-rf` SPEF)
- `scratch/v6/r1/r1c_summary.json` (`R1c`: `pad_rf_pair` + `pt_lna` + `lna_ind`/`lna_deg` + `pt_rxmix` + `pt_bbfilter` + `pt_adc` on `v5rel-rf` SPEF)
- `scratch/v6/txbuf/{rc_corner_summary.json,iso_r6_summary.json,macro_parity.json,rcx.json}` (`pt_lo_txbuf r6` `27049b2e`, commit `58498f66`)
- `scratch/v6/r1/v6_spef_recheck.json` (real re-extracted `v6trial-rf` pass-2 OpenRCX `1037/1037`-net SPEF + DEF-calibrated NDR resistance re-verification)

---

## 1. Two Preemption-Class Dead Paths Found on `pt_rf-v5`

Running `pt_rf-v5` (`v5rel-rf`) end-to-end through the real top-level OpenRCX SPEF (`top_max.spef`) and full supply-resisted R+C block netlists uncovered **two P1 dead paths**:

1. **P1 #1 — `pt_lo_txbuf r5` (`35572e00`) self-oscillation (`R1a` + `R1b`):**
   - `r5` used 3 cascaded single-ended self-biased inverters (`~60 dB` CM gain), which self-oscillate in-phase at **`245 MHz`** (`2.20 Vpk` internal, `+2.3..+14.3 dBc` spurs, `TXLO` fundamental collapsed to `0.06–0.12 Vpk`) under full R+C internal supply resistance — even at `R_TXB = 0`.
   - Combined with `v5rel-rf` top-level `TXLO_Q` (`183–213 Ω`) and `TXS`/`TXQ` (`236–291 Ω`) routing, `R1b` TX output power dropped to `-9.61 dBm` (clean LO) and `-14.36 dBm` (`v5lo`, vs `-3.3 dBm` ideal top RC).
2. **P1 #2 — `pt_lna` DC/RF top-level wire collapse (`R1c`):**
   - On `v5rel-rf`, all 8 LNA DC-bias + RF inductor nets (`LNA_VTK 370 Ω`, `LNA_TANK_P 295 Ω`, `LNA_TANK_N 83 Ω`, `LNA_SRC_P 218 Ω`, `LNA_SRC_N 107 Ω`, `LNA_TAIL 210 Ω`, `RF_RX_P/N 367/369 Ω`) were routed at `NDR=DEFAULT` (`0.28 µm`, 1-cut vias).
   - LNA DC bias current through `295 / 83 / 370 Ω` dropped `2.4–2.8 V` across the tank leads, collapsing `pt_lna` into deep triode (`Tank = 0.44 / 0.81 V` `tt`, `0.48 / 0.87 V` `ss 3.50 V`, `IRR = 1.4 dB`, `Q-I = +170°`).
   - Sweeping `route_rc_targets.txt` across all other analog/RF net classes confirmed `BIAS_*` carry only `~10 µA` (benign at `~2 kΩ`), while `RF_RX`, `RFA_I`, `LOI`, `TXLO_Q`, `TXS`, `TXQ`, `HOST_CLK`, `WIRE_CK`, `REF_IN`, and `VREF_CONV` all benefited from widening.
   - **Additional residual finding (`RFR-19`):** Full-mesh `rcx.py` extraction of `pt_lna.gds` (`11,975 R`, unsimplified) exposes `60–108 Ω` internal metal R on `rf_in`/`src`/`tank`/`rf_out`, lowering standalone LNA voltage gain from `2.33 V/V` (`lna.rext.spice`, 88 R) to `0.57 V/V` (`pt_lna.rc.spice`). Logged as new erratum **`RFR-19`** (mitigated by board fallback LNA `B25`).

---

## 2. v6 Preemption Fixes Applied (`pt_rf` Only)

1. **Drop-in `pt_lo_txbuf r6` (`27049b2e0bb5a7a8`, commit `58498f66`):**
   - 4-stage differential NMOS CML with **post-Stage-1** fast `0.8 ns` differential AC offset cancellation (`10×10 µm` MIM + `4 kΩ` to fixed `0.67×VDD`, zero self-biasing) + dual 5T active-mirror CML-to-CMOS + tapered CMOS drivers (`24/6µ -> 24/12µ -> 48/24µ`) + `33 pF` local MOS decap.
   - Signoff: Magic DRC `0`, KLayout Precheck `0/0`, `INT-37 0`, GDS Read-Back LVS unique (`105/105` devices, `0` prop errors), `macro_parity --halo 10 ok: true` vs v5 `35572e00` (`3951/4318` Via4 cuts).
   - Full supply-resisted R+C (`22,207 R`, `R_TXB = 6.83 Ω`, `260 mVppd`, `-20 mV` DC off):
     - `tt 3.30 V`: **`3.475 / 3.577 Vpk`, `Q-I = 92.55°`, spur `-75.0 / -71.4 dBc`** (PASS)
     - `ss 3.50 V`: **`2.624 / 3.137 Vpk`, `Q-I = 89.36°`, spur `-47.2 / -46.0 dBc`** (PASS)
     - `ff 3.30 V`: **`3.507 / 3.595 Vpk`, `Q-I = 92.66°`, spur `-69.7 / -68.8 dBc`** (PASS)
     - **3/3 zero-input + 150 mV VDD-step negctls:** `0.01 / 0.04 / 0.01 mVpp` (PASS — zero oscillation).
2. **`INT-39` `rf` `SIGW_LNA` + `SIGW` + `-clock Metal2-Metal5` (`rf`-only in `common.py`/`kl_place.py`/`route.tcl`):**
   - Added `SIGW_LNA` (`2.24–2.64 µm` M3–M5 + `HMC_Via*_2X2`, default auto-taper for clean OpenRCX) on the 6 LNA DC+RF nets and expanded `SIGW_NETS['rf']` to 23 nets, scoped strictly to `CHIP == "rf"` (`-clock Metal2-Metal5` keeps wide nets off Metal1; exact no-op on frozen `pt_wired`).
   - `v6trial-rf` DEF-measured R reductions vs `v5rel-rf`:
     - `LNA_VTK`: `369.7 -> 66.3 Ω` (`-82%`)
     - `LNA_TANK_P / N`: `294.9 / 83.1 -> 93.0 / 38.3 Ω` (`-68% / -54%`)
     - `LNA_SRC_P / N`: `218.4 / 106.7 -> 29.9 / 32.5 Ω` (`-86% / -70%`)
     - `LNA_TAIL`: `210.3 -> 30.7 Ω` (`-85%`)
     - `RF_RX_P / N`: `366.6 / 368.9 -> 131.3 / 130.7 Ω` (`-64%`)
     - `TXLO_QP / QN`: `183 / 213 -> 68.5 / 71.0 Ω` (`-65%`)
     - `TXS_P / N`, `TXQ_P / N`: `-68%..-70%`; `RFA_I_P / N`: `-61%..-66%`; `LOI_IP / QP`: `-64%..-69%`; `HOST_CLK`: `1812 -> 557 Ω`; `VREF_CONV`: `1667 -> 437 Ω`; `WIRE_CK`: `744 -> 266 Ω`.

---

## 3. Real Re-Extracted `v6trial-rf` SPEF Verification (`v6_spef_recheck.json`)

Extracted full `1037/1037`-net `top_max.spef` cleanly from `v6trial-rf` pass 2 (`rc = 0`, `0` nets stripped). Because OpenRCX `rules.openrcx.gf180mcuD.max` ignores NDR widths (`8×` R overestimate on `2.24 µm` `SIGW_LNA`) and `2×2` via cut counts, series R on `SIGW`/`SIGW_LNA` nets is scaled to `DEF_R * 1.25` (max-corner sheet-R margin) while retaining OpenRCX's real extracted wire-to-wire `C` and `Ccpl`.

| Bench | Corner | `v5rel-rf` (`v5` SPEF + `r5`) | `v6trial-rf` (real `v6` SPEF + `r6`) | Verdict / Note |
|---|---|---|---|---|
| `R1c` `rx_rf` | `tt 3.30 V` | Tank `0.44/0.81 V` (triode), `RF_in 0.84 mVpp`, `IRR 1.4 dB` | **Tank `1.68/2.18 V` (`Vtk 3.10 V`, `I 22.35 mA`), `RF_in 2.07 mVpp` (`+8 dB`), `IRR 9.4 dB`** | Top-level LNA DC collapse FIXED; residual RX gain loss is `RFR-19` (`pt_lna` internal metal R) |
| `R1c` `rx_rf` | `ss 3.50 V` | Tank `0.48/0.87 V` (triode) | **Tank `1.76/2.29 V` (`Vtk 3.27 V`, `I 23.07 mA`), `RF_in 1.92 mVpp`** | LNA DC bias restored into saturation |
| `R1b` `stage2_rf` | `tt 3.30 V` | `-9.61 dBm` (clean LO) / `-14.36 dBm` (`v5lo`) | **`-7.84 dBm` (`PASS`, `+1.8 dB` vs v5 clean / `+6.5 dB` vs `v5lo`), `H2 -23.9 / H3 -27.5 dBc`** | **PASS** (`+1.8 dB` TX recovery on real SPEF) |
| `R1b` `stage2_rf` | `ss 3.50 V` | `-13.21 dBm` | **`-11.35 dBm` (`+1.85 dB` vs v5), `H2 -19.2 / H3 -22.7 dBc`** | `+1.85 dB` recovery on real SPEF (`PDN-02` external PA fallback at `ss`) |
| `R1a` `txbuf_iso` | `tt 3.30 V` | `TXLO_I/Q 0.119/0.102 Vpk`, `+7..+14 dBc` `245 MHz` osc | **RX_LO `0.363/0.269 Vpk, 91.0°`; TXLO_I `3.414 Vpk` (`+29 dB`!), TXLO_Q `0.925 Vpk`** | Zero `245 MHz` osc; internal `lo_ext` `LO_QP` (`458 Ω / 718 fF`) still attenuates Q drive below `r6`'s `~200 mVppd` knee (use `lo_ext` external LO / higher drive for full `3.5 Vpk, 89–93°` TXLO) |
| `R1a` `txbuf_iso` | `ss 3.50 V` | `TXLO_I/Q 0.085/0.062 Vpk`, `+2..+7 dBc` `245 MHz` osc | **RX_LO `0.247/0.181 Vpk, 92.5°`; TXLO_I `0.762 Vpk` (`-52 dBc`), TXLO_Q `0.014 Vpk` (`-41 dBc`)** | Zero oscillation (`-52/-41 dBc`); internal `LO_QP` RC loss (`573 Ω / 718 fF`) derates Q-channel amplitude at `ss 3.50 V` (`LO-16` / `INT-39` bring-up note) |
