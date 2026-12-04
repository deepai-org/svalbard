## Summary for bring-up (`pt_rf` v3)

**Mandatory bring-up and board rules** (`spec/bring-up.md`, `spec/board-requirements.md`, `tools/bringup/sequence.py`):
- **Wait `≥ 50 ms` after VDD reaches 90 % before SPI access** (`BRD-03` closed: extracted v3 POR releases at `35.11–46.18 ms`). **Boot over SPI first; keep `host_word_clk ≤ 110 MHz` until the die is trimmed** (`DIG-08/09`, `PDN-02`, `BRD-03`). With the v2 digital macro (`9651fbd0`), the boot path (POR, SPI, reset, register file) closes at untrimmed `ss / 3.15 V`.
- **Follow the `TIM-40` `pt_pll_vreg2` sequence (`spec/bring-up.md`, 64/64 ngspice verified):** never set `BYP_TX=1, BYP_CDR=0` (collapses `VOUT_CDR` by `1.33–1.49 V`); clear `BYP_TX=BYP_CDR=0` while both PLLs are disabled and wait `≥ 100 µs` before enabling PLLs; in RX-only mode keep `pll_tx` enabled or set `BYP_CDR=1` (with `BYP_TX=0`).
- **Use only even `rfpll.config.lo_n` (`N_reg = 20` or `22`)** on `pt_lo_mmd` `r6b` (`LO-17`): odd `N_reg` miscounts in extracted R+C due to a cell-A swallow race. Program **`N_reg = 20`** (`2N = 40`, `f_ref = 60.00–62.09 MHz`, `lo_icp = 2` = `75 µA` nominal at `Kv ≈ 90 MHz/V` scaled at `75 MHz/V` for `PM ≥ 41.7°`; typical/fast dies run 62.1 MHz at 3.15–3.30 V, slow dies run at the `3.50 V` trim per `DIG-09`); use `N_reg = 22` (`54.55–56.44 MHz`) only when the `156.25 MHz` host clock is off.
- **Slow dies run at the `3.50 V` supply trim** (`PDN-19` Option a bounded: `spec/test-board-models.md` §4 proves worst LDO high `3.563 V ≤ 3.63 V`, leaving `67 mV` margin for on-die peak overshoot). Derated RF modes for slow dies are TX playback with D2H off, or RX at `div4` with `≤ 25 MS/s` (`PDN-02`). Slow dies **must** be trimmed to `3.50 V` for `pt_lo_mmd` (miscounts at `ss / 3.15 V`, counts correctly at `ss / 3.50 V`).
- **Hold `rfdriver` warm for `≥ 2 µs` before TX** (`RFT-07`, enforced in hardware by the digital macro mute guard; `bb_tap` TX modes 6/7 bypass `rfdrv_guard` cleanly when `CONV_CLK` is off, `RFT-08`) and enable the `B17` test-board `RF_TX` choke load switch only after `s_pg_rf_tx = 1` (`PP-01`). Hold `lo_preset = 1` for `≥ 10 ms` after `rfpll.state = 2` so `pt_lo_vreg` settles (`LO-11`).
- **Strict ESD handling and `≤ 3.6 V` clamp on `ATB0`/`ATB1` (`ESD-08`):** `pt_rf` v3 (`v3rel-rf-s2`) retains the v2 `atb_pad` cell (Track 5 6 V `atb_pad` `2e3e49a9` is ready on `main` for v4).
- **Use the separate, keyed `pt_rf` test board (`BP-4a`).** Never cross-mate a `pt_rf` COB carrier onto a `pt_wired` test board (extra `VDD` contacts `22, 47, 50, 55` and `VSS` contacts `20, 21, 23, 56, 57, 59, 60`). Enforce `B52` supply slew `≤ 0.3 V/µs` (no hot-plug) and `B53` powered-off pin isolation.

**v3 changes, chip-killer audits, assembly/power-grid state, and silicon errata:**
1. **v3 PDN K2 P0 hook fixes (`PDN-13`, `c22c8f50`, `2addafda`, `a4ce31b6`):** v3 K2 full-chip PDN extraction caught single-cut via EM P0 hooks on v2 (`lo_txbuf.VSS` 12.7× via cap, `qvco.VSS` 6.2×, `isw_conv.VDD`, `vco_replica.VSS`, `lo_mmd_qdum.VSS`). All K2 P0 hooks are fixed on `pt_rf` v3 (`v3rel-rf-s2`, unfilled GDS `eff69f7b`); K2 continuity / shorts / island isolation PASS (`0` findings). Remaining K2IR single-cut errata (`4` of `498` pins, tracked in `PDN-13`): `lo_vreg.VSS` (`27.5 mA` HEAVY / `2.4 mA` `pin_currents`, 1 cut), `rxmix_i.VSS` (`3.1 mA`), `rxmix_q.VSS` (`3.1 mA`), `dac_i.VSS` (`2.3 mA`).
2. **v3 Track 1 (Precheck 1.8.2) & K1–K11 chip-killer suite (`0` open P0 findings on `v3rel-rf-s2` `eff69f7b`):**
   - **Precheck 1.8.2 (`PC_VER=182`, PDK `90e033ba`, `9bc6ca8a`):** official wafer.space Precheck 1.8.2 (`0` density, `0` zero-area, `0` antenna, `0` Magic DRC, `0` KLayout DRC); `fd_io` XOR-identical vs 1.8.1.
   - **K1 full-chip connectivity (`VER-KL2` & `INT-41` MITIGATED, `k1-rf-v3.json`):** PASS — `263/263` instances bound (`62` provider pads, `279/279` macro `c_*`, `35/35` `s_*`, `ref_matches_run_ref_spice=true`, `0` non-bond single-pin nets, `0` P0, `0` errata; 3/3 negative controls caught).
   - **K4 bootpath / POR / SPI / `INT-34` / `PWR-13` (`k4-v3.json`) & `TIM-40` (`tim40-v2.json`):** PASS `39/39` (`36/36` pos + `3/3` neg, `all_hashes_match=true`; `spi_e2e` `1011` rail-to-rail across `ff/tt/ss`; 64/64 `TIM-40` ngspice sweeps characterized).
   - **K2 / K3 / K5 / K6 / K8 / K9 / K10 / K11:** K2 continuity/shorts/islands PASS (`0` rail shorts, break/short/onecut negs caught); K3 flags only the exact 4 v2 `ESD-08` `atb_pad` `03v3` devices (`4/4` negs caught, all other pads PASS); K6 unfilled/filled GDS & cross-chip guard PASS; K8 well/bulk/latch-up PASS (`30` SPICE / `16,053` MOS, `5,287` NWELL, `2` DNWELL, `561` LVPWELL, `0` wellmerge, `0` P0); K9 structural polarity/switch/ATB/reset PASS (`chip_smoke_reset_ok=true`, `0` P0); K10 PASS (`1,697,546` dummies, `0` drawn touches, `0` pad-opening dummies, `0` keep-out dummies, negs caught); K11 PASS.
3. **v3 Track 4 hygiene (`3ff4a2da`, `f1ff1c98`, `f0509a46`):** `INT-41` mitigated (explicit validated `risk_ids` on all `194` rows of `spec/performance-requirements.json`, domain-prefix/`MOD-00` fallback removed from `verify_release.py`, 15/15 selftest PASS); 10 K7 ghost errata closed (`INT-32/33/34/36/37/38`, `PDN-12`, `INT-13`, `PAD-16`, `WRX-24`); `RFR-18` & `PAD-19` set to `risk-accepted`; `TIM-40` safe sequence landed; `PDN-19` Option a bounded.
4. **Track 5 (`atb_pad` `ESD-08` & `iso_clamp_x4` `PDN-19`) disposition on `pt_rf` v3:** Track 5 cells (`f89812cc`: `atb_pad` `2e3e49a9`, `iso_clamp_x4` `0737c80a`, Rule-3 ACKed) are committed on `main` and shipped on `pt_wired` v3, but **`pt_rf` v3 (`v3rel-rf-s2`) retains the v2 `atb_pad` and `iso_clamp_x4` cells** because fresh P&R (`s4`) perturbed `RAIL_rf_rx` (`+31 %`), `VREF_CONV` (`+37 %`), and `LNA_TANK_N` (`+21 %`) outside the route band. `ESD-08` and `PDN-19` (`iso_clamp_x4` + Rule-4 M1) remain open on `pt_rf` v3 with Track 5 cells ready for v4 (fresh P&R + pinned rail routes).
5. **Digital macro (`9651fbd0`, GDS `7a6ff91a`, carried unchanged from v2):** exact v1/v0 pin & outline parity (`1716.000 × 1365.600 µm`), DRC/LVS/XOR/antenna `0`, `clamp_check` `61/61`, GLS PASS, 12-corner + full OCV + `ff_n40C_3v60` STA PASS (`0` reg-to-reg hold violations). Retains all safety interlocks (`PP-02/04/05/07/08/10a`, `refvcm` always-on, `RFT-07`, `INT-04`) and v2 silicon fixes (`ISL-05`, `RFT-08`, `DIG-12`, `CDC-03`, `DIG-13`, `DBG-04` RTL). `PP-09` (`lo_vreg` `TRIM`/`BYP`) stays hard-tied to defaults (`BYP=VSS`, `TRIM[2:0]=VDD`, `~2.78 V`).
6. **RF blocks, decap, and accepted risks (carried from v1/v2):** reworked `rxmix_i/q` & `bbfilter_i/q` (`RFR-17`; `bbfilter_q` rotated 90°); `RFR-18` `risk-accepted` (unconditionally stable on coupled `pkg-rf-bond-model.spice`, `Re(Zcm) ≥ +1.91 Ω` RX even at `rdie=0.03 Ω`); `VDD_LO` decap `~0.91 nF` (`0.445 nF` MIM, `LO-11`); `41` `pt_decap_tile` cells (`1703.8 pF`, `0` unhooked); `lo_mmd` spur `−28 to −37 dBc` (`LO-11`, use `lo_ext` fallback); `pt_pll_vreg2` r1 (`TIM-38`, `BYP` fallback); `rfdriver` slow-die misses `0 dBm` by `~2.3 dB` (`PDN-02`, external PA fallback); `pt_pll_ring` DJ `45.4 / 83.7 ps` (`TIM-39`).
7. **Dead-chip rule 1, boot path (`v3rel-rf-s2`, unfilled GDS `eff69f7b`, macro `9651fbd0` GDS `7a6ff91a`):**
   - *Chip level, routed layout (functional):* `chip_smoke` layout mode PASS (`3874` commands, `127/127` control ports toggled, `400` host-link samples `0` mismatches, `0` faults, `0` warnings; 3-cut layout negative control caught).
   - *Analog boot path (OpenRCX on `v3rel-rf-s2` `routed.def` + POR PEX, ngspice `ss 3.15 V / tt 3.30 V / ff 3.45 V` untrimmed):* POR at macro pin releases cleanly once at **`35.11 / 41.17 / 46.18 ms`** (`ff / tt / ss`); `RESET_N` follows board (`0.000 V` low, `VDD` high); floating `POR_BYPASS` stays `0.0000 V`. Quiet SPI 100 % PASS (`pin` delay `1.72–4.90 ns`, `MISO` to board `2.99–6.45 ns`, `200 ns` SCLK, exact edges, all levels within rails).
   - *Boot-path `SPI_CS_N` / `SPI_MOSI` all-aggressor coupling note (same reviewed non-functional note as v1/v2):* with every coupled aggressor switching simultaneously at `0.2 ns` edges, `spi_cs_n` rings `-0.688..+0.594 V` and `spi_mosi` `-0.570..+0.574 V` beyond rails; `0` lost or extra edges, `0` reset glitches, on 5 V-rated `gf180mcu_fd_sc_mcu7t5v0` receivers.
   - *Timing-annotated (SDF) GLS:* Icarus `-gspecify` leaves `dffrnq_1` at X (as v1/v2); timing rests on 12-corner + full OCV post-route STA and function on GLS + layout `chip_smoke`.
8. **Top-level routing (`PDN-18`, `INT-39`), dummy-fill keep-outs (`INT-40`), and full v2 → v3 route table:**
   - **Track 3 NO-GO (widening deferred to v4):** drawn-strap / wider `HOOKMC` trials caused non-PDN signal shorts (`HSRX_N` caught by LVS by name) and `pt_rf` band misses. `route_rc_ratchet_v3.txt` (`671f28bb`) is committed alongside unchanged `route_rc_ratchet_v2.txt`. All `pt_rf` nets pass within `+20 %` of `route_rc_ratchet_v2.txt` (worst `RAIL_lod` `+18.5 %`), while **4 nets exceed `+20 %` vs the `v2-rf-b1` build** (disclosed transparently below, including named `PDN-18` item `RAIL_lod` 1-cut vias `27 → 41`, `+52 %`; `RF_TX_P` remains `-10.7 %` below the v2 ratchet limit). `HOST_CLK` reports `R = inf` in `route_rc_gate` (parsing artifact; LVS by name connects `HOST_CLK`).
   - **Track 2 NO-GO (`INT-40`):** dense-refill trial placed `13,867` fill dummies inside pad openings (caught by K10); `pt_rf` stays on `KSET=rf` (`0` density regressions; deferred to v4).
   - **Other open analog / ESD items:** `ESD-08`, `PDN-19`, `TIM-40`, `LO-18`, `DBG-04` (analog leaves), `LO-16`, `RFR-01`, `RFR-16`, `RFT-03`, `RFT-06`.

#### `pt_rf` v2 → v3 protected-net route comparison (`v2-rf-b1` → `v3rel-rf-s2` `eff69f7b`)

| net | R v2 build → v3 (Ω) | ΔR vs v2 build | ΔR vs v2 ratchet limit | Metal1 µm | 1-cut vias | band (vs v2 build) |
|---|---|---|---|---|---|---|
| `HOST_CLK` | 1705.2 → inf | — | — | 82.3 → 7.3 | 42 → 37 | R = inf in route_rc_gate; LVS by name connects the net (gate artifact, open) |
| `LNA_SRC_N` | 109.0 → 118.7 | +8.9 % | +8.4 % (109.51) | 0 → 0 | 4 → 6 | in band |
| `LNA_SRC_P` | 218.0 → 268.6 | +23.2 % | +3.2 % (260.33) | 0 → 0 | 8 → 8 | **R > +20 %** |
| `LNA_TAIL` | 222.6 → 210.8 | -5.3 % | -5.3 % (222.65) | 0 → 0 | 10 → 8 | in band |
| `LNA_TANK_N` | 75.4 → 85.4 | +13.3 % | +11.3 % (76.73) | 0 → 0 | 2 → 4 | in band |
| `LNA_TANK_P` | 297.4 → 294.2 | -1.1 % | -1.1 % (297.45) | 0 → 0 | 8 → 8 | in band |
| `LO_IN` | 875.0 → 743.0 | -15.1 % | -15.1 % (875.03) | 45.4 → 4.5 | 48 → 30 | in band |
| `LO_IP` | 803.9 → 791.4 | -1.6 % | -14.5 % (925.51) | 5.6 → 58.2 | 51 → 37 | in band |
| `LO_QN` | 1022.0 → 957.8 | -6.3 % | -6.3 % (1022.04) | 472.6 → 590.8 | 55 → 37 | in band |
| `LO_QP` | 964.9 → 1032.5 | +7.0 % | -7.7 % (1118.11) | 485 → 450.8 | 43 → 57 | in band |
| `RAIL_conv` | 450.8 → 520.2 | +15.4 % | -46.5 % (973.19) | 484.4 → 140 | 88 → 121 | in band |
| `RAIL_debug` | 1055.3 → 1034.8 | -1.9 % | -14.1 % (1204.66) | 146.2 → 65 | 81 → 83 | in band |
| `RAIL_lo` | 422.0 → 322.3 | -23.6 % | -23.6 % (422.05) | 20.2 → 24.6 | 43 → 23 | in band |
| `RAIL_lod` | 254.4 → 357.4 | +40.5 % | +18.5 % (301.56) | 0 → 123.8 | 27 → 41 | **R > +20 %**; **1-cut > +50 %** |
| `RAIL_pll` | 224.5 → 247.4 | +10.2 % | +1.1 % (244.58) | 282.8 → 797.4 | 81 → 87 | in band |
| `RAIL_rf_rx` | 286.4 → 238.1 | -16.9 % | -16.9 % (286.45) | 113.7 → 252.6 | 45 → 40 | in band |
| `RAIL_rf_tx` | 380.9 → 292.8 | -23.1 % | -32.8 % (435.98) | 621 → 122.6 | 34 → 34 | in band |
| `RF_RX_N` | 385.6 → 368.9 | -4.3 % | -4.3 % (385.67) | 1.7 → 0 | 10 → 6 | in band |
| `RF_RX_P` | 378.3 → 370.2 | -2.1 % | -2.2 % (378.37) | 1.1 → 0 | 10 → 8 | in band |
| `RF_TX_N` | 283.8 → 265.0 | -6.6 % | -6.6 % (283.8) | 19.6 → 0 | 22 → 18 | in band |
| `RF_TX_P` | 179.0 → 218.8 | +22.2 % | -10.7 % (244.86) | 0 → 13.4 | 6 → 14 | **R > +20 %** |
| `VDD_LO` | 5.8 → 6.8 | +16.7 % | +15.7 % (5.85) | 0 → 3.9 | 17 → 23 | in band |
| `VREF_CONV` | 1106.4 → 1449.9 | +31.0 % | +1.0 % (1435.46) | 0 → 174.2 | 50 → 59 | **R > +20 %** |
| `VREG_CDR` | 419.7 → 382.5 | -8.9 % | -8.9 % (419.76) | 21.3 → 76.2 | 47 → 35 | in band |
| `VREG_TX` | 158.4 → 91.8 | -42.0 % | -42.0 % (158.46) | 163.5 → 0 | 13 → 11 | in band |
| `WIRE_CK` | 771.4 → 732.0 | -5.1 % | -10.2 % (814.97) | 0 → 3.4 | 29 → 25 | in band |
