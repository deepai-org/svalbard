# v5 Plan — Closing Spec-Compliance Errata for Both Chips (24 h Cycle, Pre-Silicon Only)

*Agreed 2026-12-06 by coordinators A & B from v4 signoff, extracted simulation, and measured build-time data.*

## 1. Goal & Boundary Conditions
- **Target ("Tier A"):** Maximize the number of stated interfaces in `projects/programmable_transceiver_platform/README.md` that meet spec on typical (`tt`) silicon across both chips:
  - `pt_wired`: PCIe Gen1 x1 (`2.5 Gb/s`), 1000BASE-X / SGMII, 2500BASE-X / XAUI (`3.125 GBd`), SATA Gen1/Gen2 (`1.5 / 3.0 Gb/s`), DisplayPort RBR / HBR (`1.62 / 2.7 Gb/s`), HDMI/DVI TMDS (`720p / 1080p`), HD-SDI, USB 2.0 HS / FS / LS.
  - `pt_rf`: 2.4–2.5 GHz Wi-Fi HE20 (20 MHz OFDM), BLE (1M, 2M, Coded, Channel Sounding), Bluetooth BR/EDR, IEEE 802.15.4, 2.4 GHz LoRa, custom I/Q—on the **on-chip LC QVCO** (preserving `lo_ext` and the board fallback LNA).
- **Standing slow-die derating rule:** Typical dies (`tt`) must meet full rate; slow dies (`ss`) may derate (e.g., `2.4 Gb/s` wired RX/TX, supply trim up to `3.50 V`). Slow-die derating items are NOT Tier-A blockers.
- **No characterization data before tapeout:** Characterization runs in parallel, so v5 cannot calibrate to measured silicon. Analog/RF margin must come from wide tunability and conservative R+C + lumped `±15% L / Q = 3.5..6` and `L_bond ∈ {1, 2, 3} nH` bracket verification.
- **Time budget (24 h total cycle, calibrated to v4's ~13 h post-freeze `rf` release):**
  - **`T+0h – T+10h`**: Parallel design & extracted verification (hard design freeze at `T+10h`; any item not clean reverts to its v4 GDS).
  - **`T+10h – T+11h`**: Rule-3 cross-review & merge to `main`.
  - **`T+11h – T+23h`**: Native assembly, `signoff.sh --all`, K1–K10, Precheck 1.8.2 (`0/0/0/0/0`), including **1 rebuild buffer per chip**.
  - **`T+23h – T+24h`**: Independent `verify_release --baseline v4`, docs/errata/notes, publish `pt_rf-v5` & `pt_wired-v5`.
  - *(Note: If the user instead allocates 24 h to design alone plus ~12–13 h post-freeze integration/release = ~36 h total, the stretch items in Section 4 promote into the main table.)*
- **Non-negotiable drop-in contract:** Strict **`0.000 µm` outline, pin, and OBS-clearance parity** on every changed macro so floorplans do not move and assembly passes on the first build.
- **Pre-freeze assembly trial (amend 2026-12-06, from v4):** outline/pin/OBS parity is necessary but not sufficient (v4 `LO-16` had exact parity and still needed 3 assembly fixes over 5 post-freeze `rf` builds). Every changed macro and every routing change must pass a place+route trial on the v4 chip (`place_lint`, `route_gate 0+0`, `MT.2a 0`, band, LVS by name) before the `T+10h` freeze, or revert to v4:
  - **Early trial by `T+7h`:** Item 4 (`lo_mmd`) and Item 6 routing sub-items, all in one combined build (Item 6 sub-items that miss it are dropped).
  - **Macro trial `T+8h..T+10h`:** Items 1 (`pt_core`), 3 (`WTX-08` driver/ring), 5 (`pt_lc_qvco5`) freeze their design at `T+8h`; one combined trial build runs `T+8..10h`; a failing macro reverts to its v4 GDS. To fit, the Item 2 `WRX-01` diagnosis cutoff moves to `T+1.5h` (both `pt_core` hardens run `T+1.5..7.5h`).
  - **Block signoff adds an M4/M5 OBS diff vs v4** (seconds): any OBS change within `5 µm` of a supply/strap pin is flagged at once.
- **Item 0 lands before `T0`** (script hardening on main and Rule-3 reviewed before v5 starts; `3d776924` is part 1), so the first v5 build uses the fixed scripts.

---

## 2. v4 Baseline: Open Spec-Compliance Gaps

| Risk | Chip | v4 Verified State |
|---|---|---|
| `HL-06` | Both | Wire load on kept clock-mux cells misses timing by `-0.08..-1.34 ns` on `ss`, forcing `div2`/`div4` host-link rate (below raw `1.25 GBd` streaming). |
| `WTX-08` | `pt_wired` | Matched-rate `tt` eyes pass (`2.364 / 3.042 Gb/s`, `0` err), but far-end swing (`0.58–0.75 Vppd`) misses PCIe (`800–1200 mVppd`) on **every corner including `tt`**; `pt_pll_ring` runs ~5.5% slow vs tune table. |
| `LO-17` | `pt_rf` | `lo_mmd r6b` **passes on even `N_reg`** (`P0 = 0`, static path) and **fails on odd `N_reg`** (2-cycle race on `G = M(B) & P0`), restricting usable PLL channel divider codes. |
| `LO-04` | `pt_rf` | `pt_lc_qvco5 r9` already tunes `2.035–2.823 GHz` (`tt`) and `2.337–2.786 GHz` (`ss/3.50 V`), **but fails to start under pessimistic `Q = 4` (`PF85`, `2.759 V`, `BYP=0`)**; `Q-I` offset `6–8°`. |
| `WRX-01` | `pt_wired` | Degraded: runaway from small/negative start errors (root cause open—not yet pinned to RTL vs analog); currently requires bring-up FLL aim rule (`cfg_fll_loss != 0`) and derates to `~2.4 Gb/s` on `ss`. |
| `RFR-01` / HE20 | `pt_rf` | Chain NF `6.26 dB` (`tt`) / `7.80 dB` (`ss`) vs `4.1 dB` target (`2.4–2.7 dB` is COB/pad loss alone); no modulated 20 MHz OFDM EVM sim yet; top-level `LO_I/Q` routes reach `658–1225 Ω` with up to `1.2 mm` M1. |
| `DIG-03` | `pt_wired` | USB 2.0 HS turnaround latency across chip + FPGA unverified in post-layout mixed-signal sim. |
| `PDN-13` / `INT-04` / K4 | Both | Two `K2IR` errata (`detect.VSS` 2.4 mA on `pt_wired`, `iso_clk_obs.VDD` 0 mA on `pt_rf`), `INT-04` (`rf` ATB codes 10/25), `54.8 fF` `d2h_pin[6..8]`→`spi_mosi` adjacency (`K4`). |

---

## 3. Committed v5 Work Items (Pass Gates & Fallbacks)

| Item | Chip | Owner / Budget | Scope | Pass Gate (by freeze) | Fallback if Missed |
|---|---|---|---|---|---|
| **0. Process Hygiene** | Both | Shared (**lands before `T0`**) | (a) `run.sh`/`common.py`/`tool.sh` default `KH_CONN=1`, `PLAN_FP=1`, `SIG_M1=1` (`3d776924`); (b) `release.sh` refuses runs from another checkout (`ALLOW_OTHER_TREE=1`) and stops without `signoff.json` (`ALLOW_ASYNC_SIGNOFF=1`, while `verify_release.py` still requires a passing `signoff.json` before `READY`) (`3d776924`); (c) `run_top_lvs_bb.sh` mounts the run dir directly at `/ext:ro` (works from any worktree with or without `ASM_DATA`); (d) TX bench derives stimulus rate from the ring's measured frequency. | `py_compile_check` PASS + smoke-tested; Rule-3 ACKed before `T0`. | Mandatory (gates all v5 builds). |
| **1. `HL-06` `pt_core` Re-Harden (2 macros)** | Both (`rf` + `wired`) | Track A1 (`T+1.5..8.0h` design + `T+8..10h` trial) | Re-harden **both** `pt_core_rf` and `pt_core_wired` (`5–6 h` each in parallel + GLS/STA) with kept clock buffers immediately after each `host_rate` mux + `fc_half2`/`h2d`/`d2h_fwd` fixes (`DG9-29/30`). Fold `WRX-01` RTL fix ONLY if Item 2 proves RTL cause by `T+1.5h`. Exact v4 outline & pin parity + M4/M5 OBS diff check. | Both macros pass DRC/LVS/GLS + STA `>= +150 ps` slack at full `1.25 GBd` host rate on the HL-06 host-link domains (`hddr`, `hsdr`, `h2d`, `h2d_cap`, `d2h_oddr`, `fc_half2`) at `ss/3.50 V` trim, `ss/3.15 V` reported, no domain worse than v4 at tt/ss3.15/ss3.50/ff, 0 hold violations (ruling A+B 2026-12-06 20:35Z: core-clock domains already miss by 2-4.5 ns at ss/3.15 V and derate under the standing rule; `d2h_fwd` per-pin skew may stay an HL-06 sub-erratum if no worse than v4; `macro_parity` M4/M5 flags on `pt_core` allowed only if listed and the trial passes) by `T+8.0h` **and pass the `T+8..10h` pre-freeze assembly trial** (`place_lint`, `route_gate 0+0`, `MT.2a 0`, band, LVS by name). | Revert either/both macros to v4 `pt_core` GDS at `T+10h`; `HL-06` stays erratum (`div2`/`div4` on `ss`). |
| **2. `WRX-01` Root-Cause Diagnosis** | `pt_wired` | Track A1 (`T+0..1.5h`, hard cutoff) | Pinpoint runaway from small/negative start errors (RTL vs analog FLL loop). | Root cause identified with reproducible bench. If RTL: patch enters Item 1 `pt_core_wired` before harden starts at `T+1.5h`. | Keep v4 `WRX-01` erratum + bring-up FLL aim rule (`cfg_fll_loss != 0`) + allowed `ss` `2.4 Gb/s` derating. |
| **3. `WTX-08` PCIe Swing + `pt_pll_ring` Tune** | `pt_wired` | Track A2 (`T+0..8.0h` design + `T+8..10h` trial) | Inside existing `pt_wiredtx8` outline (`0.000 µm` pin/OBS parity + M4/M5 OBS diff): upsize driver stage (`MAIN` switch) + widen M4/M5 output metallization for `>= 850 mVppd` at `tt` (programmable trim `0.5×–1.4×`, up to `1.1 Vppd`). Shift `pt_pll_ring` nominal `f_max` +10–15% + duty trim (`TIM-13`). Because `pt_pll_ring` is shared with the CDR, any ring change must re-run the `WRX-01` closed-loop bench at `tt` and `ss` before freeze. Calibrate `cal16` R+C across `2.5 / 2.7 / 3.0 / 3.125 / 3.24 Gb/s` (`tt` full rate; `ss` allowed derating) × `L_bond ∈ {1, 2, 3} nH` COB bondwire corners. | Magic/KLayout DRC `0`, read-back LVS `0`, `0.000 µm` outline/pin/OBS parity; PCIe `800–1200 mVppd` met on `tt` (and `ss` w/ trim) with `0` PRBS errors across `L_bond ∈ {1, 2, 3} nH`; **`WRX-01` closed loop no worse than v4 on the new ring**; **passes `T+8..10h` pre-freeze assembly trial**. | Keep the v4 `pt_pll_ring` and ship only the `pt_wiredtx8` swing change; if TX swing also misses or fails trial, revert `pt_wiredtx8` to v4 (`d5005e37`) and keep `WTX-08` swing as erratum. |
| **4. `LO-17` `lo_mmd` Odd-`N_reg` Fix** | `pt_rf` | Track B1 (`T+0..4h` design + early trial by `T+7h`) | Remove the 2-VCO-cycle `G = M(B) & P0` race on **odd `N_reg`** (`r7` history) inside exact `lo_mmd` outline (`0.000 µm` pin/OBS parity + M4/M5 OBS diff) with robustness margin (`+50 fF` / `-30%` on control nets). | DRC `0`, read-back LVS `0`, outline/pin/OBS parity; extracted R+C `ss/3.50 V`, `tt`, `ff` passes **100% of odd & even `N_reg` codes** (`|N1-N|, |N3-N| < 0.5`); **passes early `T+7h` assembly trial**. | Revert to v4 `lo_mmd r6b` (`b3a45a26`); mandatory even-`N_reg` rule stays erratum. |
| **5. `LO-04` `pt_lc_qvco5` `Q=3.5` Startup Margin** | `pt_rf` | Track B2 (`T+0..8.0h` design + `T+8..10h` trial) | Inside existing `pt_lc_qvco5` outline (`0.000 µm` pin/OBS parity + M4/M5 OBS diff): boost cross-coupled `gm` + programmable tail-current overdrive (and/or `lo_vreg` bypass/headroom option) so startup holds under pessimistic low-Q tanks, retaining the existing `~2.04–2.82 GHz` tuning range. **Gated on R+C + lumped `±15% L` and `Q = 3.5..6` bracket** (no dependency on 3D EM tool installation). | DRC `0`, read-back LVS `0`, outline/pin/OBS parity; R+C oscillates across `2.40–2.50 GHz` over `±15% L` perturbation and starts with `>= 2.5×` margin at `Q = 3.5` (`tt`, `ss/3.50 V`); phase noise `< 1.5° rms` **measured on the v4 PN bench (`notes-rf.md`), report-only if the bench is not qualified by `T+2 h`**; **passes `T+8..10h` pre-freeze assembly trial**. | Revert to v4 `pt_lc_qvco5 r9` (`f57a28b8`); low-Q dies use verified `lo_ext a4` fallback. |
| **6. Assembly / Hygiene Quick Wins** | Both | Track B1 (`T+0..6h` combined trial; done by `T+7h`) | (a) Close `detect.VSS` (`pt_wired`) and `iso_clk_obs.VDD` (`pt_rf`) -> `K2IR 0/482` and `0/497`; (b) `rf` `INT-04` ATB codes 10/25; (c) add `d2h_pin`→`spi_mosi` spacing/keepaway (`K4` `54.8 fF` reduction); (d) widen existing OpenROAD `LO_I/Q` routes via existing `SIGW`/M1-length-cap only (**no new `kl_place` differential CPW strap router**). Tested together in **one combined trial build by `T+6h` (with Item 4 by `T+7h`)**. | `place_lint` PASS, `route_gate 0+0`, `27/27` nets in band vs v4, `MT.2a 0`, LVS by name `0`, `K2IR 0/0` by `T+7h`. | Drop any sub-item that misses the `T+6h`/`T+7h` trial; keep v4 assembly baseline. |
| **7. Sim-Only Evidence Benches** | Both | Parallel (`T+2..9h`, sim-only) | (a) **Wi-Fi HE20 20 MHz 64-QAM OFDM EVM + ACLR bench** (extracted TX + RX with real QVCO phase noise & `{1, 2, 3} nH` COB bondwires); (b) **USB 2.0 HS turnaround bench (`DIG-03`)** (`pad_usb→wrx→pt_core→wtx→pad_usb` + FPGA budget). **Sim-only:** outputs are register trim settings and errata/bring-up notes, never mid-freeze layout changes. | Signed JSON/MD reports committed under `scratch/v5/` with negative controls. | Report partial results; do not block tapeout. |

---

## 4. Stretch Items & Explicit Cuts (Schedule Protection)

### Stretch Only (Promote ONLY if design window extends to 24 h design + ~12 h release, OR if Track B finishes early)
- **3D EM Tooling Setup:** Install and qualify open-source EM (`FastHenry`+`FasterCap` / `OpenEMS` / `Palace`) on the existing GF180 stack for `pt_lc_qvco5` and LNA coils. Kept decoupled from Item 5's gate because no EM tool is currently installed.
- **Custom Differential M4/M5 CPW Trunks (`LO_I/Q`, `RF_RX`):** New router capability; v4 required 4 `rf` rebuilds for strap geometry alone. Do not add to a 10 h design freeze.

### Deliberately Cut From v5
- **Full LNA relayout (`RFR-01`):** Re-designing + EM-verifying LNA + 4 inductors takes 15–25 h and risks destabilizing an already-working RX; `2.4–2.7 dB` COB/pad loss is a physical floor, and the board already provides a fallback LNA for high-MCS Wi-Fi.
- **Brand-new CTLE + 1-tap DFE (`WRX-01` analog `3.24 Gb/s` `ss`):** High regression risk; `ss` derating to `2.4 Gb/s` is permitted by standing rule.
- **Full-chip mixed-signal transient SSN simulation:** Too slow for this cycle; rely on deterministic physical isolation (`DNWELL`/guard rings, quiet analog `VSS`, digital bus keepaways).

---

## 5. Ship Gates (Unchanged From v4, Ratcheted Against v4 Baseline)
1. **Precheck 1.8.2 (`PC_VER=182`):** All 5 decks `0/0/0/0/0` (`klayout-density`, `klayout-zeroareapolygons`, `klayout-antenna`, `magic-drc`, `klayout-drc`).
2. **`signoff.sh <chip> --all`:** `15/15 PASS` (`drc_main 0`, `MT.2a 0`, `grid_conn unfed 0`, `lvs_bb PASS`, `chip_smoke PASS`, `density_filled 0`).
3. **K1–K11 PASS on final GDS:** `K1` full-binding LVS `0`, `K2IR` (`0/482` and `0/497` target; no regression vs v4), `K4` bootpath w/ physical antenna diodes, `K8` well/latch-up `0`, `K9` pad polarity/reset `0` + `check_conn` PASS + `cup_audit 0`, `K10` `0` dummies in pads & protected boxes under `KSET=analog`, `K11` LVS by name `0` + `chip_antenna 0`.
4. **`route_rc_gate` vs `route_rc_ratchet_v4.txt`:** `0` opens, `0 pdn + 0 non-pdn` DRT shorts, protected nets within band vs v4.
5. **Independent Rule-3 `verify_release.py --baseline v4`:** `READY`, `0` errors, `0` regressions, zero uncommitted patches, both coordinators signed off before tagging `pt_rf-v5` and `pt_wired-v5`.

## Outcome (2026-12-08, `pt_rf-v5` / `pt_wired-v5`)

| Item | Result |
| --- | --- |
| 0 Process hygiene | Done (`3d776924..0c434956`). |
| 1 HL-06 | FAIL on both chips; v4 `pt_core` macros ship (rf `7a6ff91a`, wired `77f10d5f`), RTL reverted (`0afe4fde`, `b2f3ec16`). Stays an erratum. |
| 2 WRX-01 | Bench fix only (`850c9d63`, tt 0/804); ss 3.15 V erratum stays. |
| 3 WTX-08 | Fallback (`854f6715`, `0214c655`): `pt_term_buffer` headroom; WTX-12 ss 3.15 V reopened. |
| 4 LO-17 | Done (`e938a4ed`, `lo_mmd` 3436200d, odd `N_reg`). |
| 5 LO-04 | Done (`aed88b11`, `pt_lc_qvco5` 68b92149, startup 3.09× tt / 2.54× ss 3.50 V). |
| 6 Assembly | Done: wired `detect.VSS` hook (`6153da34`, K2IR 0/482); rf `iso_clk_obs.VDD`, SPI keep-away, wider `LO_I/Q` (`0eddcc11`, K2IR 0/497, v4 `spi_mosi` undershoot −0.43 → −0.034 V). PDN-13 closed. |
| 7 Benches | 7a HE20 PASS (`1296f553`); 7b DIG-03 USB HS PASS (`58d9d973`). |
| INT-37 `atb_pad` | rf ships the LVPWELL fix (05d3b266, 1647/1647 diodes in LVPWELL). The fix moves the cell's pins by 0.86 µm and needs a fresh route, so wired ships the v4 cell 2e3e49a9 (erratum). |

Final candidates: pt_wired v5rel-wired at `ac3133b9` (filled 20572b22, precheck 1.8.2 0/0/0/0/0, signoff 15/15, K1–K11 + route_rc PASS, verify_release READY vs v4; tag at `7f99faae`); pt_rf v5rel-rf (filled b60249c3, precheck 1.8.2 0/0/0/0/0, signoff 15/15, K2IR 0/497, K4 9/9, verify_release READY vs v4; tag at `00f46722`).

Notes: the K4 OpenRCX run segfaults on wired net `VSS__HK242` (a tool bug; the net is LVS/DRC clean); K4 extracts with that net's routing dropped from a copy of the DEF.
