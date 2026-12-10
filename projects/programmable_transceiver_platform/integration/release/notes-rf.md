## Summary for bring-up (`pt_rf` v7)

**Mandatory bring-up and board rules** (`spec/bring-up.md`, `spec/board-requirements.md`, `tools/bringup/sequence.py`):
- **Wait `≥ 50 ms` after VDD reaches 90 % before SPI access** (`BRD-03` closed: extracted v3 POR releases at `35.11–46.19 ms`). **Boot over SPI first. Keep `host_word_clk ≤ 110 MHz` for quiet boot and ≤70 MHz when full concurrent digital, host and RF activity is possible** (`DIG-08/09`, `PDN-02`, `BRD-03`). With the v2 digital macro (`9651fbd0`), the boot path (POR, SPI, reset, register file) closes at untrimmed `ss / 3.15 V`. The v8 PDN-02 sustained-droop setup screen gives +0.917 ns for the RF host divider at 70 MHz and −4.278 ns at 110 MHz before trim. At the 3.50 V setpoint, 110 MHz still misses by 0.986 ns under that load. Keep the full-load cap pending board characterization.
- **`TIM-40` CLOSED in v6 (`pt_pll_vreg2 r3`, `b66cdb3c`):** `VG` is now split into two independent OTA loops inside the frozen `r1` outline (`91/91` R+C decks PASS; `BYP_TX=1, BYP_CDR=0` drops `VOUT_CDR` by only `−56..−61 mV` vs v5 `−1.31..−1.55 V`). The v3–v5 `BYP_TX`/`BYP_CDR` bring-up sequence is **retired** (no special `BYP` ordering needed).
- **On-chip LO (`LO-04`, `LO-17`, `LO-14` CLOSED; `LO-12` quantified; `LO-16` `pt_lo_txbuf r6` `27049b2e`):** both odd and even `rfpll.config.lo_n` (`N_reg = 16..26`, plus `31/32/63`) work in `pt_lo_mmd` (`3436200d`); `pt_lo_obs` (`7efef738`) closes `24/24` R+C corners including `ss 3.15 V`; `LO-12` MIM off-node drift (`10.7 MHz` worst-case over 17 ms, `~10,000×` slower than closed-loop PLL) is benign. Drop-in `pt_lo_txbuf r6` (`27049b2e`) eliminates the v5 `245 MHz` self-oscillation and delivers full `3.5 Vpk` `Q-I = 89–93°` quadrature when driven `≥ 260 mVppd`; on the internal `lo_ext` path, `LO_QP` (`458 Ω / 718 fF`, `INT-39`) still attenuates Q-channel drive below `r6`'s `~200 mVppd` limiting knee at `ss 3.50 V` (use external LO via `lo_ext` or higher CML drive for full Q-channel TXLO amplitude on slow dies).
- **RX front-end & `RFR-19` (`INT-39` LNA widening + internal LNA metal-R erratum):** v6 `SIGW_LNA` + `SIGW` (`-54..-86 %` R on `LNA_*` and `-64 %` on `RF_RX`) eliminates the v5 top-level LNA tank DC collapse (`0.44/0.81 V` triode → `1.68/2.18 V` `tt` / `1.76/2.29 V` `ss 3.50 V` saturation on real re-extracted SPEF). However, full-mesh `pt_lna` extraction (`11,975 R`) revealed `60–108 Ω` internal metal R inside `lna.gds` (`RFR-19`, reducing standalone LNA gain `2.33 → 0.57 V/V`); **plan to fit the optional board fallback LNA (`B5`, with FPGA bypass switch engaged above `-40 dBm`)** for full Wi-Fi sensitivity. Above `-35 dBm`, enable the on-chip attenuator (`att = 60`, `IIP3 = -9.11 dBm`, closing `-20 dBm` at `EVM = -31.42 dB`).
- **Wi-Fi HE20 (20 MHz 64-QAM MCS7) test-board match & operating rules (`1296f553`, `scratch/v5/he20/README.md`, sim only):**
  - **Test-board `B17` RF TX match (test board only — COB carrier is fixed):** fit a **`50 Ω` 1:1 balun (`≤ 1 dB` IL) + `20 nH` RF bias choke** on the `pt_rf` test board (do NOT use the legacy `200 Ω` 4:1 balun + `2.11 nH` choke). With v6 `SIGW` widening (`TXLO_Q`/`TXS`/`TXQ` `-65..-70 %` R), end-to-end TX `stage2_rf` recovers `+1.8 dB` on real SPEF (`-7.84 dBm` `tt` PASS, `-11.35 dBm` `ss 3.50 V`; external PA fallback for slow dies, `PDN-02`).
  - **Digital calibration:** host DSP digital I/Q mismatch calibration (`≤ 0.5° / ≤ 0.1 dB`) and per-tone LTF equalization are **mandatory** for 64-QAM.
  - **v8 packet evidence (RFT-03 remains open).** With the shipped I/Q DACs, routed filters, host I/Q calibration and the B17 output network, the 8 ns carrier-table screen gave −8.22 dBm mean power, −16.69 dB EVM and −30.00 dB mask margin at the 0.70 V command scale. The longer 16 ns table confirms the miss at −9.38 dBm mean, with −19.33 dB EVM and −30.06 dB mask margin at 0.50 V command scale. No sampled back-off met the −27 dB MCS7 EVM and mask requirements at ≥−10 dBm. The earlier stage-2 power result covers carrier output only. Keep the board PA and calibration provisions; characterize packet EVM and spectral mask on the assembled board before enabling MCS7. `scratch/v8/rf-chain/tx-tt-packet-16ns.json`.
- **Slow dies run at the `3.50 V` supply trim** (`PDN-19` Option a bounded: `spec/test-board-models.md` §4 proves worst LDO high `3.563 V ≤ 3.63 V`, leaving `67 mV` margin for on-die peak overshoot). Derated RF modes for slow dies are TX playback with D2H off, or RX at `div4` with `≤ 25 MS/s` (`PDN-02`). Slow dies **must** be trimmed to `3.50 V` for `pt_lc_qvco5` / `pt_lo_mmd` full-speed margin (`DIG-09`).
- **Hold `rfdriver` warm for `≥ 2 µs` before TX** (`RFT-07`, enforced in hardware by the digital macro mute guard; `bb_tap` TX modes 6/7 bypass `rfdrv_guard` cleanly when `CONV_CLK` is off, `RFT-08`) and enable the `B17` test-board `RF_TX` choke load switch only after `s_pg_rf_tx = 1` (`PP-01`). Hold `lo_preset = 1` for `≥ 10 ms` after `rfpll.state = 2` so `pt_lo_vreg` settles (`LO-11`).
- **`ATB0`/`ATB1` debug path note (`ESD-08` & `INT-37` CLOSED on BOTH chips):** `pt_rf` v6 ships generator-fixed `atb_pad` (`7343c60f`, `cfa6e6cb`, exact v4 origin `[-10.26, -0.5]`, `LVPWELL` drawn natively by `analog/island_support/design.py`). Use high-impedance DMM/scope probes (`≥ 1 MΩ`) when measuring `ATB0`/`ATB1`.
- **Use the separate, keyed `pt_rf` test board (`BP-4a`).** Never cross-mate a `pt_rf` COB carrier onto a `pt_wired` test board (extra `VDD` contacts `22, 47, 50, 55` and `VSS` contacts `20, 21, 23, 56, 57, 59, 60`). Enforce `B52` supply slew `≤ 0.3 V/µs` (no hot-plug) and `B53` powered-off pin isolation.

**v7 changes: none to the layout.** v7 ships the v6 filled GDS `a908d265` unchanged (verified bytes; v6 sign-off, precheck and K-suite records apply). v7 Item 1 (RFR-19 LNA metal) did not pass: the best DRC/LVS-clean trial reached 2.09 V/V at tt but lowered ff common-mode stability below v6 in RX and duplex, so the v6 LNA ships (`spec/v7-plan.md`). This ERRATA.md also lists open register rows the v6 generator dropped (`VER-KL1`, `RXR-ESD-1`), and corrects the fallback board LNA to `B5` (`B18`/`B25` are input matching and its tuning).

**v6 changes (`v6rel-rf`, GDS shas in `source.txt`):**
- **Item 0 (`9684fe04`, `9f097df1`):** automated `errata.py` ledger check, `evidence_audit.py`, `kl_stream.py` LEF-SHA guard, K4 OpenRCX supply-hook sanitizer (`run_rcx.sh`).
- **Item 3 `MOD-05` (`7d7efb13`):** 31/31 RF/Timing/LO/Core blocks audited with full supply-resisted R+C netlists (**0 dead blocks**; `evidence_audit.py` shortlist `→ 1` `in_s` PDK-only).
- **Item 1-RF First-Light + P1 Preemptions (`58498f66`, `scratch/v6/r1/REPORT.md`):**
  - **`pt_lo_txbuf r6` (`27049b2e`, `LO-16`):** 4-stage diff NMOS CML + post-Stage-1 `0.8 ns` AC offset cancellation + dual 5T active-mirror CML-to-CMOS + `33 pF` decap (exact `macro_parity`, `0` DRC/Precheck/INT-37, read-back LVS `105/105` unique). Eliminates v5 `r5` `245 MHz` self-oscillation (`3/3` negctls `0.01–0.04 mVpp`; full R+C `tt 3.48/3.58 Vpk 92.6° -75/-71 dBc`, `ss 3.50 V 2.62/3.14 Vpk 89.4° -47/-46 dBc`, `ff 3.51/3.60 Vpk 92.7° -70/-69 dBc`).
  - **`INT-39` `rf` `SIGW_LNA` + `SIGW` + `-clock Metal2-Metal5` (`rf`-only):** widens 6 LNA DC+RF nets (`2.24–2.64 µm`, `-54..-86 %` R) and 23 RF/LO/TX/clock nets (`-61..-70 %` R), restoring LNA tank DC bias from triode (`0.44/0.81 V`) to saturation (`1.68/2.18 V` `tt`, `1.76/2.29 V` `ss 3.50 V`) and lifting TX `stage2_rf` `+1.8 dB` (`-7.84 dBm` `tt` PASS, `-11.35 dBm` `ss 3.50 V`) on real re-extracted SPEF.
  - **New erratum `RFR-19`:** `pt_lna` internal metal R (`60–108 Ω` in `11,975 R` full-mesh extraction) lowers standalone LNA gain `2.33 → 0.57 V/V` (use `B5` board fallback LNA).
- **Item 4a (`cfa6e6cb`, `INT-37` closed on BOTH chips):** `atb_pad` (`7343c60f`) generator fix draws `LVPWELL` natively at exact v4 origin `[-10.26, -0.5]`.
- **Item 5 (`2605402a`, `c795e4a0`, `TIM-40` closed / `TIM-38` risk-accepted):** `pt_pll_vreg2 r3` (`b66cdb3c`, frozen `r1` outline) splits `VG` into two independent OTA loops (`91/91` R+C decks PASS; `TIM-38` DJ `7.88 / 10.48 ps` risk-accepted).
- **Item 7 (`f8188599`, `LO-14` closed / `LO-12` risk-accepted):** drop-in `pt_lo_obs` (`7efef738`, `24/24` R+C PASS including `ss 3.15 V`); `LO-12` 17 ms MIM drift quantified (`10.7 MHz`, `10,000×` slower than PLL → keep v5 `pt_qvco`).

**v5 changes (`v5rel-rf`, GDS shas in `source.txt`):**
- **`LO-04` closed (`aed88b11`):** `pt_lc_qvco5` (`68b92149`, exact `0.000 µm` drop-in parity, `0` M4/M5 OBS near supply, DRC/LVS/fillcheck `0`) boosts core `gm` for extracted R+C `Q=3.5` startup margin **`3.09×` (`TT`) / `2.54×` (`SS 3.50 V`)**, oscillates down to `Q=1.5`, covers `2.40–2.50 GHz` across `±15 % L` on `TT` and `SS PF85`, cuts quadrature error to `0.06°–1.20°`, and achieves `0.68°–0.69° rms` qualified phase noise (`< 1.5° rms`).
- **`LO-17` closed (`e938a4ed`):** `pt_lo_mmd` (`3436200d`, `optc4`, exact `0.000 µm` drop-in parity, `0` M4/M5 OBS near supply, Precheck `0/0`, LVS unique, `pt_lo_mmd_qdum` unchanged `+0.001 fF`) closes the odd-`N_reg` `G`-register race and `MOD1` loop dead-zone: **49/49** extracted R+C cases PASS (all odd+even `N_reg = 16..26` across `tt`/`ss 3.50 V`/`ff`, `ss 3.15 V`, boundary `31/32/63`, unmerged `17,975`-R, `8/8` `+50 fF` & `-30 %` robustness) and **3/3** negative controls detected.
- **`PDN-13` closed on `pt_rf` (`0eddcc11`):** `iso_clk_obs.VDD` gets `0.5 µm` LEF slot inset (`pin_inset_pins`) → `4 cuts / 1.19 µm² / 45.2 mA / 0.0 mV`, **K2IR `0/497` PASS** (zero K2IR errata on either chip).
- **`INT-37` `atb_pad` (`e0669d9b`, `pt_rf` only):** adds missing `LVPWELL` (`204/0`, `30.97 µm²`) to Track 5 `atb_pad` (`05d3b266`; XOR nothing else, DRC `0/0`; full chip `1647/1647` n+ diodes in LVPWELL, `0 FAIL`). `pt_wired` v5 ships the v4 cell (`2e3e49a9`, erratum).
- **Top-level `SPI` keepaway & `LO_I/Q` widening (`0eddcc11`):** `SPC3`/`SPC4` (fixing M1 spacing) slashes `d2h[6..8]->spi_mosi` coupling **`-95.8 %`** (`54.8 → 2.3 fF`, `Ccc_tot -58.0 %` `368.9 → 154.9 fF`), closing the v4 K4 `spi_mosi` aggressor undershoot (`-0.43 V → -0.034 V`, **K4 9/9 decks PASS**, `FAILS: none`); OpenROAD `SIGW` NDR (`0.84–1.32 µm`, `HMC_Via*_2X2`) slashes `LO_I/Q` resistance **`-56.3 %..-62.6 %`** (`364.6–418.6 Ω`, `0` 1-cut vias). All `27/27` protected nets stay inside the `+20 % R / +50 % 1-cut` band (`HOST_CLK` finite `1811.7 Ω`, `RAIL_rf_rx -19.2 %`, `DRT = 4`, `drc_main = 0`).
- **Wi-Fi HE20 OFDM closure (`1296f553`, sim only):** extracted TX + RX 64-QAM EVM/ACLR verified; `B17` test-board `50 Ω` 1:1 balun + `20 nH` choke and `att=60` / I/Q cal rules added above.
- **Not fixed in v5 (v4 hardware shipped):** `HL-06` host-link timing (`pt_core` re-harden failed the gate, `scratch/v5/hl06/REPORT.md`; digital macro stays v4 `7a6ff91a`); `LO-11` `RAIL_lod` spur; ATB codes 10 (`atb_no_leaf`) and 25 (wired-only, `INT-04`); remaining non-LO `INT-39` signal nets.

**v4 changes (`v4a8-rf`, unfilled GDS `51907e38`, filled `96068394`):**
- **`LO-16` fixed:** `pt_lo_txbuf` `35572e00` (wider supply mesh, multi-cut, frozen outline) ships; closes `RFT-06` (R+C TX end to end with the real LO: `+1.26 dBm`, `45 dB` image rejection at tt).
- **`INT-40` closed on rf:** fill uses `KSET=analog` with the keep-out minus `Pad` (`9269` dummies stripped, `0` in `64` boxes, `0` in pad openings).
- **`PDN-18` straps:** strapped rails `−94` to `−98 %` R vs v3; all 27 protected nets within `+20 %` (worst `RAIL_rf_rx` `+12.9 %`); the v3 `RAIL_lod` exception is retired.
- **Remaining errata (v4):** K2IR `1/497` (`iso_clk_obs.VDD`, closed in v5); ATB codes 10 and 25 not connected (`INT-04`); even `N_reg` only (`LO-17`, `LO-04`, both closed in v5); K4 `spi_mosi` aggressor case undershoots to `−0.43 V` at the pad (`-95.8 %` coupling reduction, `-0.034 V` K4 9/9 PASS in v5).

**v3 changes, chip-killer audits, assembly/power-grid state, and silicon errata:**
1. **v3 Track 5 native silicon fixes (`f89812cc`, `v3rel-rf-s8`, unfilled GDS `0d9d0099`, per-cell XOR `0/0` vs Track 5 masters, Rule-3 ACKed):**
   - **`atb_pad` (`ESD-08` CLOSED on `pt_rf` AND `pt_wired`, GDS `2e3e49a9`):** replaces v2's bare `pfet_03v3` gate on `ATB0`/`ATB1` with a `175 Ω` `ppolyf_u` series ESD resistor (`XRESD`), 6 V `nfet_06v0` CDM clamp (`MCDM`), and all 6 V thick-oxide pad/OVP/pass-gate devices (ON 5 V clamps `VBUS = 2.05–2.30 V` vs v2 `5.00 V`; Magic/KLayout DRC `0`, LVS `0`, Precheck `0`, K8 `0`; final K3 unfilled + filled PASS with **`0` fails** across all 74 openings and `0` thin-oxide devices on any pad node, `4/4` negs detected).
   - **`iso_clamp_x4` (`0737c80a`) (`PDN-19` crowbar FIXED in silicon on BOTH chips):** gated-input `NAND2(A, ~ISO)+INV` eliminates `ISO=1` crowbar across `A = 0..3.63 V` from v2 `38.9–87.3 µA` down to `≤ 1.12 nA` even at `ff 85 °C 3.63 V` (`ISO 1→0` glitch `≤ 1.25 mV`, unpowered back-feed `0.0 A`, `0` DRC/LVS/precheck/K8 findings). Only `pt_decap_tile` Rule-4 M1 bus width remains open in `PDN-19`.
2. **v3 PDN K2 P0 hook fixes & sign-off root-cause fixes (`PDN-13`, `c22c8f50`, `2addafda`, `a4ce31b6`, `279e5058`, `ec150b11`, `8d7493e5`, `8acfcfe3`):**
   - All v2 K2 single-cut via EM P0 hooks (`lo_txbuf.VSS` 12.7× via cap, `qvco.VSS` 6.2×, `isw_conv.VDD`, `vco_replica.VSS`, `lo_mmd_qdum.VSS`) are fixed on `pt_rf` v3 (`v3rel-rf-s8`, unfilled GDS `0d9d0099`); K2 continuity / shorts / island isolation PASS (`0` findings). Remaining K2IR errata (`5` of `497` pins, tracked in `PDN-13`): `lo_vreg.VSS` (`27.5 mA` HEAVY / `2.4 mA` `pin_currents`, 1 cut), `rxmix_i.VSS` (`3.1 mA`), `rxmix_q.VSS` (`3.1 mA`), `dac_i.VSS` (`2.3 mA`), plus `iso_clk_obs.VDD` `NO JOINT` (`0.0 mA`, `0` cuts, no plate — ruled survivable erratum by `coordinator-A`: K2 continuity confirms metal path to pad `VDD`, LVS by name binds it, Track 5 `iso_clamp_x4` static leakage `≤ pA`).
   - **Custom 2×2 via LEF (`279e5058`, `hookmc_vias.lef`):** replaced foundry tech-LEF `Via{2,3}_2X2_0_60` (`0 nm` bottom enclosure → `V3.3b`) with `HMC_Via{1-4}_2X2` (`0.06 µm` enclosure on all sides; verified `0` main DRC on `rf s6`/`s7`/`s8`).
   - **Metal5 antenna & SPI crosstalk fixes:** `BIAS_rfdriver` receiver diode (`ec150b11`, clears Metal5 `ANT.16_i_ANT.6` ratio `493.6 > 400`, pA leakage negligible vs `> 100 µA` bias → `chip_antenna = 0`); `SPC2` 2× spacing NDR on `spi_cs_n/sclk/mosi/miso` (`8d7493e5`, slashes `d2h_pin`/`spi_sclk` coupling `-43%..-63%`, clearing `CS_N` double-crossing with `~3×` margin); `data_tree_check.py` (`8acfcfe3`, verified `64/64` masters match `origin/main` by git blob SHA).
3. **v3 Track 1 (Precheck 1.8.2) & K1–K11 chip-killer suite (`0` open P0 findings on `v3rel-rf-s8` `0d9d0099`):**
   - **Precheck 1.8.2 (`PC_VER=182`, PDK `90e033ba`, `9bc6ca8a`):** official wafer.space Precheck 1.8.2 (`0` density, `0` zero-area, `0` antenna, `0` Magic DRC, `0` KLayout DRC); `fd_io` XOR-identical vs 1.8.1.
   - **K1 full-chip connectivity (`VER-KL2` & `INT-41` MITIGATED, `k1-rf-v3.json`):** PASS — `263/263` instances bound (`62` provider pads, `279/279` macro `c_*`, `35/35` `s_*`, `ref_matches_run_ref_spice=true`, `0` non-bond single-pin nets, `0` P0, `0` errata; 3/3 negative controls caught).
   - **K4 bootpath / POR / SPI / `INT-34` / `PWR-13` (`k4-v3.json`) & `TIM-40` (`tim40-v2.json`):** PASS `39/39` on final `(rf s8, wired s5e)` pair (`36/36` pos + `3/3` neg, `all_hashes_match=true`; `spi_e2e` `1011` rail-to-rail across `ff/tt/ss`; 64/64 `TIM-40` ngspice sweeps characterized).
   - **K2 / K3 / K5 / K6 / K8 / K9 / K10 / K11:** K2 continuity/shorts/islands PASS (`0` rail shorts, break/short/onecut negs caught); K3 unfilled+filled PASS **`0` fails** (`ESD-08` closed, `4/4` negs caught); K5 floating-gate PASS (`263/263` bound, `77` blocks / `805,787` MOS / `0` float, `0` UNDRIVEN/FLOAT_INPUT, both negs caught); K6 unfilled/filled GDS & cross-chip guard PASS; K8 well/bulk/latch-up PASS (`30` SPICE / `16,053` MOS, `5,287` NWELL, `2` DNWELL, `563` LVPWELL, `0` wellmerge, `0` P0); K9 structural polarity/switch/ATB/reset PASS (`chip_smoke_reset_ok=true`, `0` P0); K10 PASS (`1,701,548` dummies, `0` drawn touches, `0` pad-opening dummies, `0` keep-out dummies, negs caught); K11 PASS.
4. **v3 Track 4 hygiene (`3ff4a2da`, `f1ff1c98`, `f0509a46`):** `INT-41` mitigated (explicit validated `risk_ids` on all `194` rows of `spec/performance-requirements.json`, domain-prefix/`MOD-00` fallback removed from `verify_release.py`, 15/15 selftest PASS); 10 K7 ghost errata closed (`INT-32/33/34/36/37/38`, `PDN-12`, `INT-13`, `PAD-16`, `WRX-24`); `RFR-18` & `PAD-19` set to `risk-accepted`; `TIM-40` safe sequence landed; `PDN-19` Option a bounded.
5. **Digital macro (`9651fbd0`, GDS `7a6ff91a`, carried unchanged from v2):** exact v1/v0 pin & outline parity (`1716.000 × 1365.600 µm`), DRC/LVS/XOR/antenna `0`, `clamp_check` `61/61`, GLS PASS, 12-corner + full OCV + `ff_n40C_3v60` STA PASS (`0` reg-to-reg hold violations). Retains all safety interlocks (`PP-02/04/05/07/08/10a`, `refvcm` always-on, `RFT-07`, `INT-04`) and v2 silicon fixes (`ISL-05`, `RFT-08`, `DIG-12`, `CDC-03`, `DIG-13`, `DBG-04` RTL). `PP-09` (`lo_vreg` `TRIM`/`BYP`) stays hard-tied to defaults (`BYP=VSS`, `TRIM[2:0]=VDD`, `~2.78 V`).
6. **RF blocks, decap, and accepted risks (carried from v1/v2):** reworked `rxmix_i/q` & `bbfilter_i/q` (`RFR-17`; `bbfilter_q` rotated 90°); `RFR-18` `risk-accepted` (unconditionally stable on coupled `pkg-rf-bond-model.spice`, `Re(Zcm) ≥ +1.91 Ω` RX even at `rdie=0.03 Ω`); `VDD_LO` decap `~0.91 nF` (`0.445 nF` MIM, `LO-11`); `41` `pt_decap_tile` cells (`1703.8 pF`, `0` unhooked); `lo_mmd` spur `−28 to −37 dBc` (`LO-11`, use `lo_ext` fallback); `pt_pll_vreg2` r1 (`TIM-38`, `BYP` fallback); `rfdriver` slow-die misses `0 dBm` by `~2.3 dB` (`PDN-02`, external PA fallback); `pt_pll_ring` DJ `45.4 / 83.7 ps` (`TIM-39`).
7. **Dead-chip rule 1, boot path (`v3rel-rf-s8`, unfilled GDS `0d9d0099`, macro `9651fbd0` GDS `7a6ff91a`):**
   - *Chip level, routed layout (functional):* `chip_smoke` layout mode PASS (`3874` commands, `127/127` control ports toggled, `400` host-link samples `0` mismatches, `0` faults, `0` warnings; 3-cut layout negative control caught).
   - *Analog boot path (OpenRCX on `v3rel-rf-s8` `routed.def` + `hookmc_vias.lef` `6ee09b13` + POR PEX, ngspice `ss 3.15 V / tt 3.30 V / ff 3.45 V` untrimmed):* POR at macro pin releases cleanly once at **`35.11 / 41.17 / 46.19 ms`** (`ff / tt / ss`); `RESET_N` follows board (`0.000 V` low, `VDD` high); floating `POR_BYPASS` stays `0.0000 V`. Quiet SPI 100 % PASS (`32/32` SCLK, `2/2` CS_N, `9/9` MOSI, `16/16` MISO, all levels within rails).
   - *Boot-path all-aggressor SPI coupling (`SPC2` 2× spacing on `spi_*`, `8d7493e5`):* coupling onto `spi_cs_n` / `spi_sclk` / `spi_mosi` dropped `-53 %` / `-63 %` / `-43 %` vs `rf s7` (`spi_sclk` removed from `spi_cs_n` top neighbours). Every aggressor corner clears `≥ 0.3 V` monotonic `VDD/2` margin by `~3×` with `0` lost/extra edges and `0` reset glitches:
     - `spi_ff_aggr` (`3.45 V`): `cs_n` `[-0.769, 4.223] V`, monotonic `2/2`, **`0.956 / 0.952 V`** margin to `VDD/2`; `sclk` `[-0.231, 3.685] V` within rails.
     - `spi_tt_aggr` (`3.30 V`): all checks PASS; `cs_n` `[-0.832, 4.122] V`, monotonic `2/2`, **`0.829 / 0.829 V`** margin to `VDD/2`; `sclk` `[-0.250, 3.548] V` within rails.
     - `spi_ss_aggr` (`3.15 V`, converging rerun with `.options method=gear cshunt=1e-14 reltol=1e-3` because default trapezoidal integration hit a `timestep too small` abort at `47.21 ns`; `10 aF` per node is negligible against `pF` nets): `cs_n` `[-0.513, 3.643] V`, monotonic `2/2` (`rx=2`), **`1.083 / 1.087 V`** margin to `VDD/2`; `sclk` `[-0.194, 3.335] V` & `mosi` `[-0.048, 3.203] V` within rails.
     - Note: `-0.832 V` peak undershoot on `spi_cs_n` is an unclamped-diode upper bound (`bootpath/gen.py` omits `pt_antdiode`) on a 5 V-rated thick-oxide receiver (`gf180mcu_fd_sc_mcu7t5v0__buf_2`, abs max `6.0 V`).
   - *Timing-annotated (SDF) GLS:* Icarus `-gspecify` leaves `dffrnq_1` at X (as v1/v2); timing rests on 12-corner + full OCV post-route STA and function on GLS + layout `chip_smoke`.
8. **Top-level routing (`PDN-18`, `INT-39`), dummy-fill keep-outs (`INT-40`), and full v2 → v3 route table:**
   - **Track 3 NO-GO (widening deferred to v4):** `route_rc_ratchet_v3.txt` (`4172a3fd`, `rf s8`) is committed alongside unchanged `route_rc_ratchet_v2.txt`. **`DRT = 2`** (matches v2 baseline `2`). **Only ONE protected net exceeds `+20 %` vs `route_rc_ratchet_v2.txt` (recorded exception, `coordinator-A` `01:4xZ`): `RAIL_lod`** (`254.4` v2 build / `301.56` ratchet → `399.6 Ω`, `+57.1 %` vs build / `+32.5 %` vs ratchet; 1-cut vias `27` build / `30` ratchet → `45`, `+67 %` vs build / `+50 %` vs ratchet; metric is worst-pair segment, K2 continuity + hook IR on all `RAIL_lod` pins pass on `s8`, bring-up check: measure LO-divider rail drop). Three additional nets exceed `+20 %` vs the `v2-rf-b1` build while staying inside `route_rc_ratchet_v2.txt` (`RAIL_conv`, `RF_TX_P`, `VREF_CONV`; disclosed in full below). `HOST_CLK` reports `R = inf` in `route_rc_gate` (`antd_*` Metal2 pin feed-through artifact skipped by `route_rc_gate.py`; LVS by name connects `HOST_CLK`).
   - **Track 2 NO-GO (`INT-40`):** dense-refill trial placed `13,867` fill dummies inside pad openings (caught by K10); `pt_rf` stays on `KSET=rf` (`0` density regressions; deferred to v4).
   - **Other open analog / PDN items:** `PDN-19` (`pt_decap_tile` Rule-4 M1 width only; `iso_clamp_x4` crowbar fixed in silicon), `TIM-40`, `LO-18`, `DBG-04` (analog leaves), `LO-16`, `RFR-01`, `RFR-16`, `RFT-03`, `RFT-06`.

#### `pt_rf` v2 → v3 protected-net route comparison (`v2-rf-b1` → `v3rel-rf-s8` `0d9d0099`)

| net | R v2 build → v3 (Ω) | ΔR vs v2 build | ΔR vs v2 ratchet limit | Metal1 µm | 1-cut vias | band (vs v2 ratchet / build) |
|---|---|---|---|---|---|---|
| `HOST_CLK` | 1705.2 → inf | — | — | 82.3 → 119.8 | 42 → 52 | R = inf in route_rc_gate (`antd_*` feed-through artifact); LVS by name connects |
| `LNA_SRC_N` | 109.0 → 107.5 | -1.3 % | -1.8 % (109.51) | 0 → 0 | 4 → 4 | in band |
| `LNA_SRC_P` | 218.0 → 235.8 | +8.1 % | -9.4 % (260.33) | 0 → 1.7 | 8 → 8 | in band |
| `LNA_TAIL` | 222.6 → 211.1 | -5.2 % | -5.2 % (222.65) | 0 → 0 | 10 → 8 | in band |
| `LNA_TANK_N` | 75.4 → 83.0 | +10.1 % | +8.2 % (76.73) | 0 → 0 | 2 → 4 | in band |
| `LNA_TANK_P` | 297.4 → 318.4 | +7.1 % | +7.0 % (297.45) | 0 → 0 | 8 → 8 | in band |
| `LNA_VTK` | 351.0 → 354.6 | +1.0 % | +0.9 % (351.4) | 0 → 0 | 5 → 5 | in band |
| `LO_IN` | 875.0 → 897.4 | +2.6 % | +2.6 % (875.03) | 45.4 → 66.6 | 48 → 54 | in band |
| `LO_IP` | 803.9 → 948.1 | +17.9 % | +2.4 % (925.51) | 5.6 → 211.7 | 51 → 53 | in band |
| `LO_QN` | 1022.0 → 968.0 | -5.3 % | -5.3 % (1022.04) | 472.6 → 531.4 | 55 → 49 | in band |
| `LO_QP` | 964.9 → 1151.6 | +19.3 % | +3.0 % (1118.11) | 485 → 874.7 | 43 → 64 | in band |
| `RAIL_conv` | 450.8 → 864.5 | +91.8 % | -11.2 % (973.19) | 484.4 → 1045.5 | 88 → 99 | R > +20 % vs build only |
| `RAIL_debug` | 1055.3 → 1181.1 | +11.9 % | -2.0 % (1204.66) | 146.2 → 381.9 | 81 → 92 | in band |
| `RAIL_lo` | 422.0 → 411.9 | -2.4 % | -2.4 % (422.05) | 20.2 → 286.7 | 43 → 26 | in band |
| `RAIL_lod` | 254.4 → 399.6 | +57.1 % | +32.5 % (301.56) | 0 → 179.8 | 27 → 45 | **R > +20 % vs ratchet (recorded exception)**; 1-cut +67 % vs build / +50 % vs ratchet |
| `RAIL_pll` | 224.5 → 191.9 | -14.5 % | -21.5 % (244.58) | 282.8 → 548.2 | 81 → 68 | in band |
| `RAIL_rf_rx` | 286.4 → 282.0 | -1.5 % | -1.6 % (286.45) | 113.7 → 462.6 | 45 → 47 | in band |
| `RAIL_rf_tx` | 380.9 → 256.9 | -32.6 % | -41.1 % (435.98) | 621 → 96.3 | 34 → 35 | in band |
| `RF_RX_N` | 385.6 → 374.3 | -2.9 % | -2.9 % (385.67) | 1.7 → 0 | 10 → 8 | in band |
| `RF_RX_P` | 378.3 → 387.1 | +2.3 % | +2.3 % (378.37) | 1.1 → 0 | 10 → 8 | in band |
| `RF_TX_N` | 283.8 → 224.7 | -20.8 % | -20.8 % (283.8) | 19.6 → 18.5 | 22 → 14 | in band |
| `RF_TX_P` | 179.0 → 245.3 | +37.0 % | +0.2 % (244.86) | 0 → 290.1 | 6 → 8 | R > +20 % vs build only |
| `VDD_LO` | 5.8 → 6.8 | +16.7 % | +15.7 % (5.85) | 0 → 0 | 17 → 21 | in band |
| `VREF_CONV` | 1106.4 → 1460.3 | +32.0 % | +1.7 % (1435.46) | 0 → 432.9 | 50 → 72 | R > +20 % vs build only |
| `VREG_CDR` | 419.7 → 307.0 | -26.9 % | -26.9 % (419.76) | 21.3 → 7.8 | 47 → 23 | in band |
| `VREG_TX` | 158.4 → 108.7 | -31.4 % | -31.4 % (158.46) | 163.5 → 15.1 | 13 → 13 | in band |
| `WIRE_CK` | 771.4 → 753.7 | -2.3 % | -7.5 % (814.97) | 0 → 0 | 29 → 28 | in band |

Track 3 trunk straps (v3.1 candidate, not yet released): judged against `route_rc_ratchet_v2.txt` with the agreed band (R ≤ +20 %, 0 opens, rail one-cut vias ≤ +50 %); LVS by name 0 findings, check_conn PASS, chip_antenna 0, route gate 0 pdn shorts, 0 DRT shorts. `route_rc_ratchet_v3_1.txt` records this build. HOST_CLK on pt_rf reads R = inf in route_rc_gate on both v3 and v3.1 (gate artefact; LVS by name connects it).

#### `rf` v3 → v3.1 strapped protected-net route comparison (`v3rel-rf-s8` `0d9d0099` → `st2-rf-d` `ec16ae4d`)

| net | R v3 → v3.1 (Ω) | ΔR vs v3 | ΔR vs v2 ratchet limit | Metal1 µm | 1-cut vias | band (v2 ratchet) |
|---|---|---|---|---|---|---|
| `HOST_CLK` | inf → inf | n/a | n/a (1729.98) | 119.8 → 37.0 | 52 → 51 | in band (R = inf is the route_rc_gate artefact; LVS by name connects the net) |
| `LNA_SRC_N` | 107.5 → 108.6 | +1.0 % | -0.8 % (109.51) | 0 → 0 | 4 → 4 | in band |
| `LNA_SRC_P` | 235.8 → 218.0 | -7.5 % | -16.3 % (260.33) | 1.7 → 0 | 8 → 8 | in band |
| `LNA_TAIL` | 211.1 → 223.6 | +5.9 % | +0.4 % (222.65) | 0 → 0 | 8 → 10 | in band |
| `LNA_TANK_N` | 83.0 → 75.0 | -9.7 % | -2.3 % (76.73) | 0 → 0 | 4 → 2 | in band |
| `LNA_TANK_P` | 318.4 → 330.3 | +3.7 % | +11.0 % (297.45) | 0 → 0 | 8 → 10 | in band |
| `LNA_VTK` | 354.6 → 373.7 | +5.4 % | +6.3 % (351.4) | 0 → 0 | 5 → 9 | in band |
| `LO_IN` | 897.4 → 727.2 | -19.0 % | -16.9 % (875.03) | 66.6 → 6.2 | 54 → 27 | in band |
| `LO_IP` | 948.1 → 853.7 | -10.0 % | -7.8 % (925.51) | 211.7 → 282.8 | 53 → 43 | in band |
| `LO_QN` | 968.0 → 769.0 | -20.6 % | -24.8 % (1022.04) | 531.4 → 18.5 | 49 → 31 | in band |
| `LO_QP` | 1151.6 → 1046.1 | -9.2 % | -6.4 % (1118.11) | 874.7 → 992.9 | 64 → 34 | in band |
| `RAIL_conv` | 864.5 → 690.8 | -20.1 % | -29.0 % (973.19) | 1045.5 → 180.9 | 99 → 90 | in band |
| `RAIL_debug` | 1181.1 → 1214.4 | +2.8 % | +0.8 % (1204.66) | 381.9 → 415.5 | 92 → 97 | in band |
| `RAIL_lo` | 411.9 → 12.7 | -96.9 % | -97.0 % (422.05) | 286.7 → 8.4 | 26 → 20 | in band |
| `RAIL_lod` | 399.6 → 65.7 | -83.6 % | -78.2 % (301.56) | 179.8 → 0 | 45 → 19 | in band |
| `RAIL_pll` | 191.9 → 3.5 | -98.2 % | -98.6 % (244.58) | 548.2 → 7.8 | 68 → 69 | in band |
| `RAIL_rf_rx` | 282.0 → 264.9 | -6.0 % | -7.5 % (286.45) | 462.6 → 601.4 | 47 → 44 | in band |
| `RAIL_rf_tx` | 256.9 → 167.7 | -34.7 % | -61.5 % (435.98) | 96.3 → 159.6 | 35 → 46 | in band |
| `RF_RX_N` | 374.3 → 390.1 | +4.2 % | +1.1 % (385.67) | 0 → 3.9 | 8 → 10 | in band |
| `RF_RX_P` | 387.1 → 379.3 | -2.0 % | +0.3 % (378.37) | 0 → 0 | 8 → 8 | in band |
| `RF_TX_N` | 224.7 → 7.8 | -96.6 % | -97.3 % (283.8) | 18.5 → 0 | 14 → 0 | in band |
| `RF_TX_P` | 245.3 → 4.4 | -98.2 % | -98.2 % (244.86) | 290.1 → 0 | 8 → 0 | in band |
| `VDD_LO` | 6.8 → 2.3 | -66.2 % | -60.9 % (5.85) | 0 → 72.2 | 21 → 22 | in band |
| `VREF_CONV` | 1460.3 → 1214.4 | -16.8 % | -15.4 % (1435.46) | 432.9 → 23.5 | 72 → 58 | in band |
| `VREG_CDR` | 307.0 → 16.1 | -94.7 % | -96.2 % (419.76) | 7.8 → 0 | 23 → 0 | in band |
| `VREG_TX` | 108.7 → 6.7 | -93.8 % | -95.8 % (158.46) | 15.1 → 0 | 13 → 0 | in band |
| `WIRE_CK` | 753.7 → 723.4 | -4.0 % | -11.2 % (814.97) | 0 → 0 | 28 → 20 | in band |
